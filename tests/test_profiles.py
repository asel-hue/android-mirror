# -*- coding: utf-8 -*-
"""Profils par téléphone et reconnexion Wi-Fi (adb toujours mocké)."""
import configparser
import subprocess
import tkinter as tk

import pytest

from conftest import ADB_SAMPLE
from android_mirror import profiles
from android_mirror.profiles import Profile, ProfileStore, ReconnectScheduler, reconnect_targets
from android_mirror.ui_profiles import ProfilesMixin

USB = {'serial': '0A1B2C3D4E5F6G', 'state': 'device', 'model': 'Pixel 7', 'transport': 'usb'}
WIFI = {'serial': '192.168.1.50:5555', 'state': 'device', 'model': 'Pixel 7', 'transport': 'wifi'}


# --- Logique pure ---

def test_store_save_load_delete(tmp_path):
    path = str(tmp_path / 'config.ini')
    with open(path, 'w', encoding='utf-8') as f:
        f.write("[settings]\nbitrate = 8M\n\n[window]\ngeometry = 900x720\n")
    store = ProfileStore()
    p = store.create('ABC', model='Pixel 7', defaults={'bitrate': '4M', 'stay_awake': True,
                                                       'fullscreen': True})
    assert p.settings == {'bitrate': '4M', 'stay_awake': True}  # fullscreen : global
    p.name, p.last_wifi, p.auto_reconnect = "Pixel pro", '192.168.1.50:5555', True
    p.add_alias('192.168.1.50:5555')
    p.settings['keyboard'] = 'uhid'
    store.create('model:Galaxy S21', model='Galaxy S21')
    store.save(path)

    loaded = ProfileStore().load(path)
    assert set(loaded.profiles) == {'ABC', 'model:Galaxy S21'}
    q = loaded.get('ABC')
    assert (q.name, q.model, q.last_wifi, q.auto_reconnect) == (
        "Pixel pro", 'Pixel 7', '192.168.1.50:5555', True)
    assert q.settings == {'bitrate': '4M', 'stay_awake': True, 'keyboard': 'uhid'}
    assert q.aliases == ['192.168.1.50:5555']
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(path, encoding='utf-8')
    assert cfg.get('window', 'geometry') == '900x720' and cfg.get('settings', 'bitrate') == '8M'

    assert loaded.delete('ABC') and not loaded.delete('ABC')
    loaded.save(path)
    assert set(ProfileStore().load(path).profiles) == {'model:Galaxy S21'}


def test_invalid_choice_ignored(tmp_path):
    path = str(tmp_path / 'config.ini')
    with open(path, 'w', encoding='utf-8') as f:
        f.write("[profile:X]\nkeyboard = bidon\nmouse = sdk\n")
    assert ProfileStore().load(path).get('X').settings == {'mouse': 'sdk'}


def test_key_for_usb_wifi_serialno_and_model_fallback():
    store = ProfileStore()
    assert store.key_for(USB) == '0A1B2C3D4E5F6G'
    assert store.key_for(WIFI) is None and store.needs_serialno(WIFI)
    store.create('0A1B2C3D4E5F6G', 'Pixel 7')
    store.remember_serialno(WIFI['serial'], '0A1B2C3D4E5F6G')   # getprop ro.serialno
    assert store.key_for(WIFI) == '0A1B2C3D4E5F6G' and not store.needs_serialno(WIFI)
    assert store.get('0A1B2C3D4E5F6G').aliases == ['192.168.1.50:5555']
    # Nouvelle session : l'alias memorise suffit en attendant ro.serialno
    fresh = ProfileStore()
    fresh.profiles = store.profiles
    assert fresh.key_for(WIFI) == '0A1B2C3D4E5F6G' and fresh.needs_serialno(WIFI)
    # ro.serialno indisponible -> modele
    other = dict(WIFI, serial='10.0.0.9:5555', model='Galaxy S21')
    fresh.remember_serialno(other['serial'], profiles.model_key(other['model']))
    assert fresh.key_for(other) == 'model:Galaxy S21'
    assert profiles.model_key('') is None


def test_parse_serialno_and_ip_port():
    assert profiles.parse_serialno("0A1B2C3D4E5F6G\r\n") == '0A1B2C3D4E5F6G'
    for bad in ("", None, "error: device not found\n", "unknown\n", "a\nb\n"):
        assert profiles.parse_serialno(bad) is None
    assert profiles.is_ip_port('192.168.1.50:5555')
    for bad in ('0A1B2C3D4E5F6G', 'adb-R5CT-abc._adb-tls-connect._tcp', '1.2.3.4:', 'x:5555',
                '1.2.3.4:70000'):
        assert not profiles.is_ip_port(bad)


