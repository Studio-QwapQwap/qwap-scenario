# Qwap Scenario

> **게임 · TRPG · 머더미스터리** 세 장르를 하나의 공통 서사 엔진으로 공동 설계·독립 검수하고, 완성된 시나리오 JSON을 **Zero-LLM 오프라인 실행 · 실시간 다중 기기 멀티플레이 · 지속 학습 · 독립 시뮬레이션 훈련(QwapLab)**까지 하나로 연결하는 오픈소스 서사 엔진 및 에이전트 스킬(MIT)입니다.

---

## 핵심 구성 (Dual-Mode Engine + QwapLab)

### 1. 창작/제작 모드 (Authoring Mode · `SKILL.md`)
- **이끌어내기 인터뷰 우선 (0단계)**: AI가 혼자 초안을 던지지 않고 창작자의 느낌·세계관·톤·분량·난이도·멀티 엔딩 의도를 먼저 질문으로 이끌어냅니다.
- **수미상관 4대 변주 & 7개 톤**: 호러·판타지·코미디·추리·일상물·SF·드라마에 맞춰 `subversion`(어둠/진실 전복) · `elevation`(성장/승화) · `comic_escalation`(코믹 역전) · `quiet_resonance`(일상의 재발견)을 유연하게 설계합니다.
- **기억·비밀 분리 & 3축 독립 검수**: 작성자와 분리된 독립 검수자가 **축 1(빈틈)** · **축 2(맛·수미상관·창작성 `M6`)** · **축 3(장르 본질)**을 판정하며 Gate 1·2에서 반드시 창작자 승인을 받습니다.

### 2. 실시간 실행 & 다중 기기 멀티플레이 (Live Runtime · `scripts/`)
- **Zero-LLM 단독 실행 (`standalone_runner.py`)**: 외부 LLM API·비용 0원으로 3장르(게임·TRPG·머미) 완주, 한국어 부정절(`~지 않고`/`~말고`)·위장절(`~하는 척`/`모른 척`) 파서, 다턴 의도 전환 감지(배신·유화), 톤별 차등 반응(`toneVariants`), 이탈 NPC 인과 불변식까지 지원합니다.
- **다중 기기 실시간 룸 서버 (`room_server.py`)**:
  - 다중 방 관리(`POST /rooms`, `POST /rooms/:id/join`) 및 다인 TRPG 독립 캐릭터 시트(`p1`~`p4`), 32-bit 방 코드(`TM-XXXXXXXX`), 최대 방 수(`429`)·유휴 방 정리·`scenario` 검증 강제 (`scripts/test_room_server.py`: `test_p1_room_hardening_listing_limits_validation_and_log_redaction`)
  - **192-bit `seatToken`(`token_urlsafe(24)`) 서버 측 강제 권한 검증**: 플레이어가 `gm_only`·타 캐릭터 시점 조회/수정 시 `403 Forbidden` 차단, 비-GM 좌석 사칭(`playerId`/`playerName`) 및 클라이언트 주사위 `seed` 무시, 머미 캐릭터 좌석 GM 1회용 초대 토큰(`POST /rooms/:id/invites`) 강제 (`scripts/test_room_server.py`: `test_mm_token_security_and_per_viewer_sse_isolation`, `test_player_cannot_impersonate_or_choose_dice_seed`)
  - **시점별 필터링 SSE 실시간 동기화 (`GET /rooms/:id/events`)** + SSE 로그 토큰 자동 마스킹(`token=[REDACTED]`) + `expectedVersion` 낙관적 동시성 제어(`409 Conflict`)
  - **테모아(TaleMoa) 브리지 (`adapters/talemoa_bridge.js`)** 및 **독립 멀티디바이스 실플레이 UI (`demos/submerged4_live.html`)** 내장 (XSS 이스케이프·`textContent` 적용)
