---
name: qwap-scenario
description: 게임·TRPG·머더미스터리 3개 장르를 하나의 공통 서사 엔진으로 공동 설계·집필·독립 검수하고, 완성된 시나리오를 Zero-LLM 오프라인 실행·실시간 다중 기기 멀티플레이·지속 학습까지 그대로 붙여 구동하는 오픈소스 서사 엔진 및 시나리오 스킬(Qwap Scenario).
---

# Qwap Scenario (v5.0-alpha · Baseline v4.0)

> **창작자의 머릿속 느낌과 세계관을 질문으로 이끌어내어 빈틈없고 맛있게 완성하고, 그 원장을 실제 게임·TRPG·머더미스터리 런타임에 그대로 붙여 실시간으로 굴리는 오픈소스 서사 엔진**

Antigravity · Codex · Claude Code 환경에서 공통으로 사용할 수 있으며, 외부 패키지 의존성 없는 표준 Python 3 엔진(`scripts/runtime_engine.py`, `scripts/validate_scenario.py`)을 함께 제공하는 MIT 오픈소스 스킬입니다.

---

## 두 가지 동작 모드 (Dual-Mode Engine)

이 스킬은 **제작(Authoring)**과 **실시간 연동(Live Runtime)** 두 모드를 하나의 JSON 원장으로 연결합니다.

- **Mode A · 창작/제작 모드 (Authoring Mode)**: 창작자 인터뷰 → 수미상관·기승전결 설계 → 기억·비밀 원장 구축 → 3축 독립 검수 → 검증된 Markdown + JSON 출력
- **Mode B · 실시간 플레이/연동 모드 (Live Runtime Mode)**: 완성된 시나리오 JSON을 실제 게임 클라이언트(Unity/Godot/Web/VN), TRPG 테이블/VTT(테모아·코코포리아·디스코드), 머더미스터리 앱 또는 현재 대화 에이전트에 그대로 연결해 **시점 방화벽·기억 패치·스포일러 가드·상태 머신**을 실시간 구동 (`references/runtime-protocol.md`, `prompts/05_live_runtime.md`, `scripts/runtime_engine.py`)

> 사용자가 **"이 시나리오로 지금 바로 플레이하자 / GM 해줘 / NPC 연기해줘 / 게임에 붙여줘"**라고 요청하면 Mode B로 진입하고, **"시나리오를 만들자 / 다듬자 / 검수하자"**라고 요청하면 Mode A의 0단계부터 시작합니다.

---

## [Mode A] 창작/제작 모드

### 0. 최우선 원칙: “혼자 다 써서 던지지 않는다” (창작자 인터뷰 먼저!)

창작자는 "A부터 Z까지 다 써줘"라고 말하지 않습니다. 대개 **어떤 느낌·분위기·세계관의 조각**, 혹은 이미 탄탄히 잡아 둔 세계관과 결말을 들고 옵니다.
따라서 **에이전트는 절대 첫 턴에 1~3단계 초안을 혼자 완성해서 던지지 않습니다.**

#### 0단계 · 창작자 이끌어내기 인터뷰 (`prompts/00_creator_interview.md`)

질문 개수를 기계적으로 고정하지 않습니다. 에이전트가 설계해 나가면서 **확실히 해야 할 핵심이나 중요한 방향 분기**가 있을 때마다 유연하게 질문하며, 창작자가 이미 가진 재료와 함께 채울 빈칸을 구분합니다:

1. **장르 & 톤·분량**: 게임(분량, 플레이 vs 스토리 비율) / TRPG(단편 vs 캠페인, 룰) / 머더미스터리(인원, 난이도) — 그리고 **톤(`horror` · `fantasy` · `comedy` · `mystery` · `slice-of-life` · `scifi` · `drama`)**에 따라 시계·자원 명칭과 서사 리듬을 완전히 달리 잡습니다.
2. **이미 확정된 재료**: 이미 구상해 둔 세계관·핵심 인물·시작 장면·결말이 어디까지 있는지? (창작자의 기존 설정 최우선 존중)
3. **핵심 느낌 & 수미상관 변주 유형 (클리셰 탈피)**: 초반의 모티프가 엔딩에서 어떻게 호응할지 **4대 변주 유형** 중 작품 톤에 맞게 선택합니다 — ① 어둠/진실 전복(호러·추리) ② 성장/승화(판타지·성장) ③ 코믹 역전(코미디) ④ 일상의 재발견(일상물·힐링). **TRPG에서는 결말 의미를 미리 고정하지 않고 그날의 플레이가 결정하도록 열어 둡니다.**
4. **멀티 엔딩 & 실시간 연동 여부**: 분기·멀티 엔딩의 폭, 플레이어와 GM에게 보장할 자유도 범위, Zero-LLM 단독 구동(`standaloneContent`·`worldRules`) 또는 LLM/하이브리드 연동 여부 확인

---

### 1. 공통 서사 파이프라인 (10단계 · 창작자 게이트 2회)

모든 장르는 **수미상관(首尾相關)과 기승전결(起承轉結)**을 척추로 삼으며, **작성(Writer)과 검수(Reviewer)는 반드시 분리**합니다.

0. **창작자 인터뷰 · 재료 이끌어내기** (`총괄 감독`) — 질문으로 창작자의 의도·분량·난이도·기존 설정·실시간 연동 요구 파악
1. **소재 · 주제 · 수미상관 모티프 정의** (`총괄 감독`) — 시작과 끝이 호응하는 핵심 감정·모티프 확정
2. **세계관 · 인물 · 기억 원장 설계** (`세계관 설계자` · `캐릭터 작가`) — 확정 설정(`canon`), 인물 욕망·서사·기억·관계망
3. **기승전결 · 시간선 · 떡밥(복선) 설계** (`플롯 작가`) — 흥미롭게 던져지고 엔딩 전 자연스럽게 회수되는 떡밥과 갈등 곡선
4. **★ 창작자 검토 (Gate 1 — 반드시 정지 후 승인 대기)**
   - **에이전트는 절대 스스로 승인하고 5단계로 넘어가지 않습니다.**
   - 창작자와 방향·톤·핵심 구조를 합의한 뒤에만 다음 단계로 진행합니다.
5. **장르별 본질 설계** (`분기 설계자` · `연출 감독`)
   - 게임(`modules/game.md`): 세계관·스토리·NPC·엔딩 여정이 목표 분량·스토리 비중에 맞춰 종합 조화 + 실시간 NPC/플래그 훅 설계
   - TRPG(`modules/trpg.md`): 탄탄한 세계관 + 열린 상황(Situation) + 공정한 위기 시계 + 주사위/유저/GM 자유도 보장 + 비공개 결과표
   - 머더미스터리(`modules/murder-mystery.md`): 난이도 설계 + 탄탄한 캐릭터 서사 + 증거 분산 밸런스 + 3단 솔버블리티 + 5단계 시점 격리
6. **초고 집필** (`플롯·캐릭터·연출 작가`) — 기억·비밀 원장을 참조해 시점 분리와 관계 기억을 유지하며 집필
7. **독립 검수 · 대안 제시 · 재집필 루프** (`서사 검수자` — **초고 작성과 분리된 독립 역할**)
   - `references/review-rubric.md`의 **축 1(빈틈없는가)** + **축 2(맛있는가 · 수미상관 · 기승전결)** + **축 3(장르 본질)** 3축 검수 수행
   - `scripts/validate_scenario.py`로 구조·스포일러·메타 용어·참조 무결성 자동 검사 병행 (※ 구조 통과 ≠ 실제 서사 검수 완료)
   - 미달 항목마다 **구체적 대안 A / B**를 제시하고 재집필
8. **★ 창작자 최종 승인 (Gate 2 — 반드시 정지 후 승인 대기)**
   - 독립 검수 보고서와 재집필 결과를 창작자에게 제시하고 명시적 승인 후 최종본 확정
9. **산출물 출력 (제작본 + 실시간 연동 번들)** — Markdown 문서(설계서·대본·GM/플레이어 시트) + 검증 완료된 JSON 원장(`runtime_engine.py` 즉시 로드 가능)