def test_scheduler_interval_and_backoff():
    s = ReconnectScheduler(min_interval=30, max_interval=120)
    assert s.due('K', 0)
    s.started('K', 0)
    assert not s.due('K', 1000)            # tentative en cours
    assert s.finished('K', False, 5) == 1
    assert not s.due('K', 34) and s.due('K', 65)    # 30 s * 2
    s.started('K', 65)
    s.finished('K', False, 66)
    assert not s.due('K', 66 + 119) and s.due('K', 66 + 120)  # plafond
    s.started('K', 200)
    assert s.finished('K', True, 201) == 0
    assert s.due('K', 231) and not s.due('K', 230)


def test_reconnect_targets():
    store = ProfileStore()
    store.profiles = {
        'A': Profile('A', last_wifi='192.168.1.60:5555', auto_reconnect=True),
        'B': Profile('B', last_wifi='192.168.1.61:5555', auto_reconnect=False),
        'C': Profile('C', last_wifi='', auto_reconnect=True),
        'D': Profile('D', last_wifi='192.168.1.62:5555', auto_reconnect=True),
        '0A1B2C3D4E5F6G': Profile('0A1B2C3D4E5F6G', last_wifi='192.168.1.63:5555',
                                  auto_reconnect=True),
    }
    s = ReconnectScheduler()
    entries = [USB, dict(WIFI, serial='192.168.1.62:5555', model='')]
    # USB present (cle) et D present (adresse) : seul A
    assert reconnect_targets(store, entries, s, 0) == [('A', '192.168.1.60:5555')]
    s.started('A', 0)
    assert reconnect_targets(store, entries, s, 10) == []
    s.finished('A', False, 10)
    assert reconnect_targets(store, entries, s, 39) == []
    assert reconnect_targets(store, entries, s, 71) == [('A', '192.168.1.60:5555')]


# --- Interface (fenetre masquee, adb mocke) ---

class Recorder:
    """Remplace gui.run_command : rien n'est execute, les appels sont conserves."""

    def __init__(self):
        self.calls = []

    def __call__(self, cmd, callback=None, binary=False, timeout=60, on_error=None):
        self.calls.append((cmd, callback, on_error))

    def args(self):
        return [c[0][1:] for c in self.calls]


@pytest.fixture
def rec(gui, monkeypatch):
    recorder = Recorder()
    gui.run_command = recorder
    return recorder


def entries():
    return [USB, WIFI]


def select(gui, index):
    gui.devices_listbox.selection_clear(0, tk.END)
    gui.devices_listbox.selection_set(index)
    gui._after_devices_changed()


def test_first_device_inherits_default_then_switches(gui, rec):
    gui.config['bitrate'].set('4M')
    gui.config['max_size'].set('1024')
    assert gui.profile_label.cget('text').startswith("Réglages de : profil par défaut")
    gui._populate_devices(entries())
    p = gui.profile_store.get('0A1B2C3D4E5F6G')
    assert p is not None and p.settings['bitrate'] == '4M' and p.settings['max_size'] == '1024'
    assert gui.active_profile_key == '0A1B2C3D4E5F6G'
    assert gui.profile_label.cget('text') == "Réglages de : Pixel 7"
    gui.config['bitrate'].set('16M')           # modifie le profil, pas le defaut
    assert p.settings['bitrate'] == '16M' and gui.default_profile['bitrate'] == '4M'
    assert '--video-bit-rate=16M' in gui.build_scrcpy_command()

    select(gui, 1)  # Wi-Fi non resolu (ro.serialno inconnu) -> profil par defaut
    assert gui.active_profile_key is None and gui.config['bitrate'].get() == '4M'
    cmd = gui.build_scrcpy_command()
    assert '--serial=192.168.1.50:5555' in cmd and '--video-bit-rate=4M' in cmd

    select(gui, 0)
    cmd = gui.build_scrcpy_command()
    assert '--serial=0A1B2C3D4E5F6G' in cmd and '--video-bit-rate=16M' in cmd
    assert '--max-size=1024' in cmd

    # Sauvegarde : [settings] garde le defaut, [profile:...] le reglage du telephone
    gui.save_config(quiet=True)
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(gui.config_file, encoding='utf-8')
    assert cfg.get('settings', 'bitrate') == '4M'
    assert cfg.get('profile:0A1B2C3D4E5F6G', 'bitrate') == '16M'
    gui.load_config()   # relecture : profil par defaut, puis profil du telephone selectionne
    assert gui.config['bitrate'].get() == '16M'
    assert gui.default_profile['bitrate'] == '4M'


