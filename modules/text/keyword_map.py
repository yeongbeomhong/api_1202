from __future__ import annotations

from typing import Dict
import re
import numpy as np


# Simple keyword→FX delta lexicon.
# Values are additive deltas that will be merged with presets/CLAP results.
_KW: Dict[str, Dict[str, float]] = {
    # Tone/space
    "airy": {"eq_high_db": +1.2, "reverb_mix": +0.18, "chorus_mix": 0.18, "chorus_rate_hz": 0.9},
    "bright": {"eq_high_db": +1.8},
    "warm": {"eq_low_db": +1.6},
    "dark": {"eq_high_db": -1.8},
    "wet": {"reverb_mix": +0.22, "reverb_room": +0.14},
    "dry": {"reverb_mix": -0.20},
    "ambient": {"reverb_mix": +0.20, "reverb_room": +0.16, "delay_mix": 0.16, "delay_seconds": 0.35},
    "hall": {"reverb_mix": +0.28, "reverb_room": +0.40},
    "plate": {"reverb_mix": +0.22, "reverb_room": +0.24},
    "shimmer": {"eq_high_db": +1.0, "reverb_mix": +0.20, "chorus_mix": 0.12},
    # Dynamics/drive
    "punchy": {"limiter_thresh": -0.06},
    "soft": {"limiter_thresh": +0.02},
    "distorted": {"drive_db": +10.0},
    "overdrive": {"drive_db": +6.0},
    "crunchy": {"drive_db": +6.0, "eq_high_db": +1.0},
    "metal": {"drive_db": +12.0, "eq_low_db": +1.5, "eq_high_db": +1.5},
    "lofi": {"eq_low_db": -1.5, "eq_high_db": -1.2, "chorus_mix": 0.12, "delay_mix": 0.08, "delay_seconds": 0.25, "hp_hz": 150.0, "lp_hz": 5000.0},
    "tape": {"eq_high_db": -0.8, "delay_mix": 0.08, "delay_seconds": 0.22},
    "vintage": {"eq_high_db": -0.6, "chorus_mix": 0.10},
    # Modulation/delay specifics
    "chorus": {"chorus_mix": 0.20, "chorus_rate_hz": 0.8},
    "phaser": {"phaser_mix": 0.18, "phaser_rate_hz": 0.4},
    "flanger": {"chorus_mix": 0.18, "chorus_rate_hz": 0.4},
    "delay": {"delay_mix": 0.16, "delay_seconds": 0.30},
    "echo": {"delay_mix": 0.16, "delay_seconds": 0.30},
    "slapback": {"delay_mix": 0.14, "delay_seconds": 0.12, "delay_feedback": 0.10},
    # Metal tone helpers
    "tight": {"reverb_mix": -0.08, "hp_hz": 90.0},
    "scooped": {"eq_low_db": +1.5, "eq_high_db": +1.5},
    # Width/filters
    "wide": {"hp_hz": 50.0, "lp_hz": 12000.0},
    "narrow": {"hp_hz": 120.0, "lp_hz": 5000.0},
}

# Korean synonyms → English keys
_KO: Dict[str, str] = {
    "공기감": "airy",
    "밝은": "bright",
    "따뜻한": "warm",
    "어두운": "dark",
    "젖은": "wet",
    "건조한": "dry",
    "앰비언트": "ambient",
    "홀": "hall",
    "플레이트": "plate",
    "쉬머": "shimmer",
    "펀치": "punchy",
    "부드러운": "soft",
    "디스토션": "distorted",
    "오버드라이브": "overdrive",
    "메탈": "metal",
    "로파이": "lofi",
    "테이프": "tape",
    "빈티지": "vintage",
    "코러스": "chorus",
    "페이저": "phaser",
    "플랜저": "flanger",
    "딜레이": "delay",
    "에코": "echo",
    "슬랩백": "slapback",
    "와이드": "wide",
    "좁은": "narrow",
}


def _clamp(k: str, v: float) -> float:
    if k in ("eq_low_db", "eq_high_db"):  # dB
        return float(np.clip(v, -6.0, 6.0))
    if k.endswith("_mix"):  # 0..1
        return float(np.clip(v, 0.0, 1.0))
    if k == "drive_db":
        return float(np.clip(v, -12.0, 12.0))
    if k in ("chorus_rate_hz", "phaser_rate_hz"):
        return float(np.clip(v, 0.05, 5.0))
    if k in ("delay_seconds",):
        return float(np.clip(v, 0.01, 1.2))
    if k in ("hp_hz", "lp_hz"):
        return float(np.clip(v, 20.0, 20000.0))
    if k == "limiter_thresh":
        return float(np.clip(v, -0.2, 0.2))
    return float(v)


def compute_fx_from_keywords(text: str, *, scale: float = 1.0) -> Dict[str, float]:
    """Heuristic keyword→FX mapping independent of CLAP.

    - Tokenizes text (basic whitespace + non-alnum split),
    - Maps English and Korean synonyms to additive deltas,
    - Sums and clamps to safe ranges,
    - Applies a global scale.
    """
    if not text:
        return {}
    t = text.strip().lower()
    # rough tokenization
    toks = re.findall(r"[\w#]+", t, flags=re.UNICODE)
    deltas: Dict[str, float] = {}
    for tok in toks:
        key = tok
        # ko→en
        if tok in _KO:
            key = _KO[tok]
        if key in _KW:
            for p, dv in _KW[key].items():
                deltas[p] = deltas.get(p, 0.0) + float(dv)
    if not deltas:
        return {}
    out = {k: _clamp(k, v * float(scale)) for k, v in deltas.items()}
    return out
