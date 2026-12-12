[English](README.md) · [简体中文](README.zh-CN.md) · 한국어

# Tokenearly 스트림 예제

**Tokenearly(토큰얼리) 개발자 API**용 전달 예제입니다. Python과 Node.js 프로그램이 API 키로 실시간 스트림 `wss://api.tokenearly.com/v1/stream`에 연결해 내 알림(또는 `announcement.binance` 같은 토픽)을 구독하고, 받은 메시지를 Discord, Slack, Feishu, DingTalk으로 전달합니다. 백오프로 자동 재연결하고, 저장한 커서부터 이어 받으며, 오프라인 동안 놓친 알림은 REST로 가져오고, 인증 오류가 나면 멈춥니다. 연결을 유지할 수 없는 환경을 위한 REST 폴링 예제도 포함되어 있습니다.

Last updated: 2026-12-12

> **Tokenearly는 사용자가 운영하는 URL로 알림을 POST하지 않습니다.** 사용자의 프로그램이 API에 연결해 알림을 읽습니다. 사용자 지정 「Webhook」 알림 채널은 종료되었고, 이 저장소(이전 이름 `webhook-examples`)의 예전 수신 서버 예제도 삭제했습니다. 아래의 Discord, Slack, Feishu, DingTalk 주소는 **사용자 채팅방의 봇 webhook**으로, 전달 프로그램이 메시지를 보내는 대상입니다. Tokenearly가 호출하는 주소가 아닙니다.

## 동작 방식

```
Tokenearly ──wss /v1/stream──▶ stream_forward.py / stream-forward.js ──HTTPS POST──▶ Discord · Slack · Feishu · DingTalk
  (API 키는 Authorization: Bearer 헤더)             (사용자 서버에서 실행)              (채팅방의 봇 webhook)
```

## 준비

1. https://tokenearly.com/dashboard 에 로그인해 「개발자 API」에서 API 키를 만듭니다. 이메일 인증을 마친 가입 계정이 신청할 수 있으며, 키 종류와 권한은 [인증 문서](https://tokenearly.com/ko/developers/authentication)를 참고하십시오.
2. 웹에서 이미 받고 있는 알림(설정한 소스, 키워드, 알림 언어 그대로)을 전달하려면 「전역 알림 관리 → 알림 채널」에서 「개발자 API」를 켭니다. 꺼져 있으면 내 알림이 생성되지 않습니다. 토픽 이벤트는 이 스위치가 필요 없습니다.
3. 메시지를 받을 채팅방에 봇 webhook을 만듭니다: Discord 채널 webhook, Slack incoming webhook, Feishu 그룹 봇, DingTalk 그룹 봇.
4. [.env.example](.env.example)을 `.env`로 복사하고 `TOKENEARLY_API_KEY`와 사용할 봇 주소를 입력한 뒤 불러옵니다(`set -a; . ./.env; set +a`).
5. 아래 프로그램 중 하나를 실행합니다.

## 프로그램

| 파일 | 스택 | 역할 | 실행 |
|---|---|---|---|
| [python/stream_forward.py](python/stream_forward.py) | Python 3.10+, `websockets`, `httpx` | 실시간 스트림 → 채팅방 | `pip install -r requirements.txt && python stream_forward.py` |
| [node/stream-forward.js](node/stream-forward.js) | Node.js 18+, `ws` | 실시간 스트림 → 채팅방 | `npm install && node stream-forward.js` |
| [python/poll_alerts.py](python/poll_alerts.py) | Python 3.10+, `httpx` | `GET /v1/alerts` 폴링 → 채팅방 | `python poll_alerts.py` |

전달 대상마다 작은 함수 하나입니다([python/destinations.py](python/destinations.py)의 `to_discord`, `to_slack`, `to_feishu`, `to_dingtalk`, [node/destinations.js](node/destinations.js)도 동일). 그대로 복사해 자신의 코드에 쓸 수 있습니다. 서명 보안을 켠 Feishu, DingTalk 봇도 지원합니다(`FEISHU_SECRET`, `DINGTALK_SECRET`). DingTalk 봇이 「사용자 지정 키워드」 보안 설정을 쓰면 메시지에 그 키워드가 들어 있어야 합니다. 봇 주소를 하나도 설정하지 않으면 메시지를 터미널에만 출력하므로 처음 시험해 보기에 편합니다.

### 구독 대상