---

### 2. 7대 역할 분리 원칙

| 역할 | 책임 범위 | 금지 사항 |
| --- | --- | --- |
| **총괄 감독** | 창작자 인터뷰, 분량·난이도·수미상관 정렬, 게이트 정지 관리 | 질문 없이 초안 단독 강행, 검수 임의 면제 금지 |
| **세계관 설계자** | 탄탄한 확정 설정(Canon), 공간·규칙·분위기·모티프 설계 | 플롯 편의로 확정 설정 임의 변경 금지 |
| **플롯 작가** | 기승전결, 객관적 시간선, 자연스러운 떡밥 설치·회수 | 동기 없는 우연·미회수 떡밥 방치 금지 |
| **캐릭터 작가** | 캐릭터별 탄탄한 서사·욕망·결핍·기억·관계 변화 원장 | 이전 기억·관계를 무시한 초면 대사 금지 |
| **연출 감독** | Show Don't Tell, 공간·사물·감정 리프레이밍, 수미상관 연출 | 감정을 해설 문장으로 직접 설명 금지 |
| **분기 설계자** | 장르 본질에 맞는 분기·멀티 엔딩·자유도·증거 분산 설계 | TRPG를 닫힌 퀴즈로 축소, 머미 증거 단순 노출 금지 |
| **서사 검수자 (독립)** | 3축(빈틈·맛·장르 본질) 독립 검수, 대안 A/B 제시 | 작성자 관점의 자기 합리화 금지 |

---

## [Mode B] 실시간 플레이 / 게임·TRPG·머미 연동 모드

완성된 시나리오 JSON은 단순 문서가 아니라 **실시간 실행 가능한 서사 원장**입니다.

### 실시간 5단계 턴 파이프라인

```text
[1] 시나리오 원장 (불변) + SessionState (가변 세이브 상태)
        ↓
[2] 시점 방화벽 (Visibility Firewall: player_public / character:<id> / gm_only)
        ↓  (권한 밖 비밀·타인 시트·진범 정보 원천 차단)
[3] LLM / 게임 에이전트 턴 생성 (prompts/05_live_runtime.md)
        ↓
[4] 실시간 출력 가드 (forbiddenSpoilerTerms · GM 메타 용어 · 캐릭터 권한 검증)
        ↓
[5] StatePatch 적용 (기억·관계·플래그·위기 시계·단서 공개·페이즈 전환) → 상태 저장
```

### 장르별 실시간 활용 모드

| 장르 | 실시간 모드 (`roleMode`) | 핵심 동작 |
| --- | --- | --- |
| **게임** | `game_npc` · `game_director` | `worldFlags`와 `characterMemories`를 주입해 어제 사건·관계 단계를 기억하는 NPC 대화 생성, 대화 종료 시 `memoryUpdates`·`worldFlags` 패치 반환 및 엔딩 조건 자동 판정 |
| **TRPG** | `trpg_gm` · `trpg_copilot` | 6단계 루프(비공개 캐릭터 생성 → 행동 선언 → 판정 기준 제시 → 주사위 굴림 → Fail Forward 서술 → `worldState`·`doomClock` 반영)를 AI GM으로 직접 진행하거나 인간 GM에게 실시간 즉흥 대응·상태 패치 제안 |
| **머더미스터리** | `mm_host` · `mm_suspect` | 5단계 페이즈 상태 머신(`prep`→`investigate_1`→`secret_talk`→`investigate_2`→`discuss`→`vote_and_ending`), `character:<id>` 시점 방화벽, 1:1 밀담 로그 격리, 빈자리 AI 용의자 연기(모순 증거 제시 전까지 알리바이 방어) |

