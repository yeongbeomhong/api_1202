from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from third_party.basic_pitch import inference as bp_infer


@dataclass
class BasicPitchConfig:
    """환경 설정 및 모델 경로 정보를 보관."""

    root_dir: Path = Path(__file__).resolve().parents[2]
    # Default to None - will use basic_pitch's default saved_model from package
    # If you have a custom ONNX model, set model_path to its path
    model_path: Path = Path("models/basic_pitch_nmp.onnx")  # fallback, can be missing
    output_dir: Path = Path("data/experiments/basic_pitch")
    onset_threshold: float = bp_infer.DEFAULT_ONSET_THRESHOLD
    frame_threshold: float = bp_infer.DEFAULT_FRAME_THRESHOLD
    minimum_note_length_ms: float = bp_infer.DEFAULT_MINIMUM_NOTE_LENGTH_MS
    minimum_frequency_hz: Optional[float] = None
    maximum_frequency_hz: Optional[float] = None
    multiple_pitch_bends: bool = False
    melodia_trick: bool = True
    midi_tempo: float = bp_infer.DEFAULT_MINIMUM_MIDI_TEMPO
    amplitude_threshold: float = 0.18
    clip_pitch_min: Optional[int] = None
    clip_pitch_max: Optional[int] = None

    def __post_init__(self) -> None:
        import os
        if not self.model_path.is_absolute():
            self.model_path = (self.root_dir / self.model_path).resolve()
        if not self.output_dir.is_absolute():
            self.output_dir = (self.root_dir / self.output_dir).resolve()
        # ENV overrides for quick tuning
        self.onset_threshold = float(os.environ.get("ONSET_THR", str(self.onset_threshold)))
        self.frame_threshold = float(os.environ.get("FRAME_THR", str(self.frame_threshold)))
        self.minimum_note_length_ms = float(os.environ.get("MIN_NOTE_MS", str(self.minimum_note_length_ms)))
        self.amplitude_threshold = float(os.environ.get("AMP_THR", str(self.amplitude_threshold)))

    def ensure_paths(self) -> None:
        # If ONNX model doesn't exist, third_party/basic_pitch will use built-in TensorFlow model
        # So we don't raise an error - just create output directory
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if not self.model_path.exists():
            import warnings
            warnings.warn(f"BasicPitch ONNX model not found at {self.model_path}, will use TensorFlow model")


class BasicPitchTranscriber:
    """Spotify Basic Pitch 모델을 이용해 음성 → MIDI 변환을 수행."""

    def __init__(self, config: Optional[BasicPitchConfig] = None) -> None:
        self.config = config or BasicPitchConfig()
        self.config.ensure_paths()

    def transcribe(
        self,
        audio_path: Path,
        *,
        save_outputs: bool = True,
        experiment_name: Optional[str] = None,
    ) -> Dict[str, object]:
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"오디오 파일이 존재하지 않습니다: {audio_path}")

        basename = experiment_name or audio_path.stem
        output_dir = self.config.output_dir / basename
        if save_outputs:
            output_dir.mkdir(parents=True, exist_ok=True)

        # Use model_path if it exists, otherwise basic_pitch will use default
        model_path_arg = self.config.model_path if self.config.model_path.exists() else None

        model_output, midi_data, note_events = bp_infer.predict(
            audio_path=audio_path,
            model_or_model_path=model_path_arg,
            onset_threshold=self.config.onset_threshold,
            frame_threshold=self.config.frame_threshold,
            minimum_note_length=self.config.minimum_note_length_ms,
            minimum_frequency=self.config.minimum_frequency_hz,
            maximum_frequency=self.config.maximum_frequency_hz,
            multiple_pitch_bends=self.config.multiple_pitch_bends,
            melodia_trick=self.config.melodia_trick,
            midi_tempo=self.config.midi_tempo,
        )
        filtered_events = []
        for start_time, end_time, midi_pitch, amplitude, pitch_bend in note_events:
            if amplitude < self.config.amplitude_threshold:
                continue
            if (
                self.config.clip_pitch_min is not None
                and midi_pitch < self.config.clip_pitch_min
            ):
                continue
            if (
                self.config.clip_pitch_max is not None
                and midi_pitch > self.config.clip_pitch_max
            ):
                continue
            filtered_events.append(
                (start_time, end_time, midi_pitch, amplitude, pitch_bend)
            )
        note_events = filtered_events

        midi_path = output_dir / f"{basename}.mid" if save_outputs else None
        csv_path = output_dir / f"{basename}_notes.csv" if save_outputs else None

        if save_outputs:
            midi_data.write(str(midi_path))
            self._write_note_csv(csv_path, note_events)

        metadata = {
            "audio_path": str(audio_path),
            "note_events": len(note_events),
            "onset_threshold": self.config.onset_threshold,
            "frame_threshold": self.config.frame_threshold,
            "minimum_note_length_ms": self.config.minimum_note_length_ms,
        }

        return {
            "note_events": self._format_note_events(note_events),
            "midi_path": str(midi_path) if midi_path else None,
            "csv_path": str(csv_path) if csv_path else None,
            "metadata": metadata,
            "raw_outputs": {k: v.tolist() for k, v in model_output.items()},
        }

    @staticmethod
    def _format_note_events(
        note_events: List[tuple],
    ) -> List[Dict[str, object]]:
        formatted: List[Dict[str, object]] = []
        for start_time, end_time, midi_pitch, amplitude, pitch_bend in note_events:
            formatted.append(
                {
                    "start_time": float(start_time),
                    "end_time": float(end_time),
                    "midi_pitch": int(midi_pitch),
                    "amplitude": float(amplitude),
                    "pitch_bend": pitch_bend if pitch_bend is None else [int(v) for v in pitch_bend],
                }
            )
        return formatted

    @staticmethod
    def _write_note_csv(path: Path, note_events: List[tuple]) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write("start_time_s,end_time_s,midi_pitch,velocity,pitch_bend\n")
            for start_time, end_time, midi_pitch, amplitude, pitch_bend in note_events:
                velocity = int(np.round(bp_infer.DEFAULT_MIDI_VELOCITY_SCALE * amplitude))
                bend_str = (
                    ";".join(str(int(v)) for v in pitch_bend) if pitch_bend is not None else ""
                )
                f.write(
                    f"{start_time:.6f},{end_time:.6f},{int(midi_pitch)},{velocity},{bend_str}\n"
                )
