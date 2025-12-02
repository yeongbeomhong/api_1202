from __future__ import annotations

from typing import Dict, Iterable, List, Tuple
import numpy as np


ANCHORS: Tuple[str, ...] = (
    "bright", "warm", "dark", "airy", "wet", "dry",
    "distorted", "clean", "soft", "hard", "punchy", "mellow",
    # 추가 앵커: ambient (딜레이/공간감 제어에 직접 반영)
    "ambient",
)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    na = float(np.linalg.norm(a) + 1e-9)
    nb = float(np.linalg.norm(b) + 1e-9)
    return float(np.dot(a, b) / (na * nb))


def fx_from_clap_embedding(
    text_embed: np.ndarray,
    anchor_embeds: Dict[str, np.ndarray],
    *,
    scale: float = 1.0,
    weights: Dict[str, float] | None = None,
    temp: float = 1.0,
    gamma: float = 1.0,
) -> Dict[str, float]:
    """Compute FX parameters from CLAP embeddings via anchor similarities.

    Returns deltas for EQ/reverb/limiter/drive. Values are modest and meant
    to be added to renderer defaults.
    """
    sims_cos: Dict[str, float] = {k: _cosine(text_embed, v) for k, v in anchor_embeds.items()}
    # Softmax 정규화(temperature)로 경쟁 강도 제어; 기존 min–max 대비 튜닝 용이
    vals = np.array(list(sims_cos.values()), dtype=np.float32)
    if vals.size:
        t = max(float(temp), 1e-6)
        logits = vals / t
        logits = logits - float(np.max(logits))
        expv = np.exp(logits)
        denom = float(np.sum(expv)) + 1e-9
        sims_soft = expv / denom
    else:
        sims_soft = vals
    # gamma 곡선(>1이면 첨예화, <1이면 평탄화)
    if sims_soft.size:
        g = max(float(gamma), 1e-6)
        sims_soft = np.power(sims_soft, g)
        sims_soft = sims_soft / (float(np.sum(sims_soft)) + 1e-9)
    sims = {k: float(sims_soft[i]) for i, k in enumerate(anchor_embeds.keys())}

    def s(key: str) -> float:
        w = 1.0 if not weights else float(weights.get(key, 1.0))
        return float(np.clip(sims.get(key, 0.0), 0.0, 1.0) * w)

    k = float(scale)
    # EQ
    eq_low = (+1.6 * s("warm") + 0.8 * s("mellow") + 0.4 * s("dark") - 0.6 * s("bright")) * k
    eq_high = (+1.8 * s("bright") + 0.6 * s("airy") - 1.0 * s("dark") - 0.8 * s("warm")) * k
    # Reverb
    rev_mix = (+0.22 * s("wet") + 0.16 * s("airy") + 0.10 * s("ambient") - 0.18 * s("dry")) * k
    rev_room = (+0.14 * s("wet") + 0.10 * s("airy") + 0.08 * s("ambient") - 0.06 * s("dry")) * k
    # Dynamics/Drive
    limit_thr = (-0.04 * s("punchy") + 0.02 * s("soft")) * k
    drive_db = (+8.0 * s("distorted") - 3.0 * s("clean")) * k
    # Modulation/Delay
    chorus_mix = (0.25 * s("airy") + 0.15 * s("bright")) * k
    chorus_rate_hz = 0.2 + 0.6 * s("airy")
    phaser_mix = (0.18 * s("mellow")) * k
    phaser_rate_hz = 0.1 + 0.4 * s("mellow")
    delay_mix = (0.14 * s("ambient")) * k
    delay_seconds = 0.22 if delay_mix > 0 else 0.0

    # 클램프(안정성): EQ ±3 dB, mix 0..1, drive -12..+12dB 등
    def clamp(v: float, lo: float, hi: float) -> float:
        return float(np.clip(v, lo, hi))

    return {
        "eq_low_db": clamp(eq_low, -3.0, 3.0),
        "eq_high_db": clamp(eq_high, -3.0, 3.0),
        "reverb_mix": clamp(rev_mix, 0.0, 1.0),
        "reverb_room": clamp(rev_room, 0.0, 1.0),
        "limiter_thresh": clamp(limit_thr, -0.2, 0.2),  # additive delta
        "drive_db": clamp(drive_db, -12.0, 12.0),
        "chorus_mix": clamp(chorus_mix, 0.0, 1.0),
        "chorus_rate_hz": clamp(chorus_rate_hz, 0.05, 5.0),
        "phaser_mix": clamp(phaser_mix, 0.0, 1.0),
        "phaser_rate_hz": clamp(phaser_rate_hz, 0.05, 5.0),
        "delay_mix": clamp(delay_mix, 0.0, 1.0),
        "delay_seconds": clamp(delay_seconds, 0.01, 1.2) if delay_mix > 0 else 0.0,
    }


def compute_fx_from_text(
    encoder, texts: Iterable[str], *, weights: Dict[str, float] | None = None,
    temp: float = 1.0, gamma: float = 1.0, scale: float = 1.0,
) -> List[Dict[str, float]]:
    """Encode texts + anchors via CLAP and map to FX params.

    encoder: CLAPMiniEncoder
    """
    texts = list(texts)
    if not texts:
        return []
    # Get embeddings for all texts + anchors in one call for efficiency
    batch = texts + list(ANCHORS)
    embeds = encoder.encode_text(batch)
    text_embeds = embeds[: len(texts)]
    anchor_embeds = embeds[len(texts) :]
    anchor_map = {name: anchor_embeds[i] for i, name in enumerate(ANCHORS)}
    return [
        fx_from_clap_embedding(te, anchor_map, weights=weights, temp=temp, gamma=gamma, scale=scale)
        for te in text_embeds
    ]
