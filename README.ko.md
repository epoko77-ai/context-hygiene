# context-hygiene

> **Claude Code · Codex CLI · Antigravity(`agy`) 통합 Turn-1 X-Ray · 프롬프트 캐시 최적화 · 100% 롤백 가드**

[English](README.md) · **한국어**

<p align="center">
  <img src="assets/demo.gif" alt="context-hygiene 24초 시범 영상" width="840" />
  <br />
  <sub>24초 시범 영상 · <a href="https://github.com/epoko77-ai/context-hygiene/releases/tag/v0.2.0">v0.2.0 릴리스에서 1080p MP4 다운로드</a></sub>
</p>

---

## 설치 없이 10초 만에 스캔 (`scan`)

단 한 줄로 **Claude Code · Codex CLI · Antigravity(`agy`)** 최근 30일 사용량과 **Turn-1 비만** *(첫 질문을 보내기도 전에 매번 기본으로 깔리는 스킬·플러그인·MCP 설명서 무게)*을 X-Ray로 진단합니다:

```bash
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
```

실제 출력 예시 (멀티 에이전트 환경, 프로젝트명 익명화):

```text
╭──────────────────────────────────────────────────────────────────────────╮
│ CONTEXT HYGIENE SCAN (since 2026-11-01) — Zero Model Downgrade           │
├──────────────────────────────────────────────────────────────────────────┤
│ Total: 36,136,630,549 (36.14B) | Cache Read: 96.3% | Out: 217.7M         │
│ Agents: Claude 22.30B | Codex 10.25B | agy 3.58B                         │
├──────────────────────────────────────────────────────────────────────────┤
│ WASTE DRIVER 1: O(N^2) Ultra-Long Sessions (251+ calls)                  │
│   ███████████░░░░░░░  60.9% of Claude cache (44 sessions)                │
│ WASTE DRIVER 2: Turn-1 Static Bloat (0-call globals & heavy plugins)     │
│   ██████████████████  73.5% of Turn-1 median (51,865 tok)                │
│   0-call skills: 32 (~6,502t) | 0-call agents: 32 (~2,713t)              │
│   Heavy/0-call plugins ON: 2 (~29,670t + tools)                          │
│   0-call MCP connectors : 7 (45 tools) -> disable in app UI              │
│   Codex remote skill packs: 7 packs (33 skills)                          │
│   Project MEMORY (kept) : max ~7,108t (my-media-project)                 │
├──────────────────────────────────────────────────────────────────────────┤
│ EST. CONSERVATIVE SAVINGS: ~13.6B (37.7% of total)                       │
│   Zero model downgrade | Zero lossy auto-compact | 100% rollback         │
╰──────────────────────────────────────────────────────────────────────────╯

Next Step (copy-paste):
  Preview : context-hygiene apply --dry-run --disable-plugin vercel-plugin@vercel-vercel-plugin --keep-plugin-in ~/my-web-app
  Apply   : context-hygiene apply --disable-plugin vercel-plugin@vercel-vercel-plugin --keep-plugin-in ~/my-web-app
  Rollback: context-hygiene rollback latest
  Manual  : Disable 0-call MCPs in Claude -> Settings -> Connectors: demo_server(13), ...
```

---

## 왜 만들었는가

프롬프트 캐시 적중률 95% 이상은 정상이며 오히려 비용을 아껴줍니다(일반 입력 대비 약 90% 할인). 진짜 캐시 읽기가 폭발하는 원인은 두 가지입니다.
1. **Turn-1 기본 컨텍스트 비만** *(첫 턴 오버헤드 — 내가 첫 마디를 치기도 전에 AI 머릿속에 매번 깔아두는 기본 짐)*: 쓰지도 않는 전역 스킬·에이전트·플러그인·MCP가 매 API 호출마다 반복 읽기됨
2. **$O(N^2)$ 초장기 세션**: 컨텍스트 400K~960K 상태에서 수백~수천 회 도구 호출 누적

아이러니하게도 **무거운 "토큰 절약 스킬(`SKILL.md`)"은 그 자체로 Turn-1 오버헤드 *(첫 턴 기본 적재량)*를 늘리는 역설**이 있습니다.

`context-hygiene`는 **모델 다운그레이드 0% · 강제 요약(compact) 0%** 원칙으로 이 두 병목만 정밀하게 걷어내는 **오픈소스 실무 유틸리티**(Python 3.9+ 표준 라이브러리 전용, LLM 호출 0회)입니다.

