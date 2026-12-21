# 공통 시나리오 JSON/Markdown 스키마 (`qwapqwap-scenario` v1.0 · Runtime v3.0 호환)

`scripts/validate_scenario.py`가 검증하고 `scripts/runtime_engine.py`가 실시간으로 로드해 구동하는 표준 JSON 구조입니다.
하위 `talemoaRuntime` 필드는 **테모아(TaleMoa) v1.0 `window.TALEMOA_STORIES`**와 1:1 호환되며, `runtimeConfig`는 실시간 연동 모드(`Live Runtime`)를 위한 선택적 설정 블록입니다.

```json
{
  "schemaVersion": "1.0",
  "id": "sc-example-01",
  "title": "시나리오 제목",
  "genreModule": "game | trpg | murder-mystery",
  "tone": "horror | fantasy | comedy | mystery | slice-of-life | scifi | drama",
  "theme": "한 줄 주제",
  "targetEmotion": "플레이 후 남길 핵심 감정",
  "motifReframing": {
    "motif": "핵심 상징/풍경/사물",
    "arc": "subversion | elevation | comic_escalation | quiet_resonance",
    "earlyMeaning": "초반에 주는 인상",
    "lateMeaning": "후반/엔딩에서 변주되는 의미 (TRPG는 열린 변주 가이드)"
  },
  "publicSummary": "플레이어에게 공개되는 스포일러 없는 요약",
  "forbiddenSpoilerTerms": ["진범 실명+자백", "핵심 트릭 단어"],
  "canon": [
    "확정 설정 1 (문자열은 실시간 런타임에서 기본 gm_only로 안전 격리)",
    { "fact": "플레이어 공개 세계관 규칙", "visibility": "player_public" }
  ],
  "timeline": [
    {
      "id": "ev-01",
      "order": 1,
      "timeLabel": "Day 1 · 20:50",
      "event": "사건 내용",
      "participants": ["char-a"],
      "visibility": "gm_only"
    }
  ],
  "foreshadowing": [
    {
      "id": "fs-01",
      "setupScene": "1장",
      "payoffScene": "4장",
      "description": "설치 및 회수 설명"
    }
  ],
  "characterMemories": [
    {
      "characterId": "char-a",
      "name": "인물명",
      "desire": "핵심 욕망",
      "knownFacts": ["ev-01"],
      "secretsHeld": ["비밀 내용"],
      "relationships": [
        {
          "targetId": "char-b",
          "stage": "신뢰",
          "lastEventId": "ev-01",
          "toneNote": "편하게 반말 사용"
        }
      ]
    }
  ],
  "reviewStatus": {
    "reviewerIndependent": true,
    "coherencePassed": true,
    "craftPassed": true,
    "genreFitPassed": true,
    "notes": "3축 독립 검수 요약"
  },
  "gameRuntime": {
    "chapters": [
      { "id": "ch-1", "title": "1장", "playGoal": "플레이 목표", "narrativeGoal": "서사 목표", "worldFlags": ["flag_1"] }
    ],
    "endings": [
      { "id": "end-true", "title": "진엔딩", "condition": "flag_1 AND flag_2", "emotion": "엔딩 여운" }
    ]
  },
  "talemoaRuntime": {
    "mode": "TRPG | MM"
  },
  "runtimeConfig": {
    "realtimeModes": ["game_npc", "trpg_gm", "trpg_copilot", "mm_host", "mm_suspect"],
    "diceSystem": "2d6 + stat",
    "doomClockMax": 4,
    "narrationDensity": "compact | standard | novel",
    "gmOnlyTables": {},
    "phases": ["prep", "investigate_1", "secret_talk", "investigate_2", "discuss", "vote_and_ending"],
    "extraForbiddenTerms": []
  },
  "worldRules": [
    {
      "id": "rule-sound",
      "label": "소음 간섭 반응",
      "keywords": ["확성기", "라디오", "경적", "사이렌", "트로트"],
      "stat": "손재주",
      "strongHit": "자유 행동 대성공 시 세계의 인과 반응 서술",
      "partialHit": "부분 성공 서술",
      "miss": "실패 전진 서술",
      "worldFlags": { "sound_triggered": true }
    }
  ],
  "standaloneContent": {
    "game": {
      "chapterNarration": { "ch-1": "LLM 없이 직접 출력할 챕터 서술" },
      "npcDialogues": { "char-hamin": { "ch-1": "1장 대사", "ch-2": "기억을 이어받는 2장 대사" } }
    },
    "trpg": {
      "npcDialogues": { "npc-seoyeon": { "초면": "초면 대사", "안면": "안면 대사" } },
      "sceneOutcomes": { "0": { "0": { "strong_hit": "대성공 서술", "partial_hit": "부분 성공 서술", "miss": "실패 전진 서술" } } }
    }
  }
}
```

> **하위 호환성**: `reviewStatus.genreFitPassed`, `runtimeConfig`, `standaloneContent`는 모두 선택 필드이므로, 기존 v1.0 예제 JSON도 수정 없이 그대로 검증·Zero-LLM 단독 실행·실시간 연동이 가능합니다.
