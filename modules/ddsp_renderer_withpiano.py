from __future__ import annotations

import logging
import os
import json
import math
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Literal, Optional, Tuple

import numpy as np
import pretty_midi
import soundfile as sf
import librosa

from scipy.signal import butter, sosfilt, fftconvolve

try:
    import pyloudnorm as pyln
    PLOUD_AVAILABLE = True
except ImportError:
    PLOUD_AVAILABLE = False


InstrumentType = Literal["guitar", "piano", "violin", "saxophone", "bass"]


@dataclass
class DDSPRenderConfig:
    sample_rate: int = 16000
    noise_level: float = 0.003
    headroom_db: float = 3.0
    target_lufs: float = -14.0


class FallbackDDSPRenderer:
    """가벼운 DDSP 스타일의 가상 악기 렌더러."""

    _PROFILES: Dict[InstrumentType, Dict[str, object]] = {
        "guitar": {
            "partials": (1.0, 0.55, 0.32, 0.18, 0.12),
            "attack": 0.006,
            "decay": 0.09,
            "sustain": 0.35,
            "release": 0.22,
            "noise_scale": 0.6,
            "lowpass_hz": 6000.0,
            "highpass_hz": 90.0,
            # FX defaults (subtle)
            "eq_low_db": 0.5,
            "eq_mid_db": 0.0,
            "eq_high_db": 0.8,
            "reverb_mix": 0.08,
            "reverb_room": 0.25,
            "limiter_thresh": 0.98,
        },
        "piano": {
            "partials": (1.0, 0.7, 0.42, 0.25, 0.14, 0.08),
            "attack": 0.012,
            "decay": 0.22,
            "sustain": 0.45,
            "release": 0.48,
            "noise_scale": 0.4,
            "lowpass_hz": 5200.0,
            "highpass_hz": 60.0,
            # FX tuned for brighter, roomy piano
            "eq_low_db": 1.0,
            "eq_mid_db": 0.0,
            "eq_high_db": 1.2,
            "reverb_mix": 0.20,
            "reverb_room": 0.35,
            "limiter_thresh": 0.98,
        },
        "violin": {
            "partials": (1.0, 0.65, 0.48, 0.35, 0.22, 0.15, 0.10),
            "attack": 0.08,
            "decay": 0.15,
            "sustain": 0.70,
            "release": 0.25,
            "noise_scale": 0.3,
            "lowpass_hz": 8000.0,
            "highpass_hz": 180.0,
            # FX for bowing texture
            "eq_low_db": 0.2,
            "eq_mid_db": 0.5,
            "eq_high_db": 1.5,
            "reverb_mix": 0.12,
            "reverb_room": 0.30,
            "limiter_thresh": 0.98,
        },
        "saxophone": {
            "partials": (1.0, 0.60, 0.40, 0.28, 0.18, 0.12),
            "attack": 0.04,
            "decay": 0.12,
            "sustain": 0.60,
            "release": 0.20,
            "noise_scale": 0.5,
            "lowpass_hz": 7000.0,
            "highpass_hz": 120.0,
            # FX for warm jazz tone
            "eq_low_db": 0.8,
            "eq_mid_db": 0.3,
            "eq_high_db": 0.6,
            "reverb_mix": 0.10,
            "reverb_room": 0.28,
            "limiter_thresh": 0.98,
        },
        "bass": {
            "partials": (1.0, 0.45, 0.28, 0.15, 0.08),
            "attack": 0.008,
            "decay": 0.12,
            "sustain": 0.40,
            "release": 0.25,
            "noise_scale": 0.5,
            "lowpass_hz": 3500.0,
            "highpass_hz": 40.0,
            # FX for deep bass tone
            "eq_low_db": 2.0,
            "eq_mid_db": -0.5,
            "eq_high_db": 0.3,
            "reverb_mix": 0.06,
            "reverb_room": 0.20,
            "limiter_thresh": 0.98,
        },
    }

    def __init__(self, config: DDSPRenderConfig | None = None) -> None:
        self.config = config or DDSPRenderConfig()

    def render(
        self,
        midi_path: Path,
        output_path: Path,
        instrument: InstrumentType,
        *,
        pitch_correction_strength: float = 1.0,
    ) -> Tuple[Path, Dict[str, object]]:
        instrument = self._validate_instrument(instrument)
        midi = pretty_midi.PrettyMIDI(str(midi_path))
        duration = max(midi.get_end_time(), 0.1)
        sr = self.config.sample_rate
        buffer = np.zeros(int(np.ceil(duration * sr)) + sr, dtype=np.float32)

        profile = self._PROFILES[instrument]
        partials: Iterable[float] = profile["partials"]  # type: ignore[assignment]
        adsr = (
            float(profile["attack"]),
            float(profile["decay"]),
            float(profile["sustain"]),
            float(profile["release"]),
        )

        for track in midi.instruments:
            for note in track.notes:
                self._add_note(
                    buffer,
                    note.start,
                    note.end,
                    note.pitch,
                    note.velocity / 127.0,
                    partials,
                    adsr,
                )

        peak = np.max(np.abs(buffer))
        if peak > 0:
            headroom = 10 ** (-self.config.headroom_db / 20)
            buffer = buffer / peak * headroom

        noise_scale = float(profile.get("noise_scale", 1.0))
        base_noise = self.config.noise_level * noise_scale
        noise = np.random.normal(0.0, base_noise, size=buffer.shape).astype(np.float32)
        audio = np.tanh(buffer + noise)

        audio = self._apply_tone_filters(
            audio,
            lowpass_hz=profile.get("lowpass_hz"),
            highpass_hz=profile.get("highpass_hz"),
        )
        audio = self._normalize_loudness(audio, sr)
        # Apply lightweight FX chain (EQ -> Reverb -> Limiter) then renormalize
        audio = self._apply_fallback_fx(audio, sr, profile)
        audio = self._normalize_loudness(audio, sr)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), audio, sr, subtype="PCM_16")

        return output_path, {
            "instrument": instrument,
            "renderer": "fallback",
            "duration": float(len(audio) / sr),
            "peak": float(np.max(np.abs(audio))),
            "fx": {
                "eq_low_db": float(profile.get("eq_low_db", 0.0)),
                "eq_mid_db": float(profile.get("eq_mid_db", 0.0)),
                "eq_high_db": float(profile.get("eq_high_db", 0.0)),
                "reverb_mix": float(profile.get("reverb_mix", 0.0)),
                "reverb_room": float(profile.get("reverb_room", 0.0)),
                "limiter_thresh": float(profile.get("limiter_thresh", 0.98)),
            },
        }

    def _add_note(
        self,
        buffer: np.ndarray,
        start_time: float,
        end_time: float,
        midi_pitch: int,
        velocity: float,
        partials: Iterable[float],
        adsr: Tuple[float, float, float, float],
    ) -> None:
        sr = self.config.sample_rate
        freq = pretty_midi.note_number_to_hz(midi_pitch)
        start_idx = max(int(start_time * sr), 0)
        end_idx = max(int(end_time * sr), start_idx + 1)
        num_samples = end_idx - start_idx
        t = np.linspace(0.0, (num_samples - 1) / sr, num_samples, dtype=np.float32)

        envelope = self._adsr_envelope(num_samples, sr, *adsr)
        envelope *= np.clip(velocity, 0.05, 1.0)

        waveform = np.zeros_like(t)
        for partial_idx, amp in enumerate(partials, start=1):
            waveform += amp * np.sin(2.0 * np.pi * freq * partial_idx * t)

        waveform *= envelope
        buffer[start_idx:end_idx] += waveform.astype(np.float32)

    @staticmethod
    def _adsr_envelope(
        num_samples: int,
        sr: int,
        attack: float,
        decay: float,
        sustain_level: float,
        release: float,
    ) -> np.ndarray:
        if num_samples <= 1:
            return np.ones(num_samples, dtype=np.float32)

        a = max(int(attack * sr), 1)
        d = max(int(decay * sr), 1)
        r = max(int(release * sr), 1)
        sustain_samples = num_samples - (a + d + r)

        if sustain_samples < 0:
            scale = num_samples / float(a + d + r)
            a = max(int(a * scale), 1)
            d = max(int(d * scale), 1)
            r = max(int(r * scale), 1)
            sustain_samples = max(num_samples - (a + d + r), 0)

        attack_env = np.linspace(0.0, 1.0, a, endpoint=False, dtype=np.float32)
        decay_env = np.linspace(1.0, sustain_level, d, endpoint=False, dtype=np.float32)
        sustain_env = np.full(max(sustain_samples, 0), sustain_level, dtype=np.float32)
        release_env = np.linspace(
            sustain_level,
            0.0,
            max(r, 1),
            endpoint=True,
            dtype=np.float32,
        )

        envelope = np.concatenate([attack_env, decay_env, sustain_env, release_env])
        if envelope.size > num_samples:
            envelope = envelope[:num_samples]
        elif envelope.size < num_samples:
            envelope = np.pad(envelope, (0, num_samples - envelope.size), mode="edge")

        return envelope.astype(np.float32)

    @staticmethod
    def _validate_instrument(instrument: str) -> InstrumentType:
        key = instrument.lower()
        if key not in FallbackDDSPRenderer._PROFILES:
            allowed = ", ".join(FallbackDDSPRenderer._PROFILES.keys())
            raise ValueError(f"Unsupported instrument '{instrument}'. Allowed: {allowed}")
        return key  # type: ignore[return-value]

    def _apply_tone_filters(
        self,
        audio: np.ndarray,
        lowpass_hz: object,
        highpass_hz: object,
    ) -> np.ndarray:
        sr = self.config.sample_rate
        result = audio
        if isinstance(highpass_hz, (int, float)) and highpass_hz > 0:
            hp_norm = min(max(highpass_hz / (0.5 * sr), 1e-5), 0.999)
            sos = butter(2, hp_norm, btype="highpass", output="sos")
            result = sosfilt(sos, result)
        if isinstance(lowpass_hz, (int, float)) and 0 < lowpass_hz < 0.5 * sr:
            lp_norm = min(max(lowpass_hz / (0.5 * sr), 1e-5), 0.999)
            sos = butter(4, lp_norm, btype="lowpass", output="sos")
            result = sosfilt(sos, result)
        return result.astype(np.float32)

    def _convolve_ir(
        self,
        audio: np.ndarray,
        sr: int,
        ir_path: str,
        *,
        mix: float = 0.2,
        normalize_ir: bool = True,
    ) -> np.ndarray:
        try:
            ir, ir_sr = sf.read(ir_path, always_2d=True)
        except Exception:
            return audio
        ir_mono = ir.astype(np.float32).mean(axis=1)
        if ir_sr != sr:
            try:
                import librosa
                ir_mono = librosa.resample(ir_mono, orig_sr=ir_sr, target_sr=sr)
            except Exception:
                pass
        if normalize_ir and np.max(np.abs(ir_mono)) > 1e-6:
            ir_mono = ir_mono / np.max(np.abs(ir_mono))
        x = audio.astype(np.float32)
        if x.ndim == 1:
            x = x[:, None]
        wet_ch = []
        for ch in range(x.shape[1]):
            y = fftconvolve(x[:, ch], ir_mono, mode="full")[: x.shape[0]]
            wet_ch.append(y.astype(np.float32))
        wet = np.stack(wet_ch, axis=1)
        m = float(np.clip(mix, 0.0, 1.0))
        out = (1.0 - m) * x + m * wet
        return out.squeeze().astype(np.float32)

    @staticmethod
    def _db_to_gain(db: float) -> float:
        return float(10.0 ** (db / 20.0))

    def _eq_3band(
        self,
        audio: np.ndarray,
        sr: int,
        low_db: float,
        mid_db: float,
        high_db: float,
        low_cut_hz: float = 250.0,
        high_cut_hz: float = 4000.0,
    ) -> np.ndarray:
        # Decompose into low/mid/high via IIR filters and recombine with gains
        x = audio.astype(np.float32, copy=False)
        nyq = 0.5 * sr
        # Low band
        lp = min(max(low_cut_hz / nyq, 1e-5), 0.999)
        sos_lp = butter(2, lp, btype="lowpass", output="sos")
        low = sosfilt(sos_lp, x)
        # High band
        hp = min(max(high_cut_hz / nyq, 1e-5), 0.999)
        sos_hp = butter(2, hp, btype="highpass", output="sos")
        high = sosfilt(sos_hp, x)
        # Mid band as residual (approximation)
        mid = x - low - high
        gL = self._db_to_gain(low_db)
        gM = self._db_to_gain(mid_db)
        gH = self._db_to_gain(high_db)
        y = (gL * low + gM * mid + gH * high).astype(np.float32)
        return y

    def _reverb_schroeder(
        self,
        audio: np.ndarray,
        sr: int,
        room: float = 0.3,
        mix: float = 0.2,
    ) -> np.ndarray:
        # Simple Schroeder reverb (mono). room∈[0,1] controls decay/length.
        x = audio.astype(np.float32, copy=False)
        # Parallel comb filters
        base_delays = np.array([0.0297, 0.0371, 0.0411, 0.0437], dtype=np.float32)
        gains = 0.7 + 0.2 * float(np.clip(room, 0.0, 1.0))
        out = np.zeros_like(x)
        for d_sec in base_delays:
            d = max(1, int(d_sec * sr))
            buf = np.zeros(len(x) + d, dtype=np.float32)
            fb = gains
            for n in range(len(x)):
                yn = buf[n] + x[n]
                buf[n + d] += yn * fb
                out[n] += yn
        out /= len(base_delays)
        # Series all-pass filters
        def allpass(sig: np.ndarray, delay_s: float, g: float) -> np.ndarray:
            d = max(1, int(delay_s * sr))
            buf_in = np.zeros(len(sig) + d, dtype=np.float32)
            buf_out = np.zeros(len(sig) + d, dtype=np.float32)
            y = np.zeros_like(sig)
            for n in range(len(sig)):
                xh = sig[n] + (-g) * buf_out[n]
                buf_in[n + d] = xh
                y[n] = buf_out[n] + g * xh
                buf_out[n + d] = buf_in[n]
            return y
        out = allpass(out, 0.005, 0.5)
        out = allpass(out, 0.0017, 0.5)
        wet = out.astype(np.float32)
        dry = x
        m = float(np.clip(mix, 0.0, 1.0))
        y = (1.0 - m) * dry + m * wet
        return y.astype(np.float32)

    def _limiter_soft(self, audio: np.ndarray, thresh: float = 0.98) -> np.ndarray:
        x = audio.astype(np.float32, copy=False)
        t = float(np.clip(thresh, 0.1, 0.999))
        a = 2.5  # softness
        y = np.tanh(a * x) / np.tanh(a)
        peak = np.max(np.abs(y)) + 1e-9
        if peak > t:
            y = y / peak * t
        return y.astype(np.float32)

    def _apply_fallback_fx(self, audio: np.ndarray, sr: int, profile: Dict[str, object]) -> np.ndarray:
        eq_low = float(profile.get("eq_low_db", 0.0))
        eq_mid = float(profile.get("eq_mid_db", 0.0))
        eq_high = float(profile.get("eq_high_db", 0.0))
        rev_mix = float(profile.get("reverb_mix", 0.0))
        rev_room = float(profile.get("reverb_room", 0.3))
        limit_thr = float(profile.get("limiter_thresh", 0.98))

        y = self._eq_3band(audio, sr, eq_low, eq_mid, eq_high)
        y = self._reverb_schroeder(y, sr, room=rev_room, mix=rev_mix)
        y = self._limiter_soft(y, thresh=limit_thr)
        return y.astype(np.float32)

    def _normalize_loudness(self, audio: np.ndarray, sr: int) -> np.ndarray:
        if not PLOUD_AVAILABLE or not audio.size:
            return audio
        target = self.config.target_lufs
        meter = pyln.Meter(sr)
        loudness = meter.integrated_loudness(audio)
        gain_db = target - loudness
        gain = 10 ** (gain_db / 20.0)
        normalized = audio * gain
        peak = np.max(np.abs(normalized))
        if peak > 0.99:
            normalized = normalized / peak * 0.99
        return normalized.astype(np.float32)


