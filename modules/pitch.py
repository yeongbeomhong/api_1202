from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import librosa
import numpy as np

try:
    import torch
    import torchcrepe
    TORCHCREPE_AVAILABLE = True
except Exception:
    # torchaudio/torchcrepe 환경 불일치 등 모든 예외에서 CREPE 비활성화
    TORCHCREPE_AVAILABLE = False


@dataclass
class PitchConfig:
    sample_rate: int = 16000
    hop_length: int = 40
    confidence_threshold: float = 0.25
    crepe_model_path: Optional[Path] = None
    crepe_device: str = "cpu"


def extract_crepe(audio_path: Path, config: PitchConfig) -> np.ndarray:
    if not TORCHCREPE_AVAILABLE:
        raise RuntimeError("torchcrepe is required for CREPE-based extraction")
    audio, sr = librosa.load(str(audio_path), sr=config.sample_rate, mono=True)
    device = config.crepe_device

    if config.crepe_model_path is not None:
        path = Path(config.crepe_model_path)
        if not path.exists():
            raise FileNotFoundError(f"CREPE checkpoint not found: {path}")
        loaded_path = getattr(extract_crepe, "_loaded_path", None)
        if loaded_path != str(path):
            state = torch.load(path, map_location=device)
            if "state_dict" in state:
                state_dict = state["state_dict"]
            else:
                state_dict = state
            model = torchcrepe.Crepe("full")
            model.load_state_dict(state_dict)
            model.to(device)
            model.eval()
            torchcrepe.core.infer.model = model
            torchcrepe.core.infer.capacity = "full"
            extract_crepe._loaded_path = str(path)

    audio_tensor = torch.from_numpy(audio).unsqueeze(0).to(device)
    with torch.no_grad():
        f0, confidence = torchcrepe.predict(
            audio_tensor,
            sr,
            hop_length=config.hop_length,
            model="full",
            return_periodicity=True,
            batch_size=2048,
            device=device,
        )
    return f0.squeeze(0).cpu().numpy(), confidence.squeeze(0).cpu().numpy()


def extract_pyin(audio_path: Path, config: PitchConfig) -> np.ndarray:
    audio, sr = librosa.load(str(audio_path), sr=config.sample_rate, mono=True)
    f0, _, _ = librosa.pyin(
        audio,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
        hop_length=config.hop_length,
    )
    return f0


def merge_tracks(crepe_pitch: np.ndarray, crepe_conf: np.ndarray, pyin_pitch: np.ndarray) -> np.ndarray:
    if crepe_pitch.shape != pyin_pitch.shape:
        pyin_pitch = librosa.util.fix_length(pyin_pitch, size=crepe_pitch.shape[0])
    merged = crepe_pitch.copy()
    # treat lower confidence frames as unreliable and borrow from pYIN
    low_conf = crepe_conf < 0.40
    # pYIN may output nan; fall back to local median of CREPE where possible
    safe_pyin = np.where(np.isnan(pyin_pitch), 0.0, pyin_pitch)
    use_pyin = low_conf & ~np.isnan(pyin_pitch)
    merged[use_pyin] = safe_pyin[use_pyin]

    if np.isnan(merged).any():
        # replace remaining NaNs with nearest valid value
        valid_idx = np.where(~np.isnan(merged))[0]
        if valid_idx.size:
            filled = np.interp(
                np.arange(merged.size),
                valid_idx,
                merged[valid_idx],
            )
            merged = filled
        else:
            merged = np.zeros_like(merged)
    return merged
