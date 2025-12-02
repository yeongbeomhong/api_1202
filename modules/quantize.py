from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List

import librosa
import numpy as np
import pretty_midi


@dataclass
class QuantConfig:
    grid_division: int = 64
    min_grid_fraction: float = 0.10
    snap_to_grid: bool = False


def contour_to_notes(times: np.ndarray, midi: np.ndarray, threshold: float = 0.4) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    hop_s = times[1] - times[0]
    start_idx = None
    last_pitch = None
    for idx, pitch in enumerate(midi):
        finite = np.isfinite(pitch)
        if finite:
            if start_idx is None:
                start_idx = idx
                last_pitch = pitch
            else:
                if last_pitch is not None and np.isfinite(last_pitch):
                    if abs(pitch - last_pitch) >= threshold:
                        if idx - start_idx > 2:
                            start_time = float(times[start_idx])
                            end_time = float(times[idx])
                            velocity = 90
                            notes.append(
                                pretty_midi.Note(
                                    velocity,
                                    int(round(np.nanmean(midi[start_idx:idx]))),
                                    start_time,
                                    end_time,
                                )
                            )
                        start_idx = idx
                last_pitch = pitch
        else:
            if start_idx is not None and idx - start_idx > 2:
                start_time = float(times[start_idx])
                end_time = float(times[idx])
                velocity = 90
                notes.append(
                    pretty_midi.Note(
                        velocity,
                        int(round(np.nanmean(midi[start_idx:idx]))),
                        start_time,
                        end_time,
                    )
                )
            start_idx = None
            last_pitch = None
    if start_idx is not None and len(midi) - start_idx > 2:
        start_time = float(times[start_idx])
        end_time = float(times[-1])
        velocity = 90
        notes.append(
            pretty_midi.Note(
                velocity,
                int(round(np.nanmean(midi[start_idx:]))),
                start_time,
                end_time,
            )
        )
    return notes


def quantize_notes(notes: Iterable[pretty_midi.Note], config: QuantConfig) -> List[pretty_midi.Note]:
    quantized: List[pretty_midi.Note] = []

    # 최소 duration 50ms로 통일 (기타 연주 가능 최소치)
    MIN_DURATION_SEC = 0.05

    if config.snap_to_grid and config.grid_division > 0:
        grid = 1 / config.grid_division
        min_duration = max(MIN_DURATION_SEC, grid * max(config.min_grid_fraction, 0.1))
        for note in notes:
            start = round(note.start / grid) * grid
            end = max(start + min_duration, round(note.end / grid) * grid)
            if end - start < min_duration:
                end = start + min_duration
            quantized.append(pretty_midi.Note(note.velocity, note.pitch, start, end))
    else:
        # Do not snap starts; enforce only a minimal duration in seconds
        min_duration = MIN_DURATION_SEC
        for note in notes:
            start = float(note.start)
            end = float(max(note.end, note.start + min_duration))
            quantized.append(pretty_midi.Note(note.velocity, note.pitch, start, end))
    return quantized
