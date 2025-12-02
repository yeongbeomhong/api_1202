# Voice-to-Instrument API (v1127)

**완전한 독립 실행 패키지** - 이 폴더만 있으면 모든 것이 작동합니다!

> ⚠️ **중요**: 이 패키지는 완전히 독립적입니다. 다른 폴더나 파일이 필요하지 않습니다.
> `external/` 폴더가 이미 포함되어 있으므로, 상위 디렉토리는 신경 쓰지 마세요.

Complete pipeline for converting humming/voice to realistic instrument audio with text-based effects control.

---

## 📦 이 패키지에 포함된 것

✅ **모든 코드** - `modules/` 폴더에 완전한 Python 코드
✅ **모든 모델** - `external/` 폴더에 DDSP, SF2, IR 파일 (1.2 GB)
✅ **모든 테스트** - 5개 테스트 스크립트 (`test_*.py`)
✅ **완전한 문서** - README, 가이드, 업데이트 노트

**총 크기**: 1.2 GB (압축 해제 후)

---

## Features

### Core Capabilities
- **DDSP Synthesis**: High-quality guitar and piano rendering
- **SF2 Fallback**: Other instruments (saxophone, violin, etc.) via SoundFont
- **Text-based FX**: Natural language control of effects and mood
  - Keywords: "metal", "distorted", "clean", "bright", "warm", "ambient", etc.
  - CLAP embeddings for smooth interpolation
  - 13 FX parameters (drive, EQ, reverb, delay, chorus, etc.)
- **Key Correction**: Chromatic/auto/hint modes with 3-source ensemble
- **Audio Improvements**:
  - Octave error detection and correction
  - Guitar realism (velocity curves, duration filtering)
  - Safe LUFS normalization (-14 LUFS target)
  - High-pitch artifact removal

### Technical Stack
- **Transcription**: BasicPitch (Spotify) - fast and accurate
- **Pitch Extraction**: CREPE + pYIN ensemble with confidence filtering
- **Effects**: Pedalboard (9-stage chain)
- **Key Detection**: KeyNet + Essentia + Librosa ensemble

## Quick Start

### 1. Installation

**IMPORTANT**: Use a virtual environment to avoid dependency conflicts:

```bash
# Extract package
tar -xzf shared_v2i_mvp_1124.tar.gz
cd shared_v2i_mvp_1124

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install Python dependencies (includes basic-pitch, crepe, etc.)
pip install -r requirements.txt

# Install system dependencies (for SF2 rendering - optional)
sudo apt-get install fluidsynth libfluidsynth-dev

# Verify all components are present
python3 verify_components.py
```

**Expected verification output**:
```
✅ All critical components are present!
```

### 2. Testing

Test the installation with provided test scripts:

```bash
# Test piano rendering (includes dynamic dry/wet selection)
python3 test_piano_pipeline_only.py

# Test guitar rendering (DDSP Guitar)
python3 test_guitar_pipeline_only.py

# Test bass rendering (SF2)
python3 test_bass_pipeline.py

# Test dynamic piano selection (requires piano test to run first)
python3 test_piano_dynamic_selection.py
```

**Note**: A sample audio file is included in `test_samples/sample_humming.wav`. Test outputs will be saved to `test_outputs/`.

**Expected output**:
```
✓ Piano rendering SUCCESS!
Renderer: sf2_piano
Duration: X.Xs
```

### 3. Basic Usage

```python
from api import convert_voice_to_instrument

# Convert humming to metal guitar
result = convert_voice_to_instrument(
    audio_path="humming.wav",
    instrument="guitar",
    text_prompt="high gain metal guitar with tight scooped distorted tone",
    output_dir="outputs/"
)

print(f"Generated audio: {result['audio']}")
print(f"Notes detected: {result['note_count']}")
print(f"Key: {result['key_detected']}")
```

### 4. CLI Usage

```bash
# Metal guitar
python api.py humming.wav -i guitar -t "metal distorted heavy tight" -o output/

# Clean guitar with reverb
python api.py humming.wav -i guitar -t "clean bright reverb hall" -o output/

# Jazz saxophone
python api.py humming.wav -i saxophone -t "smooth jazz warm" -o output/

# With key hint
python api.py humming.wav -i guitar -t "rock" --key-mode hint --key-hint "Am"
```

