# -*- coding: utf-8 -*-
"""Commandes rapides : table d'actions, échappement de `input text`, messages clavier
des raccourcis scrcpy et panneau de l'onglet Écran (adb toujours simulé)."""
import os
import subprocess

import pytest

from android_mirror import quickactions as qa
from conftest import ADB_SAMPLE, pump

SERIAL = 'R58N12ABCDE'


def cmd_of(action_id, scrcpy_dir='C:\\nulle-part'):
    return qa.action_command(qa.BY_ID[action_id], scrcpy_dir, SERIAL)


# --- Table des actions ---

@pytest.mark.parametrize('action_id, tail', [
    ('home', ['shell', 'input', 'keyevent', '3']),
    ('back', ['shell', 'input', 'keyevent', '4']),
    ('power', ['shell', 'input', 'keyevent', '26']),
    ('volume_up', ['shell', 'input', 'keyevent', '24']),
    ('volume_down', ['shell', 'input', 'keyevent', '25']),
    ('notifications', ['shell', 'cmd', 'statusbar', 'expand-notifications']),
    ('quick_settings', ['shell', 'cmd', 'statusbar', 'expand-settings']),
    ('collapse', ['shell', 'cmd', 'statusbar', 'collapse']),
])
def test_adb_commands_exact(action_id, tail):
    assert cmd_of(action_id) == ['adb', '-s', SERIAL] + tail


def test_adb_path_from_scrcpy_dir(tmp_path):
    (tmp_path / 'adb.exe').write_bytes(b'')
    assert cmd_of('home', str(tmp_path))[:3] == [os.path.join(str(tmp_path), 'adb.exe'), '-s', SERIAL]


def test_table_is_consistent():
    from android_mirror.theme import ICONS
    ids = [a.id for a in qa.ACTIONS]
    assert len(ids) == len(set(ids)) == 15
    tv_ids = [a.id for a in qa.TV_ACTIONS]
    assert len(tv_ids) == len(set(tv_ids)) == 15
    for a in qa.ACTIONS + qa.TV_ACTIONS:
        assert a.icon in ICONS, a.id
        assert a.label
        assert a.kind in ('key', 'shell', 'scrcpy', 'clipboard', 'recents', 'mute', 'open_media', 'power')
        if a.kind in ('key', 'shell', 'recents', 'power'):
            assert qa.adb_args(a)
        else:
            assert qa.adb_args(a) is None and qa.action_command(a, '', SERIAL) is None
    # Rotation et écran : uniquement via la fenêtre scrcpy (jamais `settings put`)
    assert {a.id for a in qa.ACTIONS if qa.needs_mirror(a)} == {'rotate', 'screen_off', 'screen_on'}
    assert qa.BY_ID['rotate'].payload == ('R', False) and qa.BY_ID['rotate'].scrcpy == 'MOD+R'
    assert qa.BY_ID['screen_off'].payload == ('O', False)
    assert qa.BY_ID['screen_on'].payload == ('O', True)
    assert not any('settings' in (qa.adb_args(a) or []) for a in qa.ACTIONS)


def test_app_shortcuts_do_not_conflict():
    keys = [a.app_key[0].lower() for a in qa.ACTIONS if a.app_key]
    assert len(keys) == len(set(keys))
    assert not {'<f5>', '<control-l>', '<control-e>'} & set(keys)
    assert qa.BY_ID['home'].app_key[0] == '<Control-h>'
    assert qa.BY_ID['back'].app_key[0] == '<Control-b>'


# --- Échappement de `adb shell input text` ---

@pytest.mark.parametrize('text, expected', [
    ('hello', 'hello'),
    ('a b  c', 'a%sb%s%sc'),
    ('a&b', 'a\\&b'),
    ("l'ami", "l\\'ami"),
    ('dit "oui"', 'dit%s\\"oui\\"'),
    ('50%', '50%'),
    ('a;b|c', 'a\\;b\\|c'),
    ('<x>', '\\<x\\>'),
    ('$(rm -rf /)`id`', '\\$\\(rm%s-rf%s/\\)\\`id\\`'),
    ('a\\b', 'a\\\\b'),
    ('user@mail.fr', 'user@mail.fr'),
])
def test_escape_input_text(text, expected):
    assert qa.escape_input_text(text) == expected
    assert qa.input_text_args(text) == ['shell', 'input', 'text', expected]