class GuitarRendererImpl:
    def __init__(self) -> None:
        self.root = Path(__file__).resolve().parents[0] / "external" / "ddsp_guitar"
        if not self.root.exists():
            self.root = Path(__file__).resolve().parents[1] / "external" / "ddsp_guitar"
        if not self.root.exists():
            raise FileNotFoundError(f"DDSP guitar repo not found at {self.root}")
        if str(self.root) not in sys.path:
            sys.path.append(str(self.root))
        import torch  # lazy import
        from train_control import ControlBase  # type: ignore
        import preprocessing as dg_preproc  # type: ignore
        from demo_utils import (  # type: ignore
            pretty_midi_to_pitch_vel,
            linear_interpolate_list,
            remove_out_of_range_notes,
        )
        from util import convert_dtype  # type: ignore

        self.torch = torch
        self.ControlBase = ControlBase
        self.preprocessing = dg_preproc
        self.pretty_midi_to_pitch_vel = pretty_midi_to_pitch_vel
        self.linear_interpolate_list = linear_interpolate_list
        self.remove_out_of_range_notes = remove_out_of_range_notes
        self.convert_dtype = convert_dtype

        self.device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
        self.ckpt_path = self.root / "checkpoints" / "unified.ckpt"
        self._ensure_checkpoint()

        self.model = ControlBase.load_from_checkpoint(str(self.ckpt_path))
        self.model = self.model.to(self.device)
        self.model.eval()
        self.model_ft_frame_rate = self.model.config["model_ft_frame_rate"]
        self.model_frames = (
            self.model.config["n_seconds"] * self.model.config["model_ft_frame_rate"]
        )

    def _ensure_checkpoint(self) -> None:
        if self.ckpt_path.exists():
            return
        self.ckpt_path.parent.mkdir(parents=True, exist_ok=True)
        url = "https://huggingface.co/erl-j/ddsp-guitar-unified/resolve/main/unified.ckpt?download=true"
        logging.info("Downloading DDSP guitar checkpoint...")
        with urllib.request.urlopen(url) as response, open(self.ckpt_path, "wb") as dst:
            dst.write(response.read())

    @staticmethod
    def _extend_notes(pm: pretty_midi.PrettyMIDI) -> pretty_midi.PrettyMIDI:
        for instrument in pm.instruments:
            for note in instrument.notes:
                note.end = max(note.end, note.start + (note.end - note.start) * 4)
        return pm

    def reset_model_state(self) -> None:
        """렌더링 사이 모델 상태 리셋 (겹침 방지)"""
        import torch
        if hasattr(self.model, 'reset_state'):
            self.model.reset_state()
        # GRU/LSTM 히든 스테이트 클리어
        torch.cuda.empty_cache() if torch.cuda.is_available() else None

    def _apply_cabinet_ir(
        self,
        audio: np.ndarray,
        sr: int,
        ir_path: Optional[Path] = None,
    ) -> Tuple[np.ndarray, Optional[Dict[str, str]]]:
        """앰프 캐비닛 IR 컨볼루션"""
        # IR 경로 결정
        if ir_path is None:
            # 자동 선택: kalthallen > guitarhack > catharsis
            irs_dir = Path(__file__).resolve().parent.parent / "external" / "irs"
            for subdir in ["kalthallen", "guitarhack", "catharsis"]:
                ir_dir = irs_dir / subdir
                if ir_dir.exists():
                    ir_files = list(ir_dir.glob("*.wav"))
                    if ir_files:
                        ir_path = ir_files[0]  # 첫 번째 IR 사용
                        break

        if ir_path is None or not ir_path.exists():
            return audio, None

        try:
            # IR 로드
            ir_audio, ir_sr = sf.read(str(ir_path))

            # 스테레오 IR이면 모노로 변환
            if ir_audio.ndim > 1:
                ir_audio = ir_audio.mean(axis=1)

            # 샘플레이트 매칭 (필요시 리샘플)
            if ir_sr != sr:
                import scipy.signal
                ir_audio = scipy.signal.resample(
                    ir_audio,
                    int(len(ir_audio) * sr / ir_sr)
                )

            # 컨볼루션
            convolved = fftconvolve(audio, ir_audio, mode='same')

            # 정규화 (클리핑 방지)
            peak = np.abs(convolved).max()
            if peak > 0.95:
                convolved = convolved / peak * 0.95

            return convolved.astype(np.float32), {
                "ir_file": ir_path.name,
                "ir_type": ir_path.parent.name,
            }
        except Exception as e:
            logging.warning(f"IR 컨볼루션 실패: {e}")
            return audio, None

    def render(
        self,
        midi_path: Path,
        output_path: Path,
        pitch_correction: bool = True,
        legato: bool = False,
        *,
        pitch_correction_strength: float = 1.0,
        apply_ir: bool = True,
        ir_path: Optional[Path] = None,
    ) -> Tuple[Path, Dict[str, object]]:
        torch = self.torch

        # 렌더링 시작 전 모델 리셋
        self.reset_model_state()

        pm = pretty_midi.PrettyMIDI(str(midi_path))
        if pm.get_end_time() <= 0.0:
            raise RuntimeError("Empty MIDI provided to DDSP guitar renderer")

        pm = self.remove_out_of_range_notes(pm)
        pm = self._extend_notes(pm)

        seconds = pm.get_end_time()
        pitch, velocity = self.pretty_midi_to_pitch_vel(
            pm, self.model_ft_frame_rate, legato=legato
        )

        frames_before_padding = pitch.shape[-1]
        total_frames = math.ceil(frames_before_padding / self.model_frames) * self.model_frames
        if total_frames > frames_before_padding:
            pad = total_frames - frames_before_padding
            pitch = torch.nn.functional.pad(pitch, (0, pad))
            velocity = torch.nn.functional.pad(velocity, (0, pad))

        skip_frames = max(int(self.model_frames * 0.5), 1)
        voice_index = torch.arange(6, device=self.device).view(1, 6, 1)

        synth_params = []
        self.model = self.model.to(self.device)
        for window_start in range(0, pitch.shape[-1], skip_frames):
            window_end = window_start + self.model_frames
            pitch_window = pitch[:, window_start:window_end]
            velocity_window = velocity[:, window_start:window_end]
            if pitch_window.shape[-1] < self.model_frames:
                pad = self.model_frames - pitch_window.shape[-1]
                pitch_window = torch.nn.functional.pad(pitch_window, (0, pad))
                velocity_window = torch.nn.functional.pad(velocity_window, (0, pad))

            inputs = {
                "midi_pitch": pitch_window[None, ...],
                "midi_pseudo_velocity": velocity_window[None, ...],
                "string_index": voice_index,
            }
            inputs = self.preprocessing.preprocess_model_inputs(inputs)
            inputs = self.convert_dtype(
                inputs, {torch.float32: self.model.dtype, torch.float64: self.model.dtype}
            )
            inputs = {
                k: v.to(self.device) if hasattr(v, "to") else v for k, v in inputs.items()
            }
            with torch.no_grad():
                synth_param = self.model(inputs)
            if pitch_correction and "hex_f0_scaled_hat" in synth_param:
                mask = inputs["midi_pseudo_velocity"] != 1
                alpha = float(max(0.0, min(1.0, pitch_correction_strength)))
                if alpha >= 1.0:
                    synth_param["hex_f0_scaled_hat"][mask] = inputs["midi_pitch_scaled"][mask]
                elif alpha > 0.0:
                    synth_param["hex_f0_scaled_hat"][mask] = (
                        (1.0 - alpha) * synth_param["hex_f0_scaled_hat"][mask]
                        + alpha * inputs["midi_pitch_scaled"][mask]
                    )
            synth_params.append({k: v.detach().cpu() for k, v in synth_param.items()})

        model_cpu = self.model.to("cpu")
        full_synth_params: Dict[str, torch.Tensor] = {}
        keys = [
            "harmonic_partial_amp_output",
            "harmonic_global_amp_output",
            "noise_band_amp_output",
            "hex_f0_scaled_hat",
        ]
        for key in keys:
            tensors = [sp[key] for sp in synth_params]
            interpolated = self.linear_interpolate_list(tensors, skip_frames)
            full_synth_params[key] = interpolated[:, :, :frames_before_padding, :]

        full_synth_params["voice_index"] = torch.arange(6).view(1, 6, 1)
        n_samples = int(max(seconds, 0.01) * model_cpu.config["model_sample_rate"])
        with torch.no_grad():
            audio = model_cpu.render(full_synth_params, n_samples)["output"]
        audio_np = audio.detach().cpu().numpy().flatten()
        model_cpu.to(self.device)

        sr = model_cpu.config["model_sample_rate"]
        meta = {
            "instrument": "guitar",
            "renderer": "ddsp_guitar",
            "duration": float(len(audio_np) / sr),
        }

        # IR 컨볼루션 (앰프 톤)
        if apply_ir:
            audio_np, ir_info = self._apply_cabinet_ir(audio_np, sr, ir_path)
            if ir_info:
                meta["ir"] = ir_info

        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), audio_np, sr)

        return output_path, meta


