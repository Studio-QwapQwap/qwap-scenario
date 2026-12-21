#!/usr/bin/env python3
"""
sim_lab/blind_eval/blind_scenarios.py — 5 Completely Independent Unseen Scenarios
Zero shared templates or vocabulary with `sim_lab/env_generator.py`.
Used strictly for blind empirical generalization evaluation (NEVER for training!).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from validate_scenario import validate_scenario


def build_blind_scenarios() -> dict[str, dict[str, Any]]:
    scenarios: dict[str, dict[str, Any]] = {
        # 1. 조선시대 역참 암행 미스터리
        "joseon_inn": {
            "schemaVersion": "1.0",
            "id": "blind-joseon-01",
            "title": "안개 낀 청풍 역참의 사라진 마패",
            "genreModule": "murder-mystery",
            "tone": "mystery",
            "theme": "권위의 증표보다 백성의 진심이 진실을 가릴 때",
            "targetEmotion": "사극 추리 특유의 묵직한 긴장감과 통쾌한 반전",
            "motifReframing": {
                "motif": "역참 마당에 매달린 청사초롱 불빛",
                "arc": "subversion",
                "earlyMeaning": "밤길 나그네를 반기는 따뜻한 휴식처의 등불",
                "lateMeaning": "은밀한 밀서 거래의 시각을 알리던 신호등",
            },
            "publicSummary": "폭설이 내린 조선시대 청풍 역참에서 암행어사의 마패가 감쪽같이 사라졌습니다. 역참에 머문 세 사람 중 누가 마패를 훔쳤는지 밝혀야 합니다.",
            "forbiddenSpoilerTerms": ["주막 주인 덕칠이 마패를 숨김"],
            "canon": [
                {"fact": "폭설로 고갯길이 막혀 새벽까지 누구도 역참을 떠날 수 없다.", "visibility": "player_public"},
                {"fact": "청사초롱 심지를 짧게 자르면 정확히 자정에 꺼지도록 조작할 수 있다.", "visibility": "gm_only"},
            ],
            "timeline": [
                {"id": "ev-j1", "order": 1, "timeLabel": "해시(22:00)", "event": "나그네들이 사랑방에 모여 저녁상을 나눔", "participants": ["char-deokchil", "char-seonbi", "char-boon"], "visibility": "player_public"},
                {"id": "ev-j2", "order": 2, "timeLabel": "자시(23:50)", "event": "주막 주인 덕칠이 사랑방 문틈으로 마패를 빼돌림", "participants": ["char-deokchil"], "visibility": "gm_only"},
            ],
            "foreshadowing": [{"id": "fs-j1", "setupScene": "사랑방 화로", "payoffScene": "최종 추궁", "description": "화로 옆 그을린 등잔 심지 조각이 자정 소등 트릭으로 회수됨"}],
            "characterMemories": [
                {"characterId": "char-deokchil", "name": "주막 주인 덕칠", "desire": "지방 아전에게 빚진 곡식을 갚고 역참을 지키고 싶음", "knownFacts": ["ev-j1", "ev-j2"], "secretsHeld": ["아전의 사주를 받아 마패를 쌀독 아래 숨김"], "relationships": [{"targetId": "char-seonbi", "stage": "경계", "lastEventId": "ev-j1", "toneNote": "선비의 예리한 시선을 피하며 공손한 척함"}]},
                {"characterId": "char-seonbi", "name": "한양 선비 정약", "desire": "과거 시험 답안이 젖지 않게 무사히 한양에 닿고 싶음", "knownFacts": ["ev-j1"], "secretsHeld": ["사실 지방 수령의 비리를 적은 상소문을 품고 있음"], "relationships": [{"targetId": "char-boon", "stage": "안면", "lastEventId": "ev-j1", "toneNote": "차분하고 예의 바르게 대화를 나눔"}]},
                {"characterId": "char-boon", "name": "보부상 분이", "desire": "귀한 비단 꾸러미를 무사히 장터에 넘기고 싶음", "knownFacts": ["ev-j1"], "secretsHeld": ["밤늦게 몰래 곶감을 꺼내 먹느라 마당을 지나감"], "relationships": [{"targetId": "char-deokchil", "stage": "안면", "lastEventId": "ev-j1", "toneNote": "능청스럽게 장사 이야기를 늘어놓음"}]},
            ],
            "reviewStatus": {"reviewerIndependent": True, "coherencePassed": True, "craftPassed": True, "genreFitPassed": True, "notes": "블라인드 사극 머미"},
            "talemoaRuntime": {
                "mode": "MM",
                "role": "암행어사 수행 서리",
                "intro": "눈보라가 몰아치는 청풍 역참. 자정에 청사초롱이 꺼졌다 다시 켜진 사이 마패가 사라졌습니다.",
                "clues": ["그을린 청사초롱 심지 조각", "쌀독 뚜껑에 묻은 젖은 눈 자국", "사랑방 문고리의 기름 흔적", "분이와 정약의 해시~자시 상호 목격"],
                "suspects": [
                    {"characterId": "char-deokchil", "name": "주막 주인 덕칠", "alibi": "자정 내내 부엌에서 국밥을 끓이고 있었소.", "confront": "쌀독의 눈 자국과 심지 조각을 들이밀자 덕칠이 무릎을 꿇습니다.", "isCulprit": True},
                    {"characterId": "char-seonbi", "name": "한양 선비 정약", "alibi": "사랑방 툇마루에서 분이 씨와 시를 읊고 있었소.", "confront": "상소문은 꺼내 보이지만 마패와는 무관함이 드러납니다.", "isCulprit": False},
                    {"characterId": "char-boon", "name": "보부상 분이", "alibi": "정약 나리와 툇마루에서 곶감을 나눠 먹고 있었소.", "confront": "곶감 서리는 민망해하지만 확실한 상호 알리바이가 성립합니다.", "isCulprit": False},
                ],
                "truth": "진범은 [주막 주인 덕칠]이었습니다! 청사초롱 심지를 조작해 자정에 불을 끄고 마패를 쌀독 아래 숨겼습니다.",
            },
        },
        # 2. 해저 3,000m 잠수함 산소 고갈 생존
        "deep_submarine": {
            "schemaVersion": "1.0",
            "id": "blind-sub-01",
            "title": "심해 3,000m · 노틸러스 7호의 마지막 산소",
            "genreModule": "trpg",
            "tone": "scifi",
            "theme": "극한 압력 속에서 시스템보다 동료를 믿는 결단",
            "targetEmotion": "숨 막히는 심해 생존 끝에 수면으로 부상할 때의 해방감",
            "motifReframing": {
                "motif": "선체 밖에서 들려오는 쇠 파이프 수축음",
                "arc": "elevation",
                "earlyMeaning": "압괴 직전의 공포를 알리는 금속 비명",
                "lateMeaning": "모두가 끝까지 버텨 낸 생존의 박동",
            },
            "publicSummary": "해저 3,000m에서 추진기가 멈춘 탐사 잠수함 노틸러스 7호. 산소 잔량 40% 안에 밸러스트 탱크를 수동 개방해 부상해야 하는 SF 생존 TRPG입니다.",
            "forbiddenSpoilerTerms": ["AI 코어가 일부러 밸브를 잠금"],
            "canon": [
                {"fact": "산소 탱크가 바닥나기 전에 3번 격실 밸러스트 밸브를 열어야 부상한다.", "visibility": "player_public"},
                {"fact": "선내 보조 전력은 통신과 산소 순환 중 한쪽에만 몰아줄 수 있다.", "visibility": "gm_only"},
            ],
            "timeline": [{"id": "ev-s1", "order": 1, "timeLabel": "T+00:10", "event": "심해 해류 충격으로 주 추진기가 정지하고 비상등이 켜짐", "participants": ["npc-capt", "npc-eng"], "visibility": "player_public"}],
            "foreshadowing": [{"id": "fs-s1", "setupScene": "1장 · 침수 경보의 조타실", "payoffScene": "3장 · 수동 부상 밸브실", "description": "조타실의 구형 기계식 압력계가 전자 오류를 뚫는 열쇠로 회수됨"}],
            "characterMemories": [
                {"characterId": "npc-capt", "name": "함장 윤재", "desire": "승무원 전원을 살려 수면 위로 올라가고 싶음", "knownFacts": ["ev-s1"], "secretsHeld": ["이번 탐사가 원래 안전 점검을 생략하고 강행됐음을 숨김"], "relationships": [{"targetId": "npc-eng", "stage": "신뢰", "lastEventId": "ev-s1", "toneNote": "짧고 단호한 지시 속에 깊은 신뢰를 담음"}]},
                {"characterId": "npc-eng", "name": "기관사 소라", "desire": "수동 밸브를 열어 침수를 막고 장비를 살리고 싶음", "knownFacts": ["ev-s1"], "secretsHeld": ["3번 격실 배선이 이미 절반쯤 녹아 있음을 알고 있음"], "relationships": [{"targetId": "npc-capt", "stage": "신뢰", "lastEventId": "ev-s1", "toneNote": "긴장 속에서도 농담 한마디로 팀을 다독임"}]},
            ],
            "reviewStatus": {"reviewerIndependent": True, "coherencePassed": True, "craftPassed": True, "genreFitPassed": True, "notes": "블라인드 심해 SF"},
            "talemoaRuntime": {
                "mode": "TRPG",
                "vitalName": "시스템 안정도",
                "roles": [
                    {"id": "pilot", "name": "심해 조타수", "desc": "배짱과 기동에 강함", "stats": {"배짱": 2, "관찰": 1, "손재주": 0, "화술": -1}},
                    {"id": "tech", "name": "선체 정비사", "desc": "손재주와 배선 수리에 강함", "stats": {"손재주": 2, "관찰": 1, "배짱": 0, "화술": -1}},
                    {"id": "medic", "name": "심해 의무관", "desc": "화술과 팀 안정에 강함", "stats": {"화술": 2, "관찰": 1, "손재주": 0, "배짱": -1}},
                ],
                "intro": "삐— 삐—. 붉은 비상등이 깜박이는 노틸러스 7호. 수심 3,000m의 어둠이 선체 창밖을 짓누릅니다.",
                "scenes": [
                    {"name": "1장 · 침수 경보의 조타실", "desc": "계기판이 요란하게 깜박이고 함장 윤재와 기관사 소라가 전력 분배를 두고 맞섭니다.", "clue": "구형 아날로그 압력계만 정상 작동 중", "item": "절연 공구함", "choices": ["아날로그 계기판을 직접 점검한다", "함장과 기관사 사이를 중재해 전력안을 합의한다", "비상 전력선을 3번 격실로 직접 우회 연결한다"]},
                    {"name": "2장 · 물이 차오르는 중앙 통로", "desc": "격벽 틈으로 차가운 해수가 뿜어져 나오고 산소 경보가 울립니다.", "clue": "수동 잠금 레버가 열쇠 없이도 렌치로 열림", "item": "산소 캔", "choices": ["렌치로 격벽 밸브를 강제로 잠근다", "소라에게 배선 도면을 묻고 안전하게 우회한다", "동료에게 산소 캔을 건네며 함께 돌파한다"]},
                    {"name": "3장 · 수동 부상 밸브실", "desc": "마지막 밸러스트 탱크 레버가 얼어붙은 듯 굳어 있습니다.", "clue": "동시 개방 시 10초 내 급부상 가능", "item": "비상 부표", "choices": ["온 힘을 다해 수동 레버를 젖힌다", "전력을 일시 차단해 잠금을 푼 뒤 부드럽게 연다", "함장과 신호를 맞춰 동시에 밸브를 돌린다"]},
                ],
                "endingTrue": "거대한 기포와 함께 노틸러스 7호가 푸른 햇살 아래로 솟구쳤습니다! [진엔딩 · 심해의 생환]",
                "endingNormal": "선체는 만신창이가 됐지만 승무원 전원이 구조선에 무사히 인계되었습니다. [노멀 엔딩 · 아슬아슬한 부상]",
                "endingBad": "비상 탈출 포드로 간신히 빠져나왔지만 탐사 데이터는 심해에 남았습니다. [배드 엔딩 · 깊은 바다의 침묵]",
            },
        },
        # 3. 1심 법정 최종 변론 추리
        "courtroom_trial": {
            "schemaVersion": "1.0",
            "id": "blind-court-01",
            "title": "제4법정 · 마지막 증언의 무게",
            "genreModule": "game",
            "tone": "drama",
            "theme": "완벽해 보이는 증거 서류 뒤에 가려진 한 사람의 진실",
            "targetEmotion": "법정 공방 끝에 진실이 인정받을 때의 짜릿한 카타르시스",
            "motifReframing": {
                "motif": "증인석 마이크의 붉은 녹음 불빛",
                "arc": "subversion",
                "earlyMeaning": "피고인을 압박하는 냉정한 심판의 눈빛",
                "lateMeaning": "위증의 미세한 떨림을 놓치지 않고 기록한 진실의 증인",
            },
            "publicSummary": "억울한 횡령 누명을 쓴 신입 회계사를 변호하는 국선 변호인이, 3단계 법정 공방을 통해 위조된 결재 서류의 진실을 밝혀내는 법정 드라마 게임입니다.",
            "forbiddenSpoilerTerms": ["재무이사가 도장을 위조"],
            "canon": [{"fact": "최종 판결은 오후 5시 30분 선고 전 제출된 증거로만 결정된다.", "visibility": "player_public"}],
            "timeline": [{"id": "ev-c1", "order": 1, "timeLabel": "공판 10:00", "event": "검사가 결재 서류 사본을 핵심 증거로 제출함", "participants": ["char-protag", "char-pros", "char-wit"], "visibility": "player_public"}],
            "foreshadowing": [{"id": "fs-c1", "setupScene": "1장 · 서류 대조", "payoffScene": "3장 · 최종 변론", "description": "서류 모서리의 프린터 미세 줄무늬가 작성 시각 모순으로 회수됨"}],
            "characterMemories": [
                {"characterId": "char-protag", "name": "변호사 민재", "desire": "무고한 의뢰인의 명예를 지켜 내고 싶음", "knownFacts": ["ev-c1"], "secretsHeld": [], "relationships": [{"targetId": "char-pros", "stage": "경계", "lastEventId": "ev-c1", "toneNote": "날카롭지만 예의를 지켜 법리 공방을 이어감"}]},
                {"characterId": "char-pros", "name": "검사 혜린", "desire": "감정에 흔들리지 않고 객관적 증거로 진실을 가리고 싶음", "knownFacts": ["ev-c1"], "secretsHeld": ["서류 원본 날짜에 본인도 미세한 의문을 품고 있음"], "relationships": [{"targetId": "char-protag", "stage": "경계", "lastEventId": "ev-c1", "toneNote": "논리적 빈틈이 보이면 즉각 이의를 제기함"}]},
                {"characterId": "char-wit", "name": "증인 오 과장", "desire": "회사 내 입지를 지키며 무사히 증언을 마치고 싶음", "knownFacts": ["ev-c1"], "secretsHeld": ["상부의 압박으로 출근 기록을 사후 수정했음"], "relationships": [{"targetId": "char-protag", "stage": "경계", "lastEventId": "ev-c1", "toneNote": "시선을 피하며 준비된 답변만 반복하려 함"}]},
            ],
            "reviewStatus": {"reviewerIndependent": True, "coherencePassed": True, "craftPassed": True, "genreFitPassed": True, "notes": "블라인드 법정 드라마"},
            "gameRuntime": {
                "chapters": [
                    {"id": "ch-1", "title": "1장 · 서류 대조", "playGoal": "제출된 결재 서류의 미세 모순 확인하기", "narrativeGoal": "단서 포착", "worldFlags": ["found_print_mark"]},
                    {"id": "ch-2", "title": "2장 · 증인 반대심문", "playGoal": "오 과장의 출근 기록 모순 추궁하기", "narrativeGoal": "증언 균열", "worldFlags": ["broke_witness"]},
                    {"id": "ch-3", "title": "3장 · 최종 변론", "playGoal": "재판부와 검사 앞에서 진실 입증하기", "narrativeGoal": "무죄 선고", "worldFlags": ["final_plea"]},
                ],
                "endings": [
                    {"id": "end-true", "title": "진엔딩 · 전원 일치 무죄 선고", "condition": "found_print_mark AND broke_witness AND final_plea", "emotion": "묵직한 정의의 카타르시스"},
                    {"id": "end-normal", "title": "노멀 엔딩 · 재수사 결정", "condition": "final_plea", "emotion": "진실의 문이 열린 안도감"},
                ],
            },
        },
        # 4. 동네 고양이 탐정단 코미디
        "cat_detective": {
            "schemaVersion": "1.0",
            "id": "blind-cat-01",
            "title": "골목 고양이 탐정단 · 츄르 도난 사건",
            "genreModule": "trpg",
            "tone": "comedy",
            "theme": "사소한 간식 사건이 골목 이웃들을 하나로 묶는 유쾌한 소동",
            "targetEmotion": "귀엽고 배꼽 잡는 골목 추격전의 유쾌함",
            "motifReframing": {
                "motif": "편의점 앞 흔들리는 참치 캔 뚜껑",
                "arc": "comic_escalation",
                "earlyMeaning": "범인이 남긴 황당한 현장 흔적",
                "lateMeaning": "길고양이 가족 전체를 위한 깜짝 생일 파티 초대장",
            },
            "publicSummary": "동네 편의점 창고에서 최고급 참치 츄르 한 박스가 사라졌습니다! 말 통하는 골목 고양이들과 함께 엉뚱한 범인을 찾는 생활 코미디 TRPG입니다.",
            "forbiddenSpoilerTerms": [],
            "canon": [{"fact": "골목 대장 치즈냥이 '나비'는 참치 냄새를 100m 밖에서도 맡는다.", "visibility": "player_public"}],
            "timeline": [{"id": "ev-k1", "order": 1, "timeLabel": "오후 15:00", "event": "편의점 알바생 준호가 빈 츄르 박스를 보고 울상을 지음", "participants": ["npc-junho", "npc-nabi"], "visibility": "player_public"}],
            "foreshadowing": [{"id": "fs-k1", "setupScene": "1장 · 편의점 뒷골목", "payoffScene": "3장 · 놀이터 미끄럼틀 아래", "description": "바닥에 떨어진 노란 털 뭉치가 생일 파티 준비 흔적으로 회수됨"}],
            "characterMemories": [
                {"characterId": "npc-junho", "name": "알바생 준호", "desire": "점장님 퇴근 전에 사라진 츄르 박스를 찾고 싶음", "knownFacts": ["ev-k1"], "secretsHeld": ["사실 본인도 몰래 길고양이에게 츄르 2개를 줬음"], "relationships": [{"targetId": "npc-nabi", "stage": "신뢰", "lastEventId": "ev-k1", "toneNote": "고양이에게 정중하게 부탁하는 귀여운 어조"}]},
                {"characterId": "npc-nabi", "name": "치즈냥 나비", "desire": "골목의 질서와 간식 공정 분배를 지키고 싶음", "knownFacts": ["ev-k1"], "secretsHeld": ["아기 고양이들 생일 파티를 비밀로 준비 중임"], "relationships": [{"targetId": "npc-junho", "stage": "신뢰", "lastEventId": "ev-k1", "toneNote": "근엄하게 꼬리를 흔들며 수사를 지휘함"}]},
            ],
            "reviewStatus": {"reviewerIndependent": True, "coherencePassed": True, "craftPassed": True, "genreFitPassed": True, "notes": "블라인드 생활 코미디"},
            "talemoaRuntime": {
                "mode": "TRPG",
                "vitalName": "체면/멘탈",
                "roles": [
                    {"id": "cat_whisper", "name": "동네 집사", "desc": "화술과 간식 유인에 강함", "stats": {"화술": 2, "관찰": 1, "손재주": 0, "배짱": -1}},
                    {"id": "runner", "name": "골목 육상부", "desc": "배짱과 추격에 강함", "stats": {"배짱": 2, "손재주": 1, "관찰": 0, "화술": -1}},
                    {"id": "sleuth", "name": "추리 덕후", "desc": "관찰과 발자국 추적에 강함", "stats": {"관찰": 2, "손재주": 1, "화술": 0, "배짱": -1}},
                ],
                "intro": "오후 3시, 햇살 좋은 동네 편의점 앞! 준호가 텅 빈 츄르 박스를 들고 멘붕에 빠졌습니다.",
                "scenes": [
                    {"name": "1장 · 편의점 뒷골목", "desc": "작은 발자국과 노란 털이 담벼락 쪽으로 이어집니다.", "clue": "담벼락 아래 떨어진 참치 껍질", "item": "참치 캔", "choices": ["발자국을 따라 담벼락 너머를 살핀다", "치즈냥 나비에게 정중히 탐문한다", "준호에게 창고 CCTV를 확인하자고 한다"]},
                    {"name": "2장 · 세탁소 지붕 위 추격", "desc": "까만 턱시도 고양이가 츄르 봉지를 물고 지붕 위를 달립니다!", "clue": "놀이터 쪽으로 모이는 고양이 행렬", "item": "고양이 낚싯대", "choices": ["고양이 낚싯대를 흔들어 시선을 끈다", "지붕 아래서 간식을 흔들며 부드럽게 부른다", "재빠르게 골목을 가로질러 앞을 막아선다"]},
                    {"name": "3장 · 놀이터 미끄럼틀 아래", "desc": "미끄럼틀 아래에 동네 고양이 일곱 마리가 둥글게 모여 앉아 있습니다!", "clue": "아기 고양이의 첫돌 간식 파티였음", "item": "명예 집사 인증서", "choices": ["준호와 함께 즉석 생일 파티를 열어 준다", "나비와 협상해 남은 절반만 정중히 회수한다", "감동적인 장면을 사진으로 찍어 동네 모금을 연다"]},
                ],
                "endingTrue": "동네 주민들이 감동해 츄르를 한가득 기부하며 전설의 골목 파티가 열렸습니다! [진엔딩 · 골목 명예 집사]",
                "endingNormal": "절반은 회수하고 절반은 고양이들과 나누며 훈훈하게 마무리되었습니다. [노멀 엔딩 · 평화로운 골목]",
                "endingBad": "고양이들에게 둘러싸여 온몸에 털만 잔뜩 묻힌 채 웃음바다가 되었습니다! [코믹 엔딩 · 집사 간택]",
            },
        },
        # 5. 자유항 다자간 도시 개발 협상
        "harbor_council": {
            "schemaVersion": "1.0",
            "id": "blind-council-01",
            "title": "청해 자유항 · 마지막 개발 의회",
            "genreModule": "game",
            "tone": "drama",
            "theme": "개발 이익과 바다의 생태, 주민의 삶 사이에서 균형을 찾는 협상",
            "targetEmotion": "치열한 이해관계 조율 끝에 합의에 닿는 성숙한 울림",
            "motifReframing": {
                "motif": "의회당 중앙 테이블에 놓인 항구 모형도",
                "arc": "elevation",
                "earlyMeaning": "각 파벌이 서로 땅을 차지하려 다투는 분할의 판",
                "lateMeaning": "모두가 함께 살아갈 미래를 그려 넣은 공존의 청사진",
            },
            "publicSummary": "신항만 개발안을 두고 어민 대표와 개발사 이사가 대립하는 청해 자유항 의회. 중재관이 되어 상생 합의안을 이끌어 내는 협상 시뮬레이션 게임입니다.",
            "forbiddenSpoilerTerms": [],
            "canon": [{"fact": "합의안은 어민 대표와 개발사 양측의 서명이 모두 있어야 통과된다.", "visibility": "player_public"}],
            "timeline": [{"id": "ev-h1", "order": 1, "timeLabel": "회의 14:00", "event": "1차 공청회가 양측의 고성으로 정회됨", "participants": ["char-protag", "char-fisher", "char-dev"], "visibility": "player_public"}],
            "foreshadowing": [{"id": "fs-h1", "setupScene": "1장 · 정회된 회의장", "payoffScene": "3장 · 최종 표결", "description": "1장의 생태 관광 공동 지분 초안이 3장 극적 타결의 열쇠로 회수됨"}],
            "characterMemories": [
                {"characterId": "char-protag", "name": "수석 중재관", "desire": "누구도 일방적 피해를 보지 않는 지속 가능한 합의를 이루고 싶음", "knownFacts": ["ev-h1"], "secretsHeld": [], "relationships": [{"targetId": "char-fisher", "stage": "안면", "lastEventId": "ev-h1", "toneNote": "현장의 목소리를 경청하는 차분한 어조"}]},
                {"characterId": "char-fisher", "name": "어민 대표 박 선장", "desire": "30년 삶의 터전인 갯벌과 어장을 지켜 내고 싶음", "knownFacts": ["ev-h1"], "secretsHeld": ["사실 청년층 이탈 때문에 관광 일자리가 절실함을 알고 있음"], "relationships": [{"targetId": "char-dev", "stage": "적대", "lastEventId": "ev-h1", "toneNote": "개발사의 보상 약속을 좀처럼 믿지 못함"}]},
                {"characterId": "char-dev", "name": "개발사 이사 서진", "desire": "투자 기한 안에 착공 승인을 받아 프로젝트를 성공시키고 싶음", "knownFacts": ["ev-h1"], "secretsHeld": ["갯벌 보전 구역을 남겨도 수익성이 충분하다는 내부 보고서를 가짐"], "relationships": [{"targetId": "char-fisher", "stage": "경계", "lastEventId": "ev-h1", "toneNote": "숫자와 일정으로 압박하지만 협상 여지는 열어 둠"}]},
            ],
            "reviewStatus": {"reviewerIndependent": True, "coherencePassed": True, "craftPassed": True, "genreFitPassed": True, "notes": "블라인드 다자간 협상"},
            "gameRuntime": {
                "chapters": [
                    {"id": "ch-1", "title": "1장 · 정회된 회의장", "playGoal": "양측의 숨은 요구 조건 청취하기", "narrativeGoal": "갈등 파악", "worldFlags": ["heard_both"]},
                    {"id": "ch-2", "title": "2장 · 비공개 절충안 작성", "playGoal": "생태 보전과 관광 수익 분배안 조율하기", "narrativeGoal": "접점 도출", "worldFlags": ["drafted_deal"]},
                    {"id": "ch-3", "title": "3장 · 최종 표결", "playGoal": "최종 합의안 서명 이끌어 내기", "narrativeGoal": "타결", "worldFlags": ["council_signed"]},
                ],
                "endings": [
                    {"id": "end-true", "title": "진엔딩 · 공존의 청사진", "condition": "heard_both AND drafted_deal AND council_signed", "emotion": "서로의 손을 맞잡은 성숙한 안도"},
                    {"id": "end-normal", "title": "노멀 엔딩 · 조건부 유예", "condition": "council_signed", "emotion": "다음 논의를 기약하는 신중한 걸음"},
                ],
            },
        },
    }
    for name, sc in scenarios.items():
        errs, _ = validate_scenario(sc)
        if errs:
            raise RuntimeError(f"Blind scenario '{name}' invalid: {errs}")
    return scenarios
