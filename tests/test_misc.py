# -*- coding: utf-8 -*-
"""diagnostics.detect_error, process.classify_line, paths."""
import os
import sys

import pytest

from android_mirror import paths
from android_mirror.diagnostics import ERROR_SOLUTIONS, detect_error
from android_mirror.process import classify_line


@pytest.mark.parametrize('message, key', [
    ("ERROR: Could not find any ADB device", 'no devices'),
    ("adb: error: no devices/emulators found", 'no devices'),
    ("adb: device unauthorized.", 'unauthorized'),
    ("error: device offline", 'offline'),
    ("failed to connect to 192.168.1.2:5555", 'failed to connect'),
    ("java.lang.AbstractMethodError: ...", 'abstractmethoderror'),
    ("ERROR: Server connection failed", 'error'),
    ("Une error inattendue", 'error'),
])
def test_detect_error(message, key):
    assert detect_error(message) == key


@pytest.mark.parametrize('message', [
    "INFO: Renderer: direct3d",
    "3 errors corrected",           # "error" seulement dans un autre mot
    "terror.dll chargé",
])
def test_detect_error_generic_needs_word_error(message):
    assert detect_error(message) is None


def test_detect_error_noise_after_detected_error():
    msg = "ERROR: Server connection failed"
    assert detect_error(msg, already_detected='no devices') is None
    assert detect_error(msg, already_detected=None) == 'error'


def test_error_solutions_complete():
    for key, info in ERROR_SOLUTIONS.items():
        assert info['description'] and info['causes'] and info['solutions'], key


@pytest.mark.parametrize('line, level', [
    ("ERROR: Could not open video stream", 'error'),
    ("java.lang.IllegalStateException", 'error'),
    ("WARN: Demuxer error", 'warning'),
    ("ERROR: Could not load icon", 'info'),
    ("INFO: Device: Google Pixel 7", 'info'),
])
def test_classify_line(line, level):
    assert classify_line(line) == level


@pytest.mark.real_app_dir
def test_paths_source_mode():
    root = paths.source_root()
    assert os.path.isfile(os.path.join(root, 'icon.ico'))
    assert os.path.isdir(os.path.join(root, 'src', 'android_mirror'))
    assert paths.app_dir() == root
    assert paths.legacy_data_dir() == os.path.join(root, 'AndroidMirror_data')
    if not paths.is_portable():
        # LOCALAPPDATA redirige par la fixture isolate_data
        assert paths.data_dir() == os.path.join(os.environ['LOCALAPPDATA'], 'AndroidMirror')
    assert paths.resource_path('icon_512.png') == os.path.join(root, 'icon_512.png')


@pytest.mark.real_app_dir
def test_paths_frozen_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'Android Mirror.exe'))
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path / '_MEI123'), raising=False)
    assert paths.app_dir() == str(tmp_path)
    assert paths.resource_path('icon.ico') == os.path.join(str(tmp_path / '_MEI123'), 'icon.ico')