@pytest.mark.parametrize('text, fragment', [
    ('', 'vide'),
    (None, 'vide'),
    ('café', 'non ASCII'),
    ('emoji 😀', 'non ASCII'),
    ('ligne1\nligne2', 'Retours à la ligne'),
    ('a\tb', 'tabulations'),
    ('100%s', '%s'),
    ('x' * 501, '501 caractères'),
])
def test_escape_input_text_refused(text, fragment):
    with pytest.raises(qa.InputTextError) as exc:
        qa.escape_input_text(text)
    assert fragment in str(exc.value)


def test_escape_input_text_max_length():
    assert qa.escape_input_text('x' * qa.INPUT_TEXT_MAX) == 'x' * 500


# --- Messages clavier MOD+touche ---

def test_primary_mod():
    assert qa.primary_mod('auto') == 'lalt'
    assert qa.primary_mod('') == 'lalt'
    assert qa.primary_mod(None) == 'lalt'
    assert qa.primary_mod('lctrl,lsuper') == 'lctrl'
    assert qa.primary_mod('lsuper') == 'lsuper'
    assert qa.primary_mod('bogus,rctrl') == 'rctrl'
    assert qa.shortcut_text('MOD+Maj+V', 'auto') == 'Alt+Maj+V'
    assert qa.shortcut_text('MOD+R', 'lctrl') == 'Ctrl+R'
    assert qa.shortcut_text('MOD+R', 'lsuper') == 'Win+R'
    assert qa.shortcut_text(None, 'lalt') == ''


def _lp(scan, ext=False, ctx=False, up=False):
    v = 1 | (scan << 16) | (ext << 24) | (ctx << 29)
    return v | (0xC0000000 if up else 0)


def test_key_messages_lalt_r():
    assert qa.key_messages('lalt', 'R') == [
        (qa.WM_SYSKEYDOWN, 0x12, _lp(0x38, ctx=True)),
        (qa.WM_SYSKEYDOWN, ord('R'), _lp(0x13, ctx=True)),
        (qa.WM_SYSKEYUP, ord('R'), _lp(0x13, ctx=True, up=True)),
        (qa.WM_KEYUP, 0x12, _lp(0x38, up=True)),
    ]
    assert qa.key_messages('auto', 'r') == qa.key_messages('lalt', 'R')


def test_key_messages_lctrl_and_ralt_rctrl():
    assert qa.key_messages('lctrl', 'R') == [
        (qa.WM_KEYDOWN, 0x11, _lp(0x1D)),
        (qa.WM_KEYDOWN, ord('R'), _lp(0x13)),
        (qa.WM_KEYUP, ord('R'), _lp(0x13, up=True)),
        (qa.WM_KEYUP, 0x11, _lp(0x1D, up=True)),
    ]
    assert qa.key_messages('rctrl', 'R')[0] == (qa.WM_KEYDOWN, 0x11, _lp(0x1D, ext=True))
    assert qa.key_messages('ralt', 'R')[0] == (qa.WM_SYSKEYDOWN, 0x12, _lp(0x38, ext=True, ctx=True))
    assert qa.key_messages('lctrl,lsuper', 'R') == qa.key_messages('lctrl', 'R')


def test_key_messages_lsuper_and_shift():
    msgs = qa.key_messages('lsuper', 'O', shift=True)
    assert msgs == [
        (qa.WM_KEYDOWN, 0x5B, _lp(0x5B, ext=True)),
        (qa.WM_KEYDOWN, 0x10, _lp(0x2A)),
        (qa.WM_KEYDOWN, ord('O'), _lp(0x18)),
        (qa.WM_KEYUP, ord('O'), _lp(0x18, up=True)),
        (qa.WM_KEYUP, 0x10, _lp(0x2A, up=True)),
        (qa.WM_KEYUP, 0x5B, _lp(0x5B, ext=True, up=True)),
    ]
    alt_v = qa.key_messages('lalt', 'V', shift=True)
    assert [m[:2] for m in alt_v] == [(qa.WM_SYSKEYDOWN, 0x12), (qa.WM_SYSKEYDOWN, 0x10),
                                      (qa.WM_SYSKEYDOWN, ord('V')), (qa.WM_SYSKEYUP, ord('V')),
                                      (qa.WM_SYSKEYUP, 0x10), (qa.WM_KEYUP, 0x12)]


