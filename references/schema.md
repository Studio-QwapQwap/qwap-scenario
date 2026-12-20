# 공통 시나리오 JSON/Markdown 스키마 (`qwapqwap-scenario` v1.0)

`scripts/validate_scenario.py`가 검증하는 표준 JSON 구조입니다.
하위 `talemoaRuntime` 필드는 **테모아(TaleMoa) v1.0 `window.TALEMOA_STORIES`**와 1:1 호환됩니다.

```json
{
  "schemaVersion": "1.0",
  "id": "sc-example-01",
  "title": "시나리오 제목",
  "genreModule": "game | trpg | murder-mystery",
  "theme": "한 줄 주제",
  "targetEmotion": "플레이 후 남길 핵심 감정",
  "motifReframing": {
    "motif": "핵심 상징/풍경/사물",
    "earlyMeaning": "초반에 주는 인상 (예: 경이·안도)",
    "lateMeaning": "후반/엔딩에서 변주되는 의미 (예: 불안·진실)"
  },
  "publicSummary": "플레이어에게 공개되는 스포일러 없는 요약",
  "forbiddenSpoilerTerms": ["진범 실명+자백", "핵심 트릭 단어"],
  "canon": ["확정 설정 1", "확정 설정 2"],
  "timeline": [
    { "id": "ev-01", "order": 1, "timeLabel": "Day 1 · 20:50", "event": "사건 내용", "participants": ["char-a"], "visibility": "gm_only" }
  ],
  "foreshadowing": [
    { "id": "fs-01", "setupScene": "1장", "payoffScene": "4장", "description": "설치 및 회수 설명" }
  ],
  "characterMemories": [
    {
      "characterId": "char-a",
      "name": "인물명",
      "desire": "핵심 욕망",
      "knownFacts": ["ev-01"],
      "secretsHeld": ["비밀 내용"],
      "relationships": [
        { "targetId": "char-b", "stage": "신뢰", "lastEventId": "ev-01", "toneNote": "편하게 반말 사용" }
      ]
    }
  ],
  "reviewStatus": {
    "reviewerIndependent": true,
    "coherencePassed": true,
    "craftPassed": true,
    "notes": "독립 검수 요약"
  },
  "talemoaRuntime": {
    "mode": "TRPG | MM"
  }
}
```
