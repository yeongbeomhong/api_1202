#!/usr/bin/env python3
"""
Component Verification Script
Checks if all required files and dependencies are present.
"""

import sys
from pathlib import Path

def check_file(path_str, expected_size_mb=None, critical=True):
    """Check if file exists and optionally verify size."""
    path = Path(path_str)
    if path.exists():
        size_mb = path.stat().st_size / (1024 * 1024)
        status = "✅"
        if expected_size_mb and size_mb < expected_size_mb * 0.9:
            status = "⚠️"
            print(f"   {status} Found: {size_mb:.1f}MB (expected ~{expected_size_mb}MB - may be corrupt)")
        else:
            print(f"   {status} Found: {size_mb:.1f}MB")
        return True
    else:
        status = "❌" if critical else "⚠️"
        print(f"   {status} Missing: {path}")
        if critical:
            print(f"       → Critical component missing!")
        return False

def check_directory(path_str, file_pattern="*.wav"):
    """Check if directory exists and count files."""
    path = Path(path_str)
    if path.exists() and path.is_dir():
        files = list(path.glob(file_pattern))
        print(f"   ✅ Found: {len(files)} files")
        return len(files) > 0
    else:
        print(f"   ⚠️  Missing: {path}")
        return False

def check_python_package(package_name, import_name=None):
    """Check if Python package is installed."""
    if import_name is None:
        import_name = package_name

    try:
        module = __import__(import_name)
        version = getattr(module, '__version__', 'unknown')
        print(f"   ✅ {package_name}: {version}")
        return True
    except ImportError:
        print(f"   ❌ {package_name}: Not installed")
        print(f"       → Install: pip install {package_name}")
        return False

def main():
    print("=" * 70)
    print("Voice-to-Instrument API - Component Verification")
    print("=" * 70)

    all_ok = True

    # 1. Check DDSP checkpoint (CRITICAL)
    print("\n[1/8] DDSP Guitar Checkpoint (CRITICAL for guitar synthesis):")
    if not check_file("external/ddsp_guitar/checkpoints/unified.ckpt", expected_size_mb=79):
        all_ok = False
        print("       → Solution: Copy from original server or download from source")

    # 2. Check SF2 soundfont
    print("\n[2/8] FluidR3_GM SoundFont (for saxophone/violin):")
    if not check_file("external/sf2/FluidR3_GM.sf2", expected_size_mb=148, critical=False):
        print("       → Solution: Download from https://archive.org/download/fluidr3-gm-gs_2016-07-02/FluidR3_GM.sf2")
        print("       → Note: Not critical - will fallback to DDSP")

    # 3. Check BasicPitch (third_party or ONNX)
    print("\n[3/8] BasicPitch Transcription (CRITICAL for transcription):")
    third_party_bp = Path("third_party/basic_pitch")
    onnx_bp = Path("models/basic_pitch_nmp.onnx")

    if third_party_bp.exists():
        py_files = list(third_party_bp.glob("*.py"))
        print(f"   ✅ third_party/basic_pitch: {len(py_files)} Python files")
    elif onnx_bp.exists() and onnx_bp.stat().st_size > 1_000_000:  # >1MB
        size_mb = onnx_bp.stat().st_size / (1024 * 1024)
        print(f"   ✅ BasicPitch ONNX: {size_mb:.1f}MB")
    else:
        print(f"   ❌ BasicPitch: Not found")
        print(f"       → Solution: Ensure third_party/basic_pitch directory is present")
        all_ok = False

    # 4. Check Cabinet IRs
    print("\n[4/8] Cabinet Impulse Responses (for metal/rock tones):")
    ir_profiles = ["catharsis", "guitarhack", "kalthallen"]
    for profile in ir_profiles:
        ir_dir = Path(f"external/irs/{profile}")
        if ir_dir.exists():
            wav_files = list(ir_dir.glob("*.wav"))
            print(f"   ✅ {profile}: {len(wav_files)} IR files")
        else:
            print(f"   ⚠️  {profile}: Directory not found (optional)")

    # 5. Check Python packages (Critical)
    print("\n[5/8] Python Dependencies (Critical):")
    critical_packages = [
        ("torch", "torch"),
        ("pytorch-lightning", "pytorch_lightning"),
        ("pedalboard", "pedalboard"),
        ("onnxruntime", "onnxruntime"),
        ("basic-pitch", "basic_pitch"),
        ("crepe", "crepe"),
    ]

    for pkg_name, import_name in critical_packages:
        if not check_python_package(pkg_name, import_name):
            all_ok = False

    # 6. Check optional Python packages
    print("\n[6/8] Optional Python Dependencies:")
    optional_packages = [
        ("pyfluidsynth", "pyfluidsynth"),
    ]

    for pkg_name, import_name in optional_packages:
        check_python_package(pkg_name, import_name)

    # 7. Check FluidSynth system package
    print("\n[7/8] FluidSynth System Package (for SF2 rendering):")
    import subprocess
    try:
        result = subprocess.run(["which", "fluidsynth"],
                              capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            print(f"   ✅ fluidsynth CLI: {result.stdout.strip()}")
        else:
            print(f"   ⚠️  fluidsynth CLI: Not found")
            print(f"       → Install: sudo apt-get install fluidsynth libfluidsynth-dev")
            print(f"       → Note: Optional - needed only for saxophone/violin")
    except Exception as e:
        print(f"   ⚠️  Could not check fluidsynth: {e}")

    # 8. Check DDSP Python files
    print("\n[8/8] DDSP Guitar Python Files:")
    ddsp_files = [
        "external/ddsp_guitar/synth.py",
        "external/ddsp_guitar/synthesis_model.py",
        "external/ddsp_guitar/control_model.py",
    ]

    missing_ddsp = False
    for ddsp_file in ddsp_files:
        if Path(ddsp_file).exists():
            print(f"   ✅ {Path(ddsp_file).name}")
        else:
            print(f"   ❌ {Path(ddsp_file).name}")
            missing_ddsp = True

    if missing_ddsp:
        all_ok = False
        print("       → Solution: Copy entire external/ddsp_guitar/ directory from original server")

    # Summary
    print("\n" + "=" * 70)
    print("Verification Summary")
    print("=" * 70)

    if all_ok:
        print("✅ All critical components are present!")
        print("\nYou can now test the API:")
        print("  python3 api.py input.wav -i guitar -t 'clean' -o output/")
    else:
        print("❌ Some critical components are missing.")
        print("\nPlease fix the issues above before running the API.")
        print("\nQuick fix options:")
        print("  1. Run: python3 setup_external.py")
        print("  2. Copy missing files from original server")
        print("  3. See TROUBLESHOOTING_DEPLOYMENT.md for details")

    print("=" * 70)

    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(main())
