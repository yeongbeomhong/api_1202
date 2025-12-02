#!/usr/bin/env python
# encoding: utf-8

from typing import Dict, List, Optional, Tuple
import numpy as np
import librosa
import pretty_midi

from .constants import (
    AUDIO_SAMPLE_RATE,
    ANNOT_N_FRAMES,
    AUDIO_N_SAMPLES,
)


def model_output_to_notes(
    output: Dict[str, np.array],
    onset_thresh: float,
    frame_thresh: float,
    infer_onsets: bool = True,
    min_note_len: int = 11,
    min_freq: Optional[float] = None,
    max_freq: Optional[float] = None,
    include_pitch_bends: bool = True,
    multiple_pitch_bends: bool = False,
    melodia_trick: bool = True,
    midi_tempo: float = 120,
):
    frames = output["note"]; onsets = output["onset"]; contours = output["contour"]
    T, F = frames.shape
    events_idx: List[Tuple[int, int, int, float, Optional[List[int]]]] = []
    active = None; s = 0
    for t in range(T):
        f_bin = int(np.argmax(frames[t])); val = float(frames[t, f_bin]); onset_val = float(onsets[t, f_bin])
        if active is None:
            if val >= frame_thresh and onset_val >= onset_thresh:
                active = f_bin; s = t
        else:
            if val < frame_thresh or f_bin != active:
                if t - s >= min_note_len:
                    midi_pitch = 21 + active
                    amp = float(np.max(frames[s:t, active]))
                    events_idx.append((s, t, midi_pitch, amp, None))
                active = None
    if active is not None and T - s >= min_note_len:
        midi_pitch = 21 + active; amp = float(np.max(frames[s:T, active])); events_idx.append((s, T, midi_pitch, amp, None))

    times_s = librosa.core.frames_to_time(np.arange(T), sr=AUDIO_SAMPLE_RATE, hop_length=AUDIO_N_SAMPLES // ANNOT_N_FRAMES)
    events = [(times_s[s], times_s[e-1] if e > 0 else times_s[e], p, a, None) for (s, e, p, a, _) in events_idx]
    midi = note_events_to_midi(events, multiple_pitch_bends, midi_tempo)
    return midi, events


def note_events_to_midi(note_events_time_seconds, multiple_pitch_bends: bool, midi_tempo: float = 120):
    m = pretty_midi.PrettyMIDI(initial_tempo=midi_tempo)
    inst = pretty_midi.Instrument(program=0)
    for s, e, p, amp, _ in note_events_time_seconds:
        vel = int(np.clip(20 + amp * 100, 1, 127))
        inst.notes.append(pretty_midi.Note(velocity=vel, pitch=int(p), start=float(s), end=float(e)))
    m.instruments.append(inst)
    return m

