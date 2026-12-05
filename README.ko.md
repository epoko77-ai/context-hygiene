# context-hygiene

> **Claude Code · Codex CLI · Antigravity(`agy`) 통합 Turn-1 X-Ray · 프롬프트 캐시 최적화 · 100% 롤백 가드**

[English](README.md) · **한국어**

프롬프트 캐시 적중률 95% 이상은 정상이며 오히려 비용을 아껴줍니다(일반 입력 대비 약 90% 할인). 진짜 캐시 읽기가 폭발하는 원인은 두 가지입니다.
1. **Turn-1 기본 컨텍스트 비만**: 쓰지도 않는 전역 스킬·에이전트·플러그인·MCP가 매 API 호출마다 반복 읽기됨
2. **$O(N^2)$ 초장기 세션**: 컨텍스트 400K~960K 상태에서 수백~수천 회 도구 호출 누적

아이러니하게도 **무거운 "토큰 절약 스킬(`SKILL.md`)"은 그 자체로 Turn-1 오버헤드를 늘리는 역설**이 있습니다.

`context-hygiene`는 **모델 다운그레이드 0% · 강제 요약(compact) 0%** 원칙으로 이 두 병목만 정밀하게 걷어내는 **오픈소스 실무 유틸리티**(Python 3.9+ 표준 라이브러리 전용, LLM 호출 0회)입니다.

- **3대 에이전트 통합 감사(`audit`)**: Claude Code · Codex CLI · Antigravity(`agy`) 로컬 로그를 중복 제거·증분 계산해 통합 집계
- **Turn-1 페이로드 X-Ray(`xray`)**: 정적 스키마 비만(`deferred_tools_delta`, 스킬·에이전트·플러그인)과 프로젝트 `MEMORY.md`를 분리해 실제 호출 횟수와 교차 대조
- **안전 격리 + 외부 심링크 보호**: 0회 호출 전역 항목만 아카이브로 이동(삭제 없음), `~/.gemini/skills`·`~/.agents/skills`·`~/.codex/skills` 심링크 참조 대상은 절대 보호
- **프로젝트 단위 플러그인 스코핑**: 전역에서는 끄고 필요한 프로젝트에만 로컬 활성화(`--keep-plugin-in`)
- **비차단 세션 경계 훅(`H9-01`)**: `호출 150회` 또는 `컨텍스트 350K` 도달 시 **세션당 1회만 stderr 경고** (커스텀 `statusLine`이 없어도 `transcript_path` tail 폴백으로 동작)
- **3개 도구 공통 6줄 초경량 룰**: Claude Code(`CLAUDE.md`) · Codex(`AGENTS.md`) · Antigravity(`GEMINI.md`)
- **1커맨드 100% 롤백**: 모든 `apply` 직전에 전체 스냅샷 백업 자동 생성

---

## 실제 출력 예시 (`audit` + `xray`)

실제 멀티 에이전트 환경에서 실행한 예시입니다(프로젝트명은 익명화):

```text
$ context-hygiene audit --days 30
=== Context Hygiene Audit (since 2026-11-01) ===
Grand Total: 36,136,630,549 (36.14B) | Cache Read: 34,791,714,413 (34.79B) (96.3%) | Output: 217,729,602 (217.7M)

- Claude Code: total=22,299,036,554 (22.30B) | cache_read=21,433,398,109 (21.43B) (96.1%) | out=119,851,058 (119.9M) | sessions=2,071 calls=76,608
    Turn-1 ctx median=51,865 p90=65,659 | 251+ call sessions=44 (60.9% of cache_read) | subagents=49.3%
    Top models: claude-opus-5-5=17.87B, claude-fable-5-2=2.49B, claude-sonnet-5-5=1.82B
- Codex CLI: total=10,253,674,644 (10.25B) | cache_read=10,016,093,056 (10.02B) (97.7%) | out=34,108,697 (34.1M) | sessions=1,405 calls=73,046
    Sources: vscode:33 (5.19B), exec:1193 (2.90B), subagent:42 (63.5M+)
- Antigravity (agy): total=3,583,919,351 (3.58B) | cache_read=3,342,223,248 (3.34B) (93.3%) | out=63,769,847 (63.8M) | sessions=1,381 calls=16,798

$ context-hygiene xray --days 30
=== Turn-1 Payload X-Ray (since 2026-11-01) ===
Claude Global Skills : 59 active (~11,381 tok) -> 32 zero-call candidates (~6,502 tok/turn)
Claude Global Agents : 34 active (~2,849 tok)  -> 32 zero-call candidates (~2,713 tok/turn)
Claude Plugins:
  - [ON ] vercel-plugin@vercel-vercel-plugin: skills=35 agents=3 fm~28,915 tok | used: skill=5 mcp=175
  - [ON ] gws@gws-marketplace: skills=5 agents=1 fm~755 tok | used: skill=0 mcp=0
Latest Main Session Turn-1: 98,259 tok | deferred_tools=412 {'vercel-plugin': 284, 'TinyFish': 38, 'builtin': 25, 'claude-in-chrome': 20, ...}
Largest MEMORY.md: my-media-project(~7,108t), my-notes-app(~6,664t), my-web-app(~5,912t)
Other global skills: Codex=56 (incl. remote plugins), Antigravity(agy)=14
Detected Next/Vercel projects (for local plugin scoping): 29
```

