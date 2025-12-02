#!/usr/bin/env python3
"""
Setup script for external dependencies.
Downloads models, IRs, and SoundFonts required for Voice-to-Instrument API.
"""
from __future__ import annotations

import os
import shutil
import urllib.request
from pathlib import Path
from typing import Optional


def download_file(url: str, dest: Path, description: str = "") -> bool:
    """Download file with progress indicator."""
    try:
        print(f"Downloading {description or dest.name}...")
        urllib.request.urlretrieve(url, dest)
        print(f"✓ Downloaded to {dest}")
        return True
    except Exception as e:
        print(f"✗ Failed to download {description}: {e}")
        return False


def setup_ddsp_guitar(external_dir: Path) -> bool:
    """Setup DDSP guitar model."""
    ddsp_dir = external_dir / "ddsp_guitar"
    ddsp_dir.mkdir(parents=True, exist_ok=True)

    # Check if already exists
    checkpoint = ddsp_dir / "checkpoints" / "unified.ckpt"
    if checkpoint.exists():
        print(f"✓ DDSP guitar checkpoint already exists: {checkpoint}")
        return True

    # Copy from external if available (check common locations)
    possible_locations = [
        Path.home() / "external" / "ddsp_guitar" / "checkpoints" / "unified.ckpt",
        Path.home() / "base_v2i" / "external" / "ddsp_guitar" / "checkpoints" / "unified.ckpt",
    ]

    for base_ddsp in possible_locations:
        if base_ddsp.exists():
            print(f"Copying DDSP guitar checkpoint from {base_ddsp}...")
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(base_ddsp, checkpoint)
            print(f"✓ Copied to {checkpoint}")
            return True

    print("⚠️ DDSP guitar checkpoint not found.")
    print("   Please manually place 'unified.ckpt' in:")
    print(f"   {checkpoint}")
    return False


def setup_sf2(external_dir: Path) -> bool:
    """Setup SoundFont file."""
    sf2_dir = external_dir / "sf2"
    sf2_dir.mkdir(parents=True, exist_ok=True)

    sf2_file = sf2_dir / "FluidR3_GM.sf2"
    if sf2_file.exists():
        print(f"✓ SoundFont already exists: {sf2_file}")
        return True

    # Copy from external if available (check common locations)
    possible_locations = [
        Path.home() / "external" / "sf2" / "FluidR3_GM.sf2",
        Path.home() / "base_v2i" / "external" / "sf2" / "FluidR3_GM.sf2",
    ]

    for base_sf2 in possible_locations:
        if base_sf2.exists():
            print(f"Copying SoundFont from {base_sf2}...")
            shutil.copy2(base_sf2, sf2_file)
            print(f"✓ Copied to {sf2_file}")
            return True

    # Try to download
    url = "https://github.com/musescore/MuseScore/raw/master/share/sound/FluidR3_GM.sf2"
    print(f"Attempting to download SoundFont from {url}...")
    if download_file(url, sf2_file, "FluidR3_GM SoundFont"):
        return True

    print("⚠️ SoundFont not found.")
    print("   Please manually download FluidR3_GM.sf2 and place in:")
    print(f"   {sf2_file}")
    return False


def setup_irs(external_dir: Path) -> bool:
    """Setup cabinet impulse responses."""
    irs_dir = external_dir / "irs"
    irs_dir.mkdir(parents=True, exist_ok=True)

    # Copy from external if available (check common locations)
    possible_locations = [
        Path.home() / "external" / "irs",
        Path.home() / "base_v2i" / "external" / "irs",
    ]

    for base_irs in possible_locations:
        if base_irs.exists():
            for ir_profile in ["catharsis", "guitarhack", "kalthallen"]:
                src = base_irs / ir_profile
                if src.exists():
                    dst = irs_dir / ir_profile
                    if not dst.exists():
                        print(f"Copying {ir_profile} IRs from {src}...")
                        shutil.copytree(src, dst)
                        print(f"✓ Copied to {dst}")
                    else:
                        print(f"✓ {ir_profile} IRs already exist")
            break  # Stop after first valid location

    # Check if at least one profile exists
    profiles = ["catharsis", "guitarhack", "kalthallen"]
    existing = [p for p in profiles if (irs_dir / p).exists()]

    if existing:
        print(f"✓ IR profiles available: {', '.join(existing)}")
        return True

    print("⚠️ No cabinet IRs found.")
    print("   Metal tones will use default distortion without IR convolution.")
    print("   For best quality, place IR profiles in:")
    print(f"   {irs_dir}/catharsis/")
    print(f"   {irs_dir}/guitarhack/")
    print(f"   {irs_dir}/kalthallen/")
    return False


def setup_external_symlink(shared_dir: Path) -> bool:
    """Create symlink to external directory if available."""
    # Check common locations
    possible_locations = [
        Path.home() / "external",
        Path.home() / "base_v2i" / "external",
    ]

    base_external = None
    for loc in possible_locations:
        if loc.exists():
            base_external = loc
            break

    if not base_external:
        return False

    shared_external = shared_dir / "external"

    if shared_external.exists() and shared_external.is_symlink():
        print(f"✓ External symlink already exists: {shared_external}")
        return True

    if shared_external.exists():
        print(f"⚠️ External directory exists but is not a symlink")
        return False

    try:
        print(f"Creating symlink: {shared_external} -> {base_external}")
        shared_external.symlink_to(base_external)
        print(f"✓ Symlink created")
        return True
    except Exception as e:
        print(f"✗ Failed to create symlink: {e}")
        return False


def main():
    """Main setup routine."""
    print("=" * 80)
    print("Voice-to-Instrument API - External Dependencies Setup")
    print("=" * 80)

    shared_dir = Path(__file__).parent
    external_dir = shared_dir / "external"

    # Option 1: Try to create symlink to base_v2i/external
    print("\n[Option 1] Attempting to symlink to base_v2i/external...")
    if setup_external_symlink(shared_dir):
        print("\n✓ External dependencies linked successfully!")
        print("  All models, IRs, and SoundFonts are available via symlink.")
        return

    # Option 2: Copy individual components
    print("\n[Option 2] Setting up external dependencies individually...")
    external_dir.mkdir(parents=True, exist_ok=True)

    results = {
        "DDSP Guitar": setup_ddsp_guitar(external_dir),
        "SoundFont": setup_sf2(external_dir),
        "Cabinet IRs": setup_irs(external_dir),
    }

    print("\n" + "=" * 80)
    print("Setup Summary")
    print("=" * 80)

    for component, success in results.items():
        status = "✓" if success else "⚠️"
        print(f"{status} {component}")

    all_success = all(results.values())
    if all_success:
        print("\n✓ All dependencies set up successfully!")
    else:
        print("\n⚠️ Some dependencies are missing (see warnings above).")
        print("   The API will still work but with limited functionality:")
        print("   - Missing DDSP: Cannot render guitar")
        print("   - Missing SF2: Cannot render saxophone/violin/etc.")
        print("   - Missing IRs: Metal tones will be less realistic")

    print("\n" + "=" * 80)
    print("Next Steps")
    print("=" * 80)
    print("1. Install Python dependencies:")
    print("   pip install -r requirements.txt")
    print("")
    print("2. Test the API:")
    print("   python test_api.py")
    print("")
    print("3. Run conversion:")
    print("   python api.py input.wav -i guitar -t \"metal distorted\"")


if __name__ == "__main__":
    main()
