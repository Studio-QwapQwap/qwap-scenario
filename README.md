# 쾁쾁 시나리오 스킬 (QwapQwap Scenario Skill · v3.0)

> **게임 · TRPG · 머더미스터리** 세 장르를 하나의 공통 서사 엔진으로 설계·집필·독립 검수하고, 완성된 JSON 원장을 **실제 게임·TRPG·머더미스터리 런타임에 그대로 붙여 실시간으로 구동**할 수 있는 오픈소스 에이전트 스킬입니다.

---

## 핵심 철학 (v3.0 · Dual-Mode Engine)

### Mode A · 창작/제작 모드 (Authoring Mode)
1. **이끌어내기 인터뷰 우선 (0단계)**: AI가 혼자 초안을 써서 던지지 않고, 창작자가 가진 느낌·세계관·분량·난이도·멀티 엔딩 의도를 먼저 질문으로 이끌어냅니다.
2. **수미상관 & 기승전결**: 초반의 떡밥과 모티프가 자연스럽게 회수되며 기·승·전·결이 탄탄하게 흐르도록 설계합니다(TRPG는 열린 수미상관 보장).
3. **같은 엔진, 장르별 본질 모듈**:
   - **게임**: 세계관·NPC·주인공 여정·분량·스토리 비중·멀티 엔딩의 종합 조화
   - **TRPG**: 탄탄한 세계관 + 열린 상황(Situation) + 공정한 위기 시계 + 주사위/유저/GM 자유도 보장 + GM 비공개 결과표
   - **머더미스터리**: 난이도 설계 + 탄탄한 캐릭터 서사 + 증거 분산 밸런스 + 3단 분리 검수(트릭/알리바이/범인) + 5단계 시점 격리
4. **기억·비밀 분리 & 3축 독립 검수**: 작성자와 분리된 독립 검수자가 **축 1(빈틈)** · **축 2(맛·수미상관·기승전결)** · **축 3(장르 본질)**을 각각 판정합니다.

### Mode B · 실시간 플레이/연동 모드 (Zero-LLM 단독 · LLM 연동 · 하이브리드)
완성된 시나리오 JSON을 문서로 끝내지 않고, 표준 Python 3 엔진(`scripts/runtime_engine.py` · `scripts/standalone_runner.py`)을 통해 **LLM 없이 100% 자체 구조만으로도 오프라인 구동**하거나, 원하는 LLM을 붙여 하이브리드로 확장합니다:
- **Zero-LLM 단독 구동 (`step` / `play` / `POST /step`)**: API 키 없이도 게임 챕터·기억 NPC 대화·멀티 엔딩, TRPG 비공개 캐릭터 생성·`2d6` 판정·Fail Forward·공정 시계, 머미 5단계 조사·밀담·추궁·투표 결말북까지 결정적으로 완전 플레이 (자동 스포일러 가드 내장)
- **게임 (`game_npc` · `game_director`)**: 어제 사건·호감도·`worldFlags`를 기억하는 실시간 NPC 대화, 출력 스포일러 차단, 턴 종료 후 기억 원장 패치 및 엔딩 조건 자동 판정
- **TRPG (`trpg_gm` · `trpg_copilot`)**: 6단계 AI GM 루프(비공개 캐릭터 생성·판정 요청·Fail Forward·공정한 위기 시계) 또는 인간 GM 실시간 코파일럿
- **머더미스터리 (`mm_host` · `mm_suspect`)**: 5단계 페이즈 상태 머신, `character:<id>` **시점 방화벽**, 개인 비공개 단서/공개 전환, 참여자만 열람 가능한 1:1 밀담 로그, 빈자리 AI 용의자 연기

---

## 호환 범위
- **Antigravity** (`SKILL.md` 표준 스킬)
- **Codex** / **Claude Code** (Markdown 기반 스킬·레퍼런스 + 외부 패키지 의존성 없는 표준 Python 3 검증기 & 실시간 런타임 엔진)
- **게임 / VTT / 웹 앱 연동**: Python 라이브러리, CLI JSON 파이프, 로컬 HTTP JSON 브리지(`127.0.0.1:8765`, CORS 지원)

---

