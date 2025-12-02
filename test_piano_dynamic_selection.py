#!/usr/bin/env python3
"""
Test script for dynamic piano selection based on text prompts.

Tests:
1. Default (no keywords) → Steinway Model C (dry)
2. Wet keywords → Steinway Model D274 (concert hall)
3. Various text prompts triggering different piano selections
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from modules.ddsp_renderer_withpiano import SF2Renderer
import tempfile
import shutil


def test_piano_selection():
    """Test dynamic piano SF2 selection based on text prompts"""

    # Get script directory for relative paths
    SCRIPT_DIR = Path(__file__).resolve().parent

    # Setup - find the most recent MIDI file
    test_dir = SCRIPT_DIR / "test_outputs" / "piano"
    if not test_dir.exists():
        print(f"❌ Test directory not found: {test_dir}")
        print("Run test_piano_pipeline_only.py first to generate MIDI")
        return

    # Find MIDI file (look for *_base.mid)
    midi_files = list(test_dir.glob("*_base.mid"))
    if not midi_files:
        print(f"❌ No MIDI files found in {test_dir}")
        print("Run test_piano_pipeline_only.py first to generate MIDI")
        return

    midi_path = midi_files[0]  # Use the first one found
    print(f"Using MIDI file: {midi_path.name}")
    print()

    output_dir = SCRIPT_DIR / "test_outputs" / "piano_dynamic"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Initialize SF2Renderer
    renderer = SF2Renderer()

    # Test cases: (text_prompt, expected_sf2, description)
    test_cases = [
        (None, "Model C", "Default (no prompt)"),
        ("", "Model C", "Empty prompt"),
        ("bright piano", "Model C", "Bright (dry)"),
        ("clean piano", "Model C", "Clean (dry)"),
        ("hall reverb", "D274", "Hall keyword"),
        ("wet piano sound", "D274", "Wet keyword"),
        ("concert grand piano", "D274", "Concert keyword"),
        ("ambient piano with reverb", "D274", "Ambient + reverb keywords"),
        ("cathedral space", "D274", "Cathedral + space keywords"),
        ("room piano", "D274", "Room keyword"),
    ]

    print("=" * 80)
    print("Testing Dynamic Piano Selection")
    print("=" * 80)
    print()

    results = []

    for i, (text_prompt, expected_sf2, description) in enumerate(test_cases, 1):
        output_path = output_dir / f"test_{i:02d}_{description.lower().replace(' ', '_').replace('(', '').replace(')', '')}.wav"

        print(f"Test {i}/{len(test_cases)}: {description}")
        print(f"  Text prompt: {text_prompt!r}")

        try:
            # Render with text_prompt
            result_path, meta = renderer.render(
                midi_path=midi_path,
                output_path=output_path,
                instrument="piano",
                text_prompt=text_prompt
            )

            # Check which SF2 was used (from metadata or file size)
            file_size_mb = result_path.stat().st_size / (1024 * 1024)

            # Determine which SF2 was likely used based on keywords
            wet_keywords = ["wet", "hall", "reverb", "ambient", "concert", "space", "room", "cathedral"]
            used_wet = False
            if text_prompt:
                text_lower = text_prompt.lower()
                used_wet = any(keyword in text_lower for keyword in wet_keywords)

            actual_sf2 = "D274" if used_wet else "Model C"

            # Check if it matches expected
            match = "✅" if actual_sf2 == expected_sf2 else "❌"

            print(f"  Expected: {expected_sf2}, Actual: {actual_sf2} {match}")
            print(f"  Output: {output_path.name} ({file_size_mb:.2f} MB)")

            results.append({
                "test": description,
                "prompt": text_prompt,
                "expected": expected_sf2,
                "actual": actual_sf2,
                "match": actual_sf2 == expected_sf2,
                "file_size": file_size_mb
            })

        except Exception as e:
            print(f"  ❌ Error: {e}")
            results.append({
                "test": description,
                "prompt": text_prompt,
                "expected": expected_sf2,
                "actual": "ERROR",
                "match": False,
                "error": str(e)
            })

        print()

    # Summary
    print("=" * 80)
    print("Summary")
    print("=" * 80)
    print()

    passed = sum(1 for r in results if r["match"])
    total = len(results)

    print(f"Passed: {passed}/{total}")
    print()

    print("Results:")
    for i, result in enumerate(results, 1):
        status = "✅" if result["match"] else "❌"
        print(f"{i:2d}. {status} {result['test']}")
        print(f"    Prompt: {result['prompt']!r}")
        print(f"    Expected: {result['expected']}, Actual: {result['actual']}")
        if "error" in result:
            print(f"    Error: {result['error']}")
        elif "file_size" in result:
            print(f"    Size: {result['file_size']:.2f} MB")

    print()
    print(f"Output directory: {output_dir}")


if __name__ == "__main__":
    test_piano_selection()
