from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional, Tuple
import os
import time

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT  # = shared_v2i_mvp/modules/
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

import json
import importlib.util
import librosa
import numpy as np
import pretty_midi
from scipy.signal import medfilt, find_peaks

from preprocess import BasePreprocessor, PreprocessConfig
from pitch import PitchConfig, extract_crepe, extract_pyin, merge_tracks
from quantize import contour_to_notes, quantize_notes, QuantConfig
from midi.key_correct import KeyCorrector, KeyDetectionResult, KeyEstimator
from ddsp_renderer_withpiano import DDSPRenderConfig, HybridDDSPRenderer
from audio_utils import (
    normalize_audio_safe,
    detect_octave_errors,
    improve_guitar_realism,
    apply_expression_humanize,
)

# Basic Pitch 동적 로딩
_basic_pitch_path = PROJECT_ROOT / "pitch" / "basic_pitch_bridge.py"
_bp_spec = importlib.util.spec_from_file_location("basic_pitch_bridge_internal", _basic_pitch_path)
if _bp_spec is None or _bp_spec.loader is None:
    raise ImportError(f"Unable to load Basic Pitch bridge from {_basic_pitch_path}")
_bp_module = importlib.util.module_from_spec(_bp_spec)
sys.modules[_bp_spec.name] = _bp_module
_bp_spec.loader.exec_module(_bp_module)
BasicPitchConfig = _bp_module.BasicPitchConfig
BasicPitchTranscriber = _bp_module.BasicPitchTranscriber

# 텍스트 파싱 모듈
try:
    from text.parser import parse_prompt
    _PARSER_AVAILABLE = True
except Exception:
    _PARSER_AVAILABLE = False

# CLAP 임베딩 모듈
try:
    from text.clap_mini import CLAPMiniEncoder, CLAPMiniConfig
    _CLAP_AVAILABLE = True
except Exception:
    _CLAP_AVAILABLE = False

# 무드 매핑 모듈
try:
    from text.mood_map import compute_fx_from_text
    _MOODMAP_AVAILABLE = True
except Exception:
    _MOODMAP_AVAILABLE = False

# 키워드 매핑 모듈
try:
    from text.keyword_map import compute_fx_from_keywords
    _KEYWORD_AVAILABLE = True
except Exception:
    _KEYWORD_AVAILABLE = False

# 프리셋 모듈
try:
    from text.presets import PRESETS
    _PRESETS_AVAILABLE = True
except Exception:
    _PRESETS_AVAILABLE = False

# GM 프로그램 매핑
try:
    from text.gm_map import find_gm_program_from_text
    _GM_MAP_AVAILABLE = True
except Exception:
    _GM_MAP_AVAILABLE = False

# KeyNet 모듈
try:
    from midi.key_crnn import KeyNetConfig
    _KEYNET_AVAILABLE = True
except Exception:
    _KEYNET_AVAILABLE = False