class SF2Renderer:
    """High-quality SF2 (SoundFont) renderer using pyfluidsynth.
    - Provides realistic piano sounds using SoundFont samples.
    - Realistic sound especially for piano and bass.
    """

    def __init__(self, sf2_path: Optional[Path] = None, sample_rate: int = 44100) -> None:
        """Initialize SF2 renderer.

        Args:
            sf2_path: Path to SF2 file. If None, auto-selects based on instrument
            sample_rate: Output sample rate (default 44100 for high quality)
        """
        # Check if FluidSynth command-line tool is available
        fluidsynth_bin = Path.home() / "miniforge3" / "bin" / "fluidsynth" # try PAIK's conda fluidsynth directory
        if not fluidsynth_bin.exists():
            yeong_fluid_dir = Path("/usr/bin/fluidsynth") 
            fluidsynth_bin = yeong_fluid_dir # try Yeong's docker fluidsynth directory
        if fluidsynth_bin.exists():
            print(f"[renderer_withpiano] Fluidsynth is successfully found at {fluidsynth_bin}")
        else:
            raise RuntimeError(f"FluidSynth not found at neither {Path.home()}/miniforge3/bin/fluidsynth or {yeong_fluid_dir}. Install with conda.")
        self.fluidsynth_bin = fluidsynth_bin
        
        # Store paths for various SF2 files
        sf2_base = Path(__file__).resolve().parents[1] / "external" / "sf2"
        if not sf2_base.exists() :
            sf2_base = Path(__file__).resolve().parents[2] / "external" / "sf2"
        self.sf2_paths = {
            "piano": sf2_base / "Steinway_Model_C.sf2",  # Default dry piano (for case that text_prompt does not have wet keywords)
            "piano_wet": sf2_base /  "[GD] Steinway Model D274.sf2",  # Wet piano (Concert Hall piano)
            "general": sf2_base /  "FluidR3_GM.sf2", # SF for bass, saxophone, violin.
        }
        if sf2_path is not None: # If class received explicit init attribute "sf2_path"
            self.sf2_path = Path(sf2_path)
        else: # If there is no init attribute, choose general sf2
            self.sf2_path = self.sf2_paths["general"]
        if not self.sf2_path.exists():
            raise FileNotFoundError(f"SF2 file not found: {self.sf2_path}")

    
        self.sample_rate = sample_rate
        

        # GM Program numbers for instruments
        self.GM_PROGRAMS = {
            "piano": 0,          # Acoustic Grand Piano
            "bright_piano": 1,   # Bright Acoustic Piano
            "electric_piano": 4, # Electric Piano (Rhodes)
            "bass": 32,          # Acoustic Bass
            "electric_bass": 33, # Electric Bass (finger)
            "violin": 40,        # Violin
            "saxophone": 65,     # Alto Sax
            "trumpet": 56,       # Trumpet
            "guitar": 24,        # Acoustic Guitar (nylon)
        }

    def render(
        self,
        midi_path: Path,
        output_path: Path,
        instrument: str = "piano",
        program_override: Optional[int] = None,
        text_prompt: Optional[str] = None,
    ) -> Tuple[Path, Dict[str, object]]:
        """Render MIDI to audio using SF2.

        Args:
            midi_path: Path to MIDI file
            output_path: Path to save output WAV
            instrument: Instrument name (piano, bass, violin, etc.)
            program_override: Override GM program number
            text_prompt: Text prompt for selecting wet/dry piano

        Returns:
            Tuple of (output_path, metadata)
        """
        import subprocess

        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Load MIDI file and modify program if needed
        midi = pretty_midi.PrettyMIDI(str(midi_path))
        duration = max(midi.get_end_time(), 0.1)

        # Get target program number
        if program_override is not None:
            target_program = program_override
        else:
            target_program = self.GM_PROGRAMS.get(instrument, 0)

        # Change MIDI program to target instrument
        for inst in midi.instruments:
            if not inst.is_drum:
                inst.program = target_program

        # Save modified MIDI to temp file
        import tempfile
        temp_midi = tempfile.NamedTemporaryFile(suffix=".mid", delete=False)
        midi.write(temp_midi.name)
        temp_midi.close()
        modified_midi_path = Path(temp_midi.name)

        # Select appropriate SF2 file based on instrument and text prompt
        if instrument in ("piano", "bright_piano", "electric_piano"):
            # Check text prompt for wet/hall/reverb/ambient keywords
            use_wet_piano = False
            if text_prompt:
                wet_keywords = ["wet", "hall", "reverb", "ambient", "concert", "space", "room", "cathedral"]
                text_lower = text_prompt.lower()
                use_wet_piano = any(keyword in text_lower for keyword in wet_keywords)
            if use_wet_piano:
                # Use Steinway D274 (concert hall, wet)
                sf2_file = self.sf2_paths.get("piano_wet", self.sf2_path) 
                # Get path of piano_wet.sf2 (= /shared_v2i_mvp_1127/external/sf2/[GD] Steinway Model D274.sf2)
                # If path does not exist, use self.sf2_path instead.
            else:
                # Use Steinway Model C (dry, default)
                sf2_file = self.sf2_paths.get("piano", self.sf2_path)
        else:
            # Use FluidR3_GM for bass, violin, saxophone, etc.
            sf2_file = self.sf2_paths.get("general", self.sf2_path)

        try:
            # FluidSynth command: -nli = no interactive, no logo, no init file
            # -F = output to file, -g = gain, -o = options
            cmd = [
                str(self.fluidsynth_bin),
                "-nli",  # No interactive mode, no logo
                "-g", "1.0",  # Gain
                "-o", f"synth.sample-rate={self.sample_rate}",
                "-F", str(output_path),  # Output file
                str(sf2_file),
                str(modified_midi_path)
            ]

            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0 or not output_path.exists():
                raise RuntimeError(f"FluidSynth rendering failed: {result.stderr}")

            # Get file info
            import soundfile as sf
            info = sf.info(str(output_path))

            return output_path, {
                "instrument": instrument,
                "renderer": "sf2_fluidsynth",
                "sf2": sf2_file.name,
                "program": target_program,
                "duration": float(info.frames / max(info.samplerate, 1)),
                "sample_rate": info.samplerate,
            }
        finally:
            # Clean up temp MIDI file
            if modified_midi_path.exists():
                modified_midi_path.unlink()