- **서버 세션 시드 리플레이 & 4계층 지속 학습 (`runtime_engine.py`, `learning_engine.py`)**:
  - 세션 생성 시 서버가 `rngSeed`·`rngCounter`를 관리해 동일 시드·액션 로그의 100% 결정적 리플레이 지원, 플레이어 뷰·SSE에는 시드 비노출 (`scripts/test_runtime.py`: `test_session_rng_seed_replay_and_visibility`)
  - Canon 불변 · 세션 격리 · 플레이어 프로필(명시/추론 분리, 장기 NPC 기억, opt-out/초기화) · 경험 데이터(마이닝→검증→승인→롤백), 주사위 확률 공정성 엄수 (`scripts/test_learning.py`)

### 3. 독립 시뮬레이션 학습 연구실 (QwapLab · `sim_lab/`)
- 실행 엔진(`scripts/`)과 완전히 분리된 독립 훈련 환경:
  - 9개 장르군 가상 환경 생성기(`Train / Validation / Test / Regression` 구조 지문 격리)
  - 12종 가상 플레이어(혼합·동적 성향 전환) + 완전 격리 샌드박스(배치 · 다인 · 체크포인트 분기 재실행)
  - 12축 다축 평가기 + 복수 정성 평가 패널(`humanReviewRequiredForRelease: true`) + 5대 프론티어 챌린지 + **독립 블라인드 5세계관 평가 (`sim_lab/blind_eval/`)**
  - 승인된 **버전별 지식 패키지 (`sim_lab/releases/knowledge_v4.json` / `knowledge_latest.json`)**를 `--knowledge-package` 플래그로 실행 엔진에 배포(진행 중 세션은 시작 시점 버전 고정 `pinnedRuleVersion`)
  - 실플레이 피드백 자동 환류(`sim_lab/feedback_ingestor.py`) 및 향후 소형 모델(SLM)용 SFT·DPO JSONL 익스포터 *(참고: `sim_lab/releases/sft_v3.jsonl` 1,524건은 인간 집필 서사가 아닌 **엔진 템플릿 출력 기반 구조 데이터셋**입니다)*

---

## 호환 범위
- **Antigravity** (`SKILL.md` 표준 스킬) · **Codex** · **Claude Code**
- **실행 환경**: Python 3 표준 라이브러리 전용 (**외부 패키지 의존성 0**) + 브라우저/Node.js 무의존성 JS SDK (`scripts/qwapqwap_client.js`)
- **게임/VTT 연동**: 테모아(TaleMoa), 웹 게임, RPG Maker MZ, Electron, Unity/Godot(HTTP/SSE/CLI)

---

