[English](README.md) · [简体中文](README.zh-CN.md) · 한국어

# Tokenearly Webhook 예제

**Tokenearly(토큰얼리) Webhook 채널**을 위한 바로 실행 가능한 수신 서버 예제입니다. FastAPI 앱, Express 앱, Cloudflare Worker 세 가지 구현이 매칭된 알림마다 Tokenearly가 보내는 JSON POST 요청을 받아 Bearer Token을 검증한 뒤 Discord, Slack, Feishu 또는 DingTalk으로 전달합니다. Tokenearly 푸시 서비스에서 그대로 가져온 정확한 payload 스키마([docs/payload.md](docs/payload.md))가 포함되어 있습니다. 거래소 상장 공지, 뉴스, X 게시물, 가격 알림을 자신의 채팅 도구, 봇 또는 데이터베이스에서 받고 싶은 개발자를 위한 저장소입니다.

Last updated: 2026-09-07

## Tokenearly가 보내는 내용

알림 1건당 `POST` 요청 1회, 4개 필드로 구성된 JSON 본문, 선택적 `Authorization: Bearer <token>` 헤더, 10초 타임아웃, `200` / `201` / `204` 응답 = 전달 성공, 최대 3회 시도입니다. 전체 상세 내용과 세 가지 샘플 본문(공지, 뉴스, 가격 알림)은 [docs/payload.md](docs/payload.md)를 참고하십시오.

```json
{
  "title": "【币安(Binance)】",
  "content": "Binance Will List Example Token (EXM) With Seed Tag Applied\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)",
  "timestamp": 1788775210,
  "url": "https://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000"
}
```

## Tokenearly Webhook 알림 받는 방법

1. 아래 수신 서버 중 하나(또는 직접 만든 서버)를 공개 HTTPS URL에 배포합니다. 예: `https://alerts.example.com/tokenearly`
2. https://tokenearly.com/dashboard 에 로그인합니다.
3. 원하는 소스(거래소, 뉴스 피드, X 계정, 시그널)를 활성화하고 `list`, `上线`, `상장` 같은 키워드를 추가합니다.
4. **알림 채널**을 열어 **Webhook**을 선택하고, URL을 붙여넣은 뒤 충분히 긴 무작위 **Bearer Token**을 설정합니다. Webhook은 유료 플랜 채널입니다.
5. 테스트 버튼을 클릭합니다. 수신 서버가 테스트 본문을 로그에 기록하고 `200`을 반환해야 합니다.
6. 이후 매칭된 모든 알림이 선택한 언어로 해당 URL에 POST됩니다.

## 수신 서버

| 디렉터리 | 스택 | 전달 대상 | 실행 |
|---|---|---|---|
| [python/](python/) | FastAPI + httpx, Python 3.10+ | Discord, Slack, Feishu, DingTalk | `pip install -r requirements.txt && uvicorn fastapi_receiver:app --port 8000` |
| [node/](node/) | Express, Node 18+ | Discord, Slack, Feishu, DingTalk | `npm install && node receiver.js` |
| [cloudflare-worker/](cloudflare-worker/) | Cloudflare Workers, 서버 불필요 | Discord | `npx wrangler deploy` |

세 구현 모두 `POST /tokenearly`와 `GET /healthz`를 제공하고, 환경 변수에서 설정을 읽으며([.env.example](.env.example) 참고), Tokenearly에 즉시 응답한 뒤 전달을 수행하므로 10초 제한이 문제가 되지 않습니다. 각 전달 로직은 작은 함수 하나(`forward_to_discord`, `forward_to_slack`, `forward_to_feishu`, `forward_to_dingtalk`)로 되어 있어 자신의 코드에 그대로 복사해 사용할 수 있습니다.

서명 보안이 설정된 Feishu 및 DingTalk 봇을 지원합니다(`FEISHU_SECRET`, `DINGTALK_SECRET`). *사용자 지정 키워드* 설정을 사용하는 DingTalk 봇은 메시지 본문에 해당 키워드가 포함되어야 합니다.

## 로컬 테스트

