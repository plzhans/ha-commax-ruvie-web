# 구조와 프로토콜

개발자용 문서입니다. 설치와 사용법은 [README](../README.md)를 보세요.

## 통신 경로

월패드는 홈 네트워크 안에 있고 외부에서 직접 접근할 수 없다. 루비에 로그인
엔드포인트가 프록시 주소(`ls`)와 월패드 주소(`device`), TLS 사용 여부(`ssl`)를
반환하고, 이후 모든 SOAP 호출이 그 프록시를 통과한다.

```mermaid
sequenceDiagram
    autonumber
    participant HA as 홈어시스턴트
    participant Login as 로그인 서버<br/>ruvie.co.kr
    participant Proxy as 프록시<br/>ls:30128
    participant Pad as 월패드<br/>device:29700

    Note over HA,Login: 최초 1회, 세션 만료 시 재시도
    HA->>Login: POST user_id / password
    Login-->>HA: ls, device, ssl

    Note over HA,Pad: 조회 — 기기별로 한 번씩
    HA->>Proxy: POST getLightItem (order=1)
    Proxy->>Pad: 포워드
    Pad-->>Proxy: lightPower-Off + 전체 struct
    Proxy-->>HA: 응답

    Note over HA,Pad: 제어 — 읽고, 고치고, 되돌려 보내기
    HA->>Pad: getLightItem (order=1)
    Pad-->>HA: 전체 struct
    Note over HA: lightPower 요소만 치환<br/>이미 목표 상태면 전송 생략
    HA->>Pad: setLight (수정된 struct 전체)
    Pad-->>HA: ack
    HA->>Pad: getLightItem (order=1)
    Pad-->>HA: 반영된 상태
```

3~12번은 항상 하나씩만 흐른다. 월패드가 임베디드 gSOAP 장비라 겹친 요청을
버리므로, `RuvieClient`가 단일 락으로 전부 직렬화한다.

## 클라이언트 규칙

| 규칙 | 구현 위치 |
| --- | --- |
| 모든 요청을 단일 락으로 직렬화 | `api/client.py` `_call_lock` |
| 쓰기 전 전체 struct를 읽어 명령 요소만 치환 후 에코 | `api/client.py` `async_set_device` |
| 이미 목표 상태면 쓰기 생략, 단 `Do` 명령은 항상 전송 | `CategorySpec.momentary` |
| 명령 후 해당 기기 하나만 재조회 | `coordinator.py` `_async_refresh_device` |
| 세션 만료 시 1회 재로그인 후 재시도 | `api/client.py` `async_call` |

`set<Category>`는 장치 struct 전체를 요구한다. 그래서 읽기 응답의 `<return>` 내부
XML을 원본 그대로 보관했다가, 명령 요소만 치환해 되돌려 보낸다.

## 레이어

```
custom_components/commax_ruvie_use_web/
├─ api/              홈어시스턴트 의존성 없음. 단독 테스트·재사용 가능
│  ├─ soap.py        엔벨로프 생성, 응답 파싱, 태그 치환
│  ├─ client.py      로그인, 프록시 경유 전송, read-modify-write
│  ├─ model.py       요소명·enum 조회 헬퍼
│  └─ discovery.py   설치 기기 탐색
├─ categories.py     카테고리 레지스트리 (SOAP 표면의 단일 정의처)
├─ coordinator.py    폴링, 명령 후 부분 갱신
├─ entity.py         엔티티 공통 베이스
└─ <platform>.py     light / switch / climate / fan / cover / lock / valve / sensor
```

## XML 파싱

`defusedxml`로 엄격 파싱을 먼저 시도하고, 실패하면 정규식 기반 리프 추출로 폴백한다.
임베디드 gSOAP 스택이 네임스페이스 접두사를 선언하지 않고 내보내는 경우가 있어,
엄격 파싱만으로는 실제 동작하는 장비를 잃는다. `tests/test_soap.py`에 두 경로 모두
고정되어 있다.

## 요소명 확실성

캡처로 확인된 것은 명령 요소명뿐이다.

| 종류 | 예 | 확실성 |
| --- | --- | --- |
| 명령 | `lightPower-On`, `curtainDo-Close`, `dlDo-Door-Open` | 확인됨 |
| 상태 | `curtainStatus` vs `curtainState` | 펌웨어별 상이 |

상태 요소는 `CategorySpec.state_keys`의 후보 목록으로 조회한다. 조회는 대소문자와
구분자를 무시하므로 `boiler_current_temperature`도 `boilerCurrentTemperature`
후보에 걸린다. 새 펌웨어 대응은 후보를 추가하는 것으로 끝난다.

## 기기 탐색

`getDeviceCategoryItem`의 `enable-device-category`에서 카테고리별 개수를 읽는다.
개수가 `0`이면 건너뛰고, 보고되지 않은 카테고리는 `order`를 1부터 올려가며 오류가
날 때까지 탐색한다. 보고 키의 철자가 확인되지 않았으므로 "보고에 없음"을 "없는 기기"로
간주하지 않는다.

## 개발 환경

```bash
uv sync                # .python-version의 인터프리터까지 자동 설치
uv run pytest          # 홈어시스턴트 실제 부팅 테스트 포함
uv run ruff check .
uv run ruff format .
uv run mypy
```

CI는 lint·타입·테스트에 더해 hassfest와 HACS 액션 검증을 돌린다.

## 배포

GitHub Release를 발행하면 `.github/workflows/release.yml`이 동작한다.

1. `ci.yml`을 재사용해 lint·타입·테스트·hassfest·HACS 검증을 통과시킨다
2. 태그(`v0.2.0`)에서 버전을 뽑아 `manifest.json`에 기록한다
3. `custom_components/commax_ruvie_use_web/`의 **내용물**을 `commax_ruvie_use_web.zip`으로 묶는다
4. 같은 릴리스에 자산으로 첨부한다

`hacs.json`의 `zip_release: true`, `filename: commax_ruvie_use_web.zip` 때문에 HACS는 저장소
트리가 아니라 이 자산을 내려받는다. 그래서 zip 루트에 `manifest.json`이 있어야 한다.

저장소의 `manifest.json` 버전은 개발용 기준값이다. 배포 버전은 태그가 정한다.

배포 순서는 태그를 붙여 릴리스를 발행하는 것뿐이다.

```bash
git tag v0.2.0
git push origin v0.2.0
# GitHub에서 해당 태그로 Release 발행 → 워크플로가 나머지를 처리
```

## 프로토콜 확장

모델링되지 않은 기능은 `commax_ruvie_use_web.soap_call` 서비스로 직접 호출한다.

```yaml
action: commax_ruvie_use_web.soap_call
data:
  config_entry_id: <항목 ID>
  method: getFcuItem
  order: 1
response_variable: result
```

새 카테고리를 정식 지원하려면 `categories.py`에 `CategorySpec`을 추가하고 해당
플랫폼 모듈에 매핑을 넣는다.