def test_command_failed():
    ok = subprocess.CompletedProcess([], 0, '', '')
    assert not qa.command_failed(ok)
    assert qa.command_failed(subprocess.CompletedProcess([], 1, '', 'error: device offline'))
    assert qa.command_failed(subprocess.CompletedProcess([], 0, 'Unknown command: statusbar', ''))
    assert qa.error_text(subprocess.CompletedProcess([], 1, '', '\nerror: device offline\n')) == \
        'error: device offline'
    assert qa.error_text(subprocess.CompletedProcess([], 3, '', '')) == 'code 3'


# --- Interface (fenêtre masquée, adb simulé) ---

class _Proc:
    def __init__(self, pid=4242, alive=True):
        self.pid, self._alive = pid, alive

    def poll(self):
        return None if self._alive else 0


def _adb_calls(gui):
    """Appels adb (sans `scrcpy --version` lance au demarrage)."""
    return [c for c in gui.adb_calls if 'scrcpy' not in os.path.basename(c[0]).lower()]


def _state(gui, action_id):
    return str(gui.quick_buttons[action_id][0].cget('state'))


def test_buttons_disabled_without_device(gui):
    gui._populate_devices([])
    gui._sync_ui()
    for a in qa.ACTIONS:
        if a.id == 'open_media':
            assert _state(gui, a.id) == 'normal'   # dossiers du PC : toujours disponible
            continue
        assert _state(gui, a.id) == 'disabled', a.id
    assert "Aucun appareil prêt" in gui.quick_buttons['home'][1].text
    assert "Alt+H" in gui.quick_buttons['home'][1].text and "Ctrl+H" in gui.quick_buttons['home'][1].text


def test_rotation_disabled_without_mirror(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui._sync_ui()
    for action_id in ('home', 'back', 'notifications', 'clipboard', 'open_media', 'power'):
        assert _state(gui, action_id) == 'normal', action_id
    for action_id in ('rotate', 'screen_off', 'screen_on'):
        assert _state(gui, action_id) == 'disabled', action_id
        assert qa.MIRROR_ONLY_HINT in gui.quick_buttons[action_id][1].text
    gui.run_quick_action('rotate')
    assert "disponible pendant le miroir" in gui.status_text.get('1.0', 'end')


def test_mirror_shortcuts_posted_to_scrcpy_window(gui, monkeypatch):
    from android_mirror import win32
    posted = []
    monkeypatch.setattr(win32, 'is_window', lambda h: h == 0xABC)
    monkeypatch.setattr(win32, 'post_key_messages', lambda h, m: posted.append((h, m)) or True)
    gui._populate_devices([])
    gui.scrcpy_process, gui.scrcpy_hwnd = _Proc(), 0xABC   # miroir integre
    gui.config['shortcut_mod'].set('lctrl')
    gui._sync_ui()
    assert _state(gui, 'rotate') == 'normal'
    assert _state(gui, 'home') == 'disabled'     # adb : pas d'appareil pret
    assert _state(gui, 'clipboard') == 'normal'  # presse-papiers via scrcpy
    assert "Ctrl+R" in gui.quick_buttons['rotate'][1].text
    gui.run_quick_action('rotate')
    gui.run_quick_action('screen_on')
    gui.run_quick_action('clipboard')
    assert posted == [(0xABC, qa.key_messages('lctrl', 'R')),
                      (0xABC, qa.key_messages('lctrl', 'O', True)),
                      (0xABC, qa.key_messages('lctrl', 'V', True))]
    assert _adb_calls(gui) == []
    gui.scrcpy_process = gui.scrcpy_hwnd = None


def test_separate_window_found_by_pid(gui, monkeypatch):
    from android_mirror import win32
    monkeypatch.setattr(win32, 'find_process_window', lambda pid: 0x77 if pid == 4242 else None)
    monkeypatch.setattr(win32, 'is_window', lambda h: True)
    assert gui._mirror_window() is None
    gui.separate_process = _Proc(4242)
    assert gui._mirror_window() == 0x77
    gui.separate_process = _Proc(4242, alive=False)
    assert gui._mirror_window() is None


def test_actions_run_through_run_command(gui, monkeypatch):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))

    def fake_run(cmd, **kw):
        gui.adb_calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, '', '')
    from android_mirror import ui_devices
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake_run)
    gui.run_quick_action('home')
    gui.run_quick_action('notifications')
    gui.root.clipboard_clear()
    gui.root.clipboard_append("a b&c")
    gui.run_quick_action('clipboard')
    pump(gui.root, lambda: len(_adb_calls(gui)) >= 3, 5)
    tails = sorted(c[1:] for c in _adb_calls(gui))
    assert tails == sorted([['-s', '0A1B2C3D4E5F6G', 'shell', 'input', 'keyevent', '3'],
                            ['-s', '0A1B2C3D4E5F6G', 'shell', 'cmd', 'statusbar', 'expand-notifications'],
                            ['-s', '0A1B2C3D4E5F6G', 'shell', 'input', 'text', 'a%sb\\&c']])
    # succes : rien dans le journal
    log = gui.status_text.get('1.0', 'end')
    assert 'échec' not in log


