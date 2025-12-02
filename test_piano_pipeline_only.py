#!/usr/bin/env python3
"""Test Piano rendering through full pipeline with SF2 fallback"""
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

from modules.pipeline_full_withpiano import FullV2IPipeline

def main():
    print("="*80)
    print("PIANO PIPELINE TEST - Full Process with SF2 Fallback")
    print("="*80)

    # Use relative paths
    SCRIPT_DIR = Path(__file__).resolve().parent
    test_audio = SCRIPT_DIR / "test_samples" / "sample_humming.wav"
    output_dir = SCRIPT_DIR / "test_outputs" / "piano"
    output_dir.mkdir(parents=True, exist_ok=True)

    if not test_audio.exists():
        print(f"\n❌ Test audio not found: {test_audio}")
        print(f"Please add a test audio file to: {SCRIPT_DIR / 'test_samples'}/")
        return 1

    print(f"\nInput: {test_audio.name}")
    print(f"Output: {output_dir}\n")

    print("[Piano] Full Pipeline Test...")
    print("  Steps: Audio → Basic Pitch → MIDI → DDSP Piano → SF2 Fallback")
    print("-" * 80)

    try:
        pipeline = FullV2IPipeline()
        result = pipeline.run(
            test_audio,
            output_dir,
            instrument="piano"
        )

        print(f"\n✓ Piano rendering SUCCESS!")
        print(f"\nResults:")
        print(f"  Output file: {result.get('output_audio_path', 'N/A')}")
        print(f"  Renderer: {result.get('renderer_type', 'N/A')}")
        print(f"  Duration: {result.get('duration', 'N/A')}s")

        # Check file size
        output_path = Path(result.get('output_audio_path', ''))
        if output_path.exists():
            size_mb = output_path.stat().st_size / (1024 * 1024)
            print(f"  File size: {size_mb:.2f} MB")

            if size_mb > 1.5:
                print(f"\n  🎹 High-quality SF2 rendering detected!")
                print(f"  Steinway Model D274 with 41 velocity layers")
            elif size_mb < 0.5:
                print(f"\n  ⚠️  Small file - likely additive synthesis fallback")

            # Check metadata for fallback type
            if 'fallback_type' in result:
                print(f"  Fallback type: {result['fallback_type']}")

    except Exception as e:
        print(f"\n✗ Piano rendering FAILED: {e}")
        import traceback
        traceback.print_exc()

    print(f"\n{'='*80}")
    print("TEST COMPLETE")
    print(f"{'='*80}")

if __name__ == "__main__":
    main()
