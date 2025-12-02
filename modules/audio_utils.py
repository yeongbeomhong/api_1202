"""오디오 유틸리티: 음량 정규화, 아티팩트 제거"""

from __future__ import annotations
import numpy as np
from pathlib import Path
from typing import Tuple, Optional
import librosa


def normalize_audio_safe(
    audio: np.ndarray,
    sr: int,
    target_lufs: float = -14.0,
    peak_limit: float = -1.0,
    reference_path: Optional[Path] = None,
) -> np.ndarray:
    """
    안전한 음량 정규화 (LUFS 기반 + peak limiting)

    Args:
        audio: 오디오 배열 (shape: [samples] 또는 [samples, channels])
        sr: 샘플레이트
        target_lufs: 타겟 LUFS (기본 -14dB, 스트리밍 표준)
        peak_limit: Peak 리미트 (기본 -1dB, 클리핑 방지)
        reference_path: 참조 오디오 (있으면 해당 음량보다 약간 크게)

    Returns:
        정규화된 오디오
    """
    audio = audio.astype(np.float32)

    # 참조 오디오가 있으면 해당 RMS보다 약간 크게
    if reference_path and reference_path.exists():
        try:
            import soundfile as sf
            ref_audio, _ = sf.read(str(reference_path), always_2d=False)
            if ref_audio.ndim > 1:
                ref_audio = ref_audio.mean(axis=1)
            ref_rms = float(np.sqrt(np.mean(ref_audio ** 2)))

            # 현재 RMS
            if audio.ndim > 1:
                curr_rms = float(np.sqrt(np.mean(audio ** 2)))
            else:
                curr_rms = float(np.sqrt(np.mean(audio ** 2)))

            # 참조보다 1.2배 크게 (약 1.6dB 증가)
            target_rms = ref_rms * 1.2
            gain = target_rms / (curr_rms + 1e-9)

            # 과도한 증폭 방지 (최대 +6dB)
            gain = min(gain, 2.0)
            audio = audio * gain
        except Exception:
            pass
    else:
        # LUFS 기반 정규화 (간이 구현: RMS → LUFS 근사)
        if audio.ndim > 1:
            rms = float(np.sqrt(np.mean(audio ** 2)))
        else:
            rms = float(np.sqrt(np.mean(audio ** 2)))

        # RMS to dBFS
        rms_db = 20.0 * np.log10(rms + 1e-9)

        # LUFS 근사 (K-weighting 없이 간단히)
        current_lufs = rms_db

        # Gain 계산
        gain_db = target_lufs - current_lufs
        gain = 10.0 ** (gain_db / 20.0)

        audio = audio * gain

    # Peak limiting
    peak = float(np.abs(audio).max())
    peak_db_limit = 10.0 ** (peak_limit / 20.0)

    if peak > peak_db_limit:
        audio = audio * (peak_db_limit / peak)

    # Soft clip (마지막 안전장치)
    audio = np.tanh(audio * 0.95)

    return audio


def detect_octave_errors(
    midi_pitches: np.ndarray,
    confidence: np.ndarray,
    times: np.ndarray,
    window_sec: float = 0.5,
) -> np.ndarray:
    """
    옥타브 에러 감지 및 보정 (하이피치 아티팩트 해결)

    급격한 옥타브 점프(±12 semitone)를 감지하고 보정

    Args:
        midi_pitches: MIDI 피치 배열 (Hz를 librosa.hz_to_midi로 변환한 값)
        confidence: 신뢰도 배열 (CREPE confidence)
        times: 타임스탬프 배열
        window_sec: 컨텍스트 윈도우 (초)

    Returns:
        보정된 MIDI 피치 배열
    """
    pitches = midi_pitches.copy()
    n = len(pitches)

    if n < 3:
        return pitches

    # 중앙값 필터로 outlier 감지
    window_size = max(3, int(window_sec / (times[1] - times[0] + 1e-9)))
    if window_size % 2 == 0:
        window_size += 1

    from scipy.signal import medfilt
    median_pitch = medfilt(pitches, kernel_size=window_size)

    # 편차가 큰 프레임 찾기 (±10 semitone 이상)
    diff = np.abs(pitches - median_pitch)
    outliers = diff > 10.0

    # 신뢰도 낮은 프레임도 의심
    if confidence is not None and len(confidence) == n:
        low_conf = confidence < 0.5
        outliers = outliers | low_conf

    # 옥타브 단위로 보정
    for i in np.where(outliers)[0]:
        # 주변 프레임의 중앙값
        left = max(0, i - 5)
        right = min(n, i + 6)
        context = pitches[left:right]
        context_valid = context[np.isfinite(context)]

        if len(context_valid) == 0:
            continue

        median_context = float(np.median(context_valid))

        # 현재 값과 중앙값의 차이
        delta = pitches[i] - median_context

        # 옥타브 단위로 가장 가까운 값 찾기
        octave_shift = round(delta / 12.0)

        if abs(octave_shift) > 0:
            pitches[i] = pitches[i] - octave_shift * 12.0

    return pitches


