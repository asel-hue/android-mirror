# -*- coding: utf-8 -*-
"""Caractéristiques de l'appareil (version d'Android, TV, caméra), options adaptées,
Applications récentes, bascule muet/son du média, panneau Android TV, enregistrement dans
le miroir intégré, focus clavier, recalage après rotation, accès aux fichiers.
adb toujours simulé ; fonctions Win32 simulées."""
import os
import subprocess

import pytest

from android_mirror import capabilities as caps_mod
from android_mirror import quickactions as qa
from android_mirror import scrcpy_cmd
from android_mirror.capabilities import DeviceCaps
from android_mirror.diagnostics import detect_error
from conftest import ADB_SAMPLE, pump

SERIAL = '0A1B2C3D4E5F6G'

PIXEL_PROBE = """[ro.build.characteristics]: [nosdcard]
[ro.build.version.release]: [17]
[ro.build.version.sdk]: [37]
[ro.product.model]: [Pixel 7]
__FEATURES__
feature:android.hardware.camera
feature:android.hardware.camera.any
feature:android.hardware.touchscreen
feature:reqGlEsVersion=0x30002
"""

TV_PROBE = """[ro.build.characteristics]: [tv]
[ro.build.version.release]: [11]
[ro.build.version.sdk]: [30]
[ro.product.model]: [SHIELD Android TV]
__FEATURES__
feature:android.software.leanback
feature:android.hardware.type.television
"""

PIXEL = DeviceCaps(37, '17', 'Pixel 7', False, True, 'nosdcard')
TV = DeviceCaps(30, '11', 'SHIELD Android TV', True, False, 'tv')


def caps(sdk, tv=False, camera=True):
    return DeviceCaps(sdk, '', 'X', tv, camera, 'tv' if tv else '')


# --- Lecture des caractéristiques ---

def test_parse_probe_phone_and_tv():
    assert caps_mod.parse_probe(PIXEL_PROBE) == PIXEL
    assert caps_mod.parse_probe(TV_PROBE) == TV
    # Android TV reconnu par la seule fonctionnalité leanback
    leanback = TV_PROBE.replace('[tv]', '[default]').replace(
        'feature:android.hardware.type.television\n', '')
    assert caps_mod.parse_probe(leanback).tv is True
    # pm indisponible : caméra inconnue ; SDK illisible : None
    assert caps_mod.parse_probe(PIXEL_PROBE.split('__FEATURES__')[0]).camera is None
    assert caps_mod.parse_probe("error: device offline") is None
    assert caps_mod.PROBE_ARGS == ['shell', 'getprop; echo __FEATURES__; pm list features']


def test_caps_dict_roundtrip_and_profile_persistence(tmp_path):
    assert caps_mod.caps_from_dict(caps_mod.caps_to_dict(PIXEL)) == PIXEL
    assert caps_mod.caps_from_dict(caps_mod.caps_to_dict(TV._replace(camera=None))).camera is None
    assert caps_mod.caps_from_dict({}) is None
    from android_mirror.profiles import ProfileStore
    store = ProfileStore()
    store.create(SERIAL, model='Pixel 7').caps = PIXEL
    path = str(tmp_path / 'config.ini')
    store.save(path)
    assert ProfileStore().load(path).get(SERIAL).caps == PIXEL


def test_android_labels_and_unsupported():
    assert caps_mod.android_label(30) == 'Android 11'
    assert caps_mod.android_label(21) == 'Android 5.0'
    assert caps_mod.unsupported_reason(caps(19)).startswith("Cet appareil est sous Android")
    assert 'Android 5.0' in caps_mod.unsupported_reason(caps(19))
    assert caps_mod.unsupported_reason(caps(21)) is None
    assert caps_mod.unsupported_reason(None) is None


# --- Options adaptées à la version d'Android ---

