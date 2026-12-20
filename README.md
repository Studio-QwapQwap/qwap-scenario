# 쾁쾁 시나리오 스킬 (QwapQwap Scenario Skill · 가칭)

> **게임 · TRPG · 머더미스터리** 세 장르를 하나의 공통 서사 엔진으로 설계·집필·독립 검수하는 오픈소스 에이전트 스킬입니다.

## 핵심 철학
1. **같은 엔진, 다른 장르 모듈**: 공통 서사 설계(소재·세계관·인물·시간선·갈등·복선) 위에 게임·TRPG·머더미스터리 전용 모듈을 얹습니다.
2. **작성 ≠ 검수 (독립 검수 루프)**: 7개 역할 중 `서사 검수자`를 작성 역할과 분리하고, 통과하지 못하면 대안을 제시해 재집필합니다.
3. **기억과 비밀의 구조적 분리**: 확정 설정(Canon), 인물별 기억·관계 변화, 정보 비대칭 매트릭스(`누가 무엇을 언제 아는지`), 시점별 뷰(`Creator / GM / Player / Character`)를 관리해 캐릭터 기억 상실과 스포일러 유출을 막습니다.
4. **이중 검수 — ‘빈틈없는가’ + ‘맛있는가’**: 논리적 무결성뿐 아니라 행동 동기, 복선 회수의 납득, Show Don't Tell, 모티프의 정서적 리프레이밍까지 검수합니다.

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