class FullV2IPipeline:
    """
    완전한 Voice-to-Instrument 파이프라인

    Features:
    - 허밍/보컬 → MIDI 전사 (CREPE+PYIN+BasicPitch)
    - 텍스트 프롬프트 기반 악기/키/무드 파싱
    - CLAP 임베딩 + 키워드 기반 FX 파라미터 매핑
    - 3-source 앙상블 키 감지 (KeyNet+Essentia+Librosa)
    - 키 힌트 또는 크로매틱 오토튠
    - DDSP 렌더링 + Pedalboard FX 적용
    """

    def __init__(
        self,
        preprocess_config: Optional[PreprocessConfig] = None,
        ddsp_config: Optional[DDSPRenderConfig] = None,
        pitch_config: Optional[PitchConfig] = None,
        basic_pitch_config: Optional[BasicPitchConfig] = None,
        *,
        disable_preprocess: Optional[bool] = None,
        key_mode: Optional[str] = None,  # 'auto' | 'off' | 'hint' | 'chromatic'
        key_hint: Optional[str] = None,
        text_prompt: Optional[str] = None, 
        #If the key-related information is mixed(included) in text_prompt, this information will be used in priority, rather than key_mode and key_hint.
    ) -> None:
        """
        Args:
            preprocess_config: 전처리 설정
            ddsp_config: DDSP 렌더러 설정
            pitch_config: F0 추출 설정
            basic_pitch_config: BasicPitch 설정
            disable_preprocess: 전처리 비활성화 (환경변수 PREPROCESS=off 지원)
            key_mode: 키 보정 모드
                - 'auto': 3-source 앙상블 자동 감지 (기본)
                - 'off': 보정 안 함
                - 'hint': 사용자 키 힌트 강제 적용
                - 'chromatic': 크로매틱 스케일 오토튠 (12음 모두 허용)
            key_hint: 키 힌트 (예: "C# minor", "Eb dorian")
            text_prompt: 텍스트 프롬프트 (악기/키/무드)
        """
        self.preprocess = BasePreprocessor(preprocess_config or PreprocessConfig())
        self.pitch_config = pitch_config or PitchConfig()
        self.quant_config = QuantConfig()

        # KeyEstimator 초기화 (KeyNet 앙상블 지원)
        try:
            if _KEYNET_AVAILABLE:
                models_dir = ROOT.parent / 'models'  # shared_v2i_mvp_1127/models/
                latest_ckpt = None
                if models_dir.exists():
                    candidates = sorted(models_dir.glob('keynet_*.pt'),
                                        key=lambda p: p.stat().st_mtime, reverse=True)
                    if candidates:
                        latest_ckpt = candidates[0]

                # 환경변수 오버라이드
                keynet_mode = os.environ.get('KEYNET_MODE', 'ensemble')
                key_ckpt_env = os.environ.get('KEYNET_CKPT')
                if key_ckpt_env:
                    latest_ckpt = Path(key_ckpt_env)

                weights_env = os.environ.get('KEYNET_WEIGHTS')
                weights_dict = None
                if weights_env:
                    try:
                        weights_dict = json.loads(weights_env)
                    except Exception:
                        weights_dict = None

                smooth_env = float(os.environ.get('KEYNET_SMOOTH', '0'))

                if latest_ckpt is not None and keynet_mode != 'off':
                    estimator = KeyEstimator(
                        use_keynet=keynet_mode,
                        keynet_config=KeyNetConfig(checkpoint=latest_ckpt),
                        weights=weights_dict,
                        smooth_sec=smooth_env
                    )
                else:
                    estimator = KeyEstimator()
            else:
                estimator = KeyEstimator()
        except Exception:
            estimator = KeyEstimator()

        self.key_corrector = KeyCorrector(estimator)
        self.renderer = HybridDDSPRenderer(ddsp_config)
        self.basic_pitch = BasicPitchTranscriber(basic_pitch_config)

        # 전처리 비활성화 플래그
        if disable_preprocess is None:
            env_mode = os.environ.get("PREPROCESS", "on").strip().lower()
            disable_preprocess = env_mode in {"off", "false", "0", "none"}
        self.disable_preprocess = bool(disable_preprocess)

        # 키 교정 모드
        env_key_mode = os.environ.get("KEY_MODE")
        self.key_mode = (key_mode or env_key_mode or "auto").strip().lower()
        self.key_hint = key_hint or os.environ.get("KEY_HINT")

        # 텍스트 프롬프트
        self.text_prompt = (text_prompt or os.environ.get("TEXT_PROMPT") or "").strip() or None

    def run(
        self,
        audio_path: Path,
        output_dir: Path,
        summary_path: Path | None = None,
        instrument: str = "guitar",
    ) -> Dict[str, object]:
        """
        허밍→악기 변환 파이프라인 실행

        Args:
            audio_path: 입력 오디오 (허밍/보컬)
            output_dir: 출력 디렉토리
            summary_path: 요약 JSON 경로 (옵션)
            instrument: 타겟 악기 (guitar/piano/violin/saxophone)

        Returns:
            요약 딕셔너리 (MIDI, 렌더 오디오, 메타데이터)
        """
        t_all0 = time.perf_counter()
        output_dir.mkdir(parents=True, exist_ok=True)
        timings: Dict[str, float] = {}

        # ========== 1. 텍스트 파싱 ==========
        parsed_instrument: Optional[str] = None
        parsed_key_hint: Optional[str] = None
        mood_text: Optional[str] = None

        if self.text_prompt and _PARSER_AVAILABLE:
            try: #If inst,key,mood info is mixed in text_prompt, parse them first.
                parsed = parse_prompt(self.text_prompt)
                parsed_instrument = parsed.get("instrument")
                parsed_key_hint = parsed.get("key_hint")
                mood_text = parsed.get("mood")
            except Exception: #If info is not mixed, regard whole text as mood-related info.
                parsed_instrument = None
                parsed_key_hint = None
                mood_text = self.text_prompt
        elif self.text_prompt:
            mood_text = self.text_prompt
        else:
            print("[Pipeline] No text prompt is given from the user.")

        if self.text_prompt:
            try:
                (output_dir / f"{audio_path.stem}_text.txt").write_text(
                    self.text_prompt, encoding="utf-8"
                )
            except Exception:
                pass
        # 키 힌트 자동 주입 (사용자가 key_mode를 입력하지 않고 text_prompt에 키 정보를 섞어놓은 경우)
        if parsed_key_hint and self.key_mode not in {"off", "hint", "chromatic"}:
            self.key_mode = "hint"
            self.key_hint = parsed_key_hint

        # ========== 2. 전처리 ==========
        if self.disable_preprocess:
            preprocessed_path = audio_path
            preprocess_meta = {"disabled": True}
        else:
            t0 = time.perf_counter()
            preprocessed_path = output_dir / f"{audio_path.stem}_base_pre.wav"
            preprocess_meta = self.preprocess(audio_path, preprocessed_path)
            timings["preprocess_sec"] = round(time.perf_counter() - t0, 4)

        # ========== 3. F0 추출 ==========
        # 외부 F0 모드 지원
        external_mode = (os.environ.get("TRANSCRIBE_MODE", "").strip().lower() == "external")
        f0_mode = (os.environ.get("F0_MODE") or "merge").strip().lower()

        quantized = None
        note_stats: Dict[str, object] = {}

        if not external_mode:
            t0 = time.perf_counter()

            # 1) 외부 F0 사용
            if f0_mode == "external":
                ext_f0_path = os.environ.get("EXTERNAL_F0_PATH")
                if not ext_f0_path:
                    f0_dir = os.environ.get("EXTERNAL_F0_DIR")
                    if f0_dir:
                        cand = Path(f0_dir) / f"{audio_path.stem}.npy"
                        if cand.exists():
                            ext_f0_path = str(cand)

                if not ext_f0_path:
                    # 커맨드 실행하여 생성
                    f0_cmd = os.environ.get("F0_CMD") or os.environ.get("TRANSCRIBE_F0_CMD")
                    if f0_cmd:
                        try:
                            import subprocess as _sp
                            tmp_out = output_dir / f"{audio_path.stem}_f0.npy"
                            cmd = f0_cmd.replace("{audio}", str(preprocessed_path)).replace("{out}", str(tmp_out))
                            _sp.run(cmd, shell=True, check=True)
                            if tmp_out.exists():
                                ext_f0_path = str(tmp_out)
                        except Exception:
                            ext_f0_path = None

                if not ext_f0_path or not Path(ext_f0_path).exists():
                    raise RuntimeError(
                        "F0_MODE=external 이지만 외부 F0(np.npy)을 찾지 못했습니다. "
                        "EXTERNAL_F0_DIR/EXTERNAL_F0_PATH/F0_CMD 확인"
                    )

                f0_arr = np.load(ext_f0_path)
                if f0_arr.ndim == 2 and f0_arr.shape[1] >= 2:
                    merged_pitch = f0_arr[:, 0].astype(float)
                    crepe_conf = f0_arr[:, 1].astype(np.float32)
                else:
                    merged_pitch = f0_arr.astype(float).reshape(-1)
                    crepe_conf = np.ones_like(merged_pitch, dtype=np.float32)
                pyin_pitch = merged_pitch.copy()
            else:
                # 2) 내부 F0 경로
                try:
                    crepe_pitch, crepe_conf = extract_crepe(preprocessed_path, self.pitch_config)
                except Exception:
                    crepe_pitch = None
                    crepe_conf = None

                try:
                    pyin_pitch = extract_pyin(preprocessed_path, self.pitch_config)
                except Exception:
                    pyin_pitch = None

                if f0_mode == "crepe-only" and crepe_pitch is not None:
                    merged_pitch = crepe_pitch
                    crepe_conf = crepe_conf if crepe_conf is not None else np.ones_like(merged_pitch, dtype=np.float32)
                elif f0_mode == "pyin-only" and pyin_pitch is not None:
                    merged_pitch = pyin_pitch
                    crepe_conf = np.zeros_like(merged_pitch, dtype=np.float32)
                else:
                    # 기본: merge (CREPE+PYIN)
                    if crepe_pitch is None and pyin_pitch is None:
                        raise RuntimeError("F0 추출 실패: CREPE/PYIN 모두 사용 불가")
                    if crepe_pitch is None:
                        merged_pitch = pyin_pitch
                        crepe_conf = np.zeros_like(merged_pitch, dtype=np.float32)
                    elif pyin_pitch is None:
                        merged_pitch = crepe_pitch
                        crepe_conf = crepe_conf if crepe_conf is not None else np.ones_like(merged_pitch, dtype=np.float32)
                    else:
                        merged_pitch = merge_tracks(crepe_pitch, crepe_conf, pyin_pitch)

            # Pitch smoothing (중앙값 필터)
            try:
                k = int(os.environ.get("PITCH_MEDFILT_K", "5"))
                if k >= 2 and k % 2 == 0:
                    k += 1  # median filter requires odd kernel
                k = max(k, 1)
                merged_pitch = medfilt(merged_pitch.astype(float), kernel_size=k)
            except Exception:
                pass

            timings["pitch_sec"] = round(time.perf_counter() - t0, 4)

            times = librosa.times_like(
                merged_pitch,
                sr=self.pitch_config.sample_rate,
                hop_length=self.pitch_config.hop_length,
            )
            merged_midi = librosa.hz_to_midi(merged_pitch)

            # 옥타브 에러 감지 및 보정 (하이피치 아티팩트 해결)
            try:
                merged_midi = detect_octave_errors(
                    merged_midi, crepe_conf, times, window_sec=0.5
                )
            except Exception as e:
                print(f"옥타브 보정 스킵: {e}")

            # ========== 4. MIDI 전사 ==========
            t0 = time.perf_counter()
            bp_result = self.basic_pitch.transcribe(
                preprocessed_path,
                save_outputs=False,
                experiment_name=audio_path.stem,
            )
        else:
            # 외부 예측 MIDI 불러오기
            ext_dir = os.environ.get("EXTERNAL_PRED_DIR")
            ext_cmd = os.environ.get("TRANSCRIBE_CMD")
            pred_path: Optional[Path] = None

            if ext_dir:
                candidate = Path(ext_dir) / f"{audio_path.stem}.mid"
                if candidate.exists():
                    pred_path = candidate

            if pred_path is None and ext_cmd:
                try:
                    import subprocess as _sp
                    tmp_out = output_dir / f"{audio_path.stem}_external.mid"
                    cmd = ext_cmd.replace("{audio}", str(preprocessed_path)).replace("{out}", str(tmp_out))
                    _sp.run(cmd, shell=True, check=True)
                    if tmp_out.exists():
                        pred_path = tmp_out
                except Exception:
                    pred_path = None

            if pred_path is None:
                raise RuntimeError(
                    "TRANSCRIBE_MODE=external 이지만 예측 미디를 찾거나 생성하지 못했습니다. "
                    "EXTERNAL_PRED_DIR 또는 TRANSCRIBE_CMD 지정 필요"
                )

            # 로드해서 겹침 트리밍 적용 후 quantized로 사용
            pm_ext = pretty_midi.PrettyMIDI(str(pred_path))
            quantized = []
            for inst in pm_ext.instruments:
                if inst.is_drum:
                    continue
                quantized.extend(inst.notes)
            quantized.sort(key=lambda n: (n.start, n.end))

            try:
                trim_ms = float(os.environ.get("NOTE_TRIM_OVERLAP_MS", "0"))
                if trim_ms and trim_ms > 0 and quantized:
                    eps = max(0.0, trim_ms) / 1000.0
                    for a, b in zip(quantized, quantized[1:]):
                        if a.end > b.start - eps:
                            a.end = max(a.start, b.start - eps)
            except Exception:
                pass

            note_stats = {"external": True, "source": str(pred_path)}

        if not external_mode:
            basic_events = bp_result["note_events"]

            # Optional onset snapping via SuperFlux-style novelty fusion
            onset_mode = os.environ.get("ONSET_MODE", "off").strip().lower()
            if onset_mode in {"fusion", "superflux"} and basic_events:
                try:
                    snapped = self._snap_onsets_superflux(preprocessed_path, basic_events)
                    if snapped:
                        basic_events = snapped
                except Exception:
                    pass

            contour_fallback = contour_to_notes(times, merged_midi, threshold=0.30)
            notes, note_stats = self._notes_from_basic_pitch(
                basic_events,
                merged_midi,
                crepe_conf,
                times,
                contour_fallback,
            )

            if not notes:
                notes = contour_fallback
                note_stats.setdefault("fallback", True)

            quantized = quantize_notes(notes, self.quant_config)

        # Overlap trimming (기본 활성화)
        try:
            trim_ms = float(os.environ.get("NOTE_TRIM_OVERLAP_MS", "10"))  # 기본 10ms
            min_dur_sec = 0.05  # 최소 50ms 보장

            if trim_ms > 0 and quantized:
                eps = trim_ms / 1000.0
                quantized.sort(key=lambda n: (n.start, n.end))

                for a, b in zip(quantized, quantized[1:]):
                    if a.end > b.start - eps:
                        # 앞 노트를 trim하되 최소 duration 보장
                        new_end = max(a.start + min_dur_sec, b.start - eps)
                        a.end = new_end
        except Exception:
            pass

        # Cap last note tail extension
        try:
            max_tail = float(os.environ.get("NOTE_MAX_TAIL_SEC", "0.20"))
            if max_tail and quantized and notes:
                raw_last_end = max((n.end for n in notes), default=0.0)
                hard_end = raw_last_end + max_tail
                for n in quantized:
                    if n.end > hard_end:
                        n.end = max(n.start, hard_end)
        except Exception:
            pass

        # Optional: extend note tails using energy
        try:
            tail_db = float(os.environ.get("NOTE_TAIL_DB", "-40"))
            tail_pad = float(os.environ.get("NOTE_TAIL_PAD", "0.02"))
            if tail_db < 0:
                import soundfile as _sf
                y, sr_ = _sf.read(str(preprocessed_path), always_2d=False)
                if y.ndim > 1:
                    y = y.mean(axis=1)

                win = max(int(0.010 * sr_), 1)
                ker = np.ones(win, dtype=np.float32) / float(win)
                env = np.abs(y).astype(np.float32)
                env = np.convolve(env, ker, mode="same")
                thr = float(env.max()) * (10.0 ** (tail_db / 20.0))
                last = int(np.argmax(env[::-1] > thr))
                if last > 0:
                    audio_end = (env.size - last) / sr_
                else:
                    audio_end = y.size / sr_
                audio_end = max(0.0, audio_end - 1e-3)

                if quantized:
                    if quantized[-1].end < audio_end:
                        quantized[-1].end = min(audio_end + tail_pad, audio_end)
        except Exception:
            pass

        timings["transcribe_quantize_sec"] = round(time.perf_counter() - t0, 4)

        # ========== 5. MIDI 저장 ==========
        pm = pretty_midi.PrettyMIDI()

        # GM 프로그램 매핑 (텍스트 기반)
        program_num = 0
        program_name: Optional[str] = None
        if self.text_prompt and parsed_instrument not in {"guitar", "piano"} and _GM_MAP_AVAILABLE:
            try:
                gm = find_gm_program_from_text(self.text_prompt)
                if gm is not None:
                    program_num, program_name = int(gm[0]), gm[1]
            except Exception:
                program_num = 0
                program_name = None

        pm_instrument = pretty_midi.Instrument(program=program_num)
        pm_instrument.notes.extend(quantized)
        pm.instruments.append(pm_instrument)

        # 텍스트로 악기 제안이 있으면 우선 (instrument_name 결정)
        if parsed_instrument and parsed_instrument in {"guitar", "piano", "violin", "saxophone"}:
            instrument = parsed_instrument
        instrument_name = instrument.lower()

        # 기타 리얼리즘 개선 (velocity curve, 짧은 노트 제거)
        if instrument_name == "guitar":
            try:
                # 텍스트 기반 스타일 감지
                text_lower = (self.text_prompt or "").lower()
                if any(k in text_lower for k in ["metal", "distorted", "highgain"]):
                    style = "metal"
                elif any(k in text_lower for k in ["crunch", "rock", "overdrive"]):
                    style = "rock"
                elif any(k in text_lower for k in ["jazz", "mellow"]):
                    style = "jazz"
                else:
                    style = "clean"
                pm = improve_guitar_realism(pm, style=style)
                print(f"[Pipeline] The guitar style is set to '{style}'")
            except Exception as e:
                print(f"기타 리얼리즘 개선 스킵: {e}")
        

        midi_path = output_dir / f"{audio_path.stem}_base.mid"
        pm.write(str(midi_path))

        # ========== 6. 키 코렉션 ==========
        keycorr_path = output_dir / f"{audio_path.stem}_base_keycorr.mid"

        try:
            key_corr_strength = float(os.environ.get("KEY_CORR_STRENGTH", "1.0"))
        except Exception:
            key_corr_strength = 1.0
        key_corr_strength = float(np.clip(key_corr_strength, 0.0, 1.0))

        t0 = time.perf_counter()

        if self.key_mode in {"off", "none"}:
            # 키 교정 스킵
            pm_original = pretty_midi.PrettyMIDI(str(midi_path))
            pm_original.write(str(keycorr_path))
            key_result = KeyDetectionResult(
                tonic="unchanged",
                mode="major",
                confidence=0.0,
                source="off",
            )
        elif self.key_mode == "chromatic":
            # 크로매틱 오토튠 (12음 모두 허용, 반음 단위 스냅)
            key_result = self._chromatic_autotune(
                midi_path=midi_path,
                output_path=keycorr_path,
                correction_strength=key_corr_strength,
            )
        elif self.key_mode == "hint" and self.key_hint:
            # 사용자 키 힌트 강제
            key_result = self.key_corrector.correct_midi(
                midi_path=midi_path,
                audio_path=None,
                output_path=keycorr_path,
                key_hint=self.key_hint,
                correction_strength=key_corr_strength,
            )
        else:  # "auto"
            # 3-source 앙상블 자동 감지
            key_result = self.key_corrector.correct_midi(
                midi_path=midi_path,
                audio_path=preprocessed_path,
                output_path=keycorr_path,
                correction_strength=key_corr_strength,
            )

        timings["key_correct_sec"] = round(time.perf_counter() - t0, 4)

        # Clamp MIDI to preprocessed audio duration + small tail
        try:
            import soundfile as _sf
            y_len = 0
            sr_len = 16000
            y, sr_len = _sf.read(str(preprocessed_path), always_2d=False)
            y_len = (y.shape[0] if hasattr(y, 'shape') else len(y))
            audio_dur = float(y_len) / float(sr_len)
            extra_tail = float(os.environ.get("RENDER_TAIL_SEC", "0.10"))
            target_end = max(0.0, audio_dur + extra_tail)

            def _clamp_midi(path: Path) -> None:
                try:
                    pmx = pretty_midi.PrettyMIDI(str(path))
                    for inst in pmx.instruments:
                        if inst.is_drum:
                            continue
                        for n in inst.notes:
                            if n.end > target_end:
                                n.end = max(n.start, target_end)
                    pmx.write(str(path))
                except Exception:
                    pass

            _clamp_midi(midi_path)
            _clamp_midi(keycorr_path)
        except Exception:
            pass

        # Fallback safety check
        key_fallback_used = False
        try:
            pm_original = pretty_midi.PrettyMIDI(str(midi_path))
            orig_pitches = [
                note.pitch
                for instrument in pm_original.instruments
                if not instrument.is_drum
                for note in instrument.notes
            ]
            pm_corrected = pretty_midi.PrettyMIDI(str(keycorr_path))
            corrected_pitches = [
                note.pitch
                for instrument in pm_corrected.instruments
                if not instrument.is_drum
                for note in instrument.notes
            ]

            if orig_pitches and corrected_pitches:
                pitch_shift = float(np.median(corrected_pitches) - np.median(orig_pitches))
                if abs(pitch_shift) > 2.0:
                    pm_original.write(str(keycorr_path))
                    key_result = KeyDetectionResult(
                        tonic="unchanged",
                        mode="major",
                        confidence=0.0,
                        source="fallback",
                    )
                    key_fallback_used = True
        except Exception:
            pm_original = pretty_midi.PrettyMIDI(str(midi_path))
            pm_original.write(str(keycorr_path))
            key_result = KeyDetectionResult(
                tonic="unchanged",
                mode="major",
                confidence=0.0,
                source="fallback-error",
            )
            key_fallback_used = True

        # ========== 7. FX 파라미터 매핑 ==========
        # GM mapping이 있으면 렌더 파일명 조정
        gm_target = None
        if self.text_prompt and instrument_name not in {"guitar", "piano"} and _GM_MAP_AVAILABLE:
            try:
                gm_target = find_gm_program_from_text(self.text_prompt)
            except Exception:
                gm_target = None

        if gm_target is not None:
            safe_name = (program_name or f"gm_{program_num}").lower().replace(" ", "_").replace("/", "_")
            render_path = output_dir / f"{audio_path.stem}_base_{safe_name}.wav"
        else:
            render_path = output_dir / f"{audio_path.stem}_base_{instrument_name}.wav"

        # GUITAR_PROFILE 프리셋
        preset_name: Optional[str] = None
        fx_params = None
        gp = (os.environ.get("GUITAR_PROFILE") or "").strip().lower()

        if instrument_name == "guitar" and gp in {"acoustic", "clean", "crunch", "highgain", "jazz", "ambient", "lofi"}:
            base: Dict[str, float] = {
                "eq_low_db": 0.0,
                "eq_high_db": 0.0,
                "reverb_mix": 0.0,
                "reverb_room": 0.0,
                "delay_mix": 0.0,
                "delay_seconds": 0.30,
                "delay_feedback": 0.25,
                "chorus_mix": 0.0,
                "chorus_rate_hz": 0.8,
                "hp_hz": 60.0,
                "lp_hz": 12000.0,
                "drive_db": 0.0,
                "comp_threshold_db": -22.0,
                "comp_ratio": 2.5,
            }

            if gp == "acoustic":
                base.update({"reverb_mix": 0.20, "reverb_room": 0.30, "hp_hz": 60.0, "lp_hz": 12000.0, "drive_db": 0.0})
            elif gp == "clean":
                base.update({"reverb_mix": 0.25, "reverb_room": 0.35, "chorus_mix": 0.10, "chorus_rate_hz": 0.8,
                             "hp_hz": 70.0, "lp_hz": 11000.0, "drive_db": 0.0})
            elif gp == "crunch":
                base.update({"drive_db": 8.0, "eq_high_db": 0.8, "reverb_mix": 0.18, "reverb_room": 0.25,
                             "hp_hz": 90.0, "lp_hz": 9000.0, "comp_threshold_db": -20.0, "comp_ratio": 3.0})
                if not os.environ.get("EXT_IR_PATH") and not os.environ.get("IR_PROFILE"):
                    os.environ["IR_PROFILE"] = "guitarhack"
                os.environ.setdefault("EXT_IR_MIX", "0.20")
                os.environ.setdefault("DIST_PREGAIN_DB", "8.0")
            elif gp == "highgain":
                base.update({"drive_db": 12.0, "eq_low_db": 1.0, "eq_high_db": 1.2, "reverb_mix": 0.14,
                             "reverb_room": 0.20, "hp_hz": 90.0, "lp_hz": 8000.0, "comp_threshold_db": -18.0, "comp_ratio": 3.5})
                if not os.environ.get("EXT_IR_PATH") and not os.environ.get("IR_PROFILE"):
                    os.environ["IR_PROFILE"] = "catharsis"
                os.environ.setdefault("EXT_IR_MIX", "0.25")
                os.environ.setdefault("HPF_MIN_HZ_HEAVY", "90")
                os.environ.setdefault("REV_MAX_HEAVY", "0.22")
                os.environ.setdefault("PRESENCE_DB", "1.0")
                os.environ.setdefault("FIZZ_LPF_HZ", "8000")
                os.environ.setdefault("DIST_PREGAIN_DB", "10.0")
            elif gp == "jazz":
                base.update({"eq_low_db": 1.0, "eq_high_db": -0.3, "reverb_mix": 0.22, "reverb_room": 0.35,
                             "chorus_mix": 0.08, "hp_hz": 80.0, "lp_hz": 9000.0, "drive_db": 0.0})
            elif gp == "ambient":
                base.update({"reverb_mix": 0.40, "reverb_room": 0.50, "delay_mix": 0.25, "delay_seconds": 0.50,
                             "delay_feedback": 0.35, "chorus_mix": 0.15, "hp_hz": 50.0, "lp_hz": 12000.0, "drive_db": 0.0})
            elif gp == "lofi":
                base.update({"eq_low_db": -1.5, "eq_high_db": -1.2, "chorus_mix": 0.12, "delay_mix": 0.08,
                             "delay_seconds": 0.25, "hp_hz": 150.0, "lp_hz": 5000.0, "drive_db": 0.0})

            fx_params = base
            preset_name = gp

        # CLAP 임베딩 계산
        clap_embed_path: Optional[str] = None
        clap_vector = None

        if self.text_prompt and _CLAP_AVAILABLE:
            try:
                encoder = CLAPMiniEncoder()
                mood_in = mood_text or self.text_prompt
                clap_vector = encoder.encode_text([mood_in])[0]
                clap_path = output_dir / f"{audio_path.stem}_clap_text.npy"
                np.save(clap_path, clap_vector.astype(np.float32))
                clap_embed_path = str(clap_path)

                # 1) Preset 후보 (텍스트 키워드 매칭)
                preset_name_env = os.environ.get("PRESET")
                if _PRESETS_AVAILABLE and not preset_name_env:
                    if not preset_name and self.text_prompt:
                        lower = self.text_prompt.lower()
                        priority = [
                            "metal", "crunch", "jazz", "ambient", "reverb",
                            "plate", "hall", "clean", "lofi", "dry"
                        ]
                        matches = [p for p in priority if p in lower]
                        if matches:
                            preset_name_env = matches[0]

                if preset_name_env and preset_name_env in PRESETS and fx_params is None:
                    fx_params = dict(PRESETS[preset_name_env])
                    preset_name = preset_name_env

                # 2) CLAP 델타 가산
                if _MOODMAP_AVAILABLE:
                    weights_env = os.environ.get("TEXT_MOOD_WEIGHTS")
                    weights = None
                    if weights_env:
                        try:
                            weights = json.loads(weights_env)
                        except Exception:
                            weights = None

                    try:
                        temp = float(os.environ.get("TEXT_MOOD_TEMP", "1.0"))
                    except Exception:
                        temp = 1.0

                    try:
                        gamma = float(os.environ.get("TEXT_MOOD_GAMMA", "1.0"))
                    except Exception:
                        gamma = 1.0

                    try:
                        scale = float(os.environ.get("TEXT_MOOD_SCALE", "1.0"))
                    except Exception:
                        scale = 1.0

                    deltas = compute_fx_from_text(
                        encoder, [mood_in],
                        weights=weights, temp=temp, gamma=gamma, scale=scale
                    )[0]

                    fx_params = {
                        **(fx_params or {}),
                        **{k: (fx_params.get(k, 0.0) + v) if isinstance(v, (int, float)) else v
                           for k, v in deltas.items()}
                    }
            except Exception:
                clap_vector = None
                clap_embed_path = None
                fx_params = fx_params  # keep preset if any

        # 3) 키워드 직매핑 (프리셋/CLAP 보강)
        if self.text_prompt and _KEYWORD_AVAILABLE:
            try:
                kw_scale = float(os.environ.get("TEXT_KEYWORD_SCALE", "1.0"))
                kw = compute_fx_from_keywords(self.text_prompt, scale=kw_scale)
                if kw:
                    def clamp_param(k: str, v: float) -> float:
                        if k in ("eq_low_db", "eq_high_db"):
                            return float(np.clip(v, -6.0, 6.0))
                        if k.endswith("_mix"):
                            return float(np.clip(v, 0.0, 1.0))
                        if k == "drive_db":
                            return float(np.clip(v, -12.0, 12.0))
                        if k in ("chorus_rate_hz", "phaser_rate_hz"):
                            return float(np.clip(v, 0.05, 5.0))
                        if k in ("delay_seconds",):
                            return float(np.clip(v, 0.01, 1.2))
                        if k in ("hp_hz", "lp_hz"):
                            return float(np.clip(v, 20.0, 20000.0))
                        if k == "limiter_thresh":
                            return float(np.clip(v, -0.2, 0.2))
                        return float(v)

                    merged: Dict[str, float] = dict(fx_params or {})
                    for k, v in kw.items():
                        merged[k] = clamp_param(k, (merged.get(k, 0.0) + float(v)))
                    fx_params = merged
            except Exception:
                pass

        # ========== 8. DDSP 렌더링 + FX ==========
        t0 = time.perf_counter()

        # SF2 렌더링 (기타/피아노 외 모든 악기)
        sf2_path = os.environ.get("MIDI_SF2") or os.environ.get("SF2_PATH")
        # 기본 SF2 경로 (환경변수 없으면)
        if not sf2_path:
            default_sf2 = ROOT.parents[0] / "external" / "sf2" / "FluidR3_GM.sf2"
            if not default_sf2.exists():
                default_sf2 = ROOT.parents[1] / "external" / "sf2" / "FluidR3_GM.sf2"
            if default_sf2.exists():
                sf2_path = str(default_sf2)

        # 유저가 입력한 instrument 또는 parsed_instrument가 "piano" 면 일단 HybridDDSPRenderer를 사용함
        # 근데 HybridDDSPRenderer는 instrument 또는 parsed_instrument가 "piano" 면 SF2 renderer로 전환됨
        # 결국 피아노면 SF2를 강제 사용하게됨. (SF2가 DDSP보다도 사운드가 좋기 때문)
        use_sf2 = False  # (instrument_name not in {"guitar", "piano"}) and sf2_path

        if use_sf2:
            try:
                scripts_dir = ROOT.parents[0] / 'scripts'
                if not scripts_dir.exists():
                    scripts_dir = ROOT.parents[1] / 'scripts'
                render_script = scripts_dir / 'render_sf2.py'
                import subprocess as _sp

                tmp_wav = output_dir / f"{audio_path.stem}_sf2_tmp.wav"
                _sp.run([
                    sys.executable,
                    str(render_script),
                    str(Path(sf2_path)),
                    str(keycorr_path),
                    str(tmp_wav),
                    "--sr", str(44100),
                ], check=True)

                # Post-FX using pedalboard
                try:
                    from pedalboard import (
                        Pedalboard, Reverb, Limiter, Chorus, Delay, Gain,
                        HighpassFilter, LowpassFilter, Compressor, Distortion,
                    )
                    import soundfile as _sf

                    audio, sr = _sf.read(str(tmp_wav), always_2d=True)

                    _fx = fx_params or {}
                    _fx = dict(_fx)
                    _fx.setdefault("eq_low_db", 0.0)
                    _fx.setdefault("eq_high_db", 0.0)
                    _fx.setdefault("reverb_mix", float(os.environ.get("EXT_REVERB_MIX", "0.35")))
                    _fx.setdefault("reverb_room", 0.4)
                    _fx.setdefault("chorus_mix", 0.15 if (self.text_prompt and
                        any(k in self.text_prompt.lower() for k in ["airy", "chorus"])) else 0.0)
                    _fx.setdefault("delay_mix", 0.16 if (self.text_prompt and
                        any(k in self.text_prompt.lower() for k in ["ambient", "hall", "plate"])) else 0.0)
                    _fx.setdefault("delay_seconds", 0.35)
                    _fx.setdefault("delay_feedback", 0.25)
                    _fx.setdefault("drive_db", 6.0 if (self.text_prompt and
                        any(k in self.text_prompt.lower() for k in ["metal", "distorted"])) else 0.0)
                    _fx.setdefault("comp_threshold_db", -22.0)
                    _fx.setdefault("comp_ratio", 2.5)

                    board = []
                    hp = float(_fx.get("hp_hz", 60.0))
                    lp = float(_fx.get("lp_hz", 9000.0))
                    if hp > 0:
                        board.append(HighpassFilter(cutoff_frequency_hz=hp))
                    if lp > 0:
                        board.append(LowpassFilter(cutoff_frequency_hz=lp))

                    gdb = float(_fx.get("gain_db", 0.0))
                    if abs(gdb) > 0.1:
                        board.append(Gain(gain_db=gdb))

                    ct = _fx.get("comp_threshold_db")
                    cr = _fx.get("comp_ratio")
                    if ct is not None and cr is not None:
                        c = Compressor()
                        c.threshold_db = float(ct)
                        c.ratio = float(cr)
                        board.append(c)

                    drv = float(_fx.get("drive_db", 0.0))
                    if abs(drv) > 0.5:
                        d = Distortion()
                        d.drive_db = drv
                        board.append(d)

                    cmix = float(_fx.get("chorus_mix", 0.0))
                    if cmix > 0:
                        ch = Chorus()
                        ch.mix = cmix
                        ch.rate_hz = float(_fx.get("chorus_rate_hz", 0.8))
                        board.append(ch)

                    dmix = float(_fx.get("delay_mix", 0.0))
                    if dmix > 0:
                        dl = Delay()
                        dl.mix = dmix
                        dl.delay_seconds = float(_fx.get("delay_seconds", 0.35))
                        dl.feedback = float(_fx.get("delay_feedback", 0.25))
                        board.append(dl)

                    rv = Reverb()
                    rv.room_size = float(0.3 + _fx.get("reverb_room", 0.4))
                    rv.wet_level = float(_fx.get("reverb_mix", 0.35))
                    rv.dry_level = 1.0
                    rv.width = 1.0
                    board.append(rv)

                    lm = Limiter()
                    board.append(lm)

                    pb = Pedalboard(board)
                    out = pb(audio.astype(np.float32), sample_rate=sr).astype(np.float32)
                    _sf.write(str(render_path), out, sr)

                    try:
                        tmp_wav.unlink(missing_ok=True)
                    except Exception:
                        pass
                except Exception:
                    # Fallback: simple stereo reverb
                    try:
                        import soundfile as _sf
                        from scipy.signal import fftconvolve as _fftconv

                        audio, sr = _sf.read(str(tmp_wav), always_2d=False)
                        if audio.ndim > 1:
                            mono = audio.mean(axis=1)
                        else:
                            mono = audio.astype(float)

                        t = np.linspace(0, 1.0, int(sr * 1.0), endpoint=False)
                        decay_l = np.exp(-3.0 * t)
                        decay_r = np.exp(-2.4 * t)
                        ir_l = decay_l
                        ir_r = decay_r
                        wet_l = _fftconv(mono, ir_l)[: mono.shape[0]]
                        wet_r = _fftconv(mono, ir_r)[: mono.shape[0]]

                        d_samples = int(0.012 * sr)
                        wet_r = np.pad(wet_r, (d_samples, 0))[: mono.shape[0]]

                        wet_mix = float(os.environ.get("EXT_REVERB_MIX", "0.35"))
                        L = (1.0 - wet_mix) * mono + wet_mix * wet_l
                        R = (1.0 - wet_mix) * mono + wet_mix * wet_r
                        stereo = np.vstack([L, R]).T.astype(np.float32)
                        stereo = np.clip(stereo, -0.98, 0.98)
                        _sf.write(str(render_path), stereo, sr)

                        try:
                            tmp_wav.unlink(missing_ok=True)
                        except Exception:
                            pass
                    except Exception:
                        try:
                            import shutil as _sh
                            _sh.move(str(tmp_wav), str(render_path))
                        except Exception:
                            pass

                rendered_audio = str(render_path)
                render_meta = {
                    "instrument": program_name or f"GM {program_num}",
                    "renderer": "midi_sf2",
                    "sf2": str(Path(sf2_path).resolve()),
                }
            except Exception:
                # Fallback to DDSP
                rendered_audio, render_meta = self.renderer.render(
                    midi_path=keycorr_path,
                    output_path=render_path,
                    instrument="piano",
                    pitch_correction_strength=key_corr_strength,
                    text_prompt=self.text_prompt,
                    text_embed=clap_vector,
                    fx_params=fx_params,
                )
        else:
            # DDSP 렌더링
            rendered_audio, render_meta = self.renderer.render(
                midi_path=keycorr_path,
                output_path=render_path,
                instrument=instrument,
                pitch_correction_strength=key_corr_strength,
                text_prompt=self.text_prompt,
                text_embed=clap_vector,
                fx_params=fx_params,
            )

        timings["render_fx_sec"] = round(time.perf_counter() - t0, 4)
        timings["total_sec"] = round(time.perf_counter() - t_all0, 4)

        # ========== 9. 후처리 ==========
        # Trim rendered audio to preprocessed length + tail, apply fadeout
        try:
            import soundfile as _sf
            import numpy as _np

            extra_tail = float(os.environ.get("RENDER_TAIL_SEC", "0.10"))
            fade_sec = float(os.environ.get("RENDER_FADE_SEC", "0.02"))

            ay, asr = _sf.read(str(rendered_audio), always_2d=True)
            py, psr = _sf.read(str(preprocessed_path), always_2d=True)

            tgt_len = int((py.shape[0] / psr + extra_tail) * asr)
            tgt_len = max(1, min(int(ay.shape[0]), tgt_len))

            if ay.shape[0] != tgt_len:
                ay = ay[:tgt_len, :]
                # Fade out last samples
                fade_n = max(1, int(fade_sec * asr))
                if fade_n < ay.shape[0]:
                    win = _np.linspace(1.0, 0.0, fade_n, dtype=_np.float32)
                    ay[-fade_n:, :] = ay[-fade_n:, :] * win[:, None]
                _sf.write(str(rendered_audio), ay, asr)
        except Exception:
            pass

        # 음량 정규화 (오리지널보다 약간 크게, peak limiting)
        try:
            import soundfile as _sf
            ay, asr = _sf.read(str(rendered_audio), always_2d=True)

            # 오리지널 오디오를 참조로 사용
            ay_normalized = normalize_audio_safe(
                ay, asr,
                target_lufs=-14.0,
                peak_limit=-1.0,
                reference_path=audio_path if audio_path.exists() else None
            )

            _sf.write(str(rendered_audio), ay_normalized, asr)
        except Exception as e:
            print(f"음량 정규화 스킵: {e}")

        # Expression 휴머나이즈 (기계적 사운드 개선)
        if instrument_name == "guitar":
            try:
                import soundfile as _sf
                ay, asr = _sf.read(str(rendered_audio), always_2d=False)

                # MIDI 참조
                pm_final = pretty_midi.PrettyMIDI(str(keycorr_path))

                ay_humanized = apply_expression_humanize(
                    ay, asr, pm_final, amount=0.3
                )

                _sf.write(str(rendered_audio), ay_humanized, asr)
            except Exception as e:
                print(f"Expression 휴머나이즈 스킵: {e}")

        # ========== 10. 메타데이터 저장 ==========
        # Tags 파일
        try:
            tags_lines = []
            tags_lines.append(f"Text: {self.text_prompt or ''}")
            tags_lines.append(f"ParsedInstrument: {parsed_instrument or ''}")
            tags_lines.append(f"KeyMode: {self.key_mode}")
            if self.key_mode == 'hint' and self.key_hint:
                tags_lines.append(f"KeyHint: {self.key_hint}")
            if program_name is not None or gm_target is not None:
                tags_lines.append(f"GMInstrument: {program_name or f'GM {program_num}'}")
            if preset_name:
                tags_lines.append(f"Preset: {preset_name}")

            def fp(name: str) -> str:
                try:
                    return f"{float((fx_params or {}).get(name, 0.0)):.3f}"
                except Exception:
                    return ""

            tags_lines.append(
                "FX: " + ", ".join([
                    f"reverb_mix={fp('reverb_mix')}",
                    f"room={fp('reverb_room')}",
                    f"delay_mix={fp('delay_mix')}",
                    f"chorus_mix={fp('chorus_mix')}",
                    f"drive_db={fp('drive_db')}",
                    f"eq_low_db={fp('eq_low_db')}",
                    f"eq_high_db={fp('eq_high_db')}",
                ])
            )
            (output_dir / f"{audio_path.stem}_tags.txt").write_text("\n".join(tags_lines), encoding="utf-8")
        except Exception:
            pass

        # Summary JSON
        try:
            _basic_events = basic_events  # type: ignore[name-defined]
        except Exception:
            _basic_events = []

        try:
            _notes = notes  # type: ignore[name-defined]
        except Exception:
            _notes = list(quantized or [])

        summary = {
            "input_audio": str(audio_path),
            "preprocessed_audio": str(preprocessed_path),
            "midi": str(midi_path),
            "key_corrected_midi": str(keycorr_path),
            "detected_key": key_result.key_string,
            "key_detect_source": getattr(key_result, "source", None),
            "key_detect_confidence": float(getattr(key_result, "confidence", 0.0) or 0.0),
            "key_mode": self.key_mode,
            "key_hint": self.key_hint,
            "preprocess_metadata": preprocess_meta,
            "rendered_audio": str(rendered_audio),
            "render_metadata": render_meta,
            "gm_program": int(program_num),
            "gm_instrument": program_name,
            "basic_pitch_events": int(len(_basic_events)),
            "basic_pitch_notes": int(len(_notes)),
            "basic_pitch_stats": note_stats,
            "key_correction_fallback": key_fallback_used,
            "text_prompt": self.text_prompt,
            "parsed_instrument": parsed_instrument,
            "parsed_key_hint": parsed_key_hint,
            "parsed_mood" : mood_text,
            "preset": preset_name,
            "fx_params": fx_params,
            "clap_embedding": clap_embed_path,
            "timings_sec": timings,
        }

        if summary_path is not None:
            summary_path.write_text(json.dumps(summary, indent=2, default=lambda o: float(o) if hasattr(o,'item') else o), encoding="utf-8")

        return summary

    def _chromatic_autotune(
        self,
        midi_path: Path,
        output_path: Path,
        correction_strength: float = 1.0,
    ) -> KeyDetectionResult:
        """
        크로매틱 오토튠: 12음 모두 허용, 가장 가까운 반음으로 스냅
        """
        pm = pretty_midi.PrettyMIDI(str(midi_path))
        strength = float(np.clip(correction_strength, 0.0, 1.0))

        for instrument in pm.instruments:
            if instrument.is_drum:
                continue
            for note in instrument.notes:
                # 가장 가까운 반음으로 스냅
                snapped = int(np.round(note.pitch))

                if strength >= 1.0:
                    new_pitch = snapped
                elif strength <= 0.0:
                    new_pitch = int(np.round(note.pitch))
                else:
                    blended = (1.0 - strength) * float(note.pitch) + strength * float(snapped)
                    new_pitch = int(np.clip(int(np.round(blended)), 0, 127))

                note.pitch = new_pitch

        output_path.parent.mkdir(parents=True, exist_ok=True)
        pm.write(str(output_path))

        return KeyDetectionResult(
            tonic="chromatic",
            mode="all",
            confidence=1.0,
            source="chromatic",
        )

    @staticmethod
    def _snap_onsets_superflux(audio_path: Path, events: list[dict]) -> list[dict]:
        """SuperFlux-style onset snapping for better note alignment"""
        import soundfile as sf
        import librosa

        y, sr = sf.read(audio_path, always_2d=False)
        if y.ndim > 1:
            y = y.mean(axis=1)

        hop = 40  # samples at 16kHz ≈ 2.5ms
        if sr != 16000:
            hop = max(int(0.0025 * sr), 1)

        S = librosa.feature.melspectrogram(y=y.astype(float), sr=sr, n_fft=1024,
                                           hop_length=hop, n_mels=64, power=2.0)
        logS = librosa.power_to_db(S, ref=np.max)

        # Max-filter along freq and time
        try:
            from scipy.ndimage import maximum_filter1d
            logS_f = logS - maximum_filter1d(logS, size=3, axis=0)
            logS_t = logS_f - maximum_filter1d(logS_f, size=3, axis=1)
        except Exception:
            logS_t = logS

        diff = np.diff(logS_t, axis=1)
        diff[diff < 0] = 0
        nov = diff.sum(axis=0)

        if nov.std() > 1e-6:
            nov = (nov - nov.mean()) / nov.std()

        times_nov = np.arange(nov.size) * (hop / sr)

        # Peak picking
        height = float(os.environ.get("ONSET_PEAK_Z", "0.5"))
        peaks, _ = find_peaks(nov, height=height, distance=max(int(0.03 * sr / hop), 1))
        tpeaks = times_nov[peaks]

        if tpeaks.size == 0:
            return events

        max_snap = float(os.environ.get("ONSET_SNAP_MAX_SEC", "0.03"))
        snapped: list[dict] = []

        for ev in events:
            s = float(ev.get("start_time", 0.0))
            j = int(np.argmin(np.abs(tpeaks - s)))
            if j >= 0 and abs(tpeaks[j] - s) <= max_snap:
                ev = dict(ev)
                ev["start_time"] = float(tpeaks[j])
            snapped.append(ev)

        snapped.sort(key=lambda d: float(d.get("start_time", 0.0)))
        return snapped

    @staticmethod
    def _notes_from_basic_pitch(
        events: list[dict[str, object]],
        merged_midi: np.ndarray,
        crepe_conf: np.ndarray,
        times: np.ndarray,
        contour_notes: list[pretty_midi.Note],
    ) -> tuple[list[pretty_midi.Note], dict[str, object]]:
        """BasicPitch 이벤트를 MIDI 노트로 변환 (CREPE 피치 보정 + 컨투어 갭 채움)"""
        stats: dict[str, object] = {
            "filtered_short": 0,
            "filtered_amplitude": 0,
            "merged_segments": 0,
            "added_from_contour": 0,
        }

        if not events:
            return contour_notes, stats

        min_duration = 0.02
        min_amplitude = 0.1
        merge_gap = 0.02

        def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
            v = values.astype(float)
            w = weights.astype(float)
            if v.size == 0:
                return float("nan")
            order = np.argsort(v)
            v = v[order]
            w = w[order]
            cum = np.cumsum(w)
            cutoff = 0.5 * np.sum(w)
            idx = int(np.searchsorted(cum, cutoff))
            idx = int(np.clip(idx, 0, v.size - 1))
            return float(v[idx])

        candidate_notes: list[pretty_midi.Note] = []
        for event in events:
            start = float(event.get("start_time", 0.0))
            end = float(event.get("end_time", start))
            duration = end - start

            if duration <= min_duration:
                stats["filtered_short"] += 1
                continue

            amplitude = float(event.get("amplitude", 0.5))
            if amplitude < min_amplitude:
                stats["filtered_amplitude"] += 1
                continue

            pitch_from_bp = event.get("midi_pitch")
            mask = (times >= start) & (times <= end)
            seg_pitch = merged_midi[mask]
            seg_conf = crepe_conf[mask] if crepe_conf.shape == merged_midi.shape else None
            seg_pitch = seg_pitch[np.isfinite(seg_pitch)]

            if seg_pitch.size:
                if seg_conf is not None and seg_conf.size == mask.sum() and np.any(seg_conf > 0):
                    segp = merged_midi[mask]
                    segp = segp[np.isfinite(segp)]
                    segw = crepe_conf[mask]
                    segw = segw[: segp.size]
                    med = weighted_median(segp, segw)
                else:
                    med = float(np.nanmedian(seg_pitch))
                pitch = int(np.clip(np.round(med), 0, 127))
            elif pitch_from_bp is not None:
                pitch = int(np.clip(int(pitch_from_bp), 0, 127))
            else:
                continue

            velocity = int(np.clip(30 + amplitude * 80, 1, 127))
            candidate_notes.append(
                pretty_midi.Note(
                    velocity=velocity,
                    pitch=pitch,
                    start=start,
                    end=end,
                )
            )

        if not candidate_notes:
            return contour_notes, stats

        candidate_notes.sort(key=lambda n: (n.start, n.pitch))

        # Merge consecutive notes of same pitch
        merged: list[pretty_midi.Note] = []
        for note in candidate_notes:
            if (
                merged
                and note.pitch == merged[-1].pitch
                and note.start - merged[-1].end <= merge_gap
            ):
                merged[-1].end = max(merged[-1].end, note.end)
                merged[-1].velocity = max(merged[-1].velocity, note.velocity)
                stats["merged_segments"] += 1
            else:
                merged.append(note)

        merged.sort(key=lambda n: n.start)
        base_notes = list(merged)
        total_duration = float(times[-1]) if times.size else 0.0

        # 컨투어 갭 채움
        if contour_notes:
            if merged:
                base_min = min(note.pitch for note in merged)
                base_max = max(note.pitch for note in merged)
            else:
                base_min = min((note.pitch for note in contour_notes), default=40)
                base_max = max((note.pitch for note in contour_notes), default=80)

            pitch_min = max(21, base_min - 4)
            pitch_max = min(108, base_max + 4)
            gap_threshold = 0.04
            used_indices: set[int] = set()

            def pick_note(gap_start: float, gap_end: float) -> Optional[pretty_midi.Note]:
                candidates: list[tuple[int, pretty_midi.Note]] = []
                for idx, note in enumerate(contour_notes):
                    if idx in used_indices:
                        continue
                    if note.end - note.start < min_duration:
                        continue
                    if not (pitch_min <= note.pitch <= pitch_max):
                        continue
                    if note.start < gap_start - 1e-4 or note.end > gap_end + 1e-4:
                        continue
                    candidates.append((idx, note))

                if not candidates:
                    return None

                idx, note = max(candidates, key=lambda item: item[1].end - item[1].start)
                used_indices.add(idx)
                return note

            gaps: list[tuple[float, float]] = []
            if base_notes:
                first_start = base_notes[0].start
                if first_start > gap_threshold:
                    gaps.append((0.0, first_start))

                for prev, nxt in zip(base_notes, base_notes[1:]):
                    gap_start = prev.end
                    gap_end = nxt.start
                    if gap_end - gap_start >= gap_threshold:
                        gaps.append((gap_start, gap_end))

                last_end = base_notes[-1].end
                if total_duration > 0.0 and total_duration - last_end >= gap_threshold:
                    gaps.append((last_end, total_duration))
            else:
                if contour_notes:
                    gaps.append((0.0, total_duration or contour_notes[-1].end))

            for gap_start, gap_end in gaps:
                candidate = pick_note(gap_start, gap_end)
                if candidate is None:
                    continue
                merged.append(candidate)
                stats["added_from_contour"] += 1

            merged.sort(key=lambda n: n.start)

        return merged, stats