@pytest.mark.parametrize('sdk, expected', [
    (37, {'audio': True, 'playback': True, 'camera': True, 'new_display': True, 'uhid': True}),
    (30, {'audio': True, 'playback': False, 'camera': False, 'new_display': True, 'uhid': True}),
    (29, {'audio': False, 'playback': False, 'camera': False, 'new_display': True, 'uhid': True}),
    (28, {'audio': False, 'playback': False, 'camera': False, 'new_display': False, 'uhid': True}),
    (24, {'audio': False, 'playback': False, 'camera': False, 'new_display': False, 'uhid': False}),
])
def test_feature_gates(sdk, expected):
    gates = caps_mod.feature_gates(caps(sdk))
    assert {k: v[0] for k, v in gates.items()} == expected
    if not expected['audio']:
        assert gates['audio'][1] == "Nécessite Android 11"
    if not expected['camera']:
        assert gates['camera'][1] == "Nécessite Android 12"
    assert caps_mod.feature_gates(caps(33, camera=False))['camera'] == (
        False, "Aucune caméra sur cet appareil")
    assert all(ok for ok, _ in caps_mod.feature_gates(None).values())


def _defaults(**kw):
    s = dict(video_source='display', camera_facing='back', no_control=False,
             turn_screen_off=False, stay_awake=False, fullscreen=False, show_touches=False,
             no_audio=False, audio_source='auto', max_size='', bitrate='8M', max_fps='',
             new_display=False, new_display_size='', start_app='', keyboard='auto',
             mouse='auto', shortcut_mod='auto', always_on_top=False)
    s.update(kw)
    return s


def _build(settings, device_caps):
    cmd, messages = scrcpy_cmd.build_scrcpy_command('scrcpy.exe', settings, serial=SERIAL,
                                                    caps=device_caps)
    return cmd[1:], messages


def test_command_adapted_to_old_android():
    s = _defaults(video_source='camera', new_display=True, keyboard='uhid', mouse='aoa')
    args, messages = _build(s, caps(26))
    assert '--no-audio' in args                       # audio : Android 11+
    assert not any(a.startswith('--video-source') for a in args)   # caméra : Android 12+
    assert not any(a.startswith('--new-display') for a in args)    # écran virtuel : Android 10+
    assert '--keyboard=sdk' in args and '--mouse=sdk' in args      # UHID : Android 9+ (prudent)
    text = ' '.join(m for m, _ in messages)
    assert 'Audio désactivé automatiquement' in text and 'Nécessite Android 11'.lower() in text
    assert 'Caméra indisponible' in text and 'Écran virtuel ignoré' in text
    assert 'AOA' in text and 'OTG' in text


def test_command_unchanged_on_recent_android():
    s = _defaults(keyboard='uhid', audio_source='playback', new_display=True)
    args, messages = _build(s, PIXEL)
    assert '--keyboard=uhid' in args and '--audio-source=playback' in args
    assert '--new-display' in args and '--no-audio' not in args
    assert messages == []
    args, _ = _build(_defaults(audio_source='playback'), caps(31))
    assert '--audio-source=output' in args             # playback : Android 13+
    args, _ = _build(_defaults(), None)                 # appareil inconnu : rien d'imposé
    assert args == ['--serial=' + SERIAL, '--video-bit-rate=8M']


def test_audio_forwarded():
    assert caps_mod.audio_forwarded(_defaults(), PIXEL)
    assert caps_mod.audio_forwarded(_defaults(audio_source='output'), PIXEL)
    assert not caps_mod.audio_forwarded(_defaults(no_audio=True), PIXEL)
    assert not caps_mod.audio_forwarded(_defaults(audio_source='mic'), PIXEL)
    assert not caps_mod.audio_forwarded(_defaults(), caps(29))
    assert not caps_mod.audio_forwarded(_defaults(video_source='camera'), PIXEL)


# --- Applications récentes ---