def test_migration_old_settings_become_default(gui, rec):
    with open(gui.config_file, 'w', encoding='utf-8') as f:
        f.write("[settings]\nbitrate = 12M\nturn_screen_off = false\nkeyboard = uhid\n")
    gui.load_config()
    gui._populate_devices([USB])
    p = gui.profile_store.get('0A1B2C3D4E5F6G')
    assert p.settings['bitrate'] == '12M' and p.settings['turn_screen_off'] is False
    assert p.settings['keyboard'] == 'uhid' and gui.config['keyboard'].get() == 'uhid'


def test_no_autosave_loop_on_device_switch(gui, rec):
    count = []
    gui._schedule_autosave = lambda: count.append(1)
    gui.profile_store.create('0A1B2C3D4E5F6G', 'Pixel 7', {'bitrate': '16M'})
    gui._populate_devices(entries())
    assert gui.config['bitrate'].get() == '16M'
    for i in (1, 0, 1, 0):
        select(gui, i)
    assert count == []          # charger un profil ne declenche aucune sauvegarde
    gui.config['max_fps'].set('30')
    assert count == [1]


def test_wifi_resolved_by_serialno(gui, rec, monkeypatch):
    monkeypatch.setattr(type(gui), '_resolve_wifi_serials', ProfilesMixin._resolve_wifi_serials)
    gui._populate_devices(entries())
    gui.config['bitrate'].set('20M')   # profil USB
    getprop = [c for c in rec.calls if c[0][1:] == ['-s', '192.168.1.50:5555', 'shell',
                                                     'getprop', 'ro.serialno']]
    assert len(getprop) == 1
    gui._populate_devices(entries())   # une seule lecture par session
    assert len([c for c in rec.calls if 'getprop' in c[0]]) == 1
    getprop[0][1](subprocess.CompletedProcess([], 0, "0A1B2C3D4E5F6G\n", ""))
    p = gui.profile_store.get('0A1B2C3D4E5F6G')
    assert p.last_wifi == '192.168.1.50:5555' and '192.168.1.50:5555' in p.aliases
    select(gui, 1)
    assert gui.active_profile_key == '0A1B2C3D4E5F6G' and gui.config['bitrate'].get() == '20M'
    assert '--video-bit-rate=20M' in gui.build_scrcpy_command()


def test_wifi_serialno_unavailable_falls_back_to_model(gui, rec, monkeypatch):
    monkeypatch.setattr(type(gui), '_resolve_wifi_serials', ProfilesMixin._resolve_wifi_serials)
    wifi = dict(WIFI, model='Galaxy S21')
    gui._populate_devices([wifi])
    cmd, callback, on_error = rec.calls[-1]
    on_error("délai dépassé")
    assert gui.active_profile_key == 'model:Galaxy S21'
    assert gui.profile_store.get('model:Galaxy S21').last_wifi == '192.168.1.50:5555'


def test_rename_and_forget(gui, rec, monkeypatch):
    from android_mirror import ui_profiles
    gui._populate_devices(entries())
    monkeypatch.setattr(ui_profiles.simpledialog, 'askstring', lambda *a, **k: "  Pixel   pro ")
    gui.rename_profile()
    assert gui.profile_store.get('0A1B2C3D4E5F6G').name == "Pixel pro"
    assert gui.devices_listbox.get(0) == "Pixel pro · 0A1B2C3D4E5F6G (USB)"
    assert gui.profile_label.cget('text') == "Réglages de : Pixel pro"
    gui._sync_ui()
    assert gui.status_device.cget('text') == "Pixel pro · USB"
    assert gui._placeholder_spec()[2] == "Pixel pro est prêt" or not gui.is_scrcpy_installed()

    gui.config['bitrate'].set('2M')
    gui.default_profile['bitrate'] = '8M'
    monkeypatch.setattr(ui_profiles.messagebox, 'askyesno', lambda *a, **k: False)
    gui.forget_profile()
    assert gui.profile_store.get('0A1B2C3D4E5F6G').name == "Pixel pro"
    monkeypatch.setattr(ui_profiles.messagebox, 'askyesno', lambda *a, **k: True)
    gui.forget_profile()
    p = gui.profile_store.get('0A1B2C3D4E5F6G')   # recree vierge
    assert p.name == "Pixel 7" and p.settings['bitrate'] == '8M'
    assert gui.config['bitrate'].get() == '8M'
    assert gui.devices_listbox.get(0) == "Pixel 7 · 0A1B2C3D4E5F6G (USB)"


