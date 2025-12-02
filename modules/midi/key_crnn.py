from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    import librosa

    TORCH_AVAILABLE = True
except Exception:  # pragma: no cover - optional at import time
    TORCH_AVAILABLE = False


KEY_NAMES = [
    f"{t} major" for t in ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
] + [
    f"{t} minor" for t in ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
]


def key_index_to_string(idx: int) -> str:
    idx = int(idx) % 24
    return KEY_NAMES[idx]


def key_string_to_index(key: str) -> Optional[int]:
    key = key.strip().lower()
    try:
        return [k.lower() for k in KEY_NAMES].index(key)
    except ValueError:
        return None


@dataclass
class KeyNetConfig:
    sample_rate: int = 22050
    n_mels: int = 128
    hop_length: int = 512
    n_fft: int = 2048
    fmin: float = 32.7
    fmax: float = 11000.0
    checkpoint: Optional[Path] = None
    device: Optional[str] = None
    feature: str = "mel"  # mel or cqt
    cqt_bins: int = 96
    dropout: float = 0.2


class CRNNKeyNet(nn.Module):
    """경량 CRNN 키 추정기(24 클래스: 12 tonic x major/minor)."""

    def __init__(self, n_mels: int = 128, n_classes: int = 24, dropout: float = 0.2, num_layers: int = 2) -> None:
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d((2, 2)),
            nn.Dropout(p=dropout),
            nn.Conv2d(32, 64, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d((2, 2)),
            nn.Dropout(p=dropout),
        )
        conv_out = (n_mels // 4)
        self.rnn = nn.LSTM(input_size=64 * conv_out, hidden_size=128, num_layers=num_layers, bidirectional=True, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
        self.fc = nn.Linear(256, n_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, 1, n_mels, T)
        h = self.conv(x)
        # (B, C, M, T)
        b, c, m, t = h.shape
        h = h.permute(0, 3, 1, 2).reshape(b, t, c * m)
        h, _ = self.rnn(h)
        # temporal average pooling
        h = h.mean(dim=1)
        logits = self.fc(h)
        return logits


class KeyNetEstimator:
    def __init__(self, config: Optional[KeyNetConfig] = None) -> None:
        if not TORCH_AVAILABLE:
            raise ImportError("PyTorch/librosa가 필요합니다.")
        self.cfg = config or KeyNetConfig()
        self.device = torch.device(self.cfg.device or ("cuda" if torch.cuda.is_available() else "cpu"))
        bands = self.cfg.n_mels if self.cfg.feature != "cqt" else self.cfg.cqt_bins
        self.model = CRNNKeyNet(n_mels=bands, dropout=self.cfg.dropout, num_layers=2).to(self.device)
        if self.cfg.checkpoint is not None and Path(self.cfg.checkpoint).exists():
            state = torch.load(self.cfg.checkpoint, map_location=self.device)
            self.model.load_state_dict(state.get("state_dict", state))
        self.model.eval()

    def _features(self, y: np.ndarray, sr: int) -> torch.Tensor:
        if y.ndim > 1:
            y = np.mean(y, axis=0)
        if sr != self.cfg.sample_rate:
            y = librosa.resample(y, orig_sr=sr, target_sr=self.cfg.sample_rate)
            sr = self.cfg.sample_rate
        if self.cfg.feature == "cqt":
            C = np.abs(
                librosa.cqt(
                    y=y,
                    sr=sr,
                    hop_length=self.cfg.hop_length,
                    n_bins=self.cfg.cqt_bins,
                    bins_per_octave=12,
                    fmin=librosa.note_to_hz("C1"),
                )
            )
            C_db = librosa.amplitude_to_db(C, ref=np.max)
            S_norm = (C_db + 80.0) / 80.0
        else:
            S = librosa.feature.melspectrogram(
                y=y,
                sr=sr,
                n_fft=self.cfg.n_fft,
                hop_length=self.cfg.hop_length,
                n_mels=self.cfg.n_mels,
                fmin=self.cfg.fmin,
                fmax=self.cfg.fmax,
                power=2.0,
            )
            S_db = librosa.power_to_db(S, ref=np.max)
            S_norm = (S_db + 80.0) / 80.0  # [-80,0] -> [0,1]
        feat = torch.from_numpy(S_norm).unsqueeze(0).unsqueeze(0).float()  # (1,1,M,T)
        return feat

    def predict_from_audio(self, audio_path: Path) -> Tuple[str, float]:
        y, sr = librosa.load(str(audio_path), sr=None, mono=True)
        feat = self._features(y, sr).to(self.device)
        with torch.no_grad():
            logits = self.model(feat)
            prob = F.softmax(logits, dim=-1)[0].cpu().numpy()
        idx = int(prob.argmax())
        return key_index_to_string(idx), float(prob[idx])

    def predict_proba_from_audio(self, audio_path: Path) -> np.ndarray:
        y, sr = librosa.load(str(audio_path), sr=None, mono=True)
        feat = self._features(y, sr).to(self.device)
        with torch.no_grad():
            logits = self.model(feat)
            prob = F.softmax(logits, dim=-1)[0].cpu().numpy()
        return prob