@pytest.mark.parametrize('device_caps', [caps(21), caps(29), TV])
def test_recents_command_keyevent(device_caps):
    # Android < 11 (pas de `input motionevent`) et Android TV : touche APP_SWITCH
    cmd = qa.action_command(qa.BY_ID['recents'], 'C:\\nulle-part', SERIAL, device_caps)
    assert cmd == ['adb', '-s', SERIAL, 'shell', 'input', 'keyevent', '187']


@pytest.mark.parametrize('device_caps', [None, caps(30), caps(35), caps(36), PIXEL])
def test_recents_command_gesture_script(device_caps):
    # Android 11+ : geste "balayer et maintenir" si navigation par gestes, sinon 187
    cmd = qa.action_command(qa.BY_ID['recents'], 'C:\\nulle-part', SERIAL, device_caps)
    assert cmd[:4] == ['adb', '-s', SERIAL, 'shell'] and len(cmd) == 5
    script = cmd[4]
    assert 'navigation_mode' in script and '"$m" = 2' in script
    assert script.count('input motionevent') == 6 and 'DOWN' in script and 'UP' in script
    assert 'else input keyevent 187; fi' in script
    assert '312' not in script
    # jamais le raccourci scrcpy MOD+S (même touche 187, sans effet sur Android 16+)
    assert qa.BY_ID['recents'].kind == 'recents' and not qa.needs_mirror(qa.BY_ID['recents'])


# --- Couper le son (flux média) ---

def test_parse_volume_and_plan():
    out = ("[V] will control stream=3 (STREAM_MUSIC)\n[V] will get volume\n"
           "[V] Connecting to AudioService\n[V] volume is 9 in range [0..25]\n")
    assert caps_mod.parse_volume(out) == (9, 25)
    assert caps_mod.parse_volume("volume is 0 in range [0..15]") == (0, 15)
    assert caps_mod.parse_volume("Error: unknown command") is None
    assert caps_mod.mute_toggle_plan(9, 25, None) == (0, 9, True)
    assert caps_mod.mute_toggle_plan(0, 25, 9) == (9, None, False)
    assert caps_mod.mute_toggle_plan(0, 25, None) == (8, None, False)   # tiers du maximum
    assert caps_mod.mute_toggle_plan(0, 15, 40) == (5, None, False)     # mémoire invalide
    assert caps_mod.mute_toggle_plan(0, 2, None) == (1, None, False)


def test_volume_commands_by_android_version():
    assert caps_mod.volume_get_args(PIXEL) == ['shell', 'cmd', 'media_session', 'volume',
                                               '--stream', '3', '--get']
    assert caps_mod.volume_set_args(None, 0) == ['shell', 'cmd', 'media_session', 'volume',
                                                 '--stream', '3', '--set', '0']
    assert caps_mod.volume_set_args(caps(23), 7) == ['shell', 'media', 'volume', '--stream', '3',
                                                     '--set', '7']


def _volume_run(gui, monkeypatch, state):
    """Faux adb : `--get` renvoie le volume courant, `--set N` le modifie."""
    from android_mirror import ui_devices

    def fake_run(cmd, **kw):
        gui.adb_calls.append(cmd)
        if '--get' in cmd:
            return subprocess.CompletedProcess(cmd, 0, f"[V] volume is {state['v']} in range [0..25]\n", '')
        if '--set' in cmd:
            state['v'] = int(cmd[-1])
            return subprocess.CompletedProcess(cmd, 0, '[V] will set volume\n', '')
        return subprocess.CompletedProcess(cmd, 0, '', '')
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake_run)