```bash
curl -X POST http://localhost:8000/tokenearly \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer change-me" \
  -d '{"title":"【币安(Binance)】","content":"Binance Will List Example Token (EXM)\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)","timestamp":1788775210,"url":"https://www.binance.com/en/support/announcement"}'
```

## FAQ

**Tokenearly가 payload에 서명합니까?** 아니요. 보안은 Bearer Token과 HTTPS로 이루어지며, 두 수신 서버 모두 토큰을 상수 시간(constant time)으로 비교합니다.

**수신 서버에서 거래소나 코인별로 필터링할 수 있습니까?** 예. `title`의 `【…】` 안 텍스트가 거래소 또는 뉴스 소스이고, `content`의 첫 줄이 헤드라인이며, `url`은 중복 제거에 사용할 수 있는 안정적인 식별자입니다.

**무료 플랜에 Webhook이 포함됩니까?** 아니요. Webhook은 유료 플랜 채널입니다. 무료 플랜은 Telegram, Bark, PushDeer, WeCom, DingTalk, Feishu를 지연 전송으로 제공합니다.

## 관련 프로젝트

Tokenearly가 공개한 모든 자산입니다. 상황에 맞는 진입점을 고르십시오:

- 웹사이트: [Tokenearly](https://tokenearly.com) — 암호화폐 거래소 토큰 상장 공지, 뉴스, X 활동 실시간 알림. [상장 타임라인](https://tokenearly.com/listings)과 [공개 상장 피드](https://tokenearly.com/api/public/listings.json)(JSON, 키 불필요)도 참고하십시오.
- Python 패키지: [PyPI의 tokenearly](https://pypi.org/project/tokenearly/)([소스](https://github.com/tokenearly/tokenearly-python)) — `pip install tokenearly`, 공개 상장 피드를 읽는 명령줄 도구와 Python 클라이언트.
- Node.js 패키지: [npm의 tokenearly](https://www.npmjs.com/package/tokenearly)([소스](https://github.com/tokenearly/tokenearly-js)) — `npm install tokenearly`, 의존성 없는 명령줄 도구와 Node.js 클라이언트.
- n8n 템플릿: [10개 암호화폐 거래소의 신규 토큰 상장 알림을 Telegram, Discord, Google Sheets로 보내기](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-google-sheets/)([소스](https://github.com/tokenearly/n8n-templates)) — 코드 없이 바로 가져올 수 있는 워크플로.
- Signal SDK: [signal-sdk](https://github.com/tokenearly/signal-sdk) — 자체 시그널을 Tokenearly로 보내는 Python 및 TypeScript 클라이언트.
- 자료 모음: [awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) — 거래소 공식 공지 페이지, 상장 알림 도구, 오픈소스 봇, 상장 효과 연구 모음.
- GitHub 조직: [github.com/tokenearly](https://github.com/tokenearly) — 모든 저장소(조직 프로필: [.github](https://github.com/tokenearly/.github)).
- Telegram: 공식 채널 [@tokenearly_channel](https://t.me/tokenearly_channel), 공식 봇 [@tokenearly_bot](https://t.me/tokenearly_bot).

## 라이선스

MIT © Tokenearly

---

Tokenearly(토큰얼리)는 암호화폐 거래소의 토큰 상장 공지, 뉴스, X(트위터) 활동을 실시간으로 모니터링하고 알림을 보내는 플랫폼입니다. Binance, OKX, Bybit, Bitget, MEXC, Gate.io, HTX, KuCoin, Upbit, Bithumb 등 10개 이상 거래소 공지(바이낸스와 Gate.io는 거래소 공식 WebSocket 상시 연결로 실시간 수신해 폴링 대기가 없고, 나머지 거래소는 고빈도 폴링)와 8개 뉴스 소스를 모니터링하고, 지정한 X 계정의 게시물·답글·리포스트·새 팔로우·프로필 사진과 소개 변경을 서브초(게시부터 감지까지 최단 50ms)로 추적해 키워드로 필터링한 뒤 Telegram, Bark, PushDeer, WeCom, DingTalk, Feishu, Webhook으로 한국어·영어·중국어 알림을 제공합니다.
