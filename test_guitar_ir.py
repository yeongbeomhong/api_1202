#!/usr/bin/env python3
"""
Test script to verify Cabinet IR is being applied to guitar rendering.

Compares guitar output WITH IR vs WITHOUT IR.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from modules.ddsp_renderer_withpiano import GuitarRendererImpl
import soundfile as sf
import numpy as np


def test_guitar_ir():
    """Test guitar rendering with and without IR"""

    # Setup - use relative paths
    SCRIPT_DIR = Path(__file__).resolve().parent
    midi_path = SCRIPT_DIR / "test_outputs" / "guitar" / "sample_humming_base.mid"
    output_dir = SCRIPT_DIR / "test_outputs" / "guitar_ir"
    output_dir.mkdir(parents=True, exist_ok=True)

    if not midi_path.exists():
        print(f"❌ MIDI file not found: {midi_path}")
        print("Run test_guitar_pipeline_only.py first to generate MIDI")
        return

    print("=" * 80)
    print("Testing Guitar Cabinet IR Application")
    print("=" * 80)
    print()
    print(f"MIDI file: {midi_path.name}")
    print()

    # Initialize renderer
    renderer = GuitarRendererImpl()

    # Test 1: Render WITH IR (default)
    print("Test 1: Rendering WITH Cabinet IR (default)")
    output_with_ir = output_dir / "guitar_with_ir.wav"
    try:
        path_with_ir, meta_with_ir = renderer.render(
            midi_path=midi_path,
            output_path=output_with_ir,
            apply_ir=True  # Enable IR
        )

        # Load audio to check
        audio_with_ir, sr_with_ir = sf.read(str(path_with_ir))
        size_with_ir = path_with_ir.stat().st_size

        print(f"  ✅ Success!")
        print(f"  Output: {path_with_ir.name}")
        print(f"  Size: {size_with_ir / 1024 / 1024:.2f} MB")
        print(f"  Duration: {len(audio_with_ir) / sr_with_ir:.2f}s")
        print(f"  Sample rate: {sr_with_ir} Hz")
        print(f"  Peak level: {np.abs(audio_with_ir).max():.3f}")

        if "ir" in meta_with_ir:
            print(f"  IR applied: ✅ YES")
            print(f"    IR file: {meta_with_ir['ir']['ir_file']}")
            print(f"    IR type: {meta_with_ir['ir']['ir_type']}")
        else:
            print(f"  IR applied: ❌ NO")

        print()
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return

    # Test 2: Render WITHOUT IR
    print("Test 2: Rendering WITHOUT Cabinet IR")
    output_without_ir = output_dir / "guitar_without_ir.wav"
    try:
        path_without_ir, meta_without_ir = renderer.render(
            midi_path=midi_path,
            output_path=output_without_ir,
            apply_ir=False  # Disable IR
        )

        # Load audio to check
        audio_without_ir, sr_without_ir = sf.read(str(path_without_ir))
        size_without_ir = path_without_ir.stat().st_size

        print(f"  ✅ Success!")
        print(f"  Output: {path_without_ir.name}")
        print(f"  Size: {size_without_ir / 1024 / 1024:.2f} MB")
        print(f"  Duration: {len(audio_without_ir) / sr_without_ir:.2f}s")
        print(f"  Sample rate: {sr_without_ir} Hz")
        print(f"  Peak level: {np.abs(audio_without_ir).max():.3f}")

        if "ir" in meta_without_ir:
            print(f"  IR applied: ✅ YES (unexpected!)")
        else:
            print(f"  IR applied: ❌ NO (expected)")

        print()
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return

    # Compare
    print("=" * 80)
    print("Comparison")
    print("=" * 80)
    print()

    # Calculate difference
    if len(audio_with_ir) == len(audio_without_ir):
        diff = audio_with_ir - audio_without_ir
        diff_rms = np.sqrt(np.mean(diff**2))

        print(f"Audio length: {len(audio_with_ir)} samples (same ✅)")
        print(f"Difference RMS: {diff_rms:.6f}")

        if diff_rms > 0.001:
            print(f"  → IR is MAKING A DIFFERENCE ✅")
        else:
            print(f"  → IR has NO EFFECT ❌ (files are identical)")
    else:
        print(f"Audio length: WITH IR = {len(audio_with_ir)}, WITHOUT IR = {len(audio_without_ir)}")
        print(f"  → Different lengths ⚠️")

    print()
    print(f"File size WITH IR:    {size_with_ir / 1024 / 1024:.2f} MB")
    print(f"File size WITHOUT IR: {size_without_ir / 1024 / 1024:.2f} MB")

    print()
    print("=" * 80)
    print("Summary")
    print("=" * 80)
    print()

    if "ir" in meta_with_ir and "ir" not in meta_without_ir:
        print("✅ IR system is working correctly!")
        print(f"   IR file used: {meta_with_ir['ir']['ir_file']}")
        print(f"   IR type: {meta_with_ir['ir']['ir_type']}")
    elif "ir" in meta_with_ir and "ir" in meta_without_ir:
        print("❌ IR is being applied even when apply_ir=False!")
    elif "ir" not in meta_with_ir:
        print("❌ IR is NOT being applied even when apply_ir=True!")

    print()
    print(f"Output directory: {output_dir}")
    print("Listen to both files to hear the difference:")
    print(f"  WITH IR:    {output_with_ir.name}")
    print(f"  WITHOUT IR: {output_without_ir.name}")


if __name__ == "__main__":
    test_guitar_ir()
