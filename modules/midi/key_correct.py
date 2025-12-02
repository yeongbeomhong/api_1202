from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Tuple, Dict

import librosa
import numpy as np
import pretty_midi

try:
    import essentia.standard as es

    ESSENTIA_AVAILABLE = True
except ImportError:
    ESSENTIA_AVAILABLE = False
try:
    import torch  # for KeyNet smoothing
    TORCH_OK = True
except Exception:
    TORCH_OK = False

try:
    from .key_crnn import KeyNetEstimator, KeyNetConfig, key_string_to_index

    KEYNET_AVAILABLE = True
except Exception:
    KEYNET_AVAILABLE = False


MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
)
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


@dataclass
class KeyDetectionResult:
    tonic: str
    mode: str
    confidence: float
    source: str

    @property
    def key_string(self) -> str:
        return f"{self.tonic} {self.mode}"


class KeyEstimator:
    def __init__(self, use_keynet: str = "off", keynet_config: Optional[KeyNetConfig] = None, *, weights: Optional[Dict[str, float]] = None, smooth_sec: float = 0.0) -> None:
        self.essentia_available = ESSENTIA_AVAILABLE
        if self.essentia_available:
            self._essentia_extractor = es.KeyExtractor()
        self.use_keynet = use_keynet  # off | only | ensemble
        self.keynet: Optional[KeyNetEstimator] = None
        if self.use_keynet != "off" and KEYNET_AVAILABLE:
            try:
                self.keynet = KeyNetEstimator(keynet_config)
            except Exception:
                self.keynet = None
        self.weights: Dict[str, float] = weights or {"keynet": 0.6, "essentia": 0.25, "librosa": 0.15, "chroma": 0.15}
        self.smooth_sec = float(smooth_sec)

    def estimate(
        self, audio_path: Optional[Path] = None, chroma: Optional[np.ndarray] = None
    ) -> KeyDetectionResult:
        candidatos: List[KeyDetectionResult] = []

        keynet_result: Optional[KeyDetectionResult] = None
        keynet_prob: Optional[np.ndarray] = None
        if self.use_keynet in ("only", "ensemble") and self.keynet is not None and audio_path is not None:
            try:
                if self.smooth_sec > 0.0 and TORCH_OK:
                    # windowed smoothing of KeyNet probabilities
                    y, sr = librosa.load(str(audio_path), sr=None, mono=True)
                    win = max(int(self.smooth_sec * sr), sr // 2)
                    hop = max(win // 2, 1)
                    probs = []
                    for start in range(0, max(len(y) - win, 1), hop):
                        seg = y[start:start + win]
                        if seg.size < win // 4:
                            continue
                        feat = self.keynet._features(seg, sr).to(self.keynet.device)  # type: ignore[attr-defined]
                        with torch.no_grad():
                            logits = self.keynet.model(feat)  # type: ignore[attr-defined]
                            prob = torch.softmax(logits, dim=-1)[0].cpu().numpy()
                        probs.append(prob)
                    if probs:
                        keynet_prob = np.mean(np.stack(probs, axis=0), axis=0)
                    else:
                        keynet_prob = self.keynet.predict_proba_from_audio(Path(audio_path))
                    idx = int(np.argmax(keynet_prob))
                    kstr = NOTE_NAMES[idx % 12] + (" major" if idx < 12 else " minor")
                    keynet_result = KeyDetectionResult(
                        tonic=kstr.split()[0].capitalize(),
                        mode=kstr.split()[1].lower(),
                        confidence=float(keynet_prob[idx]),
                        source="keynet",
                    )
                else:
                    kstr, conf = self.keynet.predict_from_audio(Path(audio_path))
                    keynet_result = KeyDetectionResult(
                        tonic=kstr.split()[0].capitalize(),
                        mode=kstr.split()[1].lower(),
                        confidence=float(conf),
                        source="keynet",
                    )
                if self.use_keynet == "only":
                    return keynet_result
            except Exception:
                keynet_result = None

        if audio_path is not None:
            audio_path = Path(audio_path)
            if self.essentia_available:
                try:
                    key, scale, strength = self._essentia_extractor(str(audio_path))
                    candidatos.append(
                        KeyDetectionResult(
                            tonic=key.capitalize(),
                            mode=scale.lower(),
                            confidence=float(strength),
                            source="essentia",
                        )
                    )
                except Exception:
                    pass

            librosa_result = self._librosa_key(audio_path)
            if librosa_result is not None:
                candidatos.append(librosa_result)

        if chroma is not None:
            chroma_norm = chroma / np.maximum(chroma.sum(), 1e-9)
            librosa_result = self._from_chroma(chroma_norm)
            if librosa_result is not None:
                candidatos.append(librosa_result)

        if not candidatos and keynet_result is not None:
            return keynet_result
        if not candidatos:
            raise RuntimeError("Unable to determine key; provide audio_path or chroma.")

        if self.use_keynet == "ensemble" and keynet_result is not None:
            # 24-class voting with weights
            weights = self.weights
            scores = np.zeros(24, dtype=np.float32)
            def add(res: KeyDetectionResult):
                idx = key_string_to_index(res.key_string)
                if idx is None:
                    return
                w = weights.get(res.source, 0.1)
                scores[idx] += float(w * res.confidence)
            if keynet_prob is not None:
                scores += weights.get("keynet", 0.6) * keynet_prob.astype(np.float32)
            else:
                add(keynet_result)
            for res in candidatos:
                add(res)
            idx = int(scores.argmax())
            key = NOTE_NAMES[idx % 12]
            mode = "major" if idx < 12 else "minor"
            return KeyDetectionResult(tonic=key, mode=mode, confidence=float(scores[idx]), source="ensemble")

        # fallback: original fusion
        tonic_counts = {}
        for res in candidatos:
            tonic_counts.setdefault(res.key_string, []).append(res)
        best_group = max(
            tonic_counts.values(),
            key=lambda group: (len(group), np.mean([res.confidence for res in group])),
        )
        return max(best_group, key=lambda res: res.confidence)

    def _estimate_from_midi(self, midi: pretty_midi.PrettyMIDI) -> KeyDetectionResult:
        piano_roll = midi.get_piano_roll(fs=100)
        chroma = librosa.feature.chroma_cqt(C=piano_roll)
        chroma_mean = chroma.mean(axis=1)
        return self._from_chroma(chroma_mean)

    def _from_chroma(self, chroma_mean: np.ndarray) -> Optional[KeyDetectionResult]:
        chroma_norm = chroma_mean / np.maximum(chroma_mean.sum(), 1e-9)
        major_score, major_tonic = self._profile_match(chroma_norm, MAJOR_PROFILE)
        minor_score, minor_tonic = self._profile_match(chroma_norm, MINOR_PROFILE)

        if major_score >= minor_score:
            return KeyDetectionResult(
                tonic=NOTE_NAMES[major_tonic],
                mode="major",
                confidence=float(major_score),
                source="chroma",
            )
        return KeyDetectionResult(
            tonic=NOTE_NAMES[minor_tonic],
            mode="minor",
            confidence=float(minor_score),
            source="chroma",
        )

    def _librosa_key(self, audio_path: Path) -> Optional[KeyDetectionResult]:
        audio_path = Path(audio_path)
        try:
            y, sr = librosa.load(str(audio_path), sr=22050)
            chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
            chroma_mean = chroma.mean(axis=1)
            result = self._from_chroma(chroma_mean)
            if result is not None:
                result.source = "librosa"
            return result
        except Exception:
            return None

    @staticmethod
    def _profile_match(chroma: np.ndarray, profile: np.ndarray) -> Tuple[float, int]:
        profile = profile / profile.sum()
        scores = [
            np.dot(chroma, np.roll(profile, shift))
            for shift in range(len(profile))
        ]
        best_shift = int(np.argmax(scores))
        best_score = float(scores[best_shift])
        return best_score, best_shift


class KeyCorrector:
    MAJOR_SCALE = np.array([0, 2, 4, 5, 7, 9, 11])
    MINOR_SCALE = np.array([0, 2, 3, 5, 7, 8, 10])
    DORIAN_SCALE = np.array([0, 2, 3, 5, 7, 9, 10])
    PHRYGIAN_SCALE = np.array([0, 1, 3, 5, 7, 8, 10])
    LYDIAN_SCALE = np.array([0, 2, 4, 6, 7, 9, 11])
    MIXOLYDIAN_SCALE = np.array([0, 2, 4, 5, 7, 9, 10])
    LOCRIAN_SCALE = np.array([0, 1, 3, 5, 6, 8, 10])
    PENTATONIC_MAJOR = np.array([0, 2, 4, 7, 9])
    PENTATONIC_MINOR = np.array([0, 3, 5, 7, 10])
    BLUES = np.array([0, 3, 5, 6, 7, 10])

    def __init__(self, key_estimator: Optional[KeyEstimator] = None) -> None:
        self.key_estimator = key_estimator or KeyEstimator()

    def correct_midi(
        self,
        midi_path: Path,
        audio_path: Optional[Path] = None,
        output_path: Optional[Path] = None,
        key_hint: Optional[str] = None,
        correction_strength: float = 1.0,
    ) -> KeyDetectionResult:
        midi_path = Path(midi_path)
        pm = pretty_midi.PrettyMIDI(str(midi_path))

        if key_hint is not None:
            tonic, mode = self._parse_key_string(key_hint)
            key_result = KeyDetectionResult(
                tonic=tonic,
                mode=mode,
                confidence=1.0,
                source="hint",
            )
        else:
            if audio_path is not None:
                key_result = self.key_estimator.estimate(audio_path=audio_path)
            else:
                chroma = self._midi_to_chroma(pm)
                key_result = self.key_estimator.estimate(chroma=chroma)

        tonic_pitch = librosa.note_to_midi(f"{key_result.tonic}4")
        allowed = self._mode_to_intervals(key_result.mode)
        strength = float(np.clip(correction_strength, 0.0, 1.0))

        for instrument in pm.instruments:
            if instrument.is_drum:
                continue
            for note in instrument.notes:
                snapped = self._nearest_scale_pitch(note.pitch, tonic_pitch, allowed)
                if strength >= 1.0:
                    new_pitch = snapped
                elif strength <= 0.0:
                    new_pitch = int(round(note.pitch))
                else:
                    blended = (1.0 - strength) * float(note.pitch) + strength * float(snapped)
                    new_pitch = int(np.clip(int(round(blended)), 0, 127))
                note.pitch = new_pitch

        if output_path is not None:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            pm.write(str(output_path))

        return key_result

    @staticmethod
    def _nearest_scale_pitch(
        pitch: float, tonic_pitch: int, allowed_intervals: Iterable[int]
    ) -> int:
        # nearest scale pitch in MIDI space, with cent threshold to avoid over-snapping
        best_pitch = round(pitch)
        min_dist = float("inf")
        for octave in range(-2, 3):
            base = tonic_pitch + 12 * octave
            for interval in allowed_intervals:
                candidate = base + interval
                dist = abs(candidate - pitch)
                if dist < min_dist:
                    min_dist = dist
                    best_pitch = candidate
        # cents threshold (default 35c); can be overridden by KEY_SNAP_CENTS
        try:
            cents_thr = float(os.environ.get("KEY_SNAP_CENTS", "35"))
        except Exception:
            cents_thr = 35.0
        cents = 100.0 * (min_dist)
        if cents < max(cents_thr, 0.0):
            # difference is very small: keep original rounded pitch
            return int(np.clip(round(pitch), 0, 127))
        return int(np.clip(best_pitch, 0, 127))

    @staticmethod
    def _parse_key_string(key_str: str) -> Tuple[str, str]:
        parts = key_str.strip().split()
        if len(parts) == 1:
            return parts[0].capitalize(), "major"
        tonic = parts[0].capitalize()
        mode = parts[1].lower()
        # 허용 모드 확장
        allowed_modes = {
            "major",
            "minor",
            "dorian",
            "phrygian",
            "lydian",
            "mixolydian",
            "locrian",
            "pentatonic",
            "pentatonic_major",
            "pentatonic_minor",
            "blues",
        }
        if mode not in allowed_modes:
            mode = "major"
        return tonic, mode

    @staticmethod
    def _mode_to_intervals(mode: str) -> np.ndarray:
        m = mode.lower()
        if m in {"major", "ionian"}:
            return KeyCorrector.MAJOR_SCALE
        if m == "minor" or m == "aeolian":
            return KeyCorrector.MINOR_SCALE
        if m == "dorian":
            return KeyCorrector.DORIAN_SCALE
        if m == "phrygian":
            return KeyCorrector.PHRYGIAN_SCALE
        if m == "lydian":
            return KeyCorrector.LYDIAN_SCALE
        if m == "mixolydian":
            return KeyCorrector.MIXOLYDIAN_SCALE
        if m == "locrian":
            return KeyCorrector.LOCRIAN_SCALE
        if m in {"pentatonic", "pentatonic_major"}:
            return KeyCorrector.PENTATONIC_MAJOR
        if m == "pentatonic_minor":
            return KeyCorrector.PENTATONIC_MINOR
        if m == "blues":
            return KeyCorrector.BLUES
        return KeyCorrector.MAJOR_SCALE

    @staticmethod
    def _midi_to_chroma(midi: pretty_midi.PrettyMIDI) -> np.ndarray:
        piano_roll = midi.get_piano_roll(fs=100)
        if piano_roll.size == 0:
            return np.ones(12) / 12.0
        chroma = librosa.feature.chroma_cqt(C=piano_roll)
        chroma_mean = chroma.mean(axis=1)
        if chroma_mean.sum() == 0:
            return np.ones(12) / 12.0
        return chroma_mean / chroma_mean.sum()