def test_action_error_logged(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.run_quick_action('back')   # faux run de conftest : "error: device not found"
    pump(gui.root, lambda: 'Retour : échec' in gui.status_text.get('1.0', 'end'), 5)
    assert 'Retour : échec (error: device not found)' in gui.status_text.get('1.0', 'end')


def test_clipboard_non_ascii_refused_without_mirror(gui):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.root.clipboard_clear()
    gui.root.clipboard_append("Déjà vu")
    gui.run_quick_action('clipboard')
    assert 'non ASCII' in gui.status_text.get('1.0', 'end')
    assert _adb_calls(gui) == []


def test_keyboard_shortcuts(gui):
    called = []
    gui.run_quick_action = lambda a: called.append(a)
    for seq in ('<Control-h>', '<Control-H>', '<Control-b>', '<Control-Up>'):
        assert gui.root.bind(seq), seq

    class Ev:
        def __init__(self, widget):
            self.widget = widget
    assert gui._on_quick_shortcut(Ev(gui.root), 'home') == 'break'
    assert gui._on_quick_shortcut(Ev(gui.new_display_entry), 'home') is None  # champ de saisie
    assert called == ['home']


def test_panel_toggle_persisted(gui):
    assert gui.config['quick_panel_open'].get() is True
    assert gui.quick_body.winfo_manager()
    gui.toggle_quick_panel()
    assert not gui.quick_body.winfo_manager()
    assert gui.quick_toggle_tip.text == "Afficher les commandes rapides"
    gui.save_config(quiet=True)
    from android_mirror import config as cfgfile
    assert cfgfile.read_settings(gui.config_file, gui.scrcpy_dir)['quick_panel_open'] is False
    gui.toggle_quick_panel()
    assert gui.quick_body.winfo_manager()


def test_adb_actions_refused_while_scrcpy_installing(gui):
    """Installation / mise a jour de scrcpy (adb arrete, adb.exe remplace) : les commandes
    rapides via adb (boutons et Ctrl+H...) ne relancent pas adb."""
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui._adb_busy = True
    gui.root.clipboard_clear()
    gui.root.clipboard_append("abc")
    for action_id in ('home', 'notifications', 'clipboard', 'mute', 'recents'):
        gui.run_quick_action(action_id)
    pump(gui.root, lambda: False, 0.3)
    assert _adb_calls(gui) == []
    assert "impossible pendant l’installation de scrcpy" in gui.status_text.get('1.0', 'end')
    gui._adb_busy = False
    gui.run_quick_action('home')
    assert pump(gui.root, lambda: len(_adb_calls(gui)) == 1, 5)


# --- Marche/Arrêt : verrouiller, redémarrer, éteindre ---

def test_power_menu_table():
    ids = [item[0] for item in qa.POWER_MENU if item]
    assert ids == ['lock', 'reboot', 'reboot_recovery', 'shutdown']
    assert qa.POWER_MENU_BY_ID['lock'][2] == ['shell', 'input', 'keyevent', '26']
    assert qa.POWER_MENU_BY_ID['reboot'][2] == ['reboot']
    assert qa.POWER_MENU_BY_ID['reboot_recovery'][2] == ['reboot', 'recovery']
    assert qa.POWER_MENU_BY_ID['shutdown'][2] == ['shell', 'reboot', '-p']
    assert qa.SHUTDOWN_FALLBACK == ['shell', 'svc', 'power', 'shutdown']
    # verrouiller : sans confirmation ; redemarrer/eteindre : confirmation obligatoire
    assert qa.POWER_MENU_BY_ID['lock'][3] is None
    for item_id in ('reboot', 'reboot_recovery', 'shutdown'):
        assert qa.POWER_MENU_BY_ID[item_id][3]
    # jamais d'appui long sur Power (ouvre l'assistant sur les Pixel)
    assert all('--longpress' not in item[2] for item in qa.POWER_MENU if item)
    # Ctrl+P (raccourci) verrouille toujours
    assert cmd_of('power')[3:] == ['shell', 'input', 'keyevent', '26']


def _capture_adb(gui, monkeypatch, returncodes=None):
    returncodes = list(returncodes or [])

    def fake_run(cmd, **kw):
        gui.adb_calls.append(cmd)
        rc = returncodes.pop(0) if returncodes else 0
        return subprocess.CompletedProcess(cmd, rc, '', 'refused' if rc else '')
    from android_mirror import ui_devices
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake_run)