class ViolinRendererImpl:
    """DDSP Violin renderer using ACIDS PyTorch TorchScript model."""

    def __init__(self, instrument: str = "violin") -> None:
        self.instrument = instrument
        self.root = Path(__file__).resolve().parent.parent / "external" / "ddsp_pytorch_acids"
        if not self.root.exists():
            raise FileNotFoundError(f"DDSP PyTorch ACIDS repo not found at {self.root}")

        import torch
        self.torch = torch
        self.device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")

        # 체크포인트 경로
        self.model_path = self.root / "pretrained" / f"{instrument}.ts"
        if not self.model_path.exists():
            # Fallback to TorchDDSPRenderer approach
            raise FileNotFoundError(
                f"DDSP {instrument} checkpoint not found at {self.model_path}. "
                f"Please download from IRCAM or train your own model."
            )

        # TorchScript 모델 로드
        self.model = torch.jit.load(str(self.model_path), map_location=self.device)
        self.model.eval()

        # Config 로드 (옵션)
        self.config_path = self.root / "pretrained" / f"{instrument}_config.yaml"
        if self.config_path.exists():
            import yaml
            with open(self.config_path) as f:
                self.ddsp_config = yaml.safe_load(f)
            self.sr = self.ddsp_config.get("preprocess", {}).get("sampling_rate", 48000)
        else:
            self.sr = 48000  # Default

    def _extract_pitch_loudness_from_midi(
        self,
        midi_path: Path,
        hop_size: int = 512,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """MIDI에서 pitch(Hz)와 loudness 추출."""
        pm = pretty_midi.PrettyMIDI(str(midi_path))
        duration = max(pm.get_end_time(), 0.1)

        # 프레임 수 계산
        n_frames = int(np.ceil(duration * self.sr / hop_size))

        pitch = np.zeros(n_frames, dtype=np.float32)
        loudness = np.zeros(n_frames, dtype=np.float32)

        # 모든 노트 병합
        for instrument in pm.instruments:
            for note in instrument.notes:
                start_frame = int(note.start * self.sr / hop_size)
                end_frame = int(note.end * self.sr / hop_size)

                # MIDI note -> Hz
                freq = librosa.midi_to_hz(note.pitch)
                # Velocity -> loudness (dB 스케일 근사)
                vel_db = librosa.amplitude_to_db(np.array([note.velocity / 127.0]))[0]

                pitch[start_frame:end_frame] = freq
                loudness[start_frame:end_frame] = max(loudness[start_frame:end_frame].max(), vel_db)

        return pitch, loudness

    def render(
        self,
        midi_path: Path,
        output_path: Path,
    ) -> Tuple[Path, Dict[str, object]]:
        torch = self.torch

        # MIDI -> pitch, loudness
        pitch_hz, loudness_db = self._extract_pitch_loudness_from_midi(midi_path)

        # Tensor 변환
        pitch_t = torch.from_numpy(pitch_hz).unsqueeze(0).unsqueeze(-1).to(self.device)
        loudness_t = torch.from_numpy(loudness_db).unsqueeze(0).unsqueeze(-1).to(self.device)

        # 추론
        with torch.no_grad():
            audio_t = self.model(pitch_t, loudness_t)

        # 오디오 추출
        audio = audio_t.squeeze().cpu().numpy()

        # 정규화
        if audio.max() > 0:
            audio = audio / np.abs(audio).max() * 0.95

        # 저장
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), audio, self.sr)

        return output_path, {
            "instrument": self.instrument,
            "renderer": "ddsp_pytorch_acids",
            "duration": len(audio) / self.sr,
            "sample_rate": self.sr,
        }


