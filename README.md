# 쾁쾁 시나리오 스킬 (QwapQwap Scenario Skill · 가칭)

> **게임 · TRPG · 머더미스터리** 세 장르를 하나의 공통 서사 엔진으로 설계·집필·독립 검수하는 오픈소스 에이전트 스킬입니다.

## 핵심 철학 (v2.0)
1. **이끌어내기 인터뷰 우선 (0단계)**: AI가 혼자 초안을 써서 던지지 않고, 창작자가 가진 느낌·세계관·분량·난이도·멀티 엔딩 의도를 먼저 질문으로 이끌어냅니다.
2. **수미상관 & 기승전결**: 초반의 떡밥과 모티프가 자연스럽게 회수되며 기·승·전·결이 탄탄하게 흐르도록 설계합니다.
3. **같은 엔진, 장르별 본질 모듈**:
   - **게임**: 세계관·NPC·주인공 여정·분량·스토리 비중·멀티 엔딩의 종합 조화
   - **TRPG**: 탄탄한 세계관 + 열린 상황(Situation) + 위기 시계 + 주사위/유저/GM 자유도 보장
   - **머더미스터리**: 난이도 설계 + 탄탄한 캐릭터 서사 + 증거 분산 밸런스 + 3단 분리 검수(트릭/알리바이/범인) + 멀티 엔딩
4. **기억·비밀 분리 & 3축 독립 검수**: 작성자와 분리된 독립 검수자가 **축 1(빈틈)** · **축 2(맛·수미상관·기승전결)** · **축 3(장르 본질)**을 각각 판정합니다.

## 호환 범위
- **Antigravity** (`SKILL.md` 표준 스킬)
- **Codex** / **Claude Code** (Markdown 기반 스킬·레퍼런스 + 표준 Python 3 검증 스크립트, 외부 패키지 의존성 없음)

## 디렉터리 구조
```text
qwapqwap-scenario-skill/
├─ SKILL.md                          # 공통 파이프라인 · 7대 역할 · 실행 프로토콜
├─ LICENSE                           # MIT License
├─ README.md                         # 소개 · 로드맵 · 사용법
├─ modules/
│  ├─ game.md                        # 게임 모듈 (챕터·퀘스트·컷씬·플레이 연동)
│  ├─ trpg.md                        # TRPG 모듈 (세션·GM 가이드·판정·자유 행동)
│  └─ murder-mystery.md              # 머더미스터리 모듈 (진상·비밀·솔버블리티)
├─ references/
│  ├─ memory-and-secrets.md          # 기억·관계 원장 & 정보 비대칭·시점 분리
│  ├─ review-rubric.md               # 이중 검수 기준 ('빈틈없는가' / '맛있는가')
│  └─ schema.md                      # 공통 JSON/Markdown 스키마 (+ TaleMoa 호환)
├─ prompts/
│  ├─ 00_creator_interview.md        # 0단계: 창작자 이끌어내기 인터뷰 프롬프트
│  ├─ 01_world_and_plot.md           # 세계관 설계자 · 플롯 작가 프롬프트
│  ├─ 02_character_and_memory.md     # 캐릭터 작가(기억·관계 원장) 프롬프트
│  ├─ 03_director_and_branching.md   # 연출 감독 · 분기 설계자 프롬프트
│  └─ 04_independent_reviewer.md     # 독립 서사 검수자(이중 검수) 프롬프트
├─ scripts/
│  └─ validate_scenario.py           # 표준 라이브러리 Python 자동 검증 스크립트
└─ examples/
   ├─ game_sample.json               # 게임 모듈 검증 예제 (모티프 전복·기억 연속성)
   ├─ trpg_sample.json               # TRPG 검증 예제
   └─ mm_sample.json                 # 머더미스터리 검증 예제
```

## 검증 스크립트 실행
```bash
python scripts/validate_scenario.py examples/game_sample.json examples/trpg_sample.json examples/mm_sample.json
```

## 개발 로드맵
1. **Stage 1 (완료)**: 공통 서사 엔진 (`SKILL.md`, 기억·비밀 원장, 이중 검수 기준, 스키마)
2. **Stage 2 (완료)**: 3개 장르 모듈 초안 (`game.md`, `trpg.md`, `murder-mystery.md`)
3. **Stage 3 (완료)**: Python 자동 검증 스크립트(`validate_scenario.py`) 및 TRPG·머미 검증 예제
4. **Stage 4 (예정)**: 실전 검증 — 게임 모듈(*벨카*, *4시 17분의 방*), 장기 기억 원장(*만물상*), TRPG·머미 신규 시나리오 검증
5. **Stage 5 (예정)**: 검증 규칙 고도화(교차 대사 기억 검사, 멀티 에피소드 원장)
6. **Stage 6 (예정)**: 별도 공개 GitHub 저장소 정식 공개 (MIT)
