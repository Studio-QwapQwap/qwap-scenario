# 실시간 연동 프로토콜 (Live Runtime Protocol · v3.0)

`qwapqwap-scenario`로 제작·검수한 시나리오 JSON은 문서로 끝나는 산출물이 아니라, **게임 클라이언트 · TRPG VTT/봇 · 머더미스터리 진행 앱에 그대로 붙여 실시간으로 구동할 수 있는 실행 원장**입니다.

이 문서는 표준 라이브러리 Python 엔진(`scripts/runtime_engine.py`)을 통해 **시점 방화벽 · 실시간 출력 스포일러 가드 · 기억/관계 패치 · 장르별 상태 머신**을 게임/TRPG/머미 앱에 붙이는 방법을 정의합니다.

---

## 1. 핵심 아키텍처 (Immutable Ledger + Mutable SessionState)

LLM에게 시나리오 전체를 통째로 프롬프트에 넣으면 **① 진범/반전 스포일러 유출 ② 어제 사건 망각 ③ GM 메타 용어 노출 ④ 위기 시계·플래그 불일치**가 반드시 발생합니다.
`qwapqwap-scenario` 런타임은 **결정적 코드 계층(엔진)**과 **창의적 서술 계층(LLM)**을 분리합니다.

```text
┌────────────────────────┐   ┌───────────────────────────────┐
│ Scenario JSON (불변)   │   │ SessionState JSON (가변 세이브) │
│ canon · timeline ·     │   │ flags · memories · doomClock · │
│ characterMemories ·    │   │ phase · clues · secretTalks    │
│ forbiddenSpoilerTerms  │   └──────────────┬────────────────┘
└───────────┬────────────┘                  │
            └───────────────┬───────────────┘
                            ▼
          [1] Visibility Firewall (get_view)
              viewer = "player_public" | "character:<id>" | "gm_only"
                            │
                            ▼
          [2] Context Builder (build_prompt_context)
              장르·역할 모드별 최소 안전 컨텍스트 생성
                            │
                            ▼
          [3] LLM / Agent (prompts/05_live_runtime.md)
              narration + requiresRoll + statePatch 생성
                            │
                            ▼
          [4] Output Guard (guard_output)
              forbiddenSpoilerTerms · META_LEAK_TERMS · 권한 검증
              (위반 시 노출 차단 → 재생성 요청)
                            │
                            ▼
          [5] State Patcher (apply_patch)
              기억·관계·플래그·시계·단서·페이즈 반영 후 저장
```

---

## 2. 시점 방화벽 규칙 (`viewer` 권한 등급)

| `viewer` 값 | 열람 가능 범위 | 원천 차단 범위 |
| --- | --- | --- |
| `player_public` | `publicSummary`, `visibility=="player_public"`인 `canon`·사건, 현재/방문 완료 챕터 또는 현재 씬, 공개 단서(`publicClues`), 공개 플래그 | `creator_only`, `gm_only`, 레거시 문자열 `canon`(기본 `gm_only`), `theme`, `motif.lateMeaning`, 미래 미방문 챕터, `gmOnlyTables`, 모든 `character:*` 비밀, 진범 여부(`isCulprit`), `truth`, 미공개 밀담 |
| `character:<id>` | `player_public` 전체 + 본인(`character:<id>`)의 `knownFacts`, `secretsHeld`, `relationships`, 본인 개인 획득 단서(`playerClues[id]`), 본인이 참여한 `secretTalkLogs`, (머미 시) 본인 `isCulprit` 여부 | 타인의 `secretsHeld`·`knownFacts`·`isCulprit`·`confront`, 타인의 개인 단서·밀담, `gm_only`/`creator_only` 사건, `truth` |
| `gm_only` | 전체 시나리오 원장 + 모든 `SessionState` (진상, 전체 `canon`, `gmOnlyTables`, NPC 동요 조건, 위기 시계, 모든 밀담) | 없음 (GM/호스트 전용) |

---

## 3. 세 가지 연동 인터페이스 (`scripts/runtime_engine.py`)

외부 패키지 설치 없이 Python 3 표준 라이브러리만으로 3가지 방식을 모두 지원합니다.

