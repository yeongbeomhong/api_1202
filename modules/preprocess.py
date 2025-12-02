from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

import librosa
import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from scipy.signal import butter, sosfilt

try:
    from pedalboard import Compressor, Pedalboard
    PEDALBOARD_AVAILABLE = True
except ImportError:
    PEDALBOARD_AVAILABLE = False


@dataclass
class PreprocessConfig:
    sample_rate: int = 16000
    highpass_hz: float = 60.0
    target_lufs: float = -18.0
    compressor_threshold_db: float = -24.0
    compressor_ratio: float = 4.0
    compressor_attack_ms: float = 5.0
    compressor_release_ms: float = 120.0
    trim_silence: bool = True
    trim_db: float = 35.0
    min_leading_silence: float = 0.0
    min_trailing_silence: float = 0.0
    rms_floor_db: float = -28.0
    peak_ceiling: float = 0.98


class BasePreprocessor:
    def __init__(self, config: PreprocessConfig) -> None:
        self.config = config
        self._meter = pyln.Meter(config.sample_rate)

    def __call__(self, audio_path: Path, output_path: Path) -> Dict[str, float]:
        audio, sr = librosa.load(str(audio_path), sr=self.config.sample_rate, mono=True)
        audio = audio.astype(np.float32)

        trimmed, trim_meta = self._trim(audio, sr)
        filtered = self._highpass(trimmed)
        compressed, comp_meta = self._compress(filtered)
        normalized, loud_meta = self._normalize(compressed)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), normalized, sr)

        meta = {}
        meta.update(trim_meta)
        meta.update(comp_meta)
        meta.update(loud_meta)
        return meta

    def _trim(self, audio: np.ndarray, sr: int) -> Tuple[np.ndarray, Dict[str, float]]:
        if not self.config.trim_silence:
            return audio, {"trimmed_seconds": 0.0}

        trimmed, idx = librosa.effects.trim(audio, top_db=self.config.trim_db)
        if trimmed.size == 0:
            return audio, {"trimmed_seconds": 0.0}

        lead = idx[0] / sr
        tail = (audio.size - idx[1]) / sr
        total_trim = lead + tail

        if lead < self.config.min_leading_silence:
            pad = int((self.config.min_leading_silence - lead) * sr)
            trimmed = np.pad(trimmed, (pad, 0))
            lead = self.config.min_leading_silence
        if tail < self.config.min_trailing_silence:
            pad = int((self.config.min_trailing_silence - tail) * sr)
            trimmed = np.pad(trimmed, (0, pad))
            tail = self.config.min_trailing_silence

        return trimmed, {
            "trimmed_seconds": total_trim,
            "leading_trim": lead,
            "trailing_trim": tail,
        }

    def _highpass(self, audio: np.ndarray) -> np.ndarray:
        if self.config.highpass_hz <= 0:
            return audio
        sos = butter(
            2,
            self.config.highpass_hz / (0.5 * self.config.sample_rate),
            btype="highpass",
            output="sos",
        )
        return sosfilt(sos, audio)

    def _compress(self, audio: np.ndarray) -> Tuple[np.ndarray, Dict[str, float]]:
        if not PEDALBOARD_AVAILABLE:
            return audio, {"compression": 0.0}
        compressor = Compressor(
            threshold_db=self.config.compressor_threshold_db,
            ratio=self.config.compressor_ratio,
            attack_ms=self.config.compressor_attack_ms,
            release_ms=self.config.compressor_release_ms,
        )
        board = Pedalboard([compressor])
        processed = board(audio, self.config.sample_rate).astype(np.float32)
        return processed, {"compression": 1.0}

    def _normalize(self, audio: np.ndarray) -> Tuple[np.ndarray, Dict[str, float]]:
        if not audio.size:
            return audio, {"loudness_before": 0.0, "loudness_after": 0.0}
        loud_before = self._meter.integrated_loudness(audio)
        normalized = pyln.normalize.loudness(audio, loud_before, self.config.target_lufs)
        loud_after = self._meter.integrated_loudness(normalized)
        rms = np.sqrt(np.mean(normalized**2) + 1e-12)
        rms_db = 20.0 * np.log10(rms + 1e-12)
        if rms_db < self.config.rms_floor_db:
            gain = 10 ** ((self.config.rms_floor_db - rms_db) / 20.0)
            normalized = normalized * gain
            rms_db = self.config.rms_floor_db
        peak = np.max(np.abs(normalized)) if normalized.size else 0.0
        if peak > self.config.peak_ceiling:
            normalized = normalized / peak * self.config.peak_ceiling
            peak = self.config.peak_ceiling
        return normalized.astype(np.float32), {
            "loudness_before": loud_before,
            "loudness_after": loud_after,
            "rms_after_db": rms_db,
            "peak_after": peak,
        }
    trim_silence: bool = True
    trim_db: float = 35.0
    min_leading_silence: float = 0.0
    min_trailing_silence: float = 0.0
