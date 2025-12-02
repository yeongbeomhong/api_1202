#!/usr/bin/env python3
"""
Test script for Voice-to-Instrument API.
Runs quick validation to ensure everything is working.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Test import
try:
    from api import VoiceToInstrumentAPI, convert_voice_to_instrument
    print("✓ API imported successfully")
except ImportError as e:
    print(f"✗ Failed to import API: {e}")
    sys.exit(1)

# Check for test audio
# Test audio directory - update this path for your environment
test_audio_dir = Path.home() / "melodizr" / "v2i" / "data" / "HumTrans" / "wav_data_sync_with_midi"
# Alternative: Use included test examples if HumTrans data not available
if not test_audio_dir.exists():
    test_audio_dir = Path(__file__).parent / "test_examples"
if not test_audio_dir.exists():
    test_audio_dir = Path("test_examples")

test_files = list(test_audio_dir.glob("*.wav"))
if not test_files:
    print("⚠️ No test audio files found.")
    print("   Please place a WAV file in test_examples/ or specify path.")
    sys.exit(1)

test_audio = test_files[0]
print(f"✓ Using test audio: {test_audio.name}")

# Test configurations
test_cases = [
    {
        "name": "Metal Guitar",
        "instrument": "guitar",
        "text": "high gain metal guitar with tight scooped distorted tone",
    },
    {
        "name": "Clean Guitar",
        "instrument": "guitar",
        "text": "clean bright guitar with reverb",
    },
]

print("\n" + "=" * 80)
print("Running API Tests")
print("=" * 80)

results = []

for i, case in enumerate(test_cases, 1):
    print(f"\n[Test {i}/{len(test_cases)}] {case['name']}")
    print(f"  Instrument: {case['instrument']}")
    print(f"  Text: \"{case['text']}\"")

    try:
        result = convert_voice_to_instrument(
            audio_path=test_audio,
            instrument=case['instrument'],
            text_prompt=case['text'],
            output_dir=f"test_outputs/{case['name'].lower().replace(' ', '_')}",
        )

        print(f"\n  ✓ Success!")
        print(f"    Audio: {result['audio']}")
        print(f"    MIDI: {result['midi_keycorr']}")
        print(f"    Notes: {result['note_count']}")
        print(f"    Key: {result['key_detected']}")
        print(f"    Preset: {result['preset']}")

        # Show FX params
        if result.get('fx_params'):
            fx = result['fx_params']
            print(f"    FX: drive={fx.get('drive_db', 0):.1f}dB, "
                  f"reverb={fx.get('reverb_mix', 0):.2f}, "
                  f"eq_low={fx.get('eq_low_db', 0):.1f}dB, "
                  f"eq_high={fx.get('eq_high_db', 0):.1f}dB")

        results.append({"case": case['name'], "success": True, "result": result})

    except Exception as e:
        print(f"\n  ✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        results.append({"case": case['name'], "success": False, "error": str(e)})

# Summary
print("\n" + "=" * 80)
print("Test Summary")
print("=" * 80)

success_count = sum(1 for r in results if r['success'])
total_count = len(results)

print(f"Passed: {success_count}/{total_count}")

for r in results:
    status = "✓" if r['success'] else "✗"
    print(f"  {status} {r['case']}")

if success_count == total_count:
    print("\n🎉 All tests passed! API is ready to use.")
else:
    print("\n⚠️ Some tests failed. Check error messages above.")
    sys.exit(1)