def test_mute_toggle_gui(gui, monkeypatch):
    from android_mirror.theme import ICONS
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    state = {'v': 9}
    _volume_run(gui, monkeypatch, state)
    btn, tip = gui.quick_buttons['mute']
    gui._sync_ui()
    assert btn.cget('text') == ICONS['volume'] and "Couper le son" in tip.text
    gui.run_quick_action('mute')
    assert pump(gui.root, lambda: state['v'] == 0 and not gui._mute_busy, 5)
    calls = [c[1:] for c in gui.adb_calls if 'media_session' in c]
    assert calls == [['-s', SERIAL, 'shell', 'cmd', 'media_session', 'volume', '--stream', '3', '--get'],
                     ['-s', SERIAL, 'shell', 'cmd', 'media_session', 'volume', '--stream', '3',
                      '--set', '0']]
    assert btn.cget('text') == ICONS['mute'] and "rétablir (volume 9)" in tip.text
    gui.run_quick_action('mute')
    assert pump(gui.root, lambda: state['v'] == 9 and not gui._mute_busy, 5)
    assert btn.cget('text') == ICONS['volume']
    assert not any('keyevent' in c and '164' in c for c in gui.adb_calls)


def test_mute_tooltip_explains_audio_on_pc(gui, monkeypatch):
    from android_mirror import win32
    monkeypatch.setattr(win32, 'is_window', lambda h: h == 0xABC)
    gui._populate_devices([])
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(), 0xABC
    gui.config['no_audio'].set(False)
    gui._sync_ui()
    assert "sort sur les haut-parleurs du PC" in gui.quick_buttons['mute'][1].text
    gui.config['no_audio'].set(True)
    gui._sync_ui()
    assert "haut-parleurs du PC" not in gui.quick_buttons['mute'][1].text
    gui.scrcpy_process = gui.scrcpy_hwnd = None


# --- Interface selon l'appareil (profil, TV, options grisées) ---

class _Proc:
    def __init__(self, pid=4242, alive=True):
        self.pid, self._alive = pid, alive
        self.returncode = None if alive else 0

    def poll(self):
        return None if self._alive else 0


def _select_with_caps(gui, device_caps):
    gui.is_scrcpy_installed = lambda: True
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.profile_store.get(SERIAL).caps = device_caps
    gui._on_caps_changed()
    gui._sync_ui()


def test_probe_reads_caps_into_profile(gui, monkeypatch):
    from android_mirror import ui_devices
    gui._probe_device_caps = lambda entry: gui._real_probe_device_caps(entry)

    def fake_run(cmd, **kw):
        gui.adb_calls.append(cmd)
        if cmd[-1].startswith('getprop'):
            return subprocess.CompletedProcess(cmd, 0, TV_PROBE, '')
        return subprocess.CompletedProcess(cmd, 1, '', 'error')
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake_run)
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    assert pump(gui.root, lambda: gui.current_caps() is not None, 5)
    assert gui.current_caps() == TV
    probes = [c for c in gui.adb_calls if c[-1].startswith('getprop')]
    assert probes == [['adb', '-s', SERIAL, 'shell', 'getprop; echo __FEATURES__; pm list features']]
    assert 'dpad_up' in gui.quick_buttons            # panneau TV reconstruit
    gui._apply_active_profile()                      # pas de nouvelle lecture dans la session
    pump(gui.root, lambda: False, 0.2)
    assert len([c for c in gui.adb_calls if c[-1].startswith('getprop')]) == 1


def test_tv_panel_and_placeholder(gui, monkeypatch):
    _select_with_caps(gui, TV)
    ids = set(gui.quick_buttons)
    assert {'dpad_up', 'dpad_down', 'dpad_left', 'dpad_right', 'dpad_center', 'menu',
            'home', 'back', 'play_pause', 'volume_up', 'volume_down', 'mute'} <= ids
    assert not {'notifications', 'quick_settings', 'collapse', 'screenshot'} & ids
    assert gui.quick_title.cget('text') == "Télécommande"
    assert gui._placeholder_spec()[2].endswith("(Android TV) est prêt")
    expected = {'dpad_up': '19', 'dpad_down': '20', 'dpad_left': '21', 'dpad_right': '22',
                'dpad_center': '23', 'menu': '82', 'play_pause': '85'}
    for action_id, code in expected.items():
        assert qa.action_command(qa.BY_ID[action_id], 'C:\\x', SERIAL, TV)[-4:] == \
            ['shell', 'input', 'keyevent', code]
    # Ctrl+N (notifications) sans effet sur TV
    called = []
    gui.run_quick_action = lambda a: called.append(a)

    class Ev:
        widget = gui.root
    assert gui._on_quick_shortcut(Ev(), 'notifications') is None
    assert gui._on_quick_shortcut(Ev(), 'home') == 'break' and called == ['home']
    # Retour à un téléphone : panneau téléphone
    gui.profile_store.get(SERIAL).caps = PIXEL
    gui._on_caps_changed()
    assert 'notifications' in gui.quick_buttons and 'dpad_up' not in gui.quick_buttons


