# -*- coding: utf-8 -*-
"""Instanciation réelle de ScrcpyGUI (fenêtre masquée, données dans tmp_path)."""
import os
import sys
import time
import tkinter as tk

import pytest

from conftest import ADB_SAMPLE, pump


def test_window_tabs_widgets_shortcuts(gui):
    assert len(gui.notebook.tabs()) == 4
    for attr in ('record_stop_btn', 'record_indicator', 'camera_facing_combo',
                 'new_display_entry', 'devices_listbox'):
        assert hasattr(gui, attr), attr
    for seq in ('<F5>', '<Control-l>', '<Control-e>'):
        assert gui.root.bind(seq), seq


def test_data_redirected_to_tmp(gui, tmp_path):
    assert gui.app_dir == str(tmp_path)
    data = os.path.join(str(tmp_path), 'LocalAppData', 'AndroidMirror')
    assert gui.data_dir == data
    assert gui.config_file == os.path.join(data, 'config.ini')
    assert os.path.isdir(os.path.join(data, 'logs'))
    # Videos / Images (redirigees par isolate_data vers un dossier temporaire)
    assert gui.config['record_path'].get().endswith(os.path.join('Videos', 'Android Mirror'))
    assert gui.config['screenshot_path'].get().endswith(os.path.join('Pictures', 'Android Mirror'))
    assert not os.path.exists(os.path.join(str(tmp_path), 'AndroidMirror_data'))


def test_screenshot_path_persisted(gui):
    gui.config['screenshot_path'].set(r'D:\Captures')
    gui.save_config(quiet=True)
    from android_mirror import config as cfgfile
    assert cfgfile.read_settings(gui.config_file, gui.scrcpy_dir)['screenshot_path'] == r'D:\Captures'


def test_selected_serial(gui):
    entries = gui.parse_adb_devices(ADB_SAMPLE)
    gui._populate_devices(entries)
    assert gui.get_selected_serial() == '0A1B2C3D4E5F6G'
    assert gui.devices_listbox.get(0) == "Pixel 7 · 0A1B2C3D4E5F6G (USB)"
    gui.devices_listbox.selection_clear(0, tk.END)
    gui.devices_listbox.selection_set(1)
    assert gui.get_selected_serial() == '192.168.1.50:5555'
    gui.devices_listbox.selection_clear(0, tk.END)
    gui.devices_listbox.selection_set(3)  # non autorise -> repli sur le premier pret
    assert gui.get_selected_serial() == '0A1B2C3D4E5F6G'
    gui._populate_devices([])
    assert gui.get_selected_serial() is None
    # ancien format texte (liste remplie sans device_entries)
    gui.device_entries = []
    gui.devices_listbox.insert(tk.END, "0A1B2C3D4E5F6G\tdevice")
    assert gui.get_selected_serial() == '0A1B2C3D4E5F6G'


def test_build_command_wrapper(gui, help_options):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.supported_options = help_options - {'always-on-top'}
    gui.config['always_on_top'].set(True)
    gui.config['bitrate'].set('8')
    cmd = gui.build_scrcpy_command()
    assert cmd[0] == os.path.join(gui.scrcpy_dir, 'scrcpy.exe')
    assert '--serial=0A1B2C3D4E5F6G' in cmd and '--video-bit-rate=8M' in cmd
    assert '--always-on-top' not in cmd
    assert "Options non supportées" in gui.status_text.get('1.0', 'end')


def test_camera_disables_virtual_display_entry(gui):
    gui.config['video_source'].set('camera')
    assert str(gui.new_display_entry.cget('state')) == 'disabled'
    gui.config['video_source'].set('display')
    gui.config['new_display'].set(True)
    assert str(gui.new_display_entry.cget('state')) == 'normal'


def test_analyze_for_errors(gui):
    gui.log("ERROR: Could not find any ADB device", 'error')
    assert gui._detected_error == 'no devices'
    assert "Aucun appareil détecté" in gui.diag_text.get('1.0', 'end')
    gui._detected_error = None
    gui.analyze_for_errors("Une error étrange")
    assert gui._detected_error == 'error' and gui._last_error_line == "Une error étrange"
    gui._detected_error = None
    gui.analyze_for_errors("3 errors ignorées")
    assert gui._detected_error is None