## 디렉터리 구조
```text
qwap-scenario/
├─ SKILL.md                          # Dual-Mode 스킬 진입점 · 10단계 파이프라인 · 7대 역할
├─ LICENSE                           # MIT License
├─ README.md                         # 프로젝트 소개 · 빠른 실행 · 아키텍처 · 로드맵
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
│  ├─ runtime_engine.py              # 코어 런타임 엔진 (라이브러리 · CLI · HTTP 브리지)
│  ├─ standalone_runner.py           # Zero-LLM 3장르 실행 · 부정/위장/복합 의도 · 다턴 전환 엔진
│  ├─ learning_engine.py             # 선택적 4계층 지속 학습 · 장기 기억 · 버전 롤백 모듈
│  ├─ room_server.py                 # 다중 기기 멀티플레이 룸 서버 (토큰 격리 · SSE · 피드백)
│  ├─ qwapqwap_client.js             # 무의존성 JS SDK (QwapQwapClient · QwapRoomClient)
│  ├─ verify_manifest.py             # LF 정규화 기반 릴리즈 매니페스트 SHA-256 검증기
│  └─ test_*.py                      # 자동 회귀 테스트 (validator · runtime · standalone · learning · room_server)
├─ adapters/
│  └─ talemoa_bridge.js              # 테모아(TaleMoa) play.html 옵트인 실시간 연결 브리지
├─ demos/
│  └─ submerged4_live.html           # 《수몰지 4번지》 다중 기기(폰·PC·GM) 실플레이 웹 UI
├─ sim_lab/                          # QwapLab — 독립 시뮬레이션 학습 & 평가 연구실
│  ├─ env_generator.py               # 9개 장르군 가상 환경 생성기 & Train/Val/Test/Regression 분리
│  ├─ virtual_players.py             # 12종 가상 플레이어 · 혼합/동적 성향 전환
│  ├─ sandbox.py                     # 격리 샌드박스 (배치 · 다인 · 분기 재실행 · SLM JSONL)
│  ├─ evaluator.py                   # 12축 다축 평가기 · 10종 실패 분류 · 버전 비교 Diff
│  ├─ frontier_benchmark.py          # 5대 고난도 프론티어 챌린지 (의도전환·비밀충돌·120턴·부정문)
│  ├─ knowledge_pkg.py               # 버전별 지식 패키지(KnowledgePackage) 검증·승인·롤백
│  ├─ llm_bridge.py                  # 선택적 교사/가상플레이어/복수 정성평가자 & BudgetGuard
│  ├─ trainer.py                     # 다중 사이클 적응형 자동 훈련 오케스트레이터
│  ├─ studio_presets.py              # 테모아 · 이상한 만물상(60턴) · 6장 분기형 판타지(long_branching_fantasy) 프리셋
│  ├─ export_dataset.py              # SLM용 SFT(템플릿 출력 기반) · DPO · 인간검토큐 JSONL 익스포터
│  ├─ feedback_ingestor.py           # 실플레이 피드백 -> QwapLab 회귀셋·경험 환류 파이프라인
│  ├─ blind_eval/                    # 기존 훈련과 완전 독립된 5개 미경험 세계관 블라인드 평가
│  ├─ prompts/                       # 교사 일반화 · 적대적 플레이어 · 복수 정성 평가자 프롬프트
│  ├─ releases/                      # v4.0-baseline 매니페스트 · knowledge_v1~v4.json · SLM JSONL
│  └─ test_sim_lab.py                # QwapLab Phase 1~5 통합 QA 테스트
└─ examples/
   ├─ game_sample.json               # 게임 예제 (SF/드라마 · 유리 천장의 도시, 에텔리아)
   ├─ slice_of_life_cafe.json        # 일상물 게임 예제 (비 개인 오후 4시의 골목 책방)
   ├─ trpg_sample.json               # TRPG 입문 예제 (별빛 등대의 마지막 기록)
   ├─ trpg_submerged4.json           # TRPG 호러 실전 예제 (수몰지 4번지 JSON)
   ├─ trpg_submerged4.md             # TRPG 호러 세션 툴킷 (수몰지 4번지 Markdown)
   ├─ comedy_fantasy_bakery.json     # TRPG 판타지 코미디 예제 (드래곤에게 크루아상을 팔아라!)
   ├─ mm_sample.json                 # 머더미스터리 기본 예제 (붉은 서재의 초대장)
   └─ mm_musicbox_sample.json        # 머더미스터리 3단 검수 예제 (마지막 밤의 오르골 공방)
```

---

## 빠른 실행

### 1. 전체 검증 & 회귀 테스트
```bash
python scripts/validate_scenario.py examples/*.json
python scripts/test_validator.py
python scripts/test_runtime.py
python scripts/test_standalone.py
python scripts/test_learning.py
python scripts/test_room_server.py
python scripts/verify_manifest.py
python sim_lab/test_sim_lab.py
node --check scripts/qwapqwap_client.js adapters/talemoa_bridge.js
```

### 2. LLM 없이 터미널 즉시 플레이 (Zero-LLM + v4 지식 패키지)
```bash
python scripts/runtime_engine.py play examples/trpg_submerged4.json --knowledge-package sim_lab/releases/knowledge_latest.json
python scripts/runtime_engine.py play examples/comedy_fantasy_bakery.json --knowledge-package sim_lab/releases/knowledge_latest.json
python scripts/runtime_engine.py play examples/slice_of_life_cafe.json --knowledge-package sim_lab/releases/knowledge_latest.json
```

### 3. 다중 기기(폰·PC·GM) 실시간 멀티플레이 & 테모아 연결
```bash
# LAN 멀티디바이스 룸 서버 실행 (《수몰지 4번지》 + v4 지식 패키지)
python scripts/room_server.py examples/trpg_submerged4.json --host 0.0.0.0 --port 8765
```
- **독립 웹 UI**: `http://<PC-IP>:8765` (GM 방 생성 → 초대 링크로 폰·태블릿에서 플레이어 입장)
- **테모아(TaleMoa) 연결**: `play.html?id=sc-13&qwap=http://<PC-IP>:8765`

