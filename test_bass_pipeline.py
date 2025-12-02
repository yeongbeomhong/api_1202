#!/usr/bin/env python3
"""Test Bass rendering through full pipeline with SF2"""
import sys
import os
from pathlib import Path

# CRITICAL: Set LD_LIBRARY_PATH BEFORE any imports
os.environ['LD_LIBRARY_PATH'] = f"{Path.home()}/miniforge3/lib:{os.environ.get('LD_LIBRARY_PATH', '')}"

# Restart Python with correct LD_LIBRARY_PATH if not set
if 'RESTARTED' not in os.environ:
    os.environ['RESTARTED'] = '1'
    os.execve(sys.executable, [sys.executable] + sys.argv, os.environ)

src_dir = Path(__file__).parent / "src"
sys.path.insert(0, str(src_dir))

from pipeline_full_withpiano import FullV2IPipeline

def main():
    print("="*80)
    print("BASS PIPELINE TEST - Full Process with SF2")
    print("="*80)

    # Use relative paths
    SCRIPT_DIR = Path(__file__).resolve().parent
    test_audio = SCRIPT_DIR / "test_samples" / "sample_humming.wav"
    output_dir = SCRIPT_DIR / "test_outputs" / "bass"
    output_dir.mkdir(parents=True, exist_ok=True)

    if not test_audio.exists():
        print(f"\n❌ Test audio not found: {test_audio}")
        print(f"Please add a test audio file to: {SCRIPT_DIR / 'test_samples'}/")
        return 1

    print(f"\nInput: {test_audio.name}")
    print(f"Output: {output_dir}\n")

    print("[Bass] Full Pipeline Test...")
    print("  Steps: Audio → Basic Pitch → MIDI → SF2 Bass")
    print("-" * 80)

    try:
        pipeline = FullV2IPipeline()
        result = pipeline.run(
            test_audio,
            output_dir,
            instrument="bass"
        )

        print(f"\n✓ Bass rendering SUCCESS!")
        print(f"\nResults:")
        output_path = result.get('output_audio_path', 'N/A')
        print(f"  Output file: {output_path}")
        print(f"  Renderer: {result.get('renderer_type', 'N/A')}")
        print(f"  Duration: {result.get('duration', 'N/A')}s")

        # Check file size
        if output_path != 'N/A':
            output_file = Path(output_path)
            if output_file.exists():
                size_mb = output_file.stat().st_size / (1024 * 1024)
                print(f"  File size: {size_mb:.2f} MB")

                if size_mb > 0.5:
                    print(f"\n  🎸 SF2 Bass rendering detected!")
                else:
                    print(f"\n  ⚠️  Small file - possibly fallback")

    except Exception as e:
        print(f"\n✗ Bass rendering FAILED: {e}")
        import traceback
        traceback.print_exc()

    print(f"\n{'='*80}")
    print("TEST COMPLETE")
    print(f"{'='*80}")

if __name__ == "__main__":
    main()
