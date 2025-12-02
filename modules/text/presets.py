from __future__ import annotations

from typing import Dict


PRESETS: Dict[str, Dict[str, float]] = {
    # Transparent and dynamic headroom
    "clean": {
        "eq_low_db": +0.5,
        "eq_high_db": +0.6,
        "reverb_mix": 0.05,
        "reverb_room": 0.25,
        "limiter_thresh": 0.0,
        "drive_db": 0.0,
        "comp_threshold_db": -22.0,
        "comp_ratio": 2.5,
        "comp_attack_ms": 8.0,
        "comp_release_ms": 120.0,
        "hp_hz": 50.0,
        "lp_hz": 8000.0,
    },
    # Light overdrive and presence
    "crunch": {
        "eq_low_db": +1.2,
        "eq_high_db": +1.0,
        "reverb_mix": 0.08,
        "reverb_room": 0.30,
        "limiter_thresh": -0.01,
        "drive_db": +6.0,
        "comp_threshold_db": -26.0,
        "comp_ratio": 3.0,
        "comp_attack_ms": 6.0,
        "comp_release_ms": 160.0,
        "hp_hz": 70.0,
        "lp_hz": 6500.0,
        "chorus_mix": 0.06,
        "chorus_rate_hz": 0.8,
    },
    # Warm, mid‑forward jazz tone
    "jazz": {
        "eq_low_db": +1.5,
        "eq_high_db": -0.6,
        "reverb_mix": 0.12,
        "reverb_room": 0.28,
        "limiter_thresh": +0.01,
        "drive_db": +2.0,
        "comp_threshold_db": -24.0,
        "comp_ratio": 2.0,
        "comp_attack_ms": 12.0,
        "comp_release_ms": 180.0,
        "hp_hz": 55.0,
        "lp_hz": 6000.0,
        "phaser_mix": 0.05,
        "phaser_rate_hz": 0.4,
    },
    # Big space
    "reverb": {
        "reverb_mix": 0.25,
        "reverb_room": 0.5,
        "eq_high_db": +0.5,
        "hp_hz": 60.0,
        "limiter_thresh": -0.02,
    },
    # Subtle ambience and shimmer
    "ambient": {
        "reverb_mix": 0.2,
        "reverb_room": 0.45,
        "delay_mix": 0.12,
        "delay_seconds": 0.35,
        "eq_high_db": +1.0,
        "hp_hz": 70.0,
    },
    # High gain and scoop for aggressive tones
    "metal": {
        "eq_low_db": +2.0,
        "eq_high_db": +2.0,
        "reverb_mix": 0.06,
        "reverb_room": 0.22,
        "limiter_thresh": -0.05,
        "drive_db": +12.0,
        "comp_threshold_db": -28.0,
        "comp_ratio": 4.0,
        "comp_attack_ms": 4.0,
        "comp_release_ms": 180.0,
        "hp_hz": 80.0,
        "lp_hz": 7000.0,
    },
    # Low‑fi, band‑limited and roomy
    "lofi": {
        "eq_low_db": -1.5,
        "eq_high_db": -1.2,
        "reverb_mix": 0.16,
        "reverb_room": 0.4,
        "limiter_thresh": +0.02,
        "drive_db": +1.0,
        "hp_hz": 150.0,
        "lp_hz": 5000.0,
        "chorus_mix": 0.12,
        "chorus_rate_hz": 0.7,
        "delay_mix": 0.08,
        "delay_seconds": 0.25,
    },
    # Reverb plates/halls as presets through parameters
    "hall": {
        "reverb_mix": 0.3,
        "reverb_room": 0.7,
        "eq_high_db": +0.8,
        "hp_hz": 70.0,
        "limiter_thresh": -0.03,
    },
    "plate": {
        "reverb_mix": 0.22,
        "reverb_room": 0.5,
        "eq_high_db": +1.2,
        "hp_hz": 60.0,
        "limiter_thresh": -0.02,
    },
    # Nearly dry tone
    "dry": {
        "reverb_mix": 0.0,
        "reverb_room": 0.0,
        "eq_low_db": 0.0,
        "eq_high_db": 0.0,
        "limiter_thresh": 0.0,
        "hp_hz": 50.0,
        "lp_hz": 9000.0,
    },
}