def test_auto_reconnect_connect_only_backoff_quiet_log(gui, rec, monkeypatch):
    monkeypatch.setattr(type(gui), '_maybe_reconnect', ProfilesMixin._maybe_reconnect)
    p = gui.profile_store.create('0A1B2C3D4E5F6G', 'Pixel 7')
    p.name, p.last_wifi, p.auto_reconnect = "Pixel pro", '192.168.1.60:5555', True
    gui.profile_store.create('OTHER', 'Tab', {}).last_wifi = '192.168.1.61:5555'  # desactive

    def log_text():
        return gui.status_text.get('1.0', 'end')

    gui._auto_refresh_done("List of devices attached\n")
    assert rec.args() == [['connect', '192.168.1.60:5555']]
    gui._auto_refresh_done("List of devices attached\n")   # deja en cours / < 30 s
    assert len(rec.calls) == 1
    # Echec : une ligne dans le journal, puis plus rien
    rec.calls[0][1](subprocess.CompletedProcess([], 1, "", "failed to connect to 192.168.1.60:5555"))
    assert log_text().count("injoignable") == 1
    assert gui.reconnect_scheduler.failures['0A1B2C3D4E5F6G'] == 1
    assert gui._detected_error is None     # pas de bandeau d'erreur
    gui.reconnect_scheduler.next_try['0A1B2C3D4E5F6G'] = 0
    gui._auto_refresh_done("List of devices attached\n")
    rec.calls[-1][2]("timeout")             # 2e echec (delai depasse)
    assert log_text().count("injoignable") == 1
    assert gui.reconnect_scheduler.interval('0A1B2C3D4E5F6G') == 120
    # Succes -> journal + actualisation
    refreshed = []
    gui.refresh_devices = lambda event=None: refreshed.append(1)
    gui.reconnect_scheduler.next_try['0A1B2C3D4E5F6G'] = 0
    gui._auto_refresh_done("List of devices attached\n")
    rec.calls[-1][1](subprocess.CompletedProcess([], 0, "connected to 192.168.1.60:5555", ""))
    assert "Reconnecté en Wi-Fi : Pixel pro" in log_text() and refreshed == [1]
    # Telephone present (USB) : plus de tentative
    n = len(rec.calls)
    gui.reconnect_scheduler.next_try.clear()
    gui._auto_refresh_done(ADB_SAMPLE)
    assert len(rec.calls) == n
    assert all('tcpip' not in c[0] for c in rec.calls)
    assert all(a[0] == 'connect' for a in rec.args())


def test_remember_wifi_after_successful_connect(gui, rec):
    gui._populate_devices([USB])
    gui.auto_reconnect_var.set(True)
    p = gui.profile_store.get('0A1B2C3D4E5F6G')
    assert p.auto_reconnect is True
    gui._remember_wifi_connection('192.168.1.42:5555', '0A1B2C3D4E5F6G')
    assert p.last_wifi == '192.168.1.42:5555'
    # Appairage (cle inconnue) : memorise a la resolution de ro.serialno
    gui._remember_wifi_connection('192.168.1.43:41234')
    gui._serialno_resolved(dict(WIFI, serial='192.168.1.43:41234'), '0A1B2C3D4E5F6G')
    assert p.last_wifi == '192.168.1.43:41234' and p.auto_reconnect is True
    gui.save_config(quiet=True)
    loaded = ProfileStore().load(gui.config_file).get('0A1B2C3D4E5F6G')
    assert loaded.last_wifi == '192.168.1.43:41234' and loaded.auto_reconnect is True


def test_wifi_dialog_connect_memorizes_address(gui, rec, monkeypatch):
    """Dialogue Wi-Fi, mode classique : tcpip (clic utilisateur) puis connect ; l'adresse
    est memorisee dans le profil du telephone USB."""
    gui._populate_devices([USB])
    gui.auto_reconnect_var.set(True)
    monkeypatch.setattr(gui.root, 'after', lambda ms, fn=None, *a: fn() if fn else None)
    gui.show_wifi_dialog()
    gui.config['ip_address'].set('192.168.1.42')
    dialog = [w for w in gui.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]

    def buttons(widget):
        for child in widget.winfo_children():
            if child.winfo_class() == 'TButton':
                yield child
            yield from buttons(child)

    next(b for b in buttons(dialog) if b.cget('text') == "Connecter").invoke()
    assert rec.args()[-1] == ['-s', '0A1B2C3D4E5F6G', 'tcpip', '5555']
    rec.calls[-1][1](subprocess.CompletedProcess([], 0, "restarting in TCP mode", ""))
    assert rec.args()[-1] == ['connect', '192.168.1.42:5555']
    gui.refresh_devices = lambda event=None: None
    rec.calls[-1][1](subprocess.CompletedProcess([], 0, "connected to 192.168.1.42:5555", ""))
    assert gui.profile_store.get('0A1B2C3D4E5F6G').last_wifi == '192.168.1.42:5555'
