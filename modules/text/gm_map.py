from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple


_THIS_DIR = Path(__file__).resolve().parent
_LIST_PATH = _THIS_DIR / "gm_instruments.txt"


def _load_list() -> List[Tuple[int, str]]:
    items: List[Tuple[int, str]] = []
    if not _LIST_PATH.exists():
        return items
    for line in _LIST_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            num_str, name = line.split(" ", 1)
            prog = int(num_str)
        except Exception:
            continue
        items.append((prog, name.strip()))
    return items


_GM_LIST = _load_list()
_NAME_TO_PROG: Dict[str, int] = {name.lower(): prog for prog, name in _GM_LIST}

# 간단한 별칭 매핑(자주 쓰는 표현 → 공식 GM 명칭 키워드)
_ALIASES: Dict[str, str] = {
    "grand piano": "Acoustic Grand Piano",
    "piano": "Acoustic Grand Piano",
    "electric piano": "Electric Piano 1",
    "epiano": "Electric Piano 1",
    "clav": "Clavinet",
    "organ": "Drawbar Organ",
    "acoustic guitar": "Acoustic Guitar (steel)",
    "nylon guitar": "Acoustic Guitar (nylon)",
    "electric guitar": "Electric Guitar (clean)",
    "overdrive": "Overdriven Guitar",
    "distortion": "Distortion Guitar",
    "bass": "Electric Bass (finger)",
    "synth bass": "Synth Bass 1",
    "violin": "Violin",
    "viola": "Viola",
    "cello": "Cello",
    "contrabass": "Contrabass",
    "strings": "String Ensemble 1",
    "brass": "Brass Section",
    "trumpet": "Trumpet",
    "trombone": "Trombone",
    "sax": "Tenor Sax",
    "alto sax": "Alto Sax",
    "tenor sax": "Tenor Sax",
    "flute": "Flute",
    "oboe": "Oboe",
    "clarinet": "Clarinet",
    "choir": "Choir Aahs",
    "lead": "Lead 2 (sawtooth)",
    "pad": "Pad 2 (warm)",
    # Korean aliases
    "피아노": "Acoustic Grand Piano",
    "전기 피아노": "Electric Piano 1",
    "전기피아노": "Electric Piano 1",
    "기타": "Electric Guitar (clean)",
    "어쿠스틱 기타": "Acoustic Guitar (steel)",
    "일렉 기타": "Electric Guitar (clean)",
    "일렉기타": "Electric Guitar (clean)",
    "바이올린": "Violin",
    "비올라": "Viola",
    "첼로": "Cello",
    "콘트라베이스": "Contrabass",
    "플룻": "Flute",
    "오보에": "Oboe",
    "클라리넷": "Clarinet",
    "색소폰": "Tenor Sax",
    "색스": "Tenor Sax",
    "트럼펫": "Trumpet",
    "트롬본": "Trombone",
    "튜바": "Tuba",
    "호른": "French Horn",
    "오르간": "Drawbar Organ",
    "하모니카": "Harmonica",
    "하프": "Orchestral Harp",
    "팀파니": "Timpani",
    "스트링": "String Ensemble 1",
    "현": "String Ensemble 1",
    "브라스": "Brass Section",
    "합창": "Choir Aahs",
    "리드": "Lead 2 (sawtooth)",
    "패드": "Pad 2 (warm)",
}


def list_gm() -> List[Tuple[int, str]]:
    return list(_GM_LIST)


def find_gm_program_from_text(text: str) -> Optional[Tuple[int, str]]:
    t = text.lower().strip()
    if not t:
        return None
    # 1) alias 먼저 검사
    for key, target in _ALIASES.items():
        if key in t:
            name_l = target.lower()
            prog = _NAME_TO_PROG.get(name_l)
            if prog is not None:
                return prog, target
    # 2) 공식 명칭 부분 문자열 매칭
    best: Optional[Tuple[int, str]] = None
    best_len = 0
    for prog, name in _GM_LIST:
        nl = name.lower()
        if nl in t or any(tok in t for tok in nl.replace("(", " ").replace(")", " ").replace("  ", " ").split() if len(tok) >= 3):
            # 길이가 긴 이름일수록 더 정확하다고 가정
            if len(nl) > best_len:
                best = (prog, name)
                best_len = len(nl)
    return best
