# 기억 · 비밀 · 시점 분리 원장 (Memory & Secrets Ledger · v3.0)

장기 서사(게임·캠페인)에서 **이미 친해진 인물이 다시 초면처럼 굴거나, 전날 겪은 사건을 잊어버리는 문제**를 막고, 머더미스터리·TRPG에서 **스포일러와 정보 비대칭을 엄격히 관리**하기 위한 구조입니다.
이 원장은 제작 시점의 정적 설계도일 뿐 아니라, **실시간 런타임(`scripts/runtime_engine.py`)에서는 그대로 세이브·동기화되는 가변 기억 엔진이자 시점 방화벽**으로 작동합니다.

---

## 1. 4대 핵심 원장 구조

### ① 확정 설정 원장 (`canon`)
- 세계관의 변하지 않는 규칙, 지명, 과거 사건, 절대적 사실.
- 집필 도중이나 실시간 세션 중 편의상 임의로 변경할 수 없으며, 변경 시 창작자 승인을 거쳐 `canon` 원장을 먼저 갱신합니다.

### ② 사건 시간선 (`timeline` + 실시간 `liveTimeline`)
- 모든 사건을 `order`(정수 순번)와 `timeLabel`(예: `Day 1 · 20:50`)로 기록합니다.
- 각 사건에는 `participants`(참여 인물)와 `visibility`를 명시해 "그 자리에 없던 인물이 그 일을 아는 오류"를 차단합니다.
- 실시간 플레이 중 발생한 새로운 사건은 `StatePatch.timelineAppend`로 `liveTimeline`에 자동 누적됩니다.

### ③ 인물별 기억 · 관계 변화 원장 (`characterMemories`)
- 각 인물이 **어느 시점에 무엇을 알게 되었고, 누구에 대한 태도가 어떻게 바뀌었는지** 기록합니다.
- 필수 필드:
  - `characterId`: 인물 ID
  - `knownFacts`: 이 인물이 알고 있는 사실 ID 목록
  - `secretsHeld`: 이 인물이 숨기고 있는 비밀 목록
  - `relationships`: `{ targetId, stage("초면"|"안면"|"신뢰"|"경계"|"적대"), lastEventId, toneNote }`
- **집필 & 실시간 규칙**: 대사를 생성하기 전 반드시 해당 인물의 `relationships`와 `knownFacts`를 확인해 호칭·태도·직전 사건 언급을 일치시킵니다.

### ④ 시점별 정보 가시성 (`visibility`)
모든 설정·단서·비밀 항목은 아래 4개 시점 등급 중 하나를 가집니다:
- `creator_only`: 작가/제작자 전용(메타 의도, 진상 전체, 미공개 반전)
- `gm_only`: GM 전용(NPC 숨은 동기, 트릭, 비공개 결과표, 즉흥 대응)
- `player_public`: 플레이어 전체 공개(배경 소개, 공개 단서, 스포일러 없는 요약)
- `character:<id>`: 특정 캐릭터 시트에만 공개(개인 비밀, 개인 목표, 개인 획득 단서, 본인 참여 밀담)

---

## 2. 제작 시점 & 실시간 스포일러 유출 방지 규칙
1. **정적 검증 (`scripts/validate_scenario.py`)**: `publicSummary`, `player_public` 타임라인, 공개 씬 설명(`scenes[].desc`), 공개 알리바이(`suspects[].alibi`)에 `forbiddenSpoilerTerms`나 GM 메타 용어가 포함되지 않았는지 자동 검사합니다.
2. **실시간 방화벽 (`scripts/runtime_engine.py`)**:
   - `get_view(viewer)`는 `player_public`·`character:<id>`·`gm_only` 권한에 따라 `lateMeaning`, `isCulprit`, `confront`, `truth`, 타인의 `secretsHeld`, 타인의 개인 단서 및 1:1 밀담을 원천 제거합니다.
   - `guard_output(text, viewer)`는 LLM이 생성한 대사/서술을 플레이어에게 표시하기 직전에 `forbiddenSpoilerTerms`·`META_LEAK_TERMS`·타인 비밀 원문 노출을 실시간 차단합니다.
