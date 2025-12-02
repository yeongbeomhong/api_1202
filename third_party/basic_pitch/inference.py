#!/usr/bin/env python
# encoding: utf-8

import json
import pathlib
from typing import Any, Dict, Iterable, Optional, Tuple, Union, cast

from . import CT_PRESENT, ICASSP_2022_MODEL_PATH, ONNX_PRESENT, TF_PRESENT, TFLITE_PRESENT

try:
    import tensorflow as tf
except ImportError:
    pass

try:
    import coremltools as ct
except ImportError:
    pass

try:
    import tflite_runtime.interpreter as tflite
except ImportError:
    if TF_PRESENT:
        import tensorflow.lite as tflite

try:
    import onnxruntime as ort
except ImportError:
    pass

import numpy as np
import numpy.typing as npt
import librosa

from .constants import AUDIO_SAMPLE_RATE, AUDIO_N_SAMPLES, ANNOTATIONS_FPS, FFT_HOP, DEFAULT_ONSET_THRESHOLD, DEFAULT_FRAME_THRESHOLD, DEFAULT_MINIMUM_NOTE_LENGTH_MS, DEFAULT_MINIMUM_MIDI_TEMPO
from .commandline_printing import generating_file_message, no_tf_warnings
from . import note_creation as infer


class Model:
    class MODEL_TYPES:
        TENSORFLOW = "TF"; COREML = "COREML"; TFLITE = "TFLITE"; ONNX = "ONNX"

    def __init__(self, model_path: Union[pathlib.Path, str]):
        if TF_PRESENT:
            try:
                self.model_type = Model.MODEL_TYPES.TENSORFLOW; self.model = tf.saved_model.load(str(model_path)); return
            except Exception: pass
        if CT_PRESENT:
            try:
                self.model_type = Model.MODEL_TYPES.COREML; self.model = ct.models.MLModel(str(model_path), compute_units=ct.ComputeUnit.CPU_ONLY); return
            except Exception: pass
        if TFLITE_PRESENT or TF_PRESENT:
            try:
                self.model_type = Model.MODEL_TYPES.TFLITE; self.interpreter = tflite.Interpreter(str(model_path)); self.model = self.interpreter.get_signature_runner(); return
            except Exception: pass
        if ONNX_PRESENT:
            try:
                self.model_type = Model.MODEL_TYPES.ONNX; providers = ["CPUExecutionProvider"]; 
                if 'CUDAExecutionProvider' in getattr(ort, 'get_available_providers', lambda: [])(): providers.insert(0, 'CUDAExecutionProvider')
                self.model = ort.InferenceSession(str(model_path), providers=providers); return
            except Exception: pass
        raise ValueError(f"Unsupported or missing model/runtime for {model_path}")

    def predict(self, x: npt.NDArray[np.float32]) -> Dict[str, npt.NDArray[np.float32]]:
        mt = getattr(self, 'model_type', None)
        if mt == Model.MODEL_TYPES.TENSORFLOW:
            return {k: v.numpy() for k, v in cast(tf.keras.Model, self.model(x)).items()}
        elif mt == Model.MODEL_TYPES.COREML:
            result = cast(ct.models.MLModel, self.model).predict({"input_2": x}); return {"note": result["Identity_1"], "onset": result["Identity_2"], "contour": result["Identity"]}
        elif mt == Model.MODEL_TYPES.TFLITE:
            return self.model(input_2=x)  # type: ignore
        elif mt == Model.MODEL_TYPES.ONNX:
            return {k: v for k, v in zip(["note", "onset", "contour"], cast(ort.InferenceSession, self.model).run(["StatefulPartitionedCall:1", "StatefulPartitionedCall:2", "StatefulPartitionedCall:0"], {"serving_default_input_2:0": x}))}
        else:
            raise RuntimeError("Model not initialised")


DEFAULT_ONSET_THRESHOLD = DEFAULT_ONSET_THRESHOLD
DEFAULT_FRAME_THRESHOLD = DEFAULT_FRAME_THRESHOLD
DEFAULT_MINIMUM_NOTE_LENGTH_MS = DEFAULT_MINIMUM_NOTE_LENGTH_MS
DEFAULT_MINIMUM_MIDI_TEMPO = DEFAULT_MINIMUM_MIDI_TEMPO
DEFAULT_SONIFICATION_SAMPLERATE = 44100
DEFAULT_OVERLAPPING_FRAMES = 30
DEFAULT_MIDI_VELOCITY_SCALE = 127