## 디렉터리 구조
```text
qwapqwap-scenario-skill/
├─ SKILL.md                          # Dual-Mode 진입점 · 10단계 파이프라인 · 7대 역할
├─ LICENSE                           # MIT License
├─ README.md                         # 소개 · 사용법 · 실시간 연동 가이드 · 로드맵
├─ modules/
│  ├─ game.md                        # 게임 모듈 (챕터·여정·플래그·실시간 NPC 훅)
│  ├─ trpg.md                        # TRPG 모듈 (6단계 루프·위기 시계·AI GM/코파일럿)
│  └─ murder-mystery.md              # 머더미스터리 모듈 (5단계 진행·3단 검수·시점 방화벽)
├─ references/
│  ├─ memory-and-secrets.md          # 기억·관계 원장 & 제작/실시간 시점 분리
│  ├─ review-rubric.md               # 3축 독립 검수 기준 ('빈틈' / '맛·창작성' / '장르 본질')
│  ├─ schema.md                      # 공통 JSON 스키마 (+ TaleMoa · Live Runtime · worldRules)
│  ├─ runtime-protocol.md            # 실시간 게임·TRPG·머미 연동 아키텍처 & HTTP/CLI 규격
│  └─ learning-protocol.md           # 4계층 지속 학습·경험 축적·검증·롤백 프로토콜
├─ prompts/
│  ├─ 00_creator_interview.md        # 0단계: 창작자 이끌어내기 인터뷰
│  ├─ 01_world_and_plot.md           # 세계관 설계자 · 플롯 작가
│  ├─ 02_character_and_memory.md     # 캐릭터 작가 (기억·관계 원장)
│  ├─ 03_director_and_branching.md   # 연출 감독 · 분기 설계자
│  ├─ 04_independent_reviewer.md     # 3축 독립 서사 검수자
│  └─ 05_live_runtime.md             # 실시간 NPC · AI GM/코파일럿 · 머미 호스트/AI 용의자
├─ scripts/
│  ├─ validate_scenario.py           # 표준 라이브러리 시나리오 자동 검증기
│  ├─ runtime_engine.py              # 실시간 런타임 엔진 (라이브러리 · CLI · HTTP 브리지)
│  ├─ standalone_runner.py           # Zero-LLM 자체 결정적 플레이 & 3층 자유행동 엔진
│  ├─ learning_engine.py             # 선택적 4계층 지속 학습 · 경험 축적 · 버전 롤백 모듈
│  ├─ qwapqwap_client.js             # 웹 게임·테모아·Node.js용 무의존성 JS 클라이언트 SDK
│  ├─ test_validator.py              # 검증기 회귀 테스트 (7/7)
│  ├─ test_runtime.py                # 실시간 런타임·시점 방화벽·동시성 스트레스 테스트 (4/4)
│  ├─ test_standalone.py             # Zero-LLM 3장르·자유행동·범용성 E2E 테스트 (5/5)
│  └─ test_learning.py               # 지속 학습·안전 검증·장기기억·롤백 QA 테스트 (4/4)
├─ sim_lab/                          # 독립 시뮬레이션 기반 학습 연구 패키지 (Phase 1~5 완비)
│  ├─ env_generator.py               # 9개 장르군 가상 환경 생성기 & Train/Val/Test/Regression 분리
│  ├─ virtual_players.py             # 12종 가상 플레이어 · 혼합/동적 성향 전환 · 분리 어휘 풀
│  ├─ sandbox.py                     # 격리 샌드박스 (배치 · 다중 플레이어 · 분기 재실행 · SLM JSONL)
│  ├─ evaluator.py                   # 12축 다축 평가기 · 10종 실패 분류 · 버전 비교 Diff
│  ├─ knowledge_pkg.py               # 버전별 지식 패키지(KnowledgePackage) 검증·승인·롤백
│  ├─ llm_bridge.py                  # 선택적 교사/가상플레이어/복수 정성평가자 & BudgetGuard
│  ├─ trainer.py                     # 다중 사이클 적응형 자동 훈련 오케스트레이터
│  ├─ studio_presets.py              # 테모아 · 이상한 만물상(60턴 장기) · Project Velka(6장 분기) 벤치마크
│  ├─ export_dataset.py              # 향후 소형 모델(SLM)용 SFT · DPO · 인간검토큐 JSONL 익스포터
│  ├─ prompts/                       # 교사 일반화 · 적대적 플레이어 · 복수 정성 평가자 프롬프트
│  └─ test_sim_lab.py                # Phase 1~5 통합 QA 테스트 (4/4)
└─ examples/
   ├─ game_sample.json               # 게임 검증 예제 (SF/드라마 · 모티프 전복 · 기억 연속성)
   ├─ slice_of_life_cafe.json        # 일상물 게임 예제 (오후 4시 골목 책방 · 일상의 재발견)
   ├─ trpg_sample.json               # TRPG 입문 검증 예제
   ├─ trpg_submerged4.json           # TRPG 호러 실전 예제 (수몰지 4번지 · worldRules 포함)
   ├─ trpg_submerged4.md             # TRPG 호러 세션 툴킷 (수몰지 4번지 Markdown)
   ├─ comedy_fantasy_bakery.json     # TRPG 판타지 코미디 예제 (드래곤과 크루아상 · worldRules 포함)
   ├─ mm_sample.json                 # 머더미스터리 기본 검증 예제
   └─ mm_musicbox_sample.json        # 머더미스터리 실전 3단 검수 예제 (오르골 공방)
```