def test_options_greyed_with_android_tooltip(gui):
    _select_with_caps(gui, caps(28))
    radio, tip, _ = gui._gated['camera'][0]
    assert str(radio.cget('state')) == 'disabled' and tip.text == "Nécessite Android 12"
    check, tip, _ = gui._gated['new_display'][0]
    assert str(check.cget('state')) == 'disabled' and tip.text == "Nécessite Android 10"
    combo, tip, _ = gui._gated['audio'][0]
    assert str(combo.cget('state')) == 'disabled' and tip.text == "Nécessite Android 11"
    _select_with_caps(gui, PIXEL)
    assert str(gui._gated['camera'][0][0].cget('state')) == 'normal'
    assert gui._gated['camera'][0][1].text == ''
    assert "UHID recommandé" in gui.keyboard_tip.text


def test_very_old_android_refused(gui, monkeypatch):
    _select_with_caps(gui, caps(19))
    spawned = []
    gui.spawn_scrcpy = lambda cmd, own_console=False: spawned.append(cmd)
    gui.launch_scrcpy(embedded=False)
    assert spawned == []
    assert "scrcpy exige Android 5.0" in gui.status_text.get('1.0', 'end')
    assert gui._placeholder_spec()[0].startswith('unsupported:')


# --- Capture : plus de doublon, accès aux fichiers ---

def test_capture_not_duplicated_in_panel(gui):
    assert 'screenshot' not in qa.BY_ID
    assert 'open_media' in gui.quick_buttons
    assert gui.quick_buttons['open_media'][1].text.startswith("Ouvrir les captures et enregistrements")


def test_screenshot_logs_open_link(gui, monkeypatch, tmp_path):
    from android_mirror import ui_devices
    opened = []
    monkeypatch.setattr(os, 'startfile', lambda p: opened.append(p), raising=False)
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.config['screenshot_path'].set(str(tmp_path / 'shots'))
    monkeypatch.setattr(ui_devices.subprocess, 'run',
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, b'\x89PNG data', b''))
    gui.take_screenshot()
    assert pump(gui.root, lambda: 'Capture enregistrée' in gui.status_text.get('1.0', 'end'), 5)
    assert opened == []                                   # plus d'ouverture imposée
    assert 'Ouvrir' in gui.status_text.get('1.0', 'end')
    assert gui.status_open_btn.winfo_manager()            # bouton discret de la barre d'état
    gui.status_open_btn.invoke()
    assert len(opened) == 1 and opened[0].endswith('.png')