def window_audio_file(audio_original: npt.NDArray[np.float32], hop_size: int):
    for i in range(0, audio_original.shape[0], hop_size):
        window = audio_original[i : i + AUDIO_N_SAMPLES]
        if len(window) < AUDIO_N_SAMPLES:
            window = np.pad(window, pad_width=[[0, AUDIO_N_SAMPLES - len(window)]])
        t_start = float(i) / AUDIO_SAMPLE_RATE
        window_time = {"start": t_start, "end": t_start + (AUDIO_N_SAMPLES / AUDIO_SAMPLE_RATE)}
        yield np.expand_dims(window, axis=-1), window_time


def get_audio_input(audio_path: Union[pathlib.Path, str], overlap_len: int, hop_size: int):
    audio_original, _ = librosa.load(str(audio_path), sr=AUDIO_SAMPLE_RATE, mono=True)
    original_length = audio_original.shape[0]
    audio_original = np.concatenate([np.zeros((int(overlap_len / 2),), dtype=np.float32), audio_original])
    for window, window_time in window_audio_file(audio_original, hop_size):
        yield np.expand_dims(window, axis=0), window_time, original_length


def unwrap_output(output: npt.NDArray[np.float32], audio_original_length: int, n_overlapping_frames: int) -> np.array:
    if len(output.shape) != 3: return None
    n_olap = int(0.5 * n_overlapping_frames)
    if n_olap > 0: output = output[:, n_olap:-n_olap, :]
    out_shape = output.shape
    n_output_frames_original = int(np.floor(audio_original_length * (ANNOTATIONS_FPS / AUDIO_SAMPLE_RATE)))
    unwrapped = output.reshape(out_shape[0] * out_shape[1], out_shape[2])
    return unwrapped[:n_output_frames_original, :]


def run_inference(audio_path: Union[pathlib.Path, str], model_or_model_path: Union[Model, pathlib.Path, str], debug_file: Optional[pathlib.Path] = None) -> Dict[str, np.array]:
    model = model_or_model_path if isinstance(model_or_model_path, Model) else Model(model_or_model_path)
    n_overlapping_frames = DEFAULT_OVERLAPPING_FRAMES
    overlap_len = n_overlapping_frames * FFT_HOP
    hop_size = AUDIO_N_SAMPLES - overlap_len
    output: Dict[str, Any] = {"note": [], "onset": [], "contour": []}
    for audio_windowed, _, audio_original_length in get_audio_input(audio_path, overlap_len, hop_size):
        for k, v in model.predict(audio_windowed).items():
            output[k].append(v)
    unwrapped = {k: unwrap_output(np.concatenate(output[k]), audio_original_length, n_overlapping_frames) for k in output}
    if debug_file:
        with open(debug_file, "w") as f:
            json.dump({"unwrapped_output": {k: v.tolist() for k, v in unwrapped.items()}}, f)
    return unwrapped


def predict(audio_path: pathlib.Path, model_or_model_path: Union[str, pathlib.Path, Model, None] = None, onset_threshold: float = DEFAULT_ONSET_THRESHOLD, frame_threshold: float = DEFAULT_FRAME_THRESHOLD, minimum_note_length: float = DEFAULT_MINIMUM_NOTE_LENGTH_MS, minimum_frequency: Optional[float] = None, maximum_frequency: Optional[float] = None, multiple_pitch_bends: bool = False, melodia_trick: bool = True, debug_file: Optional[pathlib.Path] = None, midi_tempo: float = DEFAULT_MINIMUM_MIDI_TEMPO):
    if model_or_model_path is None: model_or_model_path = ICASSP_2022_MODEL_PATH
    with no_tf_warnings():
        generating_file_message("MODEL_OUTPUT_NPZ")
        model_output = run_inference(audio_path, model_or_model_path, debug_file=debug_file)
        midi_data, note_events = infer.model_output_to_notes(
            model_output,
            onset_threshold,
            frame_threshold,
            infer_onsets=True,
            min_note_len=int(np.round(minimum_note_length / 1000 * ANNOTATIONS_FPS)),
            min_freq=minimum_frequency,
            max_freq=maximum_frequency,
            include_pitch_bends=True,
            multiple_pitch_bends=multiple_pitch_bends,
            melodia_trick=melodia_trick,
            midi_tempo=midi_tempo,
        )
    return model_output, midi_data, note_events