def improve_guitar_realism(
    midi: 'pretty_midi.PrettyMIDI',
    style: str = "rock",
) -> 'pretty_midi.PrettyMIDI':
    """
    기타 리얼리즘 개선

    - Velocity curve 조정 (기타 특성에 맞게)
    - 짧은 노트 제거 (unplayable grace notes)
    - 슬라이드/벤드 힌트 (연속된 같은 피치)

    Args:
        midi: PrettyMIDI 객체
        style: "rock" | "metal" | "jazz" | "clean"

    Returns:
        개선된 PrettyMIDI 객체
    """
    import pretty_midi

    # Velocity 범위 (기타는 극단적인 velocity 잘 안 씀)
    if style in {"metal", "rock"}:
        vel_min, vel_max = 80, 110
    elif style == "jazz":
        vel_min, vel_max = 50, 90
    else:  # clean
        vel_min, vel_max = 60, 100

    for instrument in midi.instruments:
        if instrument.is_drum:
            continue

        # 1) Velocity curve 조정
        velocities = [n.velocity for n in instrument.notes]
        if velocities:
            vel_min_orig = min(velocities)
            vel_max_orig = max(velocities)

            for note in instrument.notes:
                # 정규화 후 재매핑
                if vel_max_orig > vel_min_orig:
                    norm = (note.velocity - vel_min_orig) / (vel_max_orig - vel_min_orig)
                else:
                    norm = 0.5

                # Sigmoid curve (중간 강조)
                norm_curved = 1.0 / (1.0 + np.exp(-6.0 * (norm - 0.5)))

                new_vel = int(vel_min + norm_curved * (vel_max - vel_min))
                note.velocity = int(np.clip(new_vel, 1, 127))

        # 2) 짧은 노트 제거 (< 50ms는 unplayable)
        min_duration = 0.05
        instrument.notes = [n for n in instrument.notes if (n.end - n.start) >= min_duration]

        # 3) 슬라이드 힌트: 연속된 같은 피치는 하나로 병합
        if len(instrument.notes) > 1:
            merged = []
            current = instrument.notes[0]

            for next_note in instrument.notes[1:]:
                # 같은 피치이고 간격이 50ms 이내면 병합
                if (next_note.pitch == current.pitch and
                    next_note.start - current.end < 0.05):
                    current.end = next_note.end
                    current.velocity = max(current.velocity, next_note.velocity)
                else:
                    merged.append(current)
                    current = next_note

            merged.append(current)
            instrument.notes = merged

    return midi


def apply_expression_humanize(
    audio: np.ndarray,
    sr: int,
    midi: 'pretty_midi.PrettyMIDI',
    amount: float = 0.3,
) -> np.ndarray:
    """
    기계적 사운드 개선: 노트별 미세한 타이밍/다이나믹 변화

    Args:
        audio: 렌더된 오디오
        sr: 샘플레이트
        midi: MIDI 객체 (노트 타이밍 참조)
        amount: 휴머나이즈 강도 (0.0=off, 1.0=max)

    Returns:
        휴머나이즈된 오디오
    """
    if amount <= 0.0:
        return audio

    amount = float(np.clip(amount, 0.0, 1.0))

    # 노트별 envelope 미세 조정
    for instrument in midi.instruments:
        if instrument.is_drum:
            continue

        for note in instrument.notes:
            start_sample = int(note.start * sr)
            end_sample = int(note.end * sr)

            if start_sample >= len(audio) or end_sample > len(audio):
                continue

            duration = end_sample - start_sample
            if duration < 10:
                continue

            # 미세한 attack 변화 (pick noise simulation)
            attack_len = min(int(0.01 * sr), duration // 4)
            if attack_len > 0:
                # Slight randomization
                rand_factor = 1.0 + amount * 0.1 * (np.random.rand() - 0.5)

                if audio.ndim == 1:
                    audio[start_sample:start_sample + attack_len] *= rand_factor
                else:
                    audio[start_sample:start_sample + attack_len, :] *= rand_factor

            # 미세한 decay 변화
            decay_len = min(int(0.05 * sr), duration // 3)
            if decay_len > 0:
                decay_curve = np.linspace(1.0, 0.95, decay_len)
                decay_curve += amount * 0.05 * (np.random.rand(decay_len) - 0.5)

                if audio.ndim == 1:
                    audio[start_sample + attack_len:start_sample + attack_len + decay_len] *= decay_curve
                else:
                    audio[start_sample + attack_len:start_sample + attack_len + decay_len, :] *= decay_curve[:, None]

    return audio
