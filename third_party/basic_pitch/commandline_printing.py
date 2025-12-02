#!/usr/bin/env python
# encoding: utf-8

import os
from contextlib import contextmanager

TF_LOG_LEVEL_KEY = "TF_CPP_MIN_LOG_LEVEL"
TF_LOG_LEVEL_NO_WARNINGS_VALUE = "3"
DEFAULT_PRINT_INDENT = "  "


def generating_file_message(output_type: str) -> None:
    print(f"\n\n{DEFAULT_PRINT_INDENT}Creating {output_type.replace('_', ' ').lower()}...")


def file_saved_confirmation(output_type: str, save_path) -> None:
    print(f"{DEFAULT_PRINT_INDENT}Saved to {save_path}")


def failed_to_save(output_type: str, save_path) -> None:
    print(f"\nFailed to save {output_type.replace('_', ' ').lower()} to {save_path} \n")


@contextmanager
def no_tf_warnings():
    tf_logging_level = os.environ.get(TF_LOG_LEVEL_KEY, TF_LOG_LEVEL_NO_WARNINGS_VALUE)
    os.environ[TF_LOG_LEVEL_KEY] = TF_LOG_LEVEL_NO_WARNINGS_VALUE
    try:
        yield
    finally:
        os.environ[TF_LOG_LEVEL_KEY] = tf_logging_level

