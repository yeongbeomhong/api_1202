#!/usr/bin/env python
# encoding: utf-8

import enum
import logging
import pathlib


try:
    import coremltools
    CT_PRESENT = True
except ImportError:
    CT_PRESENT = False

try:
    import tflite_runtime.interpreter
    TFLITE_PRESENT = True
except ImportError:
    TFLITE_PRESENT = False

try:
    import onnxruntime
    ONNX_PRESENT = True
except ImportError:
    ONNX_PRESENT = False

try:
    import tensorflow
    TF_PRESENT = True
except ImportError:
    TF_PRESENT = False


class FilenameSuffix(enum.Enum):
    tf = "nmp"
    coreml = "nmp.mlpackage"
    tflite = "nmp.tflite"
    onnx = "nmp.onnx"


if TF_PRESENT:
    _default_model_type = FilenameSuffix.tf
elif CT_PRESENT:
    _default_model_type = FilenameSuffix.coreml
elif TFLITE_PRESENT:
    _default_model_type = FilenameSuffix.tflite
elif ONNX_PRESENT:
    _default_model_type = FilenameSuffix.onnx
else:
    _default_model_type = FilenameSuffix.onnx


def build_icassp_2022_model_path(suffix: FilenameSuffix) -> pathlib.Path:
    return pathlib.Path(__file__).parent / "saved_models/icassp_2022" / suffix.value


ICASSP_2022_MODEL_PATH = build_icassp_2022_model_path(_default_model_type)