class HybridDDSPRenderer:
    def __init__(self, config: Optional[DDSPRenderConfig] = None) -> None:
        self.config = config or DDSPRenderConfig()
        self._fallback = FallbackDDSPRenderer(self.config)
        self._sf2_fallback: Optional[SF2Renderer] = None  # SF2 fallback for piano/bass
        self._guitar_impl: Optional[GuitarRendererImpl] = None
        self._violin_impl: Optional[ViolinRendererImpl] = None
        self._saxophone_impl: Optional[ViolinRendererImpl] = None
        # Torch-DDSP external routing via environment
        self._torchddsp_cmd = os.environ.get("TORCH_DDSP_CMD")
        self._torchddsp_instr = set(
            (os.environ.get("TORCH_DDSP_INSTRUMENTS") or "").lower().split(",")
        ) if os.environ.get("TORCH_DDSP_INSTRUMENTS") else set()

    def _get_guitar(self) -> Optional[GuitarRendererImpl]:
        if self._guitar_impl is None:
            try:
                self._guitar_impl = GuitarRendererImpl()
                print("[renderer.py] Succeed to initialise DDSP guitar renderer.")
            except Exception as exc:
                logging.warning("Failed to initialise DDSP guitar renderer: %s", exc)
                print("[renderer.py] Failed to initialise DDSP guitar renderer. Fallback to the additive renderer.")
                self._guitar_impl = None
        return self._guitar_impl


    def _get_violin(self) -> Optional[ViolinRendererImpl]:
        if self._violin_impl is None:
            try:
                self._violin_impl = ViolinRendererImpl(instrument="violin")
            except Exception as exc:
                logging.warning("Failed to initialise DDSP violin renderer: %s", exc)
                self._violin_impl = None
        return self._violin_impl

    def _get_saxophone(self) -> Optional[ViolinRendererImpl]:
        if self._saxophone_impl is None:
            try:
                self._saxophone_impl = ViolinRendererImpl(instrument="saxophone")
            except Exception as exc:
                logging.warning("Failed to initialise DDSP saxophone renderer: %s", exc)
                self._saxophone_impl = None
        return self._saxophone_impl

    def _get_sf2_fallback(self) -> Optional[SF2Renderer]:
        """Get SF2 renderer for piano/bass fallback (Steinway Model D274)"""
        if self._sf2_fallback is None:
            try:
                self._sf2_fallback = SF2Renderer()
                logging.info(f"SF2 Fallback initialized with: {self._sf2_fallback.sf2_path.name}")
            except Exception as exc:
                logging.warning("Failed to initialize SF2 fallback renderer: %s", exc)
                self._sf2_fallback = None
        return self._sf2_fallback

    def render(
        self,
        midi_path: Path,
        output_path: Path,
        instrument: InstrumentType,
        *,
        pitch_correction_strength: float = 1.0,
        text_prompt: Optional[str] = None,
        text_embed: Optional[np.ndarray] = None,
        fx_params: Optional[Dict[str, float]] = None,
    ) -> Tuple[Path, Dict[str, object]]:
        instrument_name = instrument.lower()

        # Optional route to external ddsp_pytorch if configured for this instrument
        if self._torchddsp_cmd and instrument_name in self._torchddsp_instr:
            try:
                from .ddsp_torch_renderer import TorchDDSPRenderer, TorchDDSPConfig  # type: ignore
                td = TorchDDSPRenderer(TorchDDSPConfig())
                return td.render(midi_path, output_path)
            except Exception as exc:
                logging.warning("Torch-DDSP render failed, falling back: %s", exc)

        # Guitar: Use DDSP Guitar renderer
        if instrument_name == "guitar":
            renderer = self._get_guitar()
            if renderer is not None:
                try:
                    path, meta = renderer.render(midi_path, output_path, pitch_correction_strength=pitch_correction_strength)
                    # 텍스트/임베딩 기반 후처리 FX 적용(있다면)
                    try:
                        self._apply_fx_inplace(path, instrument_name, text_prompt, fx_params)
                        if fx_params:
                            meta = {**meta, "fx": {**meta.get("fx", {}), **fx_params}}
                    except Exception:
                        pass
                    return path, meta
                except Exception as exc:  # pragma: no cover - defensive
                    logging.warning("DDSP guitar render failed, falling back: %s", exc)
            print(f"[renderer.py] Rendering guitar with the renderer class '{renderer}'.")
        
        # Piano/Bass: Use SF2 Renderer (Steinway Model D274)
        elif instrument_name in ("piano", "bass", "bright_piano", "electric_piano", "electric_bass"):
            sf2_renderer = self._get_sf2_fallback()
            print(f"[renderer_withpiano] Using {sf2_renderer} for instrument: {instrument_name}")
            if sf2_renderer is not None:
                try:
                    path, meta = sf2_renderer.render(midi_path, output_path, instrument=instrument_name, text_prompt=text_prompt)
                    meta["renderer_type"] = "sf2_steinway"
                    try:
                        self._apply_fx_inplace(path, instrument_name, text_prompt, fx_params, small_delta=True)
                        if fx_params:
                            meta = {**meta, "fx": {**meta.get("fx", {}), **fx_params}}
                    except Exception:
                        pass
                    return path, meta
                except Exception as exc:
                    logging.warning(f"SF2 rendering failed for {instrument_name}, using additive synthesis: {exc}")
        elif instrument_name == "violin":
            renderer = self._get_violin()
            if renderer is not None:
                try:
                    path, meta = renderer.render(midi_path, output_path)
                    try:
                        self._apply_fx_inplace(path, instrument_name, text_prompt, fx_params)
                        if fx_params:
                            meta = {**meta, "fx": {**meta.get("fx", {}), **fx_params}}
                    except Exception:
                        pass
                    return path, meta
                except Exception as exc:
                    logging.warning("DDSP violin render failed, falling back: %s", exc)
        elif instrument_name == "saxophone":
            renderer = self._get_saxophone()
            if renderer is not None:
                try:
                    path, meta = renderer.render(midi_path, output_path)
                    try:
                        self._apply_fx_inplace(path, instrument_name, text_prompt, fx_params)
                        if fx_params:
                            meta = {**meta, "fx": {**meta.get("fx", {}), **fx_params}}
                    except Exception:
                        pass
                    return path, meta
                except Exception as exc:
                    logging.warning("DDSP saxophone render failed, falling back: %s", exc)

        # Fallback: Additive synthesis for other instruments or if primary renderer failed
        path, meta = self._fallback.render(midi_path, output_path, instrument_name)
        meta["fallback_type"] = "additive"
        try:
            self._apply_fx_inplace(path, instrument_name, text_prompt, fx_params, small_delta=True)
            if fx_params:
                meta = {**meta, "fx": {**meta.get("fx", {}), **fx_params}}
        except Exception:
            pass
        return path, meta

    # ---- Text→FX mapping helpers ----
    def _fx_params_from_text(self, instrument: str, text_prompt: str, small_delta: bool = False) -> Dict[str, float]:
        t = (text_prompt or "").lower()
        # 기본 델타 크기
        k = 0.5 if small_delta else 1.0
        eq_low = 0.0
        eq_high = 0.0
        rev_mix = 0.0
        rev_room = 0.0
        limit_thr = 0.0
        def has(words: Iterable[str]) -> bool:
            return any(w in t for w in words)
        if has(["bright", "shiny", "sparkle", "airy"]):
            eq_high += 0.8 * k
            eq_low -= 0.3 * k
            rev_mix += 0.05 * k
        if has(["warm", "rich", "round"]):
            eq_low += 0.8 * k
            eq_high -= 0.4 * k
        if has(["dark", "mellow", "soft"]):
            eq_high -= 0.6 * k
            rev_mix += 0.02 * k
        if has(["airy", "hall", "space", "ambient", "wet"]):
            rev_mix += 0.12 * k
            rev_room += 0.08 * k
        if has(["dry", "intimate", "close"]):
            rev_mix -= 0.10 * k
            rev_room -= 0.05 * k
        if has(["punch", "hard", "harsh"]):
            limit_thr -= 0.03 * k
        if has(["soft", "smooth", "gentle"]):
            limit_thr += 0.02 * k
        return {
            "eq_low_db": float(eq_low),
            "eq_high_db": float(eq_high),
            "reverb_mix": float(rev_mix),
            "reverb_room": float(rev_room),
            "limiter_thresh": float(limit_thr),
        }

    def _apply_fx_inplace(
        self,
        path: Path,
        instrument: str,
        text_prompt: Optional[str],
        fx_params: Optional[Dict[str, float]],
        small_delta: bool = False,
    ) -> None:
        import soundfile as sf
        y, sr = sf.read(path, always_2d=True)
        # Derive params: prefer explicit fx_params; else fallback to text keywords
        if fx_params is None and text_prompt:
            fx_params = self._fx_params_from_text(instrument, text_prompt, small_delta=small_delta)
        if fx_params is None:
            return
        fx = self._fallback
        # EQ first (our DSP 3-band)
        eq_low = float(fx_params.get("eq_low_db", 0.0))
        eq_high = float(fx_params.get("eq_high_db", 0.0))
        rev_mix = float(fx_params.get("reverb_mix", 0.0))
        rev_room = float(fx_params.get("reverb_room", 0.0))
        thr_add = float(fx_params.get("limiter_thresh", 0.0))
        drive_db = float(fx_params.get("drive_db", 0.0))

        try:
            from pedalboard import (
                Pedalboard,
                Reverb,
                Limiter,
                Distortion,
                Gain,
                Compressor,
                HighpassFilter,
                LowpassFilter,
                Chorus,
                Phaser,
                Delay,
                load_plugin,
            )
            PB_OK = True
        except Exception:
            PB_OK = False

        out = []
        # Heavy guitar/e-guitar tone heuristics
        text_l = (text_prompt or "").lower()
        is_heavy = any(k in text_l for k in ("metal", "distorted", "crunch", "crunchy", "overdrive"))
        if is_heavy:
            # ENV knobs with sensible defaults
            try:
                dist_floor = float(os.environ.get("DIST_PREGAIN_DB", "8.0"))
            except Exception:
                dist_floor = 8.0
            try:
                hpf_min = float(os.environ.get("HPF_MIN_HZ_HEAVY", "90"))
            except Exception:
                hpf_min = 90.0
            try:
                rev_cap = float(os.environ.get("REV_MAX_HEAVY", "0.22"))
            except Exception:
                rev_cap = 0.22
            try:
                presence_db = float(os.environ.get("PRESENCE_DB", "0.8"))
            except Exception:
                presence_db = 0.8
            try:
                fizz_lpf = float(os.environ.get("FIZZ_LPF_HZ", "8000"))
            except Exception:
                fizz_lpf = 8000.0

            # Ensure minimum drive and tighter low-end
            drive_db = max(drive_db, dist_floor)
            hp_hz = max(float(fx_params.get("hp_hz", 0.0)), hpf_min)
            # Fizz control (upper lowpass cap)
            lp_hz = float(fx_params.get("lp_hz", 0.0)) if "lp_hz" in (fx_params or {}) else 0.0
            lp_hz = min(lp_hz if lp_hz > 0.0 else fizz_lpf, fizz_lpf)
            # Less reverb for tight rhythm
            rev_mix = max(0.0, min(rev_mix, rev_cap))
            # Slight high shelf for presence if not explicitly dark
            if eq_high == 0.0:
                eq_high = presence_db
        for ch in range(y.shape[1]):
            x = y[:, ch].astype(np.float32)
            if eq_low != 0.0 or eq_high != 0.0:
                x = fx._eq_3band(x, sr, eq_low, 0.0, eq_high)
            # Optional IR convolution via EXT_IR_PATH (non‑VST). If not set, try auto-pick from external/irs
            ir_path = os.environ.get("EXT_IR_PATH")
            if not ir_path or not os.path.exists(ir_path):
                try:
                    # IR profile selection: ENV IR_PROFILE overrides text
                    ir_profile = (os.environ.get("IR_PROFILE") or "").strip().lower() or None
                    want_cath = ir_profile == "catharsis" or (not ir_profile and any(k in (text_prompt or "").lower() for k in ("metal", "distort", "tight", "scooped")))
                    want_gh = ir_profile == "guitarhack" or (not want_cath and any(k in (text_prompt or "").lower() for k in ("crunch", "rock", "punchy")))
                    want_kal = ir_profile == "kalthallen" or (not (want_cath or want_gh) and any(k in (text_prompt or "").lower() for k in ("highgain", "thrash", "djent")))
                    roots = [Path.cwd()/"external"/"irs", Path.cwd()/"external"/"sf2", Path.cwd()/"external"]
                    candidates = []
                    for r in roots:
                        if not r.exists():
                            continue
                        # Prefer subfolders
                        sub = []
                        if want_cath:
                            sub += [r/"catharsis"]
                        if want_gh:
                            sub += [r/"guitarhack"]
                        if want_kal:
                            sub += [r/"kalthallen"]
                        sub += [r]
                        for sdir in sub:
                            if not sdir.exists():
                                continue
                            for p in sdir.rglob("*.wav"):
                                name = p.name.lower()
                                score = 0
                                if "s-preshigh" in name: score += 5  # common Catharsis file
                                if "57" in name or "sm57" in name: score += 2
                                if any(k in name for k in ("v30","v-30","vintage30")): score += 2
                                if want_cath and ("cath" in name or "s-pre" in name): score += 3
                                if want_gh and ("guitarhack" in str(p.parent).lower()): score += 3
                                if want_kal and ("kalthal" in str(p.parent).lower() or "kalthallen" in str(p.parent).lower()): score += 3
                                candidates.append((score, p))
                    if candidates:
                        candidates.sort(key=lambda t: t[0], reverse=True)
                        ir_path = str(candidates[0][1])
                except Exception:
                    ir_path = ir_path
            if ir_path and os.path.exists(ir_path):
                ir_mix = float(os.environ.get("EXT_IR_MIX", "0.2"))
                x = fx._convolve_ir(x, sr, ir_path, mix=ir_mix)
            hp_hz = float(fx_params.get("hp_hz", 0.0))
            lp_hz = float(fx_params.get("lp_hz", 0.0))
            if PB_OK:
                chain = []
                if hp_hz > 0.0:
                    chain.append(HighpassFilter(cutoff_frequency_hz=float(hp_hz)))
                if lp_hz > 0.0:
                    chain.append(LowpassFilter(cutoff_frequency_hz=float(lp_hz)))
                gain_db = float(fx_params.get("gain_db", 0.0))
                # In heavy mode, place distortion before compressor for more aggression
                if is_heavy and (drive_db and abs(drive_db) > 0.5):
                    chain.append(Distortion(drive_db=float(np.clip(drive_db, -18.0, 18.0))))
                if gain_db and abs(gain_db) > 0.1:
                    chain.append(Gain(gain_db=float(np.clip(gain_db, -18.0, 18.0))))
                cthr = fx_params.get("comp_threshold_db")
                cr = fx_params.get("comp_ratio")
                catk = fx_params.get("comp_attack_ms")
                crel = fx_params.get("comp_release_ms")
                if cthr is not None and cr is not None:
                    comp = Compressor()
                    comp.threshold_db = float(cthr)
                    comp.ratio = float(cr)
                    if catk is not None:
                        comp.attack_ms = float(catk)
                    if crel is not None:
                        comp.release_ms = float(crel)
                    chain.append(comp)
                # For non-heavy, apply distortion after compressor if requested
                if (not is_heavy) and (drive_db and abs(drive_db) > 0.5):
                    chain.append(Distortion(drive_db=float(np.clip(drive_db, -18.0, 18.0))))
                ch_mix = float(fx_params.get("chorus_mix", 0.0))
                if ch_mix > 0.0:
                    ch = Chorus()
                    ch.mix = float(np.clip(ch_mix, 0.0, 1.0))
                    ch.rate_hz = float(np.clip(fx_params.get("chorus_rate_hz", 0.8), 0.05, 5.0))
                    ch.depth = float(np.clip(fx_params.get("chorus_depth", 0.2), 0.0, 1.0))
                    chain.append(ch)
                ph_mix = float(fx_params.get("phaser_mix", 0.0))
                if ph_mix > 0.0:
                    ph = Phaser()
                    ph.mix = float(np.clip(ph_mix, 0.0, 1.0))
                    ph.rate_hz = float(np.clip(fx_params.get("phaser_rate_hz", 0.5), 0.05, 5.0))
                    ph.depth = float(np.clip(fx_params.get("phaser_depth", 0.3), 0.0, 1.0))
                    ph.centre_frequency_hz = float(np.clip(fx_params.get("phaser_center_hz", 700.0), 100.0, 4000.0))
                    chain.append(ph)
                d_mix = float(fx_params.get("delay_mix", 0.0))
                if d_mix > 0.0:
                    dl = Delay()
                    dl.mix = float(np.clip(d_mix, 0.0, 1.0))
                    dl.delay_seconds = float(np.clip(fx_params.get("delay_seconds", 0.3), 0.01, 1.2))
                    dl.feedback = float(np.clip(fx_params.get("delay_feedback", 0.25), 0.0, 0.98))
                    chain.append(dl)
                # External reverb plugin (VST3/AU) support via environment variable
                # EXT_REVERB_PLUGIN=/abs/path/Plugin.vst3
                # EXT_REVERB_PARAMS='{"Mix":0.2, "Room Size":0.6}'
                ext_rev_path = os.environ.get("EXT_REVERB_PLUGIN")
                ext_rev_params = os.environ.get("EXT_REVERB_PARAMS")
                ext_reverb_added = False
                if ext_rev_path:
                    try:
                        ext_rv = load_plugin(ext_rev_path)
                        # set parameters if provided
                        if ext_rev_params:
                            try:
                                params = json.loads(ext_rev_params)
                            except Exception:
                                params = None
                            if params:
                                # Try setting by name if available
                                try:
                                    # Newer pedalboard exposes .parameters iterable
                                    for p in getattr(ext_rv, "parameters", []):
                                        name = getattr(p, "name", None)
                                        if name and name in params:
                                            try:
                                                p.value = float(params[name])
                                            except Exception:
                                                pass
                                except Exception:
                                    pass
                        chain.append(ext_rv)
                        ext_reverb_added = True
                    except Exception:
                        ext_reverb_added = False
                if not ext_reverb_added and (rev_mix or rev_room):
                    rv = Reverb()
                    rv.room_size = float(np.clip(0.3 + rev_room, 0.0, 1.0))
                    rv.wet_level = float(np.clip(rev_mix, 0.0, 1.0))
                    rv.dry_level = 1.0
                    rv.damping = 0.5
                    rv.width = 1.0
                    chain.append(rv)
                if thr_add:
                    lm = Limiter()
                    lm.threshold_db = float(np.clip(-0.2 + thr_add * 10.0, -12.0, -0.2))
                    chain.append(lm)
                if chain:
                    board = Pedalboard(chain)
                    x = board(x, sr).astype(np.float32)
                # Optional final waveshaper: soft/hard clipping via keywords
                try:
                    clip_soft = any(k in text_l for k in ("soft clip", "softclip", "saturation", "tube", "tape"))
                    clip_hard = any(k in text_l for k in ("hard clip", "hardclip", "fuzz", "square", "brick"))
                    g = float(10.0 ** (float(drive_db) / 20.0)) if drive_db else 1.0
                    if clip_hard and not clip_soft:
                        try:
                            thr = float(os.environ.get("CLIP_HARD_THR", "0.8"))
                        except Exception:
                            thr = 0.8
                        x = np.clip(g * x, -thr, thr).astype(np.float32)
                    elif clip_soft:
                        shape = (os.environ.get("SOFT_SHAPE", "tanh").strip().lower())
                        gx = g * x
                        if shape == "atan":
                            x = (2.0 / np.pi) * np.arctan(gx).astype(np.float32)
                        else:
                            x = np.tanh(gx).astype(np.float32)
                    x = np.clip(x, -0.98, 0.98)
                except Exception:
                    pass
            else:
                # fallback to simple Schroeder + soft limiter
                if rev_mix or rev_room:
                    x = fx._reverb_schroeder(x, sr, room=max(0.0, 0.3 + rev_room), mix=max(0.0, rev_mix))
                thr = float(np.clip(0.98 + thr_add, 0.85, 0.995))
                x = fx._limiter_soft(x, thresh=thr)
            out.append(x)
        y_out = np.stack(out, axis=1)
        sf.write(str(path), y_out, sr, subtype="PCM_16")
