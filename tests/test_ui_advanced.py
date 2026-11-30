# -*- coding: utf-8 -*-
"""Cartes « Options avancées » (fenêtre réelle masquée) : cartes repliées, contrôles grisés
selon scrcpy / Android / réglages, listes de l'appareil, application dans sa fenêtre, OTG,
commandes de la caméra."""
import os
import subprocess

import pytest

from android_mirror import capabilities, device_lists, ui_advanced
from android_mirror import quickactions as qa
from conftest import ADB_SAMPLE, DATA

pytestmark = pytest.mark.usefixtures("gui")


def _gated(gui, fragment):
    """(widget, infobulle) du contrôle avancé dont l'infobulle contient `fragment`."""
    for widget, tip, _active, _checks, text in gui._adv_gated:
        if fragment in text:
            return widget, tip
    raise AssertionError(fragment)


def _state(widget):
    return str(widget.cget('state'))


class _Proc:
    def __init__(self, pid=4242, alive=True):
        self.pid, self.alive = pid, alive
        self.returncode = None if alive else 0

    def poll(self):
        return None if self.alive else 0


def test_cards_closed_by_default_and_badges(gui):
    titles = [b.master.winfo_children()[1].cget('text') for b, _keys in gui._card_badges]
    assert titles == ["Vidéo avancée", "Caméra", "Écran et orientation", "Audio avancé",
                      "Manette et OTG", "Alimentation", "Dépannage"]
    for badge, _keys in gui._card_badges:
        body = [w for w in badge.master.master.winfo_children() if hasattr(w, 'toggle')][0]
        assert not body.is_open()
        body.toggle()
        assert body.is_open()
        body.toggle()
    gui.config['hwdec'].set('disabled')
    gui.config['video_codec'].set('h265')
    gui.root.update_idletasks()
    badge = gui._card_badges[0][0]
    assert badge.cget('text') == "2 réglages" and badge.winfo_manager() == 'pack'
    gui.config['hwdec'].set('auto')
    gui.config['video_codec'].set('auto')
    assert badge.winfo_manager() == ''


def test_controls_greyed_by_context(gui):
    keep, tip = _gated(gui, '--keep-active')
    assert _state(keep) == 'normal'
    gui.config['no_control'].set(True)
    assert _state(keep) == 'disabled' and 'lecture seule' in tip.text
    gui.config['no_control'].set(False)
    torch, tip = _gated(gui, '--camera-torch')
    assert _state(torch) == 'disabled' and 'Caméra' in tip.text
    gui.config['video_source'].set('camera')
    assert _state(torch) == 'normal'
    crop, _tip = _gated(gui, 'largeur:hauteur:x:y')
    assert _state(crop) == 'disabled'
    gui.config['video_source'].set('display')
    dup, _tip = _gated(gui, '--audio-dup')
    gui.config['no_audio'].set(True)
    assert _state(dup) == 'disabled'
    gui.config['no_audio'].set(False)
    flex, tip = _gated(gui, '--flex-display')
    assert _state(flex) == 'disabled' and 'écran virtuel' in tip.text
    gui.config['new_display'].set(True)
    assert _state(flex) == 'normal'
    gui.config['new_display'].set(False)


def test_controls_greyed_by_scrcpy_version(gui, help_options):
    gui.supported_options = help_options      # scrcpy 3.3.4 : pas de --hwdec, --flex-display
    gui.current_version = '3.3.4'
    gui.config['new_display'].set(True)
    gui._update_source_widgets()
    hwdec, tip = _gated(gui, 'carte graphique')
    assert _state(hwdec) == 'disabled' and 'scrcpy 3.3.4' in tip.text and '--hwdec' in tip.text
    flex, _tip = _gated(gui, '--flex-display')
    assert _state(flex) == 'disabled'
    codec, _tip = _gated(gui, 'Format de compression')
    assert _state(codec) == 'readonly'         # --video-codec existe en 3.3.4
    gui.supported_options = None
    gui.config['new_display'].set(False)