### 방식 1 · Python 라이브러리 직접 임베드 (백엔드 · 에이전트 · 봇)
```python
from scripts.runtime_engine import ScenarioRuntime

rt = ScenarioRuntime.from_file("examples/game_sample.json")
ctx = rt.build_prompt_context(
    viewer="character:char-hamin",
    role_mode="game_npc",
    player_action="하민, 어제 같이 고친 망원경으로 천장을 봤는데 새 그림자가 이상해.",
)
# ctx를 LLM에 전달하여 narration과 statePatch를 생성한 뒤:
guard = rt.guard_output(narration_text, viewer="character:char-hamin")
if guard["ok"]:
    rt.apply_patch(state_patch)
    rt.save_state("save_slot_1.json")
```

### 방식 2 · CLI / JSON 파이프 (Unity/Godot 프로세스 · Node.js · 에이전트 툴콜)
```bash
# 1) 세션 초기화 (세이브 파일 생성)
python scripts/runtime_engine.py init examples/trpg_submerged4.json --state session_trpg.json

# 2) 시점 격리 뷰 조회 (플레이어/특정 캐릭터/GM)
python scripts/runtime_engine.py view examples/mm_musicbox_sample.json --state session_mm.json --viewer character:char-b

# 3) LLM 프롬프트용 안전 컨텍스트 생성
python scripts/runtime_engine.py context examples/game_sample.json --state session_game.json \
  --viewer character:char-hamin --role-mode game_npc --action "어제 망원경 잘 보이더라"

# 4) LLM 출력 실시간 스포일러·메타 용어 가드 검사
python scripts/runtime_engine.py guard examples/mm_musicbox_sample.json --viewer player_public \
  --text "오르골이 울릴 때 내 시계는 21:35를 가리키고 있었어."

# 5) 턴 종료 후 StatePatch 적용 (JSON 문자열 또는 파일)
python scripts/runtime_engine.py patch examples/game_sample.json --state session_game.json \
  --patch '{"worldFlags":{"hamin_trust":true,"truth_revealed":true}}'

# 6) 현재 누적 플래그로 엔딩 조건 평가
python scripts/runtime_engine.py endings examples/game_sample.json --state session_game.json
```

### 방식 3 · 로컬 HTTP JSON 브리지 (웹 게임 · 테모아 · Unity/Godot · 브라우저)
```bash
python scripts/runtime_engine.py serve examples/trpg_submerged4.json --state session_trpg.json --port 8765
```
기본적으로 `127.0.0.1` 로컬 호스트에만 바인딩되며 CORS 헤더를 포함합니다.

| Method & Path | 설명 | 요청 Body 예시 |
| --- | --- | --- |
| `GET /health` | 서버·시나리오 메타 상태 확인 | — |
| `GET /view?viewer=player_public` | 시점 방화벽이 적용된 현재 세션 뷰 조회 | — |
| `GET /actions?viewer=player_public` | Zero-LLM UI 메뉴용 현재 선택 가능한 행동 목록 | — |
| `POST /step` | **Zero-LLM 자체 결정적 턴 실행** (LLM API 없이 완전 오프라인 구동) | `{"type":"choose","choiceIndex":0,"autoRoll":true}` |
| `POST /context` | LLM 호출용 시점 격리 컨텍스트 조립 | `{"viewer":"player_public","roleMode":"trpg_gm","playerAction":"확성기를 튼다","diceRoll":{"total":9,"stat":"손재주"}}` |
| `POST /guard` | LLM 출력 스포일러/메타 용어 실시간 검증 | `{"viewer":"player_public","text":"..."}` |
| `POST /patch` | 턴 종료 상태 패치 적용 및 세이브 원자적 동기화 | `{"worldFlags":{...},"doomClockDelta":1,"doomClockReason":"대실패로 소동 발생"}` |
| `POST /roll` | TRPG 주사위 굴림(`2d6+2`, `1d100`, `1d20-1`) | `{"formula":"2d6+2"}` |
| `GET /endings` | 현재 `worldFlags`·위기 시계·투표(동점 감지 포함) 기준 엔딩 평가 | — |
| `POST /reset` | 세션을 초기 상태로 리셋 | `{}` |

### 방식 4 · JavaScript / 브라우저 / Node.js 클라이언트 SDK (`scripts/qwapqwap_client.js`)
웹 게임 · 테모아 · RPG Maker MZ · Electron · Node.js 봇에서 `runtime_engine.py serve`에 바로 붙이는 무의존성 SDK입니다.