## API Reference

### VoiceToInstrumentAPI

```python
class VoiceToInstrumentAPI:
    def __init__(
        self,
        key_mode: Literal["chromatic", "auto", "hint", "off"] = "chromatic",
        key_hint: Optional[str] = None,
    ):
        """
        Initialize API.

        Args:
            key_mode: Key correction mode
                - "chromatic": Snap to 12-tone scale (default)
                - "auto": Automatic key detection
                - "hint": Use provided key hint
                - "off": No correction
            key_hint: Key hint (e.g., "C", "Am") when key_mode="hint"
        """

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
            audio_path: Input audio file path
            instrument: "guitar", "piano", "saxophone", "violin", etc.
            text_prompt: Text description for FX/mood
            output_dir: Output directory (default: ./outputs)

        Returns:
            {
                "audio": Path to generated audio,
                "midi": Path to MIDI file,
                "midi_keycorr": Path to key-corrected MIDI,
                "note_count": Number of notes detected,
                "key_detected": Detected/corrected key,
                "timings": Processing timings dict,
                "fx_params": Applied FX parameters,
                "preset": Selected preset name,
            }
        """
```

## Text Prompt Examples

### Guitar Styles

| Style | Text Prompt |
|-------|-------------|
| Nu-metal (Korn) | `"high gain metal guitar with tight scooped distorted tone dark heavy"` |
| Nu-metal (Limp Bizkit) | `"high gain metal guitar with punchy distorted crunchy tone"` |
| Clean | `"clean bright guitar with reverb hall"` |
| Rock | `"rock guitar with crunch overdrive"` |
| Jazz | `"jazz guitar warm mellow chorus"` |
| Ambient | `"ambient guitar with delay reverb shimmer"` |

### Other Instruments

| Instrument | Text Prompt |
|------------|-------------|
| Saxophone | `"smooth jazz saxophone warm"` |
| Piano | `"piano bright hall reverb"` |
| Violin | `"violin warm legato"` |

### FX Keywords (45 total)

**Tone/Space**: airy, bright, warm, dark, wet, dry, ambient, hall, plate, shimmer

**Drive/Dynamics**: punchy, soft, distorted, overdrive, crunchy, metal, lofi, tape, vintage

**Modulation/Delay**: chorus, phaser, flanger, delay, echo, slapback

**Metal Helpers**: tight, scooped

**Filters**: wide, narrow

## Advanced Usage

### Custom FX Parameters

```python
import os

# Extreme distortion
os.environ["DIST_PREGAIN_DB"] = "18.0"  # DDSP internal gain (default: 8.0)
os.environ["TEXT_KEYWORD_SCALE"] = "1.5"  # Keyword delta amplification

# Custom IR profile
os.environ["IR_PROFILE"] = "catharsis"  # Metal cabinet IR

result = convert_voice_to_instrument(
    audio_path="humming.wav",
    instrument="guitar",
    text_prompt="metal distorted tight scooped",
)
```

### Batch Processing

```python
from api import VoiceToInstrumentAPI
from pathlib import Path

api = VoiceToInstrumentAPI(key_mode="chromatic")

audio_files = Path("inputs/").glob("*.wav")
for audio_file in audio_files:
    result = api.convert(
        audio_path=audio_file,
        instrument="guitar",
        text_prompt="clean bright",
        output_dir=f"outputs/{audio_file.stem}",
    )
    print(f"✓ {audio_file.name} -> {result['audio']}")
```

## Architecture

### Pipeline Flow

```
Input Audio (WAV)
    ↓
1. Preprocessing (16kHz mono, noise gate)
    ↓
2. Pitch Extraction (CREPE + pYIN)
    ↓
3. Octave Error Correction (median filter)
    ↓
4. MIDI Transcription (BasicPitch)
    ↓
5. Quantization (50ms min duration)
    ↓
6. Key Correction (chromatic/auto/hint)
    ↓
7. Guitar Realism (velocity curves, duration filter)
    ↓
8. DDSP/SF2 Rendering
    ↓
9. FX Chain (9 stages)
    ↓
10. LUFS Normalization
    ↓
Output Audio (WAV)
```