def test_open_media_folders(gui, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(gui, 'open_path', lambda p, select=False: opened.append(p))
    same = str(tmp_path / 'media')
    gui.config['screenshot_path'].set(same)
    gui.config['record_path'].set(same)
    gui.open_media_folders()
    assert opened == [same] and os.path.isdir(same)
    gui.config['record_path'].set(str(tmp_path / 'videos'))
    assert [label for label, _ in gui.media_folders()] == ["Captures d’écran", "Enregistrements vidéo"]
    import tkinter as tk
    popped = []
    monkeypatch.setattr(tk.Menu, 'tk_popup', lambda self, x, y, entry='': popped.append(self))
    gui.open_media_folders(gui.media_btn)
    menu = popped[0]
    assert menu.index('end') == 1
    menu.invoke(1)
    assert opened[-1] == str(tmp_path / 'videos')


# --- Erreur AOA reconnue ---

def test_aoa_error_detected():
    line = "ERROR: --keyboard=aoa and --mouse=aoa may only work in OTG mode"
    assert detect_error(line) == 'aoa otg'
    assert detect_error("WARN: --mouse=aoa may only work in OTG mode (use --otg)") == 'aoa otg'


# --- Enregistrement : miroir intégré relancé, sinon sans fenêtre ---

def test_recording_without_mirror_has_no_window(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    spawned = []
    gui.spawn_scrcpy = lambda cmd, own_console=False: spawned.append((cmd, own_console)) or _Proc()
    gui.launch_scrcpy_embedded = lambda cmd, own_console=False: pytest.fail("pas de miroir")
    gui.start_recording('mp4')
    cmd, own_console = spawned[0]
    assert '--no-window' in cmd and own_console is True
    assert any(a.startswith('--record=') for a in cmd)
    gui.record_process = None


def test_recording_relaunches_embedded_mirror(gui, monkeypatch):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(1), 0xABC   # miroir intégré en cours
    launched = []

    def fake_embedded(cmd, own_console=False):
        proc = _Proc(len(launched) + 2)
        launched.append((cmd, own_console))
        gui.scrcpy_process = proc
        return proc
    gui.launch_scrcpy_embedded = fake_embedded
    gui.spawn_scrcpy = lambda *a, **k: pytest.fail("pas de scrcpy séparé")
    gui.start_recording('mp4')
    cmd, own_console = launched[0]
    assert own_console is True and '--no-window' not in cmd
    assert any(a.startswith('--record=') for a in cmd)
    assert gui.record_process is gui.scrcpy_process and gui._record_embedded
    assert "courte reconnexion" in gui.status_text.get('1.0', 'end')
    # Relancer le miroir pendant l'enregistrement : refusé
    gui.launch_scrcpy(embedded=True)
    assert len(launched) == 1

    stopped = []
    monkeypatch.setattr(gui, '_graceful_stop', lambda proc, timeout=10: stopped.append(proc))
    rec = gui.record_process
    gui.stop_recording()
    pump(gui.root, lambda: bool(stopped), 2)
    assert stopped == [rec]                 # Ctrl+C (finalisation MP4)
    rec._alive = False                      # scrcpy s'est arrêté
    assert pump(gui.root, lambda: len(launched) == 2, 5)
    cmd2, own2 = launched[1]
    assert not any(a.startswith('--record') for a in cmd2) and own2 is False
    assert "Reconnexion du miroir" in gui.status_text.get('1.0', 'end')
    gui.scrcpy_process = gui.scrcpy_hwnd = None


def test_stop_button_finalizes_embedded_recording(gui, monkeypatch):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    proc = _Proc(9)
    gui.scrcpy_process = gui.record_process = proc
    gui._record_embedded = True
    gui.record_start_time = 0
    called = []
    monkeypatch.setattr(gui, 'stop_recording', lambda relaunch=True: called.append(relaunch))
    gui.stop_embedded_scrcpy()
    assert called == [False] and gui.scrcpy_process is proc   # pas de terminate brutal
    gui.record_process = gui.scrcpy_process = None


# --- Rotation : recalage de la fenêtre intégrée ---

def test_embed_geometry_ok():
    from android_mirror.embed import embed_geometry_ok
    from android_mirror.win32 import WS_CHILD, WS_CAPTION
    assert embed_geometry_ok((0, 0, 800, 600), 800, 600, 5, 5, WS_CHILD)
    assert not embed_geometry_ok((0, 0, 600, 800), 800, 600, 5, 5, WS_CHILD)     # redimensionnée
    assert not embed_geometry_ok((100, 0, 800, 600), 800, 600, 5, 5, WS_CHILD)   # décalée
    assert not embed_geometry_ok((0, 0, 800, 600), 800, 600, 6, 5, WS_CHILD)     # autre parent
    assert not embed_geometry_ok((0, 0, 800, 600), 800, 600, 5, 5, WS_CHILD | WS_CAPTION)
    assert not embed_geometry_ok(None, 800, 600, 5, 5, WS_CHILD)


def test_embed_watch_refits_window(gui, monkeypatch):
    from android_mirror import win32
    moves, redraws = [], []
    canvas = gui.embed_canvas.winfo_id()
    rect = {'r': (0, 0, 300, 500)}   # scrcpy a redimensionné sa fenêtre (rotation)
    monkeypatch.setattr(win32, 'is_window', lambda h: True)
    monkeypatch.setattr(win32, 'window_rect_in_parent', lambda h, p: rect['r'])
    monkeypatch.setattr(win32, 'get_parent', lambda h: canvas)
    monkeypatch.setattr(win32, 'get_style', lambda h: win32.WS_CHILD | win32.WS_VISIBLE)
    monkeypatch.setattr(win32, 'move_window', lambda h, x, y, w, hh: moves.append((h, x, y, w, hh)))
    monkeypatch.setattr(win32, 'redraw', lambda h: redraws.append(h))
    gui.root.deiconify()
    gui.notebook.select(gui.tab_embed)
    gui.root.update()
    w, h = gui.embed_canvas.winfo_width(), gui.embed_canvas.winfo_height()
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(), 0xABC
    gui._embed_watch()
    assert moves[-1] == (0xABC, 0, 0, w, h) and redraws[-1] == canvas
    moves.clear()
    rect['r'] = (0, 0, w, h)          # recalée : plus rien à faire
    gui._embed_watch()
    assert moves == []
    assert gui._embed_watch_job is not None       # surveillance active pendant le miroir
    gui.scrcpy_process = gui.scrcpy_hwnd = None
    gui.root.after_cancel(gui._embed_watch_job)


# --- Focus clavier ---

def test_focus_given_to_mirror_and_released(gui, monkeypatch):
    from android_mirror import win32
    focused = []
    monkeypatch.setattr(win32, 'is_window', lambda h: True)
    monkeypatch.setattr(win32, 'focus_window', lambda h: focused.append(h) or True)
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(), 0xABC
    assert gui.focus_mirror() is True and focused == [0xABC]
    gui._on_mirror_clicked()                     # clic dans le miroir (WM_PARENTNOTIFY)
    assert focused == [0xABC, 0xABC] and gui._mirror_focused

    class Ev:
        widget = gui.record_mp4_btn
    gui._on_app_click(Ev())                     # clic ailleurs : focus rendu à Tk
    assert focused[-1] == gui.root.winfo_id() and not gui._mirror_focused
    Ev.widget = gui.embed_canvas
    focused.clear()
    gui._on_app_click(Ev())
    assert focused == []
    gui.scrcpy_process = gui.scrcpy_hwnd = None
    assert gui.focus_mirror() is False           # pas de miroir


def test_parent_notify_hook_calls_back():
    from android_mirror.embed import ParentNotifyHook, WM_PARENTNOTIFY, WM_LBUTTONDOWN
    clicks = []
    hook = ParentNotifyHook(lambda: clicks.append(1))
    hook._proc, hook._old = object(), 0
    from android_mirror import dragdrop as dd
    original = dd._user32.CallWindowProcW
    try:
        dd._user32.CallWindowProcW = lambda *a: 0
        hook._wndproc(0, WM_PARENTNOTIFY, WM_LBUTTONDOWN, 0)
        hook._wndproc(0, WM_PARENTNOTIFY, 0x0001, 0)     # WM_CREATE : ignoré
    finally:
        dd._user32.CallWindowProcW = original
    assert clicks == [1]
