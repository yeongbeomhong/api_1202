"""MIDI post-processing utilities for smoother playback"""
from pathlib import Path
from typing import Optional
import pretty_midi
import numpy as np


def smooth_bass_midi(
    midi_path: Path,
    output_path: Path,
    legato_overlap: float = 0.05,
    min_velocity: int = 70,
    max_velocity: int = 110,
    velocity_smoothing_window: int = 3,
) -> Path:
    """
    Post-process MIDI for smoother bass playback.

    Args:
        midi_path: Input MIDI file
        output_path: Output MIDI file
        legato_overlap: Overlap between consecutive notes (seconds) for legato effect
        min_velocity: Minimum velocity to ensure audible notes
        max_velocity: Maximum velocity to prevent harsh attacks
        velocity_smoothing_window: Window size for velocity smoothing

    Returns:
        Path to output MIDI file
    """
    midi = pretty_midi.PrettyMIDI(str(midi_path))

    for instrument in midi.instruments:
        if instrument.is_drum:
            continue

        # Sort notes by start time
        notes = sorted(instrument.notes, key=lambda n: n.start)

        if not notes:
            continue

        # 1. Extend note durations for legato effect
        for i, note in enumerate(notes):
            if i < len(notes) - 1:
                next_note = notes[i + 1]
                time_gap = next_note.start - note.end

                # If there's a small gap, extend the note to overlap with next note
                if 0 < time_gap < 0.2:  # Gap less than 200ms
                    note.end = next_note.start + legato_overlap
            else:
                # Last note: add a bit of sustain
                note.end = note.end + 0.3

        # 2. Smooth velocities with moving average
        if len(notes) >= velocity_smoothing_window:
            velocities = np.array([n.velocity for n in notes], dtype=float)

            # Apply moving average
            smoothed = np.convolve(
                velocities,
                np.ones(velocity_smoothing_window) / velocity_smoothing_window,
                mode='same'
            )

            # Apply to notes with constraints
            for i, note in enumerate(notes):
                note.velocity = int(np.clip(smoothed[i], min_velocity, max_velocity))
        else:
            # Just clamp velocities if not enough notes for smoothing
            for note in notes:
                note.velocity = int(np.clip(note.velocity, min_velocity, max_velocity))

        # 3. Add sustain pedal CC for even smoother playback (CC 64)
        # Add sustain ON at the beginning
        sustain_on = pretty_midi.ControlChange(number=64, value=127, time=0.0)
        instrument.control_changes.append(sustain_on)

        # Add sustain OFF at the end
        end_time = max(note.end for note in notes) if notes else midi.get_end_time()
        sustain_off = pretty_midi.ControlChange(number=64, value=0, time=end_time)
        instrument.control_changes.append(sustain_off)

        # Sort control changes by time
        instrument.control_changes.sort(key=lambda cc: cc.time)

    # Write output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    midi.write(str(output_path))

    return output_path


def analyze_midi_stats(midi_path: Path) -> dict:
    """Analyze MIDI file statistics for debugging"""
    midi = pretty_midi.PrettyMIDI(str(midi_path))

    stats = {
        "duration": midi.get_end_time(),
        "instruments": len(midi.instruments),
    }

    for idx, inst in enumerate(midi.instruments):
        notes = inst.notes
        if not notes:
            continue

        velocities = [n.velocity for n in notes]
        durations = [n.end - n.start for n in notes]
        gaps = [notes[i+1].start - notes[i].end for i in range(len(notes)-1) if i < len(notes)-1]

        stats[f"instrument_{idx}"] = {
            "program": inst.program,
            "is_drum": inst.is_drum,
            "note_count": len(notes),
            "velocity_range": (min(velocities), max(velocities)),
            "avg_velocity": np.mean(velocities),
            "duration_range": (min(durations), max(durations)),
            "avg_duration": np.mean(durations),
            "avg_gap": np.mean(gaps) if gaps else 0,
            "control_changes": len(inst.control_changes),
        }

    return stats