- **원커맨드 `scan` 스코어카드**: 3대 에이전트 `audit` + Turn-1 `xray` + 내 환경 맞춤 복붙용 `apply` 명령어까지 한 화면에 출력
- **0회 호출 MCP 커넥터 · Codex 원격 플러그인 탐지**: 로컬에서 끌 수 없는 앱 UI 커넥터/플러그인까지 정확히 짚어 안내
- **안전 격리 + 외부 심링크 보호**: 0회 호출 전역 항목만 아카이브로 이동(삭제 없음), `~/.gemini/skills`·`~/.agents/skills`·`~/.codex/skills` 심링크 참조 대상은 절대 보호
- **프로젝트 단위 플러그인 스코핑**: 전역에서는 끄고 필요한 프로젝트에만 로컬 활성화(`--keep-plugin-in`)
- **비차단 세션 경계 훅(`H9-01`)**: `호출 150회` 또는 `컨텍스트 350K` 도달 시 **세션당 1회만 stderr 경고** (커스텀 `statusLine`이 없어도 `transcript_path` tail 폴백으로 동작)
- **3개 도구 공통 6줄 초경량 룰**: Claude Code(`CLAUDE.md`) · Codex(`AGENTS.md`) · Antigravity(`GEMINI.md`)
- **1커맨드 100% 롤백**: 모든 `apply` 직전에 전체 스냅샷 백업 자동 생성

---

## 하지 않는 것 & 정직한 적용 범위

- **진행 중인 대화 문맥을 자르거나 강제 요약(compact)하지 않습니다**: 작업 중인 설계 결정, 수정 파일 목록, 엣지케이스를 임의로 축약하지 않습니다. 오직 지난 기간 **0회 호출**된 정적 전역 오버헤드만 격리하고, 자연스러운 작업 경계에서만 세션당 1회 `/clear`를 권고합니다.
- **모델 다운그레이드나 추론 축소를 하지 않습니다**: 사용 중인 모델 티어와 검증 절차를 그대로 유지합니다.
- **API 종량제 vs 구독제(정액 한도) 체감 차이**: API 종량제에서는 Turn-1·장기 세션 축소가 곧바로 비용 절감으로 이어집니다. 구독제에서는 서버 측 쿼터 산식이 비공개이고 출력 토큰·턴 수 비중도 크지만, Turn-1에서 수만 토큰의 미사용 스키마를 걷어내면 `cache_creation` 부담과 첫 턴 응답 지연, 스킬 오작동이 줄어드는 실익이 분명합니다.
- **효과 검증 기준**: 단순 Turn-1 크기 감소보다 1~2주간 **완료 과제당 순토큰(Net Tokens)**과 **아카이브 복구(`restore`)/롤백 빈도**(`context-hygiene status`)로 함께 판단하는 것을 권장합니다.

---

## 빠른 시작 & 주요 명령어

```bash
# 상시 설치 (GitHub 직접 설치, Python >= 3.9, 외부 의존성 0개)
pipx install git+https://github.com/epoko77-ai/context-hygiene.git

# 설치 없이 1회 실행
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
pipx run --spec git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
```

```bash
context-hygiene scan --days 30           # 한 화면 스코어카드 + 맞춤 apply 명령어 출력 (읽기 전용)
context-hygiene audit --days 30          # 3개 도구 토큰·캐시 읽기 상세 집계 (읽기 전용)
context-hygiene xray --days 30           # Turn-1 비만·플러그인·MCP·Codex 원격팩 상세 진단 (읽기 전용)
context-hygiene apply --dry-run          # 변경 전 미리보기
context-hygiene apply --lang ko \        # 안전 적용 (직전 전체 스냅샷 자동 백업)
  --disable-plugin some-heavy-plugin@marketplace \
  --keep-plugin-in ~/my-matching-project
context-hygiene install-skill --agents claude,codex,agy  # 초경량 ~63 tok 스킬 래퍼 설치
context-hygiene rollback latest          # 언제든 1초 전체 롤백
context-hygiene restore --skill <스킬명> # 특정 스킬 1개만 복구
context-hygiene status                   # 활성/아카이브/백업/심링크 상태 확인
```

---

## 라이선스

MIT — [LICENSE](LICENSE) 참조.