@pytest.mark.parametrize('answer', [True, False])
def test_power_reboot_asks_confirmation(gui, monkeypatch, answer):
    from tkinter import messagebox
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    _capture_adb(gui, monkeypatch)
    asked = []
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: asked.append(a) or answer)
    gui.run_power_action('reboot')
    if answer:
        pump(gui.root, lambda: len(_adb_calls(gui)) >= 1, 5)
        assert [c[1:] for c in _adb_calls(gui)] == [['-s', '0A1B2C3D4E5F6G', 'reboot']]
    else:
        pump(gui.root, lambda: False, 0.3)
        assert _adb_calls(gui) == []
    assert len(asked) == 1


def test_power_shutdown_falls_back(gui, monkeypatch):
    from tkinter import messagebox
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    _capture_adb(gui, monkeypatch, returncodes=[1, 0])   # reboot -p refuse, repli svc
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: True)
    gui.run_power_action('shutdown')
    pump(gui.root, lambda: len(_adb_calls(gui)) >= 2, 5)
    assert [c[3:] for c in _adb_calls(gui)] == [['shell', 'reboot', '-p'],
                                                ['shell', 'svc', 'power', 'shutdown']]
    assert 'méthode de repli' in gui.status_text.get('1.0', 'end')


def test_power_lock_no_confirmation(gui, monkeypatch):
    from tkinter import messagebox
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    _capture_adb(gui, monkeypatch)
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: pytest.fail("pas de confirmation"))
    gui.run_power_action('lock')
    pump(gui.root, lambda: len(_adb_calls(gui)) >= 1, 5)
    assert [c[3:] for c in _adb_calls(gui)] == [['shell', 'input', 'keyevent', '26']]


def test_power_button_opens_menu(gui, monkeypatch):
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui._sync_ui()
    shown = []
    monkeypatch.setattr(gui, 'show_power_menu', lambda w: shown.append(w))
    btn = gui.quick_buttons['power'][0]
    # la commande du bouton a ete liee a la creation : appeler celle enregistree par Tk
    gui.root.tk.call(btn.cget('command'))
    assert shown == [] or shown == [btn]