### FX Chain (Pedalboard)

```
1. HighpassFilter (60-120Hz)
2. LowpassFilter (5k-12kHz)
3. Gain (optional)
4. Compressor (threshold + ratio)
5. Distortion (0-18dB drive)
6. Chorus (optional, LFO-based)
7. Delay (optional, with feedback)
8. Reverb (always on, room + mix)
9. Limiter (always on, -1dBFS ceiling)
```

### Text → FX Mapping (3-tier)

```
1. Preset (keyword → base params)
   ↓
2. CLAP Deltas (embedding → anchor similarity)
   ↓
3. Keyword Deltas (direct lookup)
   ↓
Final FX Parameters (clamped)
```

## External Dependencies

Required in `external/` directory:

```
external/
├── ddsp_guitar/
│   ├── checkpoints/
│   │   └── unified.ckpt      # DDSP guitar model
│   └── synth.py
├── ddsp_piano/
│   └── synthesize_midi_file.py
├── sf2/
│   └── FluidR3_GM.sf2        # General MIDI soundfont
└── irs/
    ├── catharsis/            # Metal cabinet IRs
    ├── guitarhack/           # Rock cabinet IRs
    └── kalthallen/           # High-gain cabinet IRs
```

Run `python setup_external.py` to download automatically.

## Improvements (v1121)

### From v1107

1. **Octave Error Correction**: Median filter + confidence-based outlier detection
2. **Guitar Realism**: Style-based velocity curves, short note removal, slide merging
3. **Safe Normalization**: LUFS-based (-14 target) with peak limiting (-1dBFS)
4. **Extreme Distortion**: 18dB DDSP pregain + 12dB pedalboard drive (30dB total)
5. **Postprocessing Optimization**: 50ms unified min duration, 10ms overlap trim
6. **SF2 Integration**: Automatic fallback for non-guitar/piano instruments

### Key Metrics

- **Transcription Speed**: 0.148s avg (BasicPitch)
- **Note Accuracy**: 18.5 notes avg on HumTrans
- **Min Playable Duration**: 50ms (guitar fingering limit)
- **Overlap Rate**: 0% (after 10ms trim)

## Troubleshooting

### Component Verification

If the API falls back to MIDI/piano or produces low-quality output, verify all components:

```bash
python3 verify_components.py
```

This checks:
- DDSP guitar checkpoint (79MB)
- SF2 soundfont (148MB)
- BasicPitch ONNX model (8MB)
- Python packages (torch, pedalboard, etc.)
- System dependencies (fluidsynth)

For detailed troubleshooting, see [TROUBLESHOOTING_DEPLOYMENT.md](TROUBLESHOOTING_DEPLOYMENT.md).

### FluidSynth Not Found

SF2 rendering requires FluidSynth:

```bash
sudo apt-get install fluidsynth libfluidsynth-dev
```

If installation fails, the pipeline automatically falls back to DDSP for all instruments.

### CUDA Out of Memory

Reduce batch size or use CPU:

```python
import os
os.environ["CUDA_VISIBLE_DEVICES"] = ""  # Force CPU
```

### Import Errors

Ensure all modules are in path:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "modules"))
```

## Performance

Tested on HumTrans dataset (8 samples):

| Stage | Time (avg) | Notes |
|-------|-----------|-------|
| Preprocessing | 0.12s | Noise gate + resample |
| Pitch extraction | 0.85s | CREPE + pYIN |
| Transcription | 0.15s | BasicPitch |
| Key correction | 0.08s | 3-source ensemble |
| DDSP render | 2.50s | Guitar synthesis |
| FX chain | 0.35s | Pedalboard |
| **Total** | **4.05s** | End-to-end |

## License

MIT License - see LICENSE file.

## Citation

If you use this in research, please cite:

```bibtex
@software{voice2instrument_v1121,
  title={Voice-to-Instrument API},
  author={Your Name},
  year={2024},
  version={1121},
  url={https://github.com/yourusername/voice2instrument}
}
```

## Contact

For issues or questions, please open a GitHub issue or contact: your.email@example.com