---

## 빠른 실행 (검증 & 실시간 연동)

### 1. 시나리오 자동 검증 & 전체 테스트
```bash
python scripts/validate_scenario.py examples/game_sample.json examples/trpg_submerged4.json examples/mm_musicbox_sample.json
python scripts/test_validator.py
python scripts/test_runtime.py
python scripts/test_standalone.py
python scripts/test_learning.py
python sim_lab/test_sim_lab.py

# 독립 시뮬레이션 학습 사이클 & 스튜디오 프리셋 벤치마크 실행
python sim_lab/trainer.py --out-dir sim_lab/artifacts --train-count 8 --val-count 4 --test-count 4 --max-runs 56
python sim_lab/studio_presets.py

# 승인된 지식 패키지를 실제 실행 엔진에 바로 배포해 플레이
python scripts/runtime_engine.py serve examples/comedy_fantasy_bakery.json --knowledge-package sim_lab/artifacts/knowledge_v1.json --port 8765
```

### 2. LLM 없이 터미널에서 바로 플레이 (Zero-LLM Standalone)
```bash
python scripts/runtime_engine.py play examples/trpg_submerged4.json
python scripts/runtime_engine.py play examples/mm_musicbox_sample.json --viewer character:char-b
python scripts/runtime_engine.py play examples/game_sample.json
```

### 2. 실시간 런타임 CLI 체험
```bash
# 세션 초기화 (세이브 상태 파일 생성)
python scripts/runtime_engine.py init examples/mm_musicbox_sample.json --state session_mm.json

# 시점 방화벽: char-b(제자 B) 시점으로만 조회 (진범·타인 비밀 자동 차단)
python scripts/runtime_engine.py view examples/mm_musicbox_sample.json --state session_mm.json --viewer character:char-b

# LLM 출력 직전 스포일러·메타 용어 실시간 가드 검사
python scripts/runtime_engine.py guard examples/trpg_submerged4.json --viewer player_public --text "괴이 법칙 ②가 발동했다!"
```

### 3. 게임 · 웹 앱 · 테모아 실시간 HTTP 브리지 실행
```bash
python scripts/runtime_engine.py serve examples/game_sample.json --state session_game.json --port 8765
```
상세 엔드포인트(`/view`, `/context`, `/guard`, `/patch`, `/endings`, `/reset`)와 `StatePatch` 규격은 `references/runtime-protocol.md`를 참고하세요.

---

## 개발 로드맵
1. **Stage 1 (완료)**: 공통 서사 엔진 (`SKILL.md`, 기억·비밀 원장, 3축 검수 기준, 스키마)
2. **Stage 2 (완료)**: 3개 장르 모듈 (`game.md`, `trpg.md`, `murder-mystery.md`) 및 실전 예제 (*수몰지 4번지*, *마지막 밤의 오르골 공방*)
3. **Stage 3 (완료)**: Python 자동 검증 스크립트(`validate_scenario.py`) 및 회귀 테스트
4. **Stage 4 (완료)**: **실시간 연동 · Zero-LLM 3층 자유행동 · 4계층 지속 학습 확장 (`runtime_engine.py`, `standalone_runner.py`, `learning_engine.py`, `qwapqwap_client.js`)** — 시점 방화벽 · 출력 스포일러 가드 · `StatePatch` · 패턴 마이닝·검증·승인·롤백 · 동시성 안전 HTTP 브리지
5. **Stage 5 (완료)**: **독립 시뮬레이션 기반 학습 시스템 (`sim_lab/` Phase 1~5)** — 9장르 가상환경 · 12종 가상 플레이어 · 격리 샌드박스 · 12축 평가 & 복수 정성 평가 패널 · 버전 고정 지식 패키지 배포(`--knowledge-package`) · 테모아/만물상/Velka 스튜디오 프리셋 · SLM용 SFT/DPO JSONL 익스포터
6. **Stage 6 (예정)**: 별도 공개 GitHub 저장소 정식 공개 (MIT)
