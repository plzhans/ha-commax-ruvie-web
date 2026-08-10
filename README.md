# 코맥스 루비에 (Commax Ruvie Web)

*한국어 · [English](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/README.en.md)*

[![GitHub](https://img.shields.io/badge/GitHub-plzhans%2Fha--commax--ruvie--web-181717?logo=github)](https://github.com/plzhans/ha-commax-ruvie-web)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Release](https://img.shields.io/github/v/release/plzhans/ha-commax-ruvie-web)](https://github.com/plzhans/ha-commax-ruvie-web/releases)
[![Downloads](https://img.shields.io/github/downloads/plzhans/ha-commax-ruvie-web/total)](https://github.com/plzhans/ha-commax-ruvie-web/releases)
[![Stars](https://img.shields.io/github/stars/plzhans/ha-commax-ruvie-web)](https://github.com/plzhans/ha-commax-ruvie-web/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/LICENSE)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=plzhans&repository=ha-commax-ruvie-web&category=integration)

코맥스 루비에 월패드를 홈어시스턴트에 연결하는 통합입니다. 월패드로 하던 조명, 난방,
환기, 커튼 조작을 홈어시스턴트 대시보드와 자동화, 음성 비서로 할 수 있습니다.

## 기존 방식과 다른 점

월패드를 홈어시스턴트에 연결하려면 보통 **패킷을 주고받을 하드웨어**가 필요합니다.
RS-485 컨버터나 브릿지 허브(EW11 등)를 월패드의 통신선에 연결하고, 기종에 맞는 패킷
설정을 넣어야 합니다.

이 통합은 **그 하드웨어가 필요 없습니다.** 루비에 앱이 사용하는 통로로 연결하기
때문에, 패킷을 직접 다루는 장비 없이 계정만으로 동작합니다. 인터넷을 거치므로 연결이
필요한 대신, 집 밖에서도 그대로 제어됩니다.

## 연결 구조

우리 집 월패드는 인터넷에서 직접 찾아갈 수 없습니다. 그래서 홈어시스턴트가 먼저
루비에 서버에 로그인해 접속 정보를 받고, 이후 조회와 제어가 모두 그 서버를 거쳐
전달됩니다.

- **처음 연결** — 아이디·비밀번호로 로그인하고 우리 집 월패드 접속 정보를 받습니다.
- **상태 확인** — 조회 주기마다 루비에 서버를 통해 각 기기 상태를 물어봅니다.
- **제어** — 버튼을 누르면 루비에 서버를 통해 월패드로 명령이 전달됩니다.

월패드는 상태가 바뀌어도 먼저 알려주지 않습니다. 그래서 홈어시스턴트가 주기적으로
물어보는 방식이고, 이 간격이 아래 **설정 → 조회 주기**입니다.

## 지원 기기

월패드에 설치된 기기는 자동으로 찾아냅니다. 아래 목록 중 우리 집에 있는 것만 나타납니다.

| 기기 | 홈어시스턴트에서 |
| --- | --- |
| 조명 | 켜기 / 끄기 |
| 일괄조명 | 일괄점등 / 일괄소등 |
| 보일러 | 켜기 / 끄기, 희망 온도 |
| FCU 냉난방기 | 켜기 / 끄기, 온도, 모드, 풍량 |
| 시스템에어컨 | 켜기 / 끄기 |
| 환기 | 켜기 / 끄기, 풍량 3단계 |
| 커튼 | 열기 / 닫기 / 정지 |
| 콘센트 | 켜기 / 끄기 |
| 도어락 | 잠그기 (열기는 **안전** 참고) |
| 가스밸브 | 잠그기 (열기는 **안전** 참고) |
| 검침 | 수도 · 가스 · 전기 · 난방 사용량 |

## 준비물

- **루비에 앱 계정** — 평소 앱에서 쓰는 아이디와 비밀번호
- **홈어시스턴트 2026.3 이상**

## 설치

### HACS로 설치 (권장)

1. HACS 화면 오른쪽 위 **⋮** → **사용자 지정 저장소**
2. 저장소 주소에 `https://github.com/plzhans/ha-commax-ruvie-web` 를 넣고 종류는
   **통합(Integration)** 선택 후 추가
3. 목록에서 **Commax Ruvie (Web)** 를 찾아 다운로드
4. 홈어시스턴트 재시작

### 직접 복사해서 설치

`custom_components/commax_ruvie_use_web` 폴더를 홈어시스턴트 설정 폴더 안의
`custom_components` 아래에 복사하고 재시작합니다.

## 계정 연결

1. **설정 → 기기 및 서비스 → 통합 추가**
2. **Commax Ruvie (Web)** 검색
3. 루비에 앱 아이디와 비밀번호, **프록시 인증 정보** 입력

**고급** 항목(기기 ID·토큰·로그인 주소)은 비워 두면 됩니다.

연결되면 월패드에 설치된 기기를 자동으로 찾아 등록합니다. 처음엔 조명·일괄조명·난방·
FCU·시스템에어컨·검침이 켜져 있고, 나머지(환기·커튼·콘센트·가스밸브·도어락)는 **구성**
화면의 **제어할 기기 종류**에서 필요할 때 켜면 됩니다.

## 설정

통합 화면의 **구성** 버튼에서 바꿀 수 있습니다.

| 항목 | 기본값 | 설명 |
| --- | --- | --- |
| 조회 주기 | 1시간 | 월패드 상태를 확인하는 간격 (15초 ~ 1시간) |
| 요청 제한 시간 | 15초 | 응답을 기다리는 시간 |
| 현관문 원격 열기 허용 | 꺼짐 | **안전** 참고 |
| 가스밸브 원격 열기 허용 | 꺼짐 | **안전** 참고 |
| 제어할 기기 종류 | 6종 | 엔티티로 만들 기기 종류 선택 |
| 프록시 포트 | 30128 | 바꾸지 마세요 |
| 월패드 포트 | 29700 | 바꾸지 마세요 |

### 조회 주기

월패드는 상태가 바뀌어도 알려주지 않습니다. 그래서 통합이 주기적으로 물어봅니다.

이 주기는 **월패드에서 직접 조작한 내용이 홈어시스턴트에 나타나기까지 걸리는
시간**입니다. 기본값 1시간이면, 벽 스위치로 끈 불이 홈어시스턴트에 반영되기까지
최대 한 시간이 걸립니다.

**홈어시스턴트에서 내리는 명령은 주기와 상관없이 즉시 전달됩니다.** 주기는 상태를
읽어오는 쪽에만 영향을 줍니다.

주기를 짧게 할수록 코맥스 서버에 자주 요청합니다. 기기 16개 기준입니다.

| 조회 주기 | 하루 요청 수 | 벽 조작 반영까지 |
| --- | --- | --- |
| 1분 | 약 23,000회 | 최대 1분 |
| 5분 | 약 4,600회 | 최대 5분 |
| **1시간 (기본)** | **약 380회** | 최대 1시간 |

상태가 실시간으로 보여야 하는 자동화를 만든다면 주기를 줄이세요. 다만 요청량이
그만큼 늘어나고, 코맥스가 요청 빈도를 제한할 경우 그 영향은 사용자가 감수해야
합니다.

## 안전

**현관문 열기와 가스밸브 열기는 기본적으로 막혀 있습니다.**

켜기 전까지는 홈어시스턴트 화면에 열기 버튼 자체가 나타나지 않습니다.

현관문 원격 열기를 켜면, 홈어시스턴트에 접근할 수 있는 모든 경로에서 현관문이
열립니다. 자동화와 음성 비서도 포함됩니다. 잘못 만든 자동화 하나나 음성 비서의
오인식으로 문이 열릴 수 있습니다.

가스밸브는 대부분의 월패드에서 원격으로 잠글 수만 있고 열 수는 없습니다. 잠금은
기본으로 동작합니다.

## 문제 해결

### 값이 "알 수 없음"으로 표시됩니다

월패드 기종에 따라 상태를 알려주는 방식이 조금씩 다릅니다. 켜고 끄는 것은 되는데
현재 상태만 안 보이는 경우가 여기에 해당합니다.

기기 화면에서 **진단 정보 다운로드**를 눌러 받은 파일을
[이슈](https://github.com/plzhans/ha-commax-ruvie-web/issues)에 첨부해 주시면
해당 기종을 지원 목록에 추가합니다.

### 일부 기기가 나타나지 않습니다

월패드가 알려주지 않는 기기는 등록되지 않습니다. 홈어시스턴트를 재시작한 뒤에도
없다면 위와 같이 진단 정보를 첨부해 이슈를 남겨 주세요.

### "인증 정보가 거부되었습니다"

루비에 앱에서 같은 아이디와 비밀번호로 로그인되는지 먼저 확인하세요. 비밀번호를
바꿨다면 홈어시스턴트가 다시 입력을 요청합니다.

### 연결이 자주 끊깁니다

공인 IP가 바뀌면 월패드 주소도 바뀝니다. **개발자 도구 → 작업**에서
`commax_ruvie_use_web.relogin` 을 실행하면 주소를 다시 받아옵니다.

## 기여

구조와 프로토콜 설명은 [docs/ARCHITECTURE.md](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/docs/ARCHITECTURE.md)에 있습니다.

## 크레딧

코맥스(COMMAX)와 제휴하거나 승인받은 프로젝트가 아닙니다.

## 라이선스

MIT — [LICENSE](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/LICENSE) 참고.
