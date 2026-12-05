# context-hygiene

> **Claude Code · Codex CLI · Antigravity(`agy`) 통합 Turn-1 X-Ray · 프롬프트 캐시 최적화 · 100% 롤백 가드**

[English](README.md) · **한국어**

프롬프트 캐시 적중률 95% 이상은 정상이며 오히려 비용을 아껴줍니다(일반 입력 대비 약 90% 할인). 진짜 캐시 읽기가 폭발하는 원인은 두 가지입니다.
1. **Turn-1 기본 컨텍스트 비만**: 쓰지도 않는 전역 스킬·에이전트·플러그인·MCP가 매 API 호출마다 반복 읽기됨
2. **$O(N^2)$ 초장기 세션**: 컨텍스트 400K~960K 상태에서 수백~수천 회 도구 호출 누적

아이러니하게도 **무거운 "토큰 절약 스킬(`SKILL.md`)"은 그 자체로 Turn-1 오버헤드를 늘리는 역설**이 있습니다.

`context-hygiene`는 **모델 다운그레이드 0% · 강제 요약(compact) 0%** 원칙으로 문제를 해결합니다.
- **무의존성 Python 3.9+ CLI** (완전 오프라인, LLM 호출 0회)
- **Turn-1 페이로드 X-Ray**: 실제 호출된 스킬·에이전트·플러그인·MCP와 Turn-1 적재량을 교차 대조
- **안전 격리 + 심링크 보호**: 0회 호출 전역 항목만 아카이브로 이동(삭제 없음), `~/.gemini/skills`·`~/.agents/skills`·`~/.codex/skills` 심링크 참조 대상은 절대 보호
- **프로젝트 단위 플러그인 스코핑**: 전역에서는 끄고 필요한 프로젝트에만 로컬 활성화
- **비차단 세션 경계 훅(`H9-01`)**: `호출 150회` 또는 `컨텍스트 350K` 도달 시 **세션당 1회만 stderr 경고** (커스텀 `statusLine`이 없어도 `transcript_path` tail 폴백으로 동작)
- **3개 도구 공통 6줄 초경량 룰**: Claude Code(`CLAUDE.md`) · Codex(`AGENTS.md`) · Antigravity(`GEMINI.md`)
- **1커맨드 100% 롤백**: 모든 `apply` 직전에 전체 스냅샷 백업 자동 생성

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

```bash
# GitHub에서 바로 설치 (Python >= 3.9, 외부 의존성 0개)
pipx install git+https://github.com/epoko77-ai/context-hygiene.git

# 또는 로컬 클론 후 개발 설치
git clone https://github.com/epoko77-ai/context-hygiene.git
cd context-hygiene
pipx install -e .
```

### 1. 3개 도구 토큰·캐시 읽기 통합 진단 (읽기 전용)
```bash
context-hygiene audit --days 30
```

### 2. Turn-1 비만 및 0회 호출 전역 항목 X-Ray (읽기 전용)
```bash
context-hygiene xray --days 30
```

### 3. 적용 전 미리보기 (`--dry-run`)
```bash
context-hygiene apply --dry-run
```

### 4. 안전 적용 (직전 전체 스냅샷 자동 백업)
```bash
context-hygiene apply --lang ko \
  --disable-plugin some-heavy-plugin@marketplace \
  --keep-plugin-in ~/my-matching-project
```

### 5. 초경량 스킬 래퍼 설치 (선택)
```bash
context-hygiene install-skill --agents claude,codex,agy
```

### 6. 언제든 1초 롤백 · 개별 복구
```bash
context-hygiene rollback latest
context-hygiene restore --skill <스킬명>
context-hygiene restore --agent <에이전트명>
context-hygiene status
```

---

## 안전 원칙

1. **품질 손실 0%**: 모델 티어, 추론 강도, 검증 절차를 절대 축소하지 않습니다.
2. **무삭제 아카이브**: 미사용 스킬/에이전트는 `~/.claude/skills-archive/` 및 `~/.claude/agents-archive/`로 이동되며 모든 이동 이력이 `~/.ai-rules/backups/<timestamp>/manifest.json`에 기록됩니다.
3. **외부 심링크 자동 보호**: `~/.gemini/skills`, `~/.agents/skills`, `~/.codex/skills`에서 심링크로 가리키는 대상은 절대 이동하지 않습니다.
4. **비차단 훅**: 모든 훅은 `stderr`로만 안내하며 항상 `exit 0`을 반환합니다.

---

## 라이선스

MIT — [LICENSE](LICENSE) 참조.
