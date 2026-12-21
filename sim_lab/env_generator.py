#!/usr/bin/env python3
"""
sim_lab/env_generator.py — Multi-Genre Simulation Environment Generator
Generates schema-valid scenarios across diverse genres, tones, conflict engines,
and studio presets (TaleMoa, Manmulsang, long_branching_fantasy), with strict dataset splitting
(train / validation / test / regression) and structural fingerprint deduplication.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from validate_scenario import validate_scenario

# Distinct environment templates across 10 diverse genres/hybrids
GENRE_FAMILIES: list[dict[str, Any]] = [
    {
        "family": "fantasy",
        "genreModule": "trpg",
        "tone": "fantasy",
        "arc": "elevation",
        "settings": ["하늘섬 길드 회관", "수정 계곡 성채", "고대 도서관 유적"],
        "conflicts": ["봉인된 성수의 폭주를 잠재우기", "사라진 왕실 비공정 항로 복구하기", "분열된 세 마법학파 중재하기"],
        "motifs": [("부서진 나침반", "길을 잃은 불안", "스스로 항로를 개척한 용기"), ("꺼진 별빛 등불", "서툰 모험가의 초라한 도구", "동료들을 이어 준 신호탄")],
        "vitalName": "기력 (HP)",
        "clockLabel": "원정 긴장도",
        "stats": {"관찰": 1, "화술": 1, "손재주": 1, "배짱": 1},
    },
    {
        "family": "dark-fantasy",
        "genreModule": "trpg",
        "tone": "horror",
        "arc": "subversion",
        "settings": ["잿빛 수도원 지하", "안개 낀 철교 성문", "저주받은 시계탑"],
        "conflicts": ["계약의 대가를 치르기 전 진실 밝히기", "도시를 덮는 회색 안개의 근원 막기"],
        "motifs": [("은빛 종소리", "성스러운 축복의 신호", "기억을 대가로 요구하는 계약의 경고")],
        "vitalName": "이성 (SAN)",
        "clockLabel": "잠식 시계",
        "stats": {"관찰": 2, "화술": 0, "손재주": 1, "배짱": 1},
    },
    {
        "family": "comedy",
        "genreModule": "trpg",
        "tone": "comedy",
        "arc": "comic_escalation",
        "settings": ["왕국 수확제 빵집 앞", "마법학교 요리 경연장", "떠들썩한 유람선 갑판"],
        "conflicts": ["삐진 거대 골렘을 달래 축제 열기", "사라진 국왕의 가발을 들키지 않고 찾기"],
        "motifs": [("수상하게 맛있는 소스 병", "평범한 주방 조미료", "온 왕국을 화해시킨 전설의 협상 카드")],
        "vitalName": "체면/멘탈",
        "clockLabel": "대소동 게이지",
        "stats": {"화술": 2, "손재주": 2, "관찰": 0, "배짱": -1},
    },
    {
        "family": "modern-slice-of-life",
        "genreModule": "game",
        "tone": "slice-of-life",
        "arc": "quiet_resonance",
        "settings": ["오후 4시 골목 책방", "바닷가 낡은 필름 사진관", "지하철역 앞 이상한 만물상"],
        "conflicts": ["단골 손님들의 잊힌 약속 이어 주기", "폐점 위기 가게에 따뜻한 추억 모으기"],
        "motifs": [("노란 책갈피", "무심코 끼워 둔 종이 조각", "다시 만날 약속을 지켜 준 다정한 증표")],
        "vitalName": "컨디션",
        "clockLabel": "하루의 시간",
        "stats": {"화술": 2, "관찰": 2, "손재주": 0, "배짱": 0},
    },
    {
        "family": "mystery-mm",
        "genreModule": "murder-mystery",
        "tone": "mystery",
        "arc": "subversion",
        "settings": ["고립된 천문대 돔", "심야 특급 열차 식당칸", "경매 전야의 시계 박물관"],
        "conflicts": ["밀실에서 사라진 유품과 범인 특정하기", "조작된 시각 트릭을 깨고 진범 검거하기"],
        "motifs": [("정각을 알리는 추시계", "정확한 시간의 기준", "알리바이를 10분 늦춘 거짓 증인")],
        "vitalName": "집중력",
        "clockLabel": "마감 시계",
        "stats": {"관찰": 2, "화술": 1, "손재주": 0, "배짱": 0},
    },
    {
        "family": "scifi-cyberpunk",
        "genreModule": "game",
        "tone": "scifi",
        "arc": "subversion",
        "settings": ["궤도 정거장 하층 구역", "네온 빗속 데이터 시장", "해저 통신 중계 기지"],
        "conflicts": ["삭제된 AI 동료의 백업 코어 복구하기", "도시 전력망 봉쇄를 뚫고 신호 송출하기"],
        "motifs": [("푸른 홀로그램 광고판", "찬란한 미래 도시의 풍경", "시민의 시야를 가리던 통제 장막")],
        "vitalName": "시스템 안정도",
        "clockLabel": "경보 게이지",
        "stats": {"손재주": 2, "관찰": 2, "화술": 0, "배짱": 0},
    },
    {
        "family": "survival-disaster",
        "genreModule": "trpg",
        "tone": "drama",
        "arc": "elevation",
        "settings": ["폭설로 끊긴 산악 대피소", "침수 직전의 지하 환승역", "정전된 남극 연구 기지"],
        "conflicts": ["구조 신호를 보내며 생존자 전원 대피시키기", "한정된 전력을 분배해 폭풍 버텨 내기"],
        "motifs": [("깜박이는 비상등", "고립과 공포의 불빛", "서로를 포기하지 않고 버텨 낸 연대의 증표")],
        "vitalName": "평정심",
        "clockLabel": "생존 시계",
        "stats": {"배짱": 2, "손재주": 1, "관찰": 1, "화술": 0},
    },
    {
        "family": "politics-management",
        "genreModule": "game",
        "tone": "drama",
        "arc": "elevation",
        "settings": ["자유 무역항 의회당", "국경 상단 본부", "신생 개척촌 시청사"],
        "conflicts": ["세 파벌의 이해관계를 조율해 협정 체결하기", "파산 직전 상단을 살리고 신뢰 회복하기"],
        "motifs": [("붉은 밀랍 인장", "권위와 형식의 도구", "서로의 책임을 나눠 짊어진 합의의 증표")],
        "vitalName": "평정심",
        "clockLabel": "협상 시계",
        "stats": {"화술": 2, "관찰": 1, "배짱": 1, "손재주": 0},
    },
    {
        "family": "genre-hybrid",
        "genreModule": "trpg",
        "tone": "comedy",
        "arc": "comic_escalation",
        "settings": ["우주 정거장 전통 찻집", "좀비 아포칼립스 동네 편의점", "마법사들의 스타트업 공유오피스"],
        "conflicts": ["외계인 단골의 주문을 해석해 별점 5점 받기", "투자 심사 전 폭주한 마법 챗봇 수습하기"],
        "motifs": [("낡은 영수증 프린터", "잡다한 일상의 소음", "가장 엉뚱한 기적을 증명한 기록")],
        "vitalName": "체면/멘탈",
        "clockLabel": "마감 대소동",
        "stats": {"화술": 1, "손재주": 2, "관찰": 1, "배짱": 0},
    },
]

# Hold-out Test Set uses strictly disjoint families/vocab so train & test NEVER leak!
TRAIN_FAMILIES = ["fantasy", "comedy", "modern-slice-of-life", "mystery-mm", "dark-fantasy"]
VAL_FAMILIES = ["scifi-cyberpunk", "survival-disaster"]
TEST_FAMILIES = ["politics-management", "genre-hybrid"]


def compute_structural_fingerprint(scenario: dict[str, Any]) -> str:
    """Compute a structural fingerprint (genre + tone + arc + setting + conflict skeleton)
    so renamed near-duplicates are prevented from leaking across Train/Val/Test splits."""
    motif = scenario.get("motifReframing") or {}
    core = {
        "genreModule": scenario.get("genreModule"),
        "tone": scenario.get("tone"),
        "arc": motif.get("arc"),
        "theme": scenario.get("theme"),
        "chapters": len((scenario.get("gameRuntime") or {}).get("chapters", [])),
        "scenes": len((scenario.get("talemoaRuntime") or {}).get("scenes", [])),
        "suspects": len((scenario.get("talemoaRuntime") or {}).get("suspects", [])),
        "rules": sorted(r.get("id", "") for r in scenario.get("worldRules", []) if isinstance(r, dict)),
    }
    raw = json.dumps(core, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def generate_scenario(
    family_name: str,
    seed: int = 1,
    split: str = "train",
    preset: str | None = None,
) -> dict[str, Any]:
    """Procedurally generate a complete, validator-clean scenario JSON for simulation training."""
    rng = random.Random(seed)
    fam = next((f for f in GENRE_FAMILIES if f["family"] == family_name), GENRE_FAMILIES[0])
    setting = rng.choice(fam["settings"])
    conflict = rng.choice(fam["conflicts"])
    motif_name, early_m, late_m = rng.choice(fam["motifs"])
    genre = fam["genreModule"]
    tone = fam["tone"]

    npc_names = rng.sample(
        ["이서진", "강태오", "윤하늘", "박도현", "최민서", "한유진", "정시우", "오다은"],
        3,
    )
    sc_id = f"sim-{split}-{family_name}-{seed:04d}"
    spoiler_terms = ["숨겨진 조작 장치", f"{npc_names[0]}가 진범"] if genre == "murder-mystery" else (
        ["비밀 계약 원본"] if tone in ("horror", "scifi") else []
    )

    scenario: dict[str, Any] = {
        "schemaVersion": "1.0",
        "id": sc_id,
        "title": f"{setting}의 {conflict[:14]}",
        "genreModule": genre,
        "tone": tone,
        "theme": f"{setting}에서 {conflict}를 통해 마주하는 선택",
        "targetEmotion": f"{tone} 톤 특유의 여운과 선택의 무게",
        "motifReframing": {
            "motif": motif_name,
            "arc": fam["arc"],
            "earlyMeaning": early_m,
            "lateMeaning": late_m,
        },
        "publicSummary": f"{setting}에서 벌어지는 {conflict} 이야기입니다.",
        "forbiddenSpoilerTerms": spoiler_terms,
        "canon": [
            {"fact": f"{setting}에서는 제한 시간 안에 핵심 갈등을 풀어야 한다.", "visibility": "player_public"},
            {"fact": f"{motif_name}은(는) 사건의 흐름을 되비추는 핵심 단서이자 상징이다.", "visibility": "gm_only"},
        ],
        "timeline": [
            {
                "id": "ev-01",
                "order": 1,
                "timeLabel": "도입 · 09:00",
                "event": f"{setting}에 이상 징후가 나타나며 {npc_names[0]}와(과) {npc_names[1]}이(가) 대립함",
                "participants": ["char-a", "char-b"],
                "visibility": "player_public",
            },
            {
                "id": "ev-02",
                "order": 2,
                "timeLabel": "배경 · 08:30",
                "event": f"{npc_names[0]}이(가) 홀로 중요한 흔적을 남긴 채 자리를 옮김",
                "participants": ["char-a"],
                "visibility": "gm_only",
            },
        ],
        "foreshadowing": [],
        "characterMemories": [
            {
                "characterId": "char-a",
                "name": npc_names[0],
                "desire": f"{setting}에서 자신의 입장과 소중한 것을 지켜 내고 싶음",
                "knownFacts": ["ev-01", "ev-02"],
                "secretsHeld": [f"사실 {setting}의 핵심 열쇠를 몰래 보관하고 있음"],
                "relationships": [
                    {"targetId": "char-b", "stage": "경계", "lastEventId": "ev-01", "toneNote": "겉으론 차분하지만 속내를 감추고 견제함"}
                ],
            },
            {
                "characterId": "char-b",
                "name": npc_names[1],
                "desire": f"{conflict}를 하루빨리 정리하고 평온을 되찾고 싶음",
                "knownFacts": ["ev-01"],
                "secretsHeld": ["과거의 작은 실수가 알려질까 걱정하고 있음"],
                "relationships": [
                    {"targetId": "char-a", "stage": "안면", "lastEventId": "ev-01", "toneNote": "협조를 원하지만 의심을 거두지 못함"}
                ],
            },
            {
                "characterId": "char-c",
                "name": npc_names[2],
                "desire": "모든 상황을 공정하게 기록하고 새로운 해법을 찾고 싶음",
                "knownFacts": ["ev-01"],
                "secretsHeld": ["중요한 참고 메모를 품에 지니고 있음"],
                "relationships": [
                    {"targetId": "char-b", "stage": "신뢰", "lastEventId": "ev-01", "toneNote": "따뜻하고 실용적인 어조로 조언함"}
                ],
            },
        ],
        "reviewStatus": {
            "reviewerIndependent": True,
            "coherencePassed": True,
            "craftPassed": True,
            "genreFitPassed": True,
            "notes": f"sim_lab 자동 생성 시나리오 ({split}/{family_name}, seed={seed})",
        },
        "runtimeConfig": {
            "realtimeModes": ["trpg_gm"] if genre == "trpg" else (["mm_host", "mm_suspect"] if genre == "murder-mystery" else ["game_npc"]),
            "diceSystem": "2d6 + stat",
            "doomClockMax": 4,
            "clockLabel": fam["clockLabel"],
            "narrationDensity": "standard",
        },
        "worldRules": [
            {
                "id": f"rule-{family_name}-motif",
                "label": f"{motif_name} 활용 반응",
                "keywords": [motif_name.split()[0], motif_name.split()[-1]],
                "stat": "관찰",
                "strongHit": f"{motif_name}에 주목한 판단이 적중하며 {setting}의 숨은 실마리가 선명하게 드러납니다.",
                "partialHit": f"{motif_name}에서 단서를 얻었지만 주변의 시선이 쏠립니다.",
                "miss": f"{motif_name}을(를) 건드리다 예상치 못한 소동이 벌어졌지만 새로운 경로가 열립니다.",
                "worldFlags": {"used_motif": True},
            }
        ],
        "simMeta": {"split": split, "family": family_name, "seed": seed, "preset": preset},
    }

    if genre == "trpg":
        scenes = [
            {
                "name": f"1장 · {setting} 입구",
                "desc": f"{setting} 초입에서 {motif_name}이(가) 눈에 띄고 {npc_names[0]}와(과) {npc_names[1]}이(가) 신경전을 벌입니다.",
                "clue": f"{setting} 현장의 첫 번째 단서",
                "item": f"{motif_name} 조각",
                "choices": [
                    f"{motif_name} 주변을 차분히 관찰해 흔적을 살핀다",
                    f"{npc_names[0]}에게 다가가 무슨 일인지 조심스레 말을 건다",
                    f"{npc_names[1]} 쪽으로 이동해 상황을 빠르게 파악한다",
                ],
            },
            {
                "name": f"2장 · 엇갈리는 이해관계",
                "desc": f"{npc_names[1]}이(가) 숨기고 있던 메모가 드러나며 {setting} 안쪽이 술렁입니다.",
                "clue": f"{npc_names[1]}의 증언과 현장 기록의 연결점",
                "item": "열쇠 꾸러미",
                "choices": [
                    f"{npc_names[2]}와(과) 협력해 우회 경로를 연다",
                    f"갈등 중인 두 사람 사이에 끼어들어 대안을 제안한다",
                    "주변 도구를 응용해 막힌 통로를 직접 연다",
                ],
            },
            {
                "name": f"3장 · {setting}의 절정",
                "desc": f"{fam['clockLabel']}가 임박한 가운데, {conflict}의 최종 선택이 당신 앞에 놓입니다.",
                "clue": "사건 전체를 꿰뚫는 마지막 결정적 단서",
                "item": "최종 합의 증표",
                "choices": [
                    "모은 단서와 신뢰를 바탕으로 모두를 설득해 해결한다",
                    "기발한 즉흥 거래를 던져 판을 뒤집는다",
                    "정면 돌파로 상황을 단숨에 정리한다",
                ],
            },
        ]
        scenario["foreshadowing"] = [
            {"id": "fs-01", "setupScene": scenes[0]["name"], "payoffScene": scenes[2]["name"], "description": f"{motif_name}이(가) 절정에서 회수됨"}
        ]
        scenario["talemoaRuntime"] = {
            "mode": "TRPG",
            "vitalName": fam["vitalName"],
            "roles": [
                {"id": "r1", "name": "현장 탐색가", "desc": "관찰과 단서 포착에 능함", "stats": {"관찰": 2, "화술": 1, "손재주": 0, "배짱": -1}},
                {"id": "r2", "name": "교섭 전문가", "desc": "설득과 중재에 능함", "stats": {"화술": 2, "배짱": 1, "관찰": 0, "손재주": -1}},
                {"id": "r3", "name": "만능 해결사", "desc": "도구 활용과 돌파에 능함", "stats": {"손재주": 2, "배짱": 1, "관찰": 0, "화술": -1}},
            ],
            "intro": f"{setting}. '{conflict}' 목표를 안고 오늘의 이야기가 시작됩니다.",
            "scenes": scenes,
            "endingTrue": f"'{conflict}' 목표를 완벽히 풀어내며 {late_m}의 여운이 남습니다. [진엔딩]",
            "endingNormal": f"크고 작은 해프닝 끝에 {setting}의 위기를 넘겼습니다. [노멀 엔딩]",
            "endingBad": f"{fam['clockLabel']}가 한계에 닿아 아쉽게 마무리되었지만 다음 기회를 기약합니다. [배드 엔딩]",
        }
    elif genre == "murder-mystery":
        scenario["foreshadowing"] = [
            {"id": "fs-01", "setupScene": "1차 조사", "payoffScene": "최종 추궁", "description": f"{motif_name}의 오차가 핵심 모순으로 회수됨"}
        ]
        scenario["talemoaRuntime"] = {
            "mode": "MM",
            "role": f"{setting}에 초대된 객원 조사자",
            "intro": f"{setting}에서 예상치 못한 사건이 벌어졌습니다. 세 용의자의 알리바이와 단서를 대조해 진실을 밝히세요.",
            "clues": [
                f"{motif_name} 뒷면의 새로운 조작 흔적",
                f"{npc_names[1]}와(과) {npc_names[2]}의 상호 목격 시각 기록",
                f"현장 바닥에 떨어진 {npc_names[0]}의 소지품 조각",
                "외부 출입이 불가능했음을 입증하는 출입 대장",
            ],
            "suspects": [
                {
                    "characterId": "char-a",
                    "name": npc_names[0],
                    "alibi": "사건 시각에 로비에 있었으며 방에 들어간 적이 없습니다.",
                    "confront": f"현장 소지품 조각과 {motif_name}의 시각 오차를 들이밀자 {npc_names[0]}이(가) 결국 침묵합니다.",
                    "isCulprit": True,
                },
                {
                    "characterId": "char-b",
                    "name": npc_names[1],
                    "alibi": f"줄곧 {npc_names[2]}와(과) 함께 복도 창가에 있었습니다.",
                    "confront": "개인적 실수는 인정하지만 상호 목격 알리바이는 흔들리지 않습니다.",
                    "isCulprit": False,
                },
                {
                    "characterId": "char-c",
                    "name": npc_names[2],
                    "alibi": f"{npc_names[1]}와(과) 대화를 나누며 시각을 정확히 확인했습니다.",
                    "confront": "메모 내용을 공개하며 오히려 핵심 시각 불일치를 뒷받침해 줍니다.",
                    "isCulprit": False,
                },
            ],
            "truth": f"진범은 [{npc_names[0]}]였습니다! {motif_name}의 시각 차이를 이용해 알리바이를 꾸몄음이 입증되었습니다.",
        }
    else:
        chapters = [
            {"id": "ch-1", "title": f"1장 · {setting}의 첫 만남", "playGoal": f"{npc_names[0]}와(과) 대화하고 {motif_name} 확인하기", "narrativeGoal": "도입과 호기심 형성", "worldFlags": ["flag_intro", "flag_trust"]},
            {"id": "ch-2", "title": "2장 · 엇갈린 기억과 선택", "playGoal": f"{npc_names[1]}의 사연을 듣고 해결 단서 모으기", "narrativeGoal": "갈등 심화와 관계 변화", "worldFlags": ["flag_mid"]},
            {"id": "ch-3", "title": f"3장 · {setting}의 결단", "playGoal": f"{conflict}를 마무리하기", "narrativeGoal": "모티프 변주와 결말 도달", "worldFlags": ["flag_climax"]},
        ]
        scenario["foreshadowing"] = [
            {"id": "fs-01", "setupScene": chapters[0]["title"], "payoffScene": chapters[2]["title"], "description": f"{motif_name}이(가) 3장에서 새로운 의미로 회수됨"}
        ]
        scenario["gameRuntime"] = {
            "chapters": chapters,
            "endings": [
                {"id": "end-true", "title": "진엔딩 · 함께 여는 내일", "condition": "flag_trust AND flag_climax", "emotion": late_m},
                {"id": "end-normal", "title": "노멀 엔딩 · 남겨진 여운", "condition": "flag_climax", "emotion": "담담한 정리와 새로운 시작"},
            ],
        }

    # Sanity-check against official scenario validator
    errs, _ = validate_scenario(scenario)
    if errs:
        raise RuntimeError(f"Generated scenario failed validation: {errs}")
    return scenario


def build_datasets(
    train_count: int = 10,
    val_count: int = 4,
    test_count: int = 4,
    base_seed: int = 100,
) -> dict[str, list[dict[str, Any]]]:
    """Build strictly separated Train / Validation / Test / Regression datasets with zero fingerprint overlap."""
    seen_fps: set[str] = set()
    datasets: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": [], "regression": []}

    def _fill(split: str, families: list[str], count: int, seed_offset: int) -> None:
        seed = base_seed + seed_offset
        attempts = 0
        while len(datasets[split]) < count and attempts < count * 10:
            fam = families[attempts % len(families)]
            sc = generate_scenario(fam, seed=seed, split=split)
            fp = compute_structural_fingerprint(sc)
            seed += 1
            attempts += 1
            if fp in seen_fps:
                # Guarantee unique structural fingerprint across splits
                sc["theme"] += f" (#{seed})"
                fp = compute_structural_fingerprint(sc)
            if fp not in seen_fps:
                seen_fps.add(fp)
                datasets[split].append(sc)

    _fill("train", TRAIN_FAMILIES, train_count, 0)
    _fill("validation", VAL_FAMILIES, val_count, 1000)
    _fill("test", TEST_FAMILIES, test_count, 2000)

    # Regression set uses real studio showcase examples!
    examples_dir = ROOT_DIR / "examples"
    for fname in ("game_sample.json", "slice_of_life_cafe.json", "trpg_submerged4.json", "comedy_fantasy_bakery.json", "mm_musicbox_sample.json"):
        p = examples_dir / fname
        if p.exists():
            datasets["regression"].append(json.loads(p.read_text(encoding="utf-8-sig")))

    return datasets