### 4. QwapLab 시뮬레이션 훈련 · 프론티어 · 블라인드 평가
```bash
# 독립 블라인드 5세계관 구어체 평가
python sim_lab/blind_eval/evaluate_blind.py sim_lab/releases/knowledge_v4.json

# 5대 프론티어 챌린지 & 스튜디오 프리셋 벤치마크
python sim_lab/frontier_benchmark.py sim_lab/releases/knowledge_v4.json
python sim_lab/studio_presets.py

# 실플레이 피드백 -> QwapLab 회귀셋 환류
python sim_lab/feedback_ingestor.py playtest_logs/playtest_feedback.jsonl
```

---

## 실측 벤치마크 & 알려진 한계 (`knowledge_v4.json` 기준)

| 평가 항목 | 실행 명령 | 실측 결과 | 비고 |
| --- | --- | --- | --- |
| **프론티어 5대 챌린지** | `python sim_lab/frontier_benchmark.py sim_lab/releases/knowledge_v4.json` | **`1.0000` (5/5)** | 다턴 의도 전환 · 비밀 목표 충돌 · 세계관 차등 결과 · 120턴 인과 · 부정/위장문 |
| **독립 블라인드 5세계관 평가** | `python sim_lab/blind_eval/evaluate_blind.py sim_lab/releases/knowledge_v4.json` | 의도 정답률 **`60.0%` (18/30)** · 타깃 NPC `100.0%` · 상태 전이 `100.0%` · `responseValidityRate` `100.0%` · 보안 누출 **`0건`** | 훈련·프론티어와 어휘·세계관이 분리된 신규 5세계관 구어체 30발화 |

### 알려진 한계
- **블라인드 구어체 의도 분류 한계 (`60.0%`, 18/30)**: 오답 12건 중 **7건이 `creative_improv`로 폴백**됩니다(`investigate -> creative_improv` 3건, `social_persuade -> creative_improv` 3건, `craft_use -> creative_improv` 1건). 규칙 기반 Zero-LLM 파서는 학습되지 않은 구어·은유 표현에 한계가 있으며, 블라인드셋에 맞춰 파서를 직접 튜닝하지 않고 기준선으로 유지합니다.
- **응답 유효성 지표(`responseValidityRate`)의 범위**: 이 지표는 `ok == True`, 40자 이상, 스포일러 가드 통과 여부만 측정하며, 실제 문장의 서사적 자연스러움은 별도의 인간 평가 또는 심사 모델 평가가 필요합니다.
- **SFT 데이터셋(`sim_lab/releases/sft_v3.jsonl`)의 성격**: 1,524건은 결정적 엔진 템플릿 출력 기반 데이터셋이며, 자연스러운 창작 문체 학습을 위해서는 별도 인간 검수·리라이팅 데이터가 필요합니다.

---

## 개발 로드맵
1. **v1~v3 (완료)**: 공통 서사 엔진 (`SKILL.md`, 기억·비밀 원장, 3축 검수, 3장르 모듈, Zero-LLM 실행, 4계층 지속 학습)
2. **v4.0-baseline (동결 완료 · Git 태그 `v4.0-baseline`)**: **QwapLab (`sim_lab/`)** 구축 · `knowledge_v1~v4.json` 검증 릴리즈 · 5대 프론티어 챌린지(다턴 의도 전환 · 비밀 목표 충돌 · 세계관별 차등 결과 · 120턴 인과 일관성 · 부정/위장문) 통과
3. **v5.0-alpha (완료)**: 독립 블라인드 5세계관 평가(`blind_eval`) · 다중 기기 룸 서버(`room_server.py`, 토큰 권한 격리 · SSE 실시간 동기화) · 테모아 《수몰지 4번지》 브리지 & 실플레이 UI · QwapLab 피드백 환류
4. **v5.x~v6.0 (후속 R&D)**: 살아 있는 세계(World Tick) & 자율 NPC · 장기 약속 원장(Promise Ledger) · 경량 자체 의도 분류 AI · `QwapFrame` / `QwapDirector` 연동 인터페이스 및 공개 패키지 배포