---

## 하지 않는 것 & 정직한 적용 범위

- **진행 중인 대화 문맥을 자르거나 강제 요약(compact)하지 않습니다**: 작업 중인 설계 결정, 수정 파일 목록, 엣지케이스를 임의로 축약하지 않습니다. 오직 지난 기간 **0회 호출**된 정적 전역 오버헤드만 격리하고, 자연스러운 작업 경계에서만 세션당 1회 `/clear`를 권고합니다.
- **모델 다운그레이드나 추론 축소를 하지 않습니다**: 사용 중인 모델 티어와 검증 절차를 그대로 유지합니다.
- **API 종량제 vs 구독제(정액 한도) 체감 차이**: API 종량제에서는 Turn-1·장기 세션 축소가 곧바로 비용 절감으로 이어집니다. 구독제에서는 서버 측 쿼터 산식이 비공개이고 출력 토큰·턴 수 비중도 크지만, Turn-1에서 수만 토큰의 미사용 스키마를 걷어내면 `cache_creation` 부담과 첫 턴 응답 지연, 스킬 오작동이 줄어드는 실익이 분명합니다.
- **효과 검증 기준**: 단순 Turn-1 크기 감소보다 1~2주간 **완료 과제당 순토큰(Net Tokens)**과 **아카이브 복구(`restore`)/롤백 빈도**(`context-hygiene status`)로 함께 판단하는 것을 권장합니다.

---

## 기존 도구와의 비교

| 기능 | `ccusage`류 집계기 | 순수 `SKILL.md` 스킬 | `context-hygiene` |
|---|---|---|---|
| 3대 도구 통합 집계 (Claude + Codex + `agy`) | 일부 | X | **O** |
| Turn-1 페이로드 X-Ray (실사용 vs 적재량) | X | X | **O** |
| 0회 호출 자동 격리 + 외부 심링크 보호 | X | X | **O** |
| 비차단 세션 경계 훅 (컨텍스트 0 소비) | X | X | **O** |
| 자기 자신의 Turn-1 부담 | 없음 | 큼 | **~63 tok 얇은 래퍼** |
| 1커맨드 원상복구(바이트 단위 복원) | - | - | **O** |

---

## 빠른 시작

### 설치 없이 10초 만에 읽기 전용 진단 (`xray`)
```bash
# uv 사용 시 (권장)
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene xray --days 30

# 또는 pipx 사용 시
pipx run --spec git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene xray --days 30
```

### 상시 설치
```bash
# GitHub에서 바로 설치 (Python >= 3.9, 외부 의존성 0개)
pipx install git+https://github.com/epoko77-ai/context-hygiene.git

# 또는 로컬 클론 후 개발 설치
git clone https://github.com/epoko77-ai/context-hygiene.git
cd context-hygiene
pipx install -e .
```

### 주요 명령어
```bash
context-hygiene audit --days 30          # 3개 도구 토큰·캐시 읽기 통합 진단 (읽기 전용)
context-hygiene xray --days 30           # Turn-1 비만 및 0회 호출 전역 항목 X-Ray (읽기 전용)
context-hygiene apply --dry-run          # 변경 전 미리보기
context-hygiene apply --lang ko \        # 안전 적용 (직전 전체 스냅샷 자동 백업)
  --disable-plugin some-heavy-plugin@marketplace \
  --keep-plugin-in ~/my-matching-project
context-hygiene install-skill --agents claude,codex,agy  # 초경량 스킬 래퍼 설치
context-hygiene rollback latest          # 언제든 1초 전체 롤백
context-hygiene restore --skill <스킬명> # 특정 스킬 1개만 복구
context-hygiene status                   # 활성/아카이브/백업/심링크 상태 확인
```

---

## 라이선스

MIT — [LICENSE](LICENSE) 참조.
