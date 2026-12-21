# 지속 학습 및 경험 축적 프로토콜 (Continual Learning Protocol · v3.4)

`scripts/learning_engine.py`는 기존 `ScenarioRuntime`·`StandaloneRunner`·`QwapQwapClient`를 교체하지 않고 **선택적(Opt-in) 확장 모듈**로 결합해, 플레이 경험을 축적하고 검증된 패턴을 다음 플레이(Zero-LLM 오프라인 포함)에 활용합니다.

---

## 1. 4계층 데이터 분리 원칙 (Zero Contamination · Zero Secret Leak)

| 계층 | 저장 위치 | 변경 시점 | 핵심 제약 |
| --- | --- | --- | --- |
| **A. 원본 설정 (Canon)** | `<scenario.json>` | 창작자 승인 시에만 | 학습 과정에서 **절대 자동 변경 금지** |
| **B. 세션 기억 (Session Memory)** | `ScenarioRuntime.state` (`--state`) | 실시간 매 턴 | 세션마다 독립 격리, 원자적 저장/복원 |
| **C. 플레이어 프로필 (Player Memory)** | `PlayerProfileStore` (`--player-profile`) | 실시간(opt-in) | **명시 설정(`explicit`)**과 **추론 성향(`inferred`)** 분리, 활성화/비활성화/초기화 지원, 스포일러·비밀 저장 차단, 장기 기억 중복 제거·용량 상한(200건) |
| **D. 엔진 경험 데이터 (Experience Knowledge)** | `ExperienceStore` (`--experience-store`) | 텔레메트리 기록 + **검증·승인 후 버전 승격** | 개인정보·시나리오 비밀 제거된 일반화 패턴만 저장, 버전별 승인·롤백·비활성화 지원 |

> **주사위 공정성 원칙**: 학습 모듈은 판정 실패율·성공률을 품질 진단(`analyze_quality`)에만 사용하며, **주사위 확률이나 공개 판정 기준(`7+` / `10+`)을 절대로 몰래 조작하지 않습니다.**

---

## 2. 지속 학습 9단계 파이프라인 (Zero-LLM & LLM 하이브리드 공통)

```text
[1] 플레이 실행 (Zero-LLM step / freeform 또는 LLM 하이브리드)
        ↓
[2] 텔레메트리 & 기억 수집 (실패율·교착·단서부족·반복서술·미등록 자유행동·NPC 장기기억)
        ↓  (스포일러·비밀·메타 용어 자동 필터링)
[3] 개선 후보 생성
    ├─ Zero-LLM: mine_candidates(min_count=2) — 반복 자유행동 키워드·의도 자동 마이닝
    └─ LLM 하이브리드: propose_candidate(rule, source="llm_hybrid_proposal") — 즉시 활성화 금지!
        ↓
[4] 자동 안전 검증: validate_candidate(candidateId, scenario)
    (스키마 · forbiddenSpoilerTerms · secretsHeld · META_LEAK_TERMS · 규칙 ID 충돌 검사)
        ↓
[5] 창작자/운영자 명시적 승인: approve_candidate(candidateId)
    → ruleSchemaVersion +1, versionHistory 감사 로그 기록
        ↓
[6] 이후 플레이 자동 활용 (LLM 연결 해제 후에도 Zero-LLM Layer 1.5 `learned_rule`로 동작!)
        ↓
[7] 문제 발생 시 즉시 롤백: rollback(targetVersion) 또는 deactivate_rule(ruleId)
```

---

## 3. 실행 및 연동 방법 (CLI · HTTP · JS SDK)

### ① CLI (`scripts/runtime_engine.py`)
```bash
# 학습 저장소를 붙여 Zero-LLM 플레이 (생략하면 완전 독립 모드)
python scripts/runtime_engine.py play examples/comedy_fantasy_bakery.json \
  --state session.json --player-profile player.json --experience-store exp.json

# 누적 경험 진단 · 후보 마이닝 · 안전 검증 · 승인 · 롤백
python scripts/runtime_engine.py learn status --experience-store exp.json
python scripts/runtime_engine.py learn mine --experience-store exp.json --min-count 2
python scripts/runtime_engine.py learn validate --experience-store exp.json --scenario examples/comedy_fantasy_bakery.json --candidate-id cand-0001
python scripts/runtime_engine.py learn approve --experience-store exp.json --candidate-id cand-0001
python scripts/runtime_engine.py learn rollback --experience-store exp.json --version 0

# 플레이어 프로필 초기화
python scripts/runtime_engine.py learn reset-profile --player-profile player.json
```

### ② HTTP 브리지 (`serve --player-profile ... --experience-store ...`)

| Method & Path | 설명 |
| --- | --- |
| `GET /learning/profile` | 플레이어 명시 설정(`explicit`) · 추론 성향(`inferred`) · 장기 기억 조회 |
| `POST /learning/profile` | `enabled` 토글, `preferredDensity` 설정, 또는 `{"reset": true, "keepExplicit": true}` |
| `GET /learning/experience` | 품질 진단(`qualityReport`), 후보 목록, 승인된 규칙, 버전 이력 조회 |
| `POST /learning/mine` | Zero-LLM 패턴 마이닝 실행 (`{"minCount": 2}`) |
| `POST /learning/propose` | LLM 하이브리드/수동 규칙 후보 등록 (`{"rule": {...}, "source": "llm_hybrid_proposal"}`) |
| `POST /learning/validate` | 후보 안전 검증 (`{"candidateId": "cand-0001"}`) |
| `POST /learning/approve` | 검증된 후보 버전 승격 (`{"candidateId": "cand-0001", "reviewer": "creator"}`) |
| `POST /learning/rollback` | 이전 버전 롤백 (`{"targetVersion": 0}`) 또는 단일 규칙 비활성화 (`{"deactivateRuleId": "..."}`) |

### ③ JS 클라이언트 SDK (`scripts/qwapqwap_client.js`)
```js
const { QwapQwapClient } = require("./scripts/qwapqwap_client.js");
const client = new QwapQwapClient("http://127.0.0.1:8765");

// Zero-LLM 패턴 마이닝 → 검증 → 승인 → 이후 LLM 없이도 학습 규칙 즉시 활용!
const { candidates } = await client.mineCandidates(2);
await client.validateCandidate(candidates[0].candidateId);
await client.approveCandidate(candidates[0].candidateId, "creator");

// 장기 플레이어 설정 제어 (학습 끄기/켜기/초기화)
await client.updateProfile({ enabled: true, preferredDensity: "novel" });
```
