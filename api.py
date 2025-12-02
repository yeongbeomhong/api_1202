#!/usr/bin/env python3
"""
Voice-to-Instrument API (v1121)
Complete pipeline for converting humming/voice to instrument audio with text-based FX control.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, Dict, Any, Literal

# Add modules to path
sys.path.insert(0, str(Path(__file__).parent / "modules"))

from pipeline_full import FullV2IPipeline


class VoiceToInstrumentAPI:
    """
    API for Voice-to-Instrument synthesis with text-based effects.

    Features:
    - DDSP-based guitar/piano synthesis
    - SF2-based other instruments (saxophone, violin, etc.)
    - Text-based FX mapping (CLAP + keyword)
    - Chromatic/key-hint/auto key correction
    - Octave error detection
    - Guitar realism improvements
    - Safe audio normalization

    Example:
        >>> api = VoiceToInstrumentAPI()
        >>> result = api.convert(
        ...     audio_path="humming.wav",
        ...     instrument="guitar",
        ...     text_prompt="high gain metal guitar with tight scooped tone",
        ...     output_dir="output/"
        ... )
        >>> print(result["audio"])  # Path to generated audio
    """

    def __init__(
        self,
        key_mode: Literal["chromatic", "auto", "hint", "off"] = "chromatic",
        key_hint: Optional[str] = None,
    ):
        """
        Initialize API.

        Args:
            key_mode: Key correction mode
                - "chromatic": Snap to 12-tone chromatic scale (no key detection)
                - "auto": Automatic key detection using 3-source ensemble
                - "hint": Use provided key hint
                - "off": No key correction
            key_hint: Key hint (e.g., "C", "Am") when key_mode="hint"
        """
        self.key_mode = key_mode
        self.key_hint = key_hint

    def convert(
        self,
        audio_path: str | Path,
        instrument: str = "guitar",
        text_prompt: Optional[str] = None,
        output_dir: Optional[str | Path] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Convert voice/humming to instrument audio.

        Args:
            audio_path: Path to input audio file (WAV)
            instrument: Target instrument ("guitar", "piano", "saxophone", "violin", etc.)
            text_prompt: Text description for FX/mood
                Examples:
                - "high gain metal guitar with tight scooped distorted tone"
                - "clean bright guitar with reverb"
                - "smooth jazz saxophone"
                - "ambient hall reverb"
            output_dir: Output directory (default: ./outputs)
            **kwargs: Additional pipeline arguments

        Returns:
            Dictionary with:
                - audio: Path to generated audio
                - midi: Path to MIDI file
                - midi_keycorr: Path to key-corrected MIDI
                - note_count: Number of notes
                - key_detected: Detected/corrected key
                - timings: Processing timings

        Raises:
            FileNotFoundError: If audio_path doesn't exist
            ValueError: If invalid parameters
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        if output_dir is None:
            output_dir = Path("./outputs") / audio_path.stem
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Create pipeline
        pipeline = FullV2IPipeline(
            text_prompt=text_prompt,
            key_mode=self.key_mode,
            key_hint=self.key_hint,
        )

        # Run conversion
        summary = pipeline.run(
            audio_path=audio_path,
            output_dir=output_dir,
            instrument=instrument,
            **kwargs,
        )

        return {
            "audio": summary.get("rendered_audio"),
            "midi": summary.get("midi"),
            "midi_keycorr": summary.get("midi_keycorr"),
            "note_count": summary.get("note_count"),
            "key_detected": summary.get("key_result", {}).get("tonic"),
            "timings": summary.get("timings"),
            "fx_params": summary.get("fx_params"),
            "preset": summary.get("preset"),
        }


def convert_voice_to_instrument(
    audio_path: str | Path,
    instrument: str = "guitar",
    text_prompt: Optional[str] = None,
    output_dir: Optional[str | Path] = None,
    key_mode: str = "chromatic",
    key_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Convenience function for single conversion.

    Args:
        audio_path: Path to input audio
        instrument: Target instrument
        text_prompt: Text description for FX
        output_dir: Output directory
        key_mode: Key correction mode
        key_hint: Key hint (when key_mode="hint")

    Returns:
        Conversion result dictionary

    Example:
        >>> result = convert_voice_to_instrument(
        ...     "humming.wav",
        ...     instrument="guitar",
        ...     text_prompt="metal distorted heavy",
        ... )
    """
    api = VoiceToInstrumentAPI(key_mode=key_mode, key_hint=key_hint)
    return api.convert(
        audio_path=audio_path,
        instrument=instrument,
        text_prompt=text_prompt,
        output_dir=output_dir,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Voice-to-Instrument API")
    parser.add_argument("audio", help="Input audio file")
    parser.add_argument("-i", "--instrument", default="guitar", help="Target instrument")
    parser.add_argument("-t", "--text", help="Text prompt for FX/mood")
    parser.add_argument("-o", "--output", help="Output directory")
    parser.add_argument("-k", "--key-mode", default="chromatic",
                       choices=["chromatic", "auto", "hint", "off"])
    parser.add_argument("--key-hint", help="Key hint (e.g., 'C', 'Am')")

    args = parser.parse_args()

    result = convert_voice_to_instrument(
        audio_path=args.audio,
        instrument=args.instrument,
        text_prompt=args.text,
        output_dir=args.output,
        key_mode=args.key_mode,
        key_hint=args.key_hint,
    )

    print(f"✅ Conversion complete!")
    print(f"   Audio: {result['audio']}")
    print(f"   MIDI: {result['midi_keycorr']}")
    print(f"   Notes: {result['note_count']}")
    print(f"   Key: {result['key_detected']}")