def test_controls_greyed_by_android_version(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    profile = gui.profile_store.get(gui.active_profile_key)
    profile.caps = capabilities.DeviceCaps(sdk=31, release='12', model='', tv=False,
                                           camera=True, characteristics='')
    gui._on_caps_changed()
    dup, tip = _gated(gui, '--audio-dup')
    assert _state(dup) == 'disabled' and 'Android 13' in tip.text
    profile.caps = profile.caps._replace(sdk=34)
    gui._on_caps_changed()
    assert _state(dup) == 'normal'


def test_keep_active_and_stay_awake_exclusive(gui):
    gui.config['stay_awake'].set(True)
    gui.config['keep_active'].set(True)
    assert gui.config['stay_awake'].get() is False
    gui.config['stay_awake'].set(True)
    assert gui.config['keep_active'].get() is False


def test_app_picker_search_and_launch(gui, monkeypatch):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui._apps = [device_lists.App("Téléphone", 'com.google.android.dialer', True),
                 device_lists.App("Firefox", 'org.mozilla.firefox', False),
                 device_lists.App("Fichiers", 'com.google.android.documentsui', True)]
    combo = gui.start_app_combo
    combo.set("tele")
    gui._on_app_search_key()
    assert list(combo.cget('values')) == ["Téléphone — com.google.android.dialer"]
    combo.set("Firefox — org.mozilla.firefox")
    combo.event_generate('<<ComboboxSelected>>')
    assert gui.config['start_app'].get() == 'org.mozilla.firefox'
    launched = []
    monkeypatch.setattr(gui, 'spawn_scrcpy', lambda cmd, own_console=False: launched.append(cmd)
                        or _Proc())
    gui.config['video_source'].set('camera')   # remplacé pour ce lancement seulement
    gui.launch_app_window()
    cmd = launched[0]
    assert '--new-display' in cmd and '--flex-display' in cmd
    assert '--start-app=org.mozilla.firefox' in cmd and '--window-title=Firefox' in cmd
    assert '--video-source=camera' not in cmd
    assert gui.config['video_source'].get() == 'camera'   # réglage enregistré inchangé
    gui.config['video_source'].set('display')
    gui.config['no_control'].set(True)
    gui.launch_app_window()
    assert len(launched) == 1                   # lecture seule : refusé
    gui.config['no_control'].set(False)
    gui.config['start_app'].set('')


def _fake_list_run(outputs, calls):
    def run(cmd, **kw):
        calls.append(cmd)
        kind = next(k for k, opt in device_lists.LIST_OPTIONS.items() if opt in cmd)
        return subprocess.CompletedProcess(cmd, 0, outputs[kind], '')
    return run


def _read(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return f.read()


def test_device_lists_loaded_and_cached(gui, monkeypatch):
    from conftest import pump
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    outputs = {'apps': _read('list_apps.txt'), 'displays': _read('list_displays.txt'),
               'encoders': _read('list_encoders.txt'), 'cameras': _read('list_cameras.txt'),
               'camera_sizes': _read('list_camera_sizes.txt')}
    calls = []
    monkeypatch.setattr(ui_advanced.subprocess, 'run', _fake_list_run(outputs, calls))
    gui.load_apps()
    assert pump(gui.root, lambda: gui._apps, 5)
    assert calls[0][1:] == ['--serial=0A1B2C3D4E5F6G', '--list-apps']
    assert len(gui.start_app_combo.cget('values')) == min(len(gui._apps), ui_advanced.APP_LIST_LIMIT)
    gui.load_apps()                             # cache : pas de nouvel appel
    assert len(calls) == 1
    gui.load_device_list('encoders', gui._on_encoders_loaded)
    assert pump(gui.root, lambda: gui._cached('encoders'), 5)
    values = list(gui.video_encoder_combo.cget('values'))
    assert values[0] == "Automatique" and len(values) > 1
    gui.load_device_list('displays', gui._on_displays_loaded)
    assert pump(gui.root, lambda: gui._cached('displays'), 5)
    assert list(gui.display_id_combo.cget('values'))[1].startswith('0')
    gui.load_camera_lists()
    assert pump(gui.root, lambda: gui._cached('cameras') and gui._cached('camera_sizes'), 5)
    assert 'back' in gui.camera_info.cget('text')
    # Autre appareil : listes vides, puis retour au premier (cache)
    gui._populate_devices([])
    assert gui._apps == []


def test_list_error_logged(gui, monkeypatch):
    from conftest import pump
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    monkeypatch.setattr(ui_advanced.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 1, "ERROR: Could not find any ADB device\n", ''))
    logged = []
    monkeypatch.setattr(gui, 'log', lambda text, level='info', **kw: logged.append((text, level)))
    gui.load_apps()
    assert pump(gui.root, lambda: any('Could not find' in t for t, _ in logged), 5)
    assert gui._cached('apps') is None


def test_otg_launch_pauses_adb(gui, monkeypatch):
    from tkinter import messagebox
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    monkeypatch.setattr(messagebox, 'askokcancel', lambda *a, **k: True)
    launched = []
    proc = _Proc()
    monkeypatch.setattr(gui, 'spawn_scrcpy', lambda cmd, own_console=False: launched.append(cmd)
                        or proc)
    gui.config['video_codec'].set('h265')
    gui.launch_otg()
    assert launched[0][1:] == ['--otg', '--serial=0A1B2C3D4E5F6G']
    assert gui._otg_active()
    before = len(gui.adb_calls)
    from android_mirror.ui_devices import DevicesMixin
    DevicesMixin.refresh_devices(gui)          # vrai refresh (neutralisé par la fixture)
    assert len(gui.adb_calls) == before        # adb non relancé pendant l'OTG
    gui.run_quick_action('home')
    assert len(gui.adb_calls) == before
    proc.alive = False
    assert not gui._otg_active()
    gui.config['video_codec'].set('auto')


def test_camera_buttons_in_quick_panel(gui, monkeypatch):
    from android_mirror import win32
    posted = []
    monkeypatch.setattr(win32, 'is_window', lambda h: h == 0xABC)
    monkeypatch.setattr(win32, 'post_key_messages', lambda h, m: posted.append(m) or True)
    assert 'torch' not in gui.quick_buttons
    gui.config['video_source'].set('camera')
    assert {'torch', 'zoom_in', 'zoom_out'} <= set(gui.quick_buttons)
    assert str(gui.quick_buttons['torch'][0].cget('state')) == 'disabled'   # pas de miroir
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(), 0xABC
    gui._sync_quick_actions()
    assert str(gui.quick_buttons['torch'][0].cget('state')) == 'normal'
    gui._torch_lit = False
    gui.run_quick_action('torch')
    gui.run_quick_action('torch')
    gui.run_quick_action('zoom_in')
    mod = gui.config['shortcut_mod'].get()
    assert posted == [qa.key_messages(mod, 'T'), qa.key_messages(mod, 'T', True),
                      qa.key_messages(mod, 'UP')]
    gui.config['no_control'].set(True)
    gui._sync_quick_actions()
    assert str(gui.quick_buttons['zoom_in'][0].cget('state')) == 'disabled'
    gui.config['no_control'].set(False)
    gui.scrcpy_process = gui.scrcpy_hwnd = None
    gui.config['video_source'].set('display')
    assert 'torch' not in gui.quick_buttons


def test_advanced_settings_saved_per_profile(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    key = gui.active_profile_key
    gui.config['keep_active'].set(True)
    gui.config['video_codec'].set('h265')
    gui.config['hwdec'].set('disabled')         # global (PC)
    gui.save_config(quiet=True)
    from android_mirror import config as cfgfile, profiles
    store = profiles.ProfileStore().load(gui.config_file)
    assert store.get(key).settings['keep_active'] is True
    assert store.get(key).settings['video_codec'] == 'h265'
    assert 'hwdec' not in store.get(key).settings
    assert cfgfile.read_settings(gui.config_file, gui.scrcpy_dir)['hwdec'] == 'disabled'