def test_auto_refresh_logs_only_changes(gui):
    def log_len():
        return len(gui.status_text.get('1.0', 'end'))
    gui._auto_refresh_done("List of devices attached\n")
    n0 = log_len()
    gui._auto_refresh_done(ADB_SAMPLE)
    n1 = log_len()
    gui._auto_refresh_done(ADB_SAMPLE)
    assert n1 > n0 and gui.devices_listbox.size() == 5
    assert log_len() == n1


def test_save_load_config_roundtrip(gui):
    c = gui.config
    c['fullscreen'].set(True)
    c['keyboard'].set('uhid')
    c['start_app'].set('com.example.app')
    gui.recent_ips = ['192.168.1.10', '10.0.0.5']
    gui.save_config(quiet=True)
    assert os.path.isfile(gui.config_file)
    c['fullscreen'].set(False)
    c['keyboard'].set('auto')
    gui.recent_ips = []
    gui.load_config()
    assert c['fullscreen'].get() is True and c['keyboard'].get() == 'uhid'
    assert c['start_app'].get() == 'com.example.app'
    assert gui.recent_ips == ['192.168.1.10', '10.0.0.5']


@pytest.mark.skipif(sys.platform != 'win32', reason="arrêt par Ctrl+C : Windows uniquement")
def test_recording_graceful_stop(gui, tmp_path):
    """Faux scrcpy (console cachée) qui sort en 42 sur Ctrl+C : l'arrêt doit être propre."""
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.scrcpy_dir = str(tmp_path)
    gui.config['record_no_window'].set(True)
    gui.config['record_path'].set(str(tmp_path / 'rec dir'))
    dummy = ("import time, sys\n"
             "try:\n"
             "    while True: time.sleep(0.1)\n"
             "except KeyboardInterrupt:\n"
             "    sys.exit(42)\n")
    captured = {}
    real_spawn = gui.spawn_scrcpy

    def fake_spawn(cmd, own_console=False):
        captured['cmd'], captured['own_console'] = cmd, own_console
        return real_spawn([sys.executable, '-c', dummy], own_console=own_console)

    gui.spawn_scrcpy = fake_spawn
    gui.start_recording('mp4')
    args = captured['cmd'][1:]
    assert captured['own_console'] is True
    assert any(a.startswith('--record=') and a.endswith('.mp4') and 'rec dir' in a for a in args)
    assert '--no-window' in args
    assert str(gui.record_stop_btn.cget('state')) == 'normal'

    pump(gui.root, lambda: False, 2.3)
    assert gui.record_indicator.cget('text').startswith('● REC 00:0')
    proc = gui.record_process
    gui.start_recording('mp4')  # refuse un 2e enregistrement
    assert gui.record_process is proc

    t0 = time.time()
    gui.stop_recording()
    assert pump(gui.root, lambda: gui.record_process is None, 20)
    assert proc.returncode == 42, f"rc={proc.returncode} en {time.time() - t0:.1f}s"
    assert gui.record_indicator.cget('text') == ''
    assert str(gui.record_mp4_btn.cget('state')) == 'normal'
    # le lecteur de sortie signale le code de fin (laisser son after() s'executer)
    assert pump(gui.root, lambda: 'arrêté (code 42)' in gui.status_text.get('1.0', 'end'), 5)


def test_on_closing_cancels_pending_after(gui):
    """Fermeture : aucun after() en attente au moment de destroy() (sinon « invalid command
    name ..._auto_refresh_tick » si des evenements sont traites apres la fermeture)."""
    gui.root.after(5000, lambda: None)          # comme _auto_refresh_tick / _ui_tick
    assert gui.root.tk.call('after', 'info')
    seen = {}
    real_destroy = gui.root.destroy

    def destroy():
        seen['pending'] = gui.root.tk.splitlist(gui.root.tk.call('after', 'info'))
        real_destroy()

    gui.root.destroy = destroy
    gui.on_closing()
    assert seen['pending'] == ()
