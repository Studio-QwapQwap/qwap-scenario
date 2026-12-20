# 기억 · 비밀 · 시점 분리 원장 (Memory & Secrets Ledger)

장기 서사(게임·캠페인)에서 **이미 친해진 인물이 다시 초면처럼 굴거나, 전날 겪은 사건을 잊어버리는 문제**를 막고, 머더미스터리·TRPG에서 **스포일러와 정보 비대칭을 엄격히 관리**하기 위한 구조입니다.

---

## 1. 4대 핵심 원장 구조

### ① 확정 설정 원장 (`canon`)
- 세계관의 변하지 않는 규칙, 지명, 과거 사건, 절대적 사실.
- 집필 도중 편의상 임의로 변경할 수 없으며, 변경 시 창작자 승인을 거쳐 `canon` 원장을 먼저 갱신합니다.

### ② 사건 시간선 (`timeline`)
- 모든 사건을 `order`(정수 순번)와 `timeLabel`(예: `Day 1 · 20:50`)로 기록합니다.
- 각 사건에는 `participants`(참여 인물)와 `witnesses`(목격자)를 명시해 "그 자리에 없던 인물이 그 일을 아는 오류"를 차단합니다.

### ③ 인물별 기억 · 관계 변화 원장 (`characterMemories`)
- 각 인물이 **어느 시점에 무엇을 알게 되었고, 누구에 대한 태도가 어떻게 바뀌었는지** 기록합니다.
- 필수 필드:
  - `characterId`: 인물 ID
  - `knownFacts`: 이 인물이 알고 있는 사실 ID 목록
  - `secretsHeld`: 이 인물이 숨기고 있는 비밀 ID 목록
  - `relationships`: `{ targetId, stage("초면"|"안면"|"신뢰"|"경계"|"적대"), lastEventId, toneNote }`
- **집필 규칙**: 대사를 쓰기 전 반드시 해당 인물의 `relationships`와 `knownFacts`를 확인해 호칭·태도·전날 사건 언급을 일치시킵니다.

### ④ 시점별 정보 가시성 (`visibility`)
모든 설정·단서·비밀 항목은 아래 4개 시점 등급 중 하나를 가집니다:
- `creator_only`: 작가/제작자 전용(메타 의도, 진상 전체, 미공개 반전)
- `gm_only`: GM 전용(NPC 숨은 동기, 트릭, 즉흥 대응)
- `player_public`: 플레이어 전체 공개(배경 소개, 공개 단서, 스포일러 없는 요약)
- `character:<id>`: 특정 캐릭터 시트에만 공개(개인 비밀, 개인 목표)

## 2. 스포일러 유출 방지 규칙
- `player_public` 텍스트(`summary`, 공개 핸드아웃, 오프닝)에는 `creator_only`나 `gm_only`에 정의된 `forbiddenSpoilerTerms`(예: 진범 실명+범행 자백, 핵심 트릭 키워드)가 절대 포함되면 안 됩니다.
- `scripts/validate_scenario.py`가 이 규칙을 자동 검사합니다.
