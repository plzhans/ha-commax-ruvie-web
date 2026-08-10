"""gSOAP envelope construction and response parsing.

The wall-pad speaks a hand-rolled gSOAP dialect: writes echo the *entire* device
struct back with only the command element changed. That is why this module keeps
the raw inner XML of a read alongside the parsed values -- the inner XML is the
template a subsequent write is built from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from defusedxml import ElementTree as DefusedElementTree

from .exceptions import RuvieResponseError

_ENVELOPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"'
    ' xmlns:SOAP-ENC="http://schemas.xmlsoap.org/soap/encoding/"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' xmlns:xsd="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:ns="{ns}">'
    "<SOAP-ENV:Body SOAP-ENV:encodingStyle="
    '"http://schemas.xmlsoap.org/soap/encoding/">'
    "<ns:{method}>{inner}</ns:{method}>"
    "</SOAP-ENV:Body></SOAP-ENV:Envelope>"
)

_RETURN_RE = re.compile(r"<return\b([^>]*)>([\s\S]*?)</return>", re.IGNORECASE)
_TYPE_RE = re.compile(r'xsi:type="([^"]+)"', re.IGNORECASE)


def xml_escape(value: Any) -> str:
    """Escape ``value`` for use as XML character data."""
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_envelope(method: str, inner: str, namespace: str) -> str:
    """Wrap ``inner`` in a SOAP envelope for ``method``."""
    return _ENVELOPE.format(ns=namespace, method=method, inner=inner)


def fields_to_xml(fields: dict[str, Any] | None) -> str:
    """Render ``{element: value}`` pairs as sibling XML elements."""
    return "".join(f"<{k}>{xml_escape(v)}</{k}>" for k, v in (fields or {}).items())


def _localname(tag: str) -> str:
    """Strip an XML namespace from ``tag``."""
    return tag.rpartition("}")[2]


def _flatten(element: Any, out: dict[str, str]) -> None:
    """Collect leaf ``tag -> text`` pairs from ``element`` into ``out``."""
    for child in element:
        if len(child):
            _flatten(child, out)
            continue
        name = _localname(child.tag)
        out[name] = (child.text or "").strip()


@dataclass(frozen=True)
class SoapResponse:
    """A parsed ``get``/``set`` response."""

    method: str
    raw: str
    fault: str | None = None
    values: dict[str, str] = field(default_factory=dict)
    inner: str | None = None
    """Raw XML inside ``<return>``, used as the template for writes."""

    return_type: str | None = None
    """The ``xsi:type`` of ``<return>``, echoed back on writes."""


def parse_response(method: str, raw: str) -> SoapResponse:
    """Parse a raw SOAP body into a :class:`SoapResponse`.

    Raises:
        RuvieResponseError: if ``raw`` is not well-formed XML or carries no
            SOAP Body.

    """
    try:
        root = DefusedElementTree.fromstring(raw)
    except Exception:
        # Embedded gSOAP stacks emit undeclared namespace prefixes often enough
        # that strict parsing alone would lose working devices.
        return _parse_leniently(method, raw)

    body = next(
        (child for child in root if _localname(child.tag) == "Body"),
        None,
    )
    if body is None:
        raise RuvieResponseError(f"{method}: response has no SOAP Body")

    for child in body:
        if _localname(child.tag) == "Fault":
            values: dict[str, str] = {}
            _flatten(child, values)
            return SoapResponse(
                method=method,
                raw=raw,
                fault=values.get("faultstring") or "unknown SOAP fault",
            )

    values = {}
    for child in body:
        _flatten(child, values)

    extracted = extract_return(raw)
    inner = extracted[1] if extracted else None
    return_type = extracted[0] if extracted else None
    return SoapResponse(
        method=method,
        raw=raw,
        values=values,
        inner=inner,
        return_type=return_type,
    )


#: Matches leaf elements only -- the text capture forbids nested markup.
_LEAF_RE = re.compile(r"<([A-Za-z_][\w.:-]*)\b[^>]*>([^<]*)</\1>")
_FAULTSTRING_RE = re.compile(
    r"<(?:[\w.-]+:)?faultstring\b[^>]*>([\s\S]*?)</(?:[\w.-]+:)?faultstring>",
    re.IGNORECASE,
)


def _parse_leniently(method: str, raw: str) -> SoapResponse:
    """Recover values from XML that a strict parser rejected.

    Raises:
        RuvieResponseError: if ``raw`` carries no recognisable elements at all.

    """
    if fault := _FAULTSTRING_RE.search(raw):
        return SoapResponse(method=method, raw=raw, fault=fault.group(1).strip())

    values = {
        _localname(tag).rpartition(":")[2]: text.strip()
        for tag, text in _LEAF_RE.findall(raw)
    }
    if not values:
        raise RuvieResponseError(f"{method}: malformed XML response")

    extracted = extract_return(raw)
    return SoapResponse(
        method=method,
        raw=raw,
        values=values,
        inner=extracted[1] if extracted else None,
        return_type=extracted[0] if extracted else None,
    )


def extract_return(raw: str) -> tuple[str | None, str] | None:
    """Return ``(xsi_type, inner_xml)`` of the ``<return>`` element, if present."""
    match = _RETURN_RE.search(raw)
    if not match:
        return None
    type_match = _TYPE_RE.search(match.group(1))
    return (type_match.group(1) if type_match else None, match.group(2))


def _tag_pattern(tag: str) -> re.Pattern[str]:
    """Build a regex matching ``<tag ...>...</tag>`` but never ``<tag-Foo>``."""
    return re.compile(
        rf"(<{re.escape(tag)}(?=[\s>])[^>]*>)([\s\S]*?)(</{re.escape(tag)}>)",
        re.IGNORECASE,
    )


def read_tag(inner: str, tag: str) -> str | None:
    """Read the text of ``<tag>`` inside ``inner``, or ``None`` when absent."""
    match = _tag_pattern(tag).search(inner)
    return match.group(2).strip() if match else None


def replace_tag(inner: str, tag: str, value: Any) -> str:
    """Return ``inner`` with ``<tag>`` set to ``value``, appending it if missing."""
    escaped = xml_escape(value)
    pattern = _tag_pattern(tag)
    if pattern.search(inner):
        return pattern.sub(rf"\g<1>{escaped}\g<3>", inner, count=1)
    return f"{inner}<{tag}>{escaped}</{tag}>"


def default_return_type(category: str) -> str:
    """Fallback ``xsi:type`` for ``set<Category>`` when the read had none."""
    return f"ns:{category[0].lower()}{category[1:]}"