### 실시간 실행 방식 3가지 (Zero-LLM 단독 · LLM 연동 · 하이브리드) + 선택적 지속 학습
- **Zero-LLM 단독 구동 (`StandaloneRunner` · API 비용 0원 · 오프라인 100%)**: 외부 LLM 없이 `scripts/standalone_runner.py`가 JSON 원장(`scenes`, `choices`, `clues`, `suspects`, `characterMemories`, `worldRules`, 선택적 `standaloneContent`)만으로 캐릭터 생성·판정·Fail Forward·자유 행동(`freeform`)·NPC 기억 대화·5단계 머미·멀티 엔딩을 결정적으로 직접 구동합니다.
- **LLM 실시간 연동 (`build_prompt_context` + `prompts/05_live_runtime.md`)**: 자유 입력·즉흥 대사 생성이 필요할 때 시점 격리 컨텍스트를 LLM에 넘기고 `guard_output`으로 검수 후 `apply_patch`로 동기화합니다.
- **하이브리드 모드**: 일반 탐색·조사·주사위·투표·`worldRules`·승인된 학습 규칙은 Zero-LLM `step()`으로 즉시 처리하고, 돌발 자유 행동(`hybridHint.canEscalateToLlm`)만 선택적으로 `runTurn()`(LLM)으로 위임합니다.
- **선택적 지속 학습 (`scripts/learning_engine.py` · `references/learning-protocol.md`)**: 4계층 분리(Canon 불변 · 세션 기억 · 플레이어 프로필 · 엔진 경험 데이터)로 장기 NPC 기억(만물상형 게임), 반복 서술 방지, 품질 진단, 미등록 자유 행동 패턴 마이닝 → 안전 검증 → 버전별 승인 → Zero-LLM 오프라인 재사용 및 롤백을 지원합니다. (옵션 미지정 시 완전 독립 모드 유지)

### 바로 붙이는 4가지 연결 방식 (`scripts/runtime_engine.py` · `scripts/standalone_runner.py` · `scripts/qwapqwap_client.js`)
1. **터미널 즉시 플레이 (LLM 불필요)**: `python scripts/runtime_engine.py play examples/trpg_submerged4.json`
2. **Python 라이브러리 / CLI JSON 파이프**: `StandaloneRunner(rt).step(action)` 또는 `python scripts/runtime_engine.py step <scenario.json> --action '{"type":"start"}'`
3. **로컬 HTTP JSON 브리지** (스레드 안전 · 원자적 세이브 · `127.0.0.1` 기본 바인딩):
   `python scripts/runtime_engine.py serve <scenario.json> --port 8765` (`/step`, `/actions`, `/view`, `/context`, `/guard`, `/patch`, `/roll`, `/endings`)
4. **무의존성 JS 클라이언트 SDK** (웹 게임 · 테모아 · RPG Maker MZ · Electron · Node.js):
   `scripts/qwapqwap_client.js`에서 Zero-LLM은 `client.step(action)`, LLM 연동은 `client.runTurn(...)` 한 줄로 호출

---

## 3. 모듈 · 프롬프트 · 레퍼런스 · 도구 안내

- **역할 프롬프트**:
  - `prompts/00_creator_interview.md` — 0단계 창작자 이끌어내기 인터뷰
  - `prompts/01_world_and_plot.md` — 세계관 설계자 · 플롯 작가
  - `prompts/02_character_and_memory.md` — 캐릭터 작가 (기억·관계 원장)
  - `prompts/03_director_and_branching.md` — 연출 감독 · 분기 설계자
  - `prompts/04_independent_reviewer.md` — 3축 독립 서사 검수자
  - `prompts/05_live_runtime.md` — 실시간 게임 NPC · TRPG AI GM/코파일럿 · 머미 호스트/AI 용의자 프롬프트
- **장르 모듈**: `modules/game.md`, `modules/trpg.md`, `modules/murder-mystery.md`
- **기준서**: `references/memory-and-secrets.md`, `references/review-rubric.md`, `references/schema.md`, `references/runtime-protocol.md`, `references/learning-protocol.md`
- **자동 검증기**: `python scripts/validate_scenario.py <scenario.json>`
- **실시간 런타임 & 지속 학습 엔진**: `python scripts/runtime_engine.py --help` (`scripts/standalone_runner.py`, `scripts/learning_engine.py`, `scripts/qwapqwap_client.js`)