```js
// 브라우저: <script src="scripts/qwapqwap_client.js"></script> → new window.QwapQwapClient()
// Node.js:
const { QwapQwapClient } = require("./scripts/qwapqwap_client.js");
const client = new QwapQwapClient("http://127.0.0.1:8765");

// 1) Zero-LLM 완전 오프라인 단독 플레이 (API 키·비용 0원!)
const start = await client.step({ type: "start" });
const turn0 = await client.step({ type: "chargen" });
const turn1 = await client.step({ type: "choose", choiceIndex: 0, autoRoll: true });

// 2) LLM 연동 / 하이브리드 모드 (자유 입력에만 선택적으로 LLM 연결)
const turn = await client.runTurn({
  viewer: "character:char-hamin",
  roleMode: "game_npc",
  playerAction: "어제 고친 망원경으로 하늘을 봤어.",
  llmFn: async (ctx, prevViolations) => myLlmCall(ctx, prevViolations),
});
```

---

## 4. `StatePatch` 표준 규격

`apply_patch(patch)`가 지원하는 모든 필드(모두 선택 항목, 필요한 필드만 전달):

```json
{
  "currentChapter": "ch-2",
  "currentScene": 1,
  "worldFlags": {
    "hamin_trust": true,
    "found_basement_key": true
  },
  "doomClockDelta": 1,
  "doomClockReason": "6- 대실패로 방송실 경보가 울림",
  "timelineAppend": [
    {
      "id": "ev-live-01",
      "timeLabel": "Day 2 · 11:00",
      "event": "서윤이 하민에게 유리 천장 새 그림자 이상을 공유함",
      "participants": ["char-protag", "char-hamin"],
      "visibility": "player_public"
    }
  ],
  "memoryUpdates": [
    {
      "characterId": "char-hamin",
      "addKnownFacts": ["ev-live-01"],
      "addSecrets": [],
      "revealSecrets": []
    }
  ],
  "relationshipUpdates": [
    {
      "characterId": "char-hamin",
      "targetId": "char-protag",
      "stage": "신뢰",
      "lastEventId": "ev-live-01",
      "toneNote": "진실을 함께 쫓는 동반자로서 낮고 단단한 어조"
    }
  ],
  "clueTransfers": [
    { "clue": "작업대의 기름 묻은 조율 드라이버", "owner": "char-b", "public": false }
  ],
  "secretTalkAppend": [
    { "participants": ["char-b", "char-c"], "summary": "21:25~21:35 전시실 상호 알리바이 재확인" }
  ],
  "votes": {
    "char-b": "제자 A",
    "char-c": "제자 A"
  },
  "phaseTransition": "discuss",
  "npcStates": {
    "npc-park": { "breakingPointTriggered": true, "stance": "협조" }
  },
  "playerUpdates": {
    "p1": { "name": "지수", "role": "현장 기록자", "san": 10, "stats": { "investigate": 2, "talk": 1, "act": 0 } }
  },
  "pendingRoll": null
}
```

---

## 5. 장르별 실제 부착 패턴 요약

1. **게임 (Unity / Godot / RPG Maker / Web VN)**:
   - NPC와 대화를 열 때 `POST /context` (`roleMode="game_npc"`, `viewer="character:<npcId>"`) → 게임의 LLM API 호출 → `POST /guard` 통과 확인 → 대사 출력 → `POST /patch`로 기억·플래그 반영 → 게임 세이브 파일에 `sessionState` 동봉 저장.
2. **TRPG (테모아 / 코코포리아 / 디스코드 봇 / 1인·다인 AI GM)**:
   - 채팅 입력마다 `POST /context` (`roleMode="trpg_gm"` 또는 `"trpg_copilot"`) → 판정 필요 시 `requiresRoll` 버튼/채팅 팔레트 표시 → 유저가 주사위 굴린 뒤 `diceRoll`을 실어 재호출 → `POST /guard`로 GM 메타 용어/진상 누출 차단 후 출력 → `POST /patch`로 `doomClock`·`worldFlags`·`npcStates` 갱신.
3. **머더미스터리 (온라인 머미 플랫폼 / 솔로 추리 / AI 용의자 보충)**:
   - 각 플레이어 클라이언트마다 자신의 `viewer="character:<id>"`로만 `GET /view` 조회 → 단서 조사 시 `clueTransfers`로 개인 지급, 공개 버튼 클릭 시 `public: true` 패치 → 1:1 밀담 방은 `secretTalkAppend`로 참여자 2인에게만 노출 → AI 용의자 대화는 `roleMode="mm_suspect"`, `viewer="character:<suspectId>"`로 시점 격리 호출 → `phaseTransition="vote_and_ending"` 후 진상·결말북 잠금 해제.
