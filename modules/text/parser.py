from __future__ import annotations

import re
from typing import Dict, Optional

_INST_MAP = {
    "guitar": {"guitar", "gt", "electric", "acoustic"},
    "piano": {"piano", "keys", "grand"},
}

_KEY_PATTERN = re.compile(r"\b([A-Ga-g])([#b])?\s*(major|minor|dorian|phrygian|lydian|mixolydian|locrian|pentatonic(?:_minor)?|blues)\b", re.IGNORECASE)


def parse_prompt(text: str) -> Dict[str, Optional[str]]:
    t = (text or "").strip()
    if not t:
        return {"instrument": None, "key_hint": None, "mood": None}

    inst: Optional[str] = None
    for name, aliases in _INST_MAP.items():
        for a in aliases:
            if re.search(rf"\b{re.escape(a)}\b", t, re.IGNORECASE):
                inst = name
                break
        if inst:
            break

    key_hint: Optional[str] = None
    m = _KEY_PATTERN.search(t)
    if m:
        tonic = m.group(1).upper()
        acc = m.group(2) or ""
        mode = m.group(3).lower()
        key_hint = f"{tonic}{acc} {mode}"

    # mood: 프롬프트에서 악기/키 토큰 제거 후 잔여 문자열
    mood = t
    if inst:
        for a in _INST_MAP[inst]:
            mood = re.sub(rf"\b{re.escape(a)}\b", "", mood, flags=re.IGNORECASE)
    if key_hint:
        tonic_mode = key_hint.replace("#", "#").replace("b", "b")
        parts = tonic_mode.split()
        if len(parts) == 2:
            mood = re.sub(rf"\b{re.escape(parts[0])}\b", "", mood, flags=re.IGNORECASE)
            mood = re.sub(rf"\b{re.escape(parts[1])}\b", "", mood, flags=re.IGNORECASE)
    mood = re.sub(r"\s+", " ", mood).strip() or None

    return {"instrument": inst, "key_hint": key_hint, "mood": mood}