`TOKENEARLY_TOPICS`는 스트림의 `topics` 파라미터로 전달됩니다:

| 값 | 받는 내용 |
|---|---|
| `my_alerts`(기본값) | `op = "alert"`: Bark, WeCom, Telegram으로 받는 것과 같은 알림 |
| `announcement.binance,news.*` | `op = "event"`: 구조화된 `data`가 있는 토픽 이벤트 |
| `my_alerts,announcement.*` | 둘 다, `op`로 구분 |

키로 읽을 수 있는 토픽은 `GET https://api.tokenearly.com/v1/topics`로 확인합니다. `*`에는 `my_alerts`가 포함되지 않으므로 따로 적어야 합니다.

## 연결 처리

온라인 [asyncapi.json](https://api.tokenearly.com/v1/asyncapi.json)과 [WebSocket 문서](https://tokenearly.com/ko/developers/websocket)의 규칙을 따릅니다:

- **인증 오류는 즉시 중단합니다.** 서버가 `{"op":"error","code":"invalid_api_key",…}`(또는 `missing_api_key`, `key_expired` 등)를 보낸 뒤 **4001**로 닫습니다. **4003**(요금제, 계정, IP 허용 목록)과 **4400**(`after` 커서 오류)도 복구할 수 없습니다. 그대로 재연결해도 소용없으므로 상태 코드 1로 종료합니다.
- **4029**는 이 키의 연결 한도가 사용 중이라는 뜻입니다. 기본적으로 키당 실시간 연결 1개입니다(`GET /v1/me`의 `limits.streams_per_key`). 최소 5초 기다린 뒤 점점 늘려 가며 재시도합니다.
- **네트워크 끊김과 서버 재시작**(1001 / 1006 / 1011 / 1012 / 1013, 그리고 4008)은 `after=<저장한 커서 또는 이벤트 ID>`로 재연결하며 1, 2, 4… 최대 60초 간격으로 기다립니다.
- **하트비트**: `welcome`에 `heartbeat_seconds`가 있습니다. 하트비트 두 주기 동안 아무 메시지도 없으면 연결이 끊긴 것으로 보고 다시 연결합니다.
- **놓친 알림**: 스트림은 토픽 이벤트는 다시 보내 주지만 내 알림은 다시 보내 주지 않습니다. 재연결 후 `GET /v1/alerts?after=<마지막 알림 ID>`로 가져오며(7일 보관), `429`이면 `Retry-After`만큼 기다립니다.
- **중복 제거**: 재전송과 REST 보충이 실시간 메시지와 겹칠 수 있어 알림과 이벤트 ID마다 한 번만 전달합니다. X 게시물의 첫 프레임이 축약본(`complete: false`)이면 완전한 버전이 도착했을 때 전달합니다.
- 이어 받을 위치는 메시지마다 `STATE_FILE`(기본 `tokenearly_state.json`)에 저장합니다.

잘못되었거나 폐기된 키로 실행한 결과(실제 실행):

```
$ TOKENEARLY_API_KEY=te_live_fake0000000000 python stream_forward.py
2026-12-12 09:46:36,871 WARNING no chat webhook configured (see .env.example): messages are only printed here
2026-12-12 09:46:38,761 ERROR server error invalid_api_key: This API key does not exist or has been revoked.
2026-12-12 09:46:39,076 ERROR stream closed with 4001: API key missing, invalid, reset, revoked or expired. Not reconnecting.
$ echo $?
1
```

## 메시지 형식

이 저장소는 메시지 형식 사본을 유지하지 않으며 온라인 정의를 기준으로 합니다:

- WebSocket 메시지, 종료 코드, 하트비트: [`/v1/asyncapi.json`](https://api.tokenearly.com/v1/asyncapi.json)
- 이벤트 JSON Schema: [`/v1/schema`](https://api.tokenearly.com/v1/schema)
- REST: [`/v1/openapi.json`](https://api.tokenearly.com/v1/openapi.json)
- 문서: [tokenearly.com/ko/developers](https://tokenearly.com/ko/developers), `op = "alert"` 필드는 [내 알림](https://tokenearly.com/ko/developers/my-alerts) 참고

[docs/payload.md](docs/payload.md)도 참고하십시오.

## 자주 묻는 질문

**Tokenearly가 제 엔드포인트를 직접 호출하게 할 수 있나요?** 아니요. 프로그램으로 받는 방법은 개발자 API뿐입니다: WebSocket 실시간 스트림, REST(`https://api.tokenearly.com/v1`), MCP(`https://api.tokenearly.com/v1/mcp`). 시스템에 HTTP 콜백이 필요하다면 이 전달 프로그램을 실행하고 자신의 엔드포인트로 보내는 함수를 하나 추가하면 됩니다.

**Cloudflare Workers 같은 서버리스 플랫폼에서 돌릴 수 있나요?** 실시간 스트림은 장시간 연결이 필요하므로 상시 실행되는 작은 프로세스(VPS, 컨테이너, 라즈베리 파이)를 쓰십시오. 예약 실행만 되는 플랫폼에서는 `poll_alerts.py`처럼 `GET /v1/alerts`를 폴링하십시오.

**전달 프로그램에서 필터링할 수 있나요?** 네. `alert.source.id`는 거래소나 뉴스 소스이고 `event.topic`은 `<유형>.<소스>` 형식이며, 둘 다 중복 제거에 쓸 수 있는 고정 ID가 있습니다. 보통은 웹에서 소스와 키워드를 설정하고 `my_alerts`를 그대로 전달하는 편이 간단합니다.

## 관련 프로젝트

Tokenearly가 공개한 모든 자산입니다. 상황에 맞는 진입점을 고르십시오:

- 웹사이트: [Tokenearly](https://tokenearly.com) — 암호화폐 거래소 토큰 상장 공지, 뉴스, X 활동 실시간 알림. [상장 타임라인](https://tokenearly.com/listings)과 [공개 상장 피드](https://tokenearly.com/api/public/listings.json)(JSON, 키 불필요)도 참고하십시오.
- 개발자 API 문서: [tokenearly.com/ko/developers](https://tokenearly.com/ko/developers) — REST, WebSocket 실시간 스트림, MCP.
- Python 패키지: [PyPI의 tokenearly](https://pypi.org/project/tokenearly/)([소스](https://github.com/tokenearly/tokenearly-python)) — `pip install tokenearly`, 공개 상장 피드를 읽는 명령줄 도구와 Python 클라이언트.
- Node.js 패키지: [npm의 tokenearly](https://www.npmjs.com/package/tokenearly)([소스](https://github.com/tokenearly/tokenearly-js)) — `npm install tokenearly`, 의존성 없는 명령줄 도구와 Node.js 클라이언트.
- n8n 템플릿: [10개 이상 암호화폐 거래소의 신규 토큰 상장 알림을 Telegram, Discord, Google Sheets로 보내기](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-sheets/)([소스](https://github.com/tokenearly/n8n-templates)) — 코드 없이 바로 가져올 수 있는 워크플로.
- Signal SDK: [signal-sdk](https://github.com/tokenearly/signal-sdk) — 자체 시그널을 Tokenearly로 보내는 Python 및 TypeScript 클라이언트.
- 자료 모음: [awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) — 거래소 공식 공지 페이지, 상장 알림 도구, 오픈소스 봇, 상장 효과 연구 모음.
- GitHub 조직: [github.com/tokenearly](https://github.com/tokenearly) — 모든 저장소(조직 프로필: [.github](https://github.com/tokenearly/.github)).
- Telegram: 공식 채널 [@tokenearly_channel](https://t.me/tokenearly_channel), 공식 봇 [@tokenearly_bot](https://t.me/tokenearly_bot).

## 라이선스

MIT © Tokenearly

---

Tokenearly(토큰얼리)는 암호화폐 거래소의 토큰 상장 공지, 뉴스, X(트위터) 활동을 실시간으로 모니터링하고 알림을 보내는 플랫폼입니다. Binance, OKX, Bybit, Bitget, MEXC, Gate.io, HTX, KuCoin, Upbit, Bithumb 등 10개 이상 거래소 공지와 8개 뉴스 소스를 모니터링하며(바이낸스와 Gate.io는 거래소 공식 WebSocket 실시간 수신으로 폴링 대기가 없고 나머지는 고빈도 폴링), 지정한 X 계정의 게시물·답글·리포스트·프로필 사진과 소개 변경을 서브초(게시부터 감지까지 최단 50ms)로 추적해 키워드로 필터링한 뒤 Telegram, Bark, PushDeer, WeCom, DingTalk, Feishu로 한국어·영어·중국어 알림을 제공하며 프로그램 연동용 개발자 API도 제공합니다.
