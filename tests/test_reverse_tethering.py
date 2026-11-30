# -*- coding: utf-8 -*-
"""Partage de connexion (gnirehtet) : release, téléchargement, commandes, sortie, et cycle
démarrer/arrêter dans l'interface avec un faux gnirehtet (script Python : aucune commande
n'atteint un vrai téléphone)."""
import hashlib
import io
import os
import subprocess
import sys
import textwrap
import zipfile

import pytest

from android_mirror import adb, diagnostics, process, updater
from android_mirror import reverse_tethering as rt
from conftest import ADB_SAMPLE, pump

ZIP_URL = "https://github.com/Genymobile/gnirehtet/releases/download/v9.9/gnirehtet-rust-win64-v9.9.zip"
SUMS_URL = "https://github.com/Genymobile/gnirehtet/releases/download/v9.9/SHA256SUMS.txt"


class _Resp(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_http(table):
    def get(url, timeout=30):
        if url not in table:
            raise OSError(f"URL inattendue : {url}")
        return _Resp(table[url])
    return get


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def release(size, digest=None, sums=True):
    return {'version': '9.9', 'asset_name': 'gnirehtet-rust-win64-v9.9.zip',
            'download_url': ZIP_URL, 'size': size, 'digest': digest,
            'sums_url': SUMS_URL if sums else None}


GOOD_ZIP = {'gnirehtet-rust-win64/gnirehtet.exe': b'MZexe',
            'gnirehtet-rust-win64/gnirehtet.apk': b'PKapk',
            'gnirehtet-rust-win64/gnirehtet-run.cmd': b'@gnirehtet run'}


# --- Release et téléchargement ---

def test_select_asset_and_parse_release():
    assets = [{'name': 'gnirehtet-java-v2.5.1.zip', 'browser_download_url': 'https://x/j'},
              {'name': 'gnirehtet-rust-linux64-v2.5.1.zip', 'browser_download_url': 'https://x/l'},
              {'name': 'gnirehtet-rust-win64-v2.5.1.zip', 'browser_download_url': 'https://x/w',
               'size': 891262, 'digest': None},
              {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://x/s'}]
    assert rt.select_asset(assets)['name'] == 'gnirehtet-rust-win64-v2.5.1.zip'
    info = rt.parse_release({'tag_name': 'v2.5.1', 'assets': assets})
    assert info == {'version': '2.5.1', 'asset_name': 'gnirehtet-rust-win64-v2.5.1.zip',
                    'download_url': 'https://x/w', 'size': 891262, 'digest': None,
                    'sums_url': 'https://x/s'}
    assets[2]['digest'] = 'sha256:' + 'AB' * 32
    assert rt.parse_release({'assets': assets})['digest'] == 'ab' * 32
    with pytest.raises(rt.TetherError):
        rt.parse_release({'assets': assets[:2]})


def test_release_falls_back_to_pinned_when_api_fails():
    info = rt.get_release_info(http_get=fake_http({}))
    assert info['asset_name'] == 'gnirehtet-rust-win64-v2.5.1.zip'
    assert info['digest'] == rt.PINNED['sha256'] and info['size'] == 891262
    assert info['download_url'].startswith('https://github.com/Genymobile/gnirehtet/')


def test_expected_sha256_sources():
    assert rt.expected_sha256({'digest': 'aa' * 32}) == 'aa' * 32
    pinned = {'asset_name': rt.PINNED['asset_name'], 'digest': None}
    assert rt.expected_sha256(pinned, http_get=fake_http({})) == rt.PINNED['sha256']
    sums = f"{'cd' * 32}  gnirehtet-rust-win64-v9.9.zip\n".encode()
    assert rt.expected_sha256(release(1), http_get=fake_http({SUMS_URL: sums})) == 'cd' * 32
    with pytest.raises(rt.TetherError):
        rt.expected_sha256(release(1, sums=False))


def test_download_and_install_ok(tmp_path):
    data = make_zip(GOOD_ZIP)
    sums = f"{hashlib.sha256(data).hexdigest()}  gnirehtet-rust-win64-v9.9.zip\n".encode()
    folder = tmp_path / 'gnirehtet'
    messages = []
    version = rt.download_and_install(str(folder), messages.append,
                                      http_get=fake_http({ZIP_URL: data, SUMS_URL: sums}),
                                      info=release(len(data)))
    assert version == '9.9' and rt.is_installed(str(folder))
    assert sorted(os.listdir(folder)) == ['gnirehtet.apk', 'gnirehtet.exe', 'version.txt']
    assert rt.installed_version(str(folder)) == '9.9'
    assert any('SHA-256' in m for m in messages)
    assert any('Ko)' in m for m in messages)   # petite archive : progression en Ko


@pytest.mark.parametrize('case', ['sha', 'size', 'slip', 'missing', 'http'])
def test_download_and_install_refused(tmp_path, case):
    files = dict(GOOD_ZIP)
    if case == 'slip':
        files['../../evil.exe'] = b'x'
    if case == 'missing':
        del files['gnirehtet-rust-win64/gnirehtet.apk']
    data = make_zip(files)
    digest = '0' * 64 if case == 'sha' else hashlib.sha256(data).hexdigest()
    info = release(len(data) + (1 if case == 'size' else 0), digest=digest)
    if case == 'http':
        info['download_url'] = 'http://example.com/g.zip'
    folder = tmp_path / 'gnirehtet'
    with pytest.raises(Exception):
        rt.download_and_install(str(folder), lambda m: None,
                                http_get=fake_http({ZIP_URL: data}), info=info)
    assert not rt.is_installed(str(folder))
    assert not (tmp_path / 'evil.exe').exists()


# --- Commandes et options ---

def test_build_env_and_commands():
    env = rt.build_env(r'C:\d\scrcpy\adb.exe', r'C:\d\gnirehtet\gnirehtet.apk',
                       base_env={'PATH': 'x'})
    assert env == {'PATH': 'x', 'ADB': r'C:\d\scrcpy\adb.exe',
                   'GNIREHTET_APK': r'C:\d\gnirehtet\gnirehtet.apk'}
    exe = r'C:\d\gnirehtet\gnirehtet.exe'
    assert rt.run_command(exe, 'ABC') == [exe, 'run', 'ABC']
    assert rt.run_command(exe, 'ABC', '1.1.1.1,9.9.9.9', '10.0.0.0/8', port=31417) == [
        exe, 'run', 'ABC', '-d', '1.1.1.1,9.9.9.9', '-r', '10.0.0.0/8', '-p', '31417']
    assert rt.run_command(exe, 'ABC', port=31416) == [exe, 'run', 'ABC']
    assert rt.stop_command(exe, 'ABC') == [exe, 'stop', 'ABC']
    assert rt.tunnel_command(exe, 'ABC') == [exe, 'tunnel', 'ABC']
    with pytest.raises(ValueError):
        rt.run_command(exe, '')


def test_normalize_dns_and_routes():
    assert rt.normalize_dns('') == ''
    assert rt.normalize_dns(' 1.1.1.1, 9.9.9.9 ;8.8.4.4') == '1.1.1.1,9.9.9.9,8.8.4.4'
    for bad in ('1.1.1', '2001:4860::8888', 'dns.google'):
        with pytest.raises(ValueError):
            rt.normalize_dns(bad)
    assert rt.normalize_routes('192.168.0.0/16 10.0.0.0/8') == '192.168.0.0/16,10.0.0.0/8'
    for bad in ('192.168.0.0', '10.0.0.0/33', 'abc/8'):
        with pytest.raises(ValueError):
            rt.normalize_routes(bad)


def test_can_tether_usb_only():
    entries = {e['serial']: e for e in adb.parse_adb_devices(ADB_SAMPLE)}
    assert rt.can_tether(entries['0A1B2C3D4E5F6G']) == (True, None)
    ok, reason = rt.can_tether(entries['192.168.1.50:5555'])
    assert not ok and 'USB' in reason
    ok, reason = rt.can_tether(entries['adb-R5CT-abc._adb-tls-connect._tcp'])
    assert not ok and 'USB' in reason
    assert not rt.can_tether(entries['ZY22ABC'])[0]
    assert not rt.can_tether(None)[0]
    from android_mirror.capabilities import DeviceCaps
    old = DeviceCaps(sdk=19, release='4.4', model='x', tv=False, camera=True,
                     characteristics='')
    ok, reason = rt.can_tether(entries['0A1B2C3D4E5F6G'], old)
    assert not ok and 'Android 5.0' in reason


# --- Sortie de gnirehtet et diagnostic ---

@pytest.mark.parametrize('line, level, text, event', [
    ("2026-11-30 10:00:00.123 INFO Main: Starting relay server on port 31416...", 'info',
     "Main: Starting relay server on port 31416...", 'relay_starting'),
    ("2026-11-30 10:00:00.200 INFO Relay: Relay server started", 'info',
     "Relay: Relay server started", 'relay_started'),
    ("2026-11-30 10:00:01.000 INFO TunnelServer: Client #0 connected", 'info',
     "TunnelServer: Client #0 connected", 'client_connected'),
    ("2026-11-30 10:00:09.000 INFO TunnelServer: Client #0 disconnected", 'info',
     "TunnelServer: Client #0 disconnected", 'client_disconnected'),
    ("2026-11-30 10:00:09.000 INFO Main: Interrupted", 'info', "Main: Interrupted",
     'interrupted'),
    ("2026-11-30 10:00:00.100 ERROR Main: Execution error: IO error: Une seule utilisation de "
     "chaque adresse de socket (protocole/adresse réseau/port) est habituellement autorisée. "
     "(os error 10048)", 'error', None, 'port_busy'),
    ('2026-11-30 10:00:00.100 ERROR Main: Cannot start client: Command "adb" ["-s", "X", '
     '"install", "-r", "gnirehtet.apk"] returned with value 1', 'error', None, 'install_failed'),
    ("adb: failed to install gnirehtet.apk: Failure [INSTALL_FAILED_OLDER_SDK: Requires newer "
     "sdk version #21]", 'error', None, 'old_android'),
    ("Performing Streamed Install", 'info', "Performing Streamed Install", None),
])
def test_parse_line(line, level, text, event):
    got = rt.parse_line(line)
    assert got[0] == level and got[2] == event
    if text:
        assert got[1] == text


@pytest.mark.parametrize('message, key', [
    ("gnirehtet: Main: Execution error: IO error: (os error 10048)", 'gnirehtet port'),
    ('gnirehtet: Main: Cannot start client: Command "adb" ["-s", "X", "install", "-r", '
     '"C:\\\\g\\\\gnirehtet.apk"] returned with value 1', 'gnirehtet apk'),
    ("gnirehtet: adb: failed to install gnirehtet.apk: Failure [INSTALL_FAILED_USER_RESTRICTED]",
     'gnirehtet apk'),
    ("gnirehtet: Failure [INSTALL_FAILED_OLDER_SDK: Requires newer sdk version #21]",
     'gnirehtet android'),
    ('gnirehtet: Main: Cannot start client: Command "adb" ["-s", "X", "reverse", '
     '"localabstract:gnirehtet", "tcp:31416"] returned with value 1', 'gnirehtet start'),
    (rt.VPN_HINT, 'gnirehtet vpn'),
])
def test_known_errors_detected(message, key):
    assert diagnostics.detect_error(message) == key
    assert diagnostics.ERROR_SOLUTIONS[key]['solutions']


def test_describe_exit():
    assert rt.describe_exit(0, True) is None
    assert 'code 3' in rt.describe_exit(3, False)
    assert 'fermé' in rt.describe_exit(0, False)


# --- Faux gnirehtet (processus réel, console cachée, Ctrl+C) ---

FAKE = textwrap.dedent('''
    import os, sys, time
    marker = os.environ['FAKE_MARKER']
    def note(text):
        with open(marker, 'a', encoding='utf-8') as f:
            f.write(text + '\\n')
    def log(level, msg):
        print('2026-11-30 10:00:00.000 %s %s' % (level, msg), flush=True)
    args = sys.argv[1:]
    note(' '.join(args) + ' ADB=%s APK=%s' % (os.environ.get('ADB'), os.environ.get('GNIREHTET_APK')))
    if args[0] == 'run':
        if os.environ.get('FAKE_MODE') == 'crash':
            log('ERROR', 'Main: Execution error: IO error: (os error 10048)')
            sys.exit(3)
        log('INFO', 'Main: Checking gnirehtet client...')
        log('INFO', 'Main: Starting relay server on port 31416...')
        log('INFO', 'Relay: Relay server started')
        if os.environ.get('FAKE_MODE') != 'noclient':
            log('INFO', 'TunnelServer: Client #0 connected')
        try:
            while True:
                time.sleep(0.05)
        except KeyboardInterrupt:
            log('INFO', 'Main: Interrupted')
            log('INFO', 'Main: Stopping client...')
            note('ctrl-c')
            sys.exit(0)
''')


@pytest.fixture
def fake_gnirehtet(tmp_path, monkeypatch):
    script = tmp_path / 'fake_gnirehtet.py'
    script.write_text(FAKE, encoding='utf-8')
    marker = tmp_path / 'marker.txt'
    marker.write_text('', encoding='utf-8')
    monkeypatch.setenv('FAKE_MARKER', str(marker))
    return script, marker


@pytest.mark.skipif(sys.platform != 'win32', reason="console Windows")
def test_stop_process_ctrl_c_real_console(fake_gnirehtet, tmp_path):
    script, marker = fake_gnirehtet
    env = rt.build_env('adb.exe', 'g.apk')
    proc = process.popen_scrcpy([sys.executable, '-I', str(script), 'run', 'SER'], str(tmp_path),
                                own_console=True, env=env)
    first = proc.stdout.readline()
    assert 'Checking gnirehtet client' in first
    assert rt.stop_process(proc, process.send_ctrl_c) is True
    assert proc.returncode == 0
    text = marker.read_text(encoding='utf-8')
    assert 'run SER ADB=adb.exe APK=g.apk' in text and 'ctrl-c' in text


def test_stop_process_falls_back_to_terminate():
    class P:
        pid, returncode = 1, None
        terminated = False

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            if self.returncode is None:
                raise subprocess.TimeoutExpired('x', timeout)
            return self.returncode

        def terminate(self):
            self.terminated, self.returncode = True, 1

    p = P()
    assert rt.stop_process(p, lambda pid: False) is False and p.terminated


# --- Interface ---

def _install_fake(gui, script):
    """gnirehtet « installé » (fichiers factices), adb présent, commande -> faux script."""
    os.makedirs(gui.tether_dir, exist_ok=True)
    for name in ('gnirehtet.exe', 'gnirehtet.apk'):
        open(os.path.join(gui.tether_dir, name), 'wb').close()
    with open(os.path.join(gui.tether_dir, 'version.txt'), 'w') as f:
        f.write('2.5.1')
    os.makedirs(gui.scrcpy_dir, exist_ok=True)
    open(os.path.join(gui.scrcpy_dir, 'adb.exe'), 'wb').close()
    gui._tether_command = lambda serial, dns, routes: (
        [sys.executable, '-I', str(script), 'run', serial]
        + (['-d', dns] if dns else []) + (['-r', routes] if routes else []))


def _devices(gui, sample=ADB_SAMPLE, select=0):
    gui._populate_devices(adb.parse_adb_devices(sample))
    gui.devices_listbox.selection_clear(0, 'end')
    gui.devices_listbox.selection_set(select)
    gui._after_devices_changed()


def test_card_install_button_and_wifi_refused(gui, monkeypatch):
    gui._sync_tethering_ui()
    assert gui.tether_btn.cget('text') == "Installer le partage de connexion"
    assert not gui.tether_card.is_open()
    calls = []

    def fake_install(folder, progress, http_get=None, info=None):
        progress("Téléchargement… 50 % (400 / 870 Ko)")
        calls.append(folder)
        os.makedirs(folder, exist_ok=True)
        for name in ('gnirehtet.exe', 'gnirehtet.apk'):
            open(os.path.join(folder, name), 'wb').close()
        with open(os.path.join(folder, 'version.txt'), 'w') as f:
            f.write('2.5.1')
        return '2.5.1'

    monkeypatch.setattr(rt, 'download_and_install', fake_install)
    gui.tether_toggle()
    assert pump(gui.root, lambda: gui._tether_state == 'idle' and calls, 5)
    assert calls == [os.path.join(gui.data_dir, 'gnirehtet')]
    os.makedirs(gui.scrcpy_dir, exist_ok=True)
    open(os.path.join(gui.scrcpy_dir, 'adb.exe'), 'wb').close()
    _devices(gui, select=0)                      # Pixel 7 en USB
    gui._sync_tethering_ui()
    assert gui.tether_btn.cget('text') == "Activer"
    assert str(gui.tether_btn.cget('state')) == 'normal'
    assert "gnirehtet 2.5.1" in gui.tether_about.cget('text')
    _devices(gui, select=1)                      # Galaxy en Wi-Fi
    gui._sync_tethering_ui()
    assert str(gui.tether_btn.cget('state')) == 'disabled'
    assert 'USB' in gui.tether_btn_tip.text and 'USB' in gui.tether_reason.cget('text')
    gui.start_tethering()
    assert gui.tether_process is None


def test_start_stop_cycle_with_fake_process(gui, fake_gnirehtet):
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui.config['tether_dns'].set('1.1.1.1, 9.9.9.9')
    gui.start_tethering()
    assert gui.tether_running()
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    log = gui.status_text.get('1.0', 'end')
    assert 'gnirehtet: Relay: Relay server started' in log
    assert 'Internet du PC partagé avec Pixel 7' in log
    assert gui.tether_indicator.winfo_manager() == 'pack'
    assert gui.tether_btn.cget('text') == "Désactiver"
    text = marker.read_text(encoding='utf-8')
    adb_path = os.path.join(gui.scrcpy_dir, 'adb.exe')
    apk = os.path.join(gui.tether_dir, 'gnirehtet.apk')
    assert f"run 0A1B2C3D4E5F6G -d 1.1.1.1,9.9.9.9 ADB={adb_path} APK={apk}" in text
    gui.stop_tethering()
    assert pump(gui.root, lambda: gui.tether_process is None, 15)
    assert 'ctrl-c' in marker.read_text(encoding='utf-8')
    assert gui.tether_indicator.winfo_manager() == ''
    assert 'Partage de connexion arrêté (Pixel 7)' in gui.status_text.get('1.0', 'end')


def test_double_click_activate_does_not_stop(gui, fake_gnirehtet, monkeypatch):
    """Double clic sur « Activer » : le 2e clic (bouton devenu « Désactiver ») est ignoré."""
    from android_mirror import ui_tethering
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui.tether_toggle()
    proc = gui.tether_process
    gui.tether_toggle()
    assert gui.tether_process is proc and gui._tether_state != 'stopping'
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    monkeypatch.setattr(ui_tethering, 'TOGGLE_GUARD', 0)
    gui.tether_toggle()                          # clic ultérieur : arrêt normal
    assert pump(gui.root, lambda: gui.tether_process is None, 15)
    assert 'ctrl-c' in marker.read_text(encoding='utf-8')


def test_invalid_dns_refused(gui, fake_gnirehtet):
    script, _marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui.config['tether_dns'].set('dns.google')
    gui.start_tethering()
    assert gui.tether_process is None
    assert 'Serveur DNS invalide' in gui.status_text.get('1.0', 'end')


def test_unplug_stops_without_stop_command(gui, fake_gnirehtet, monkeypatch):
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    stops = []
    monkeypatch.setattr(rt, 'run_stop', lambda *a, **k: stops.append(a))
    gui.start_tethering()
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    _devices(gui, sample="List of devices attached\n")       # téléphone débranché
    assert pump(gui.root, lambda: gui.tether_process is None, 15)
    assert 'débranché, partage arrêté' in gui.status_text.get('1.0', 'end')
    assert 'ctrl-c' in marker.read_text(encoding='utf-8') and stops == []


def test_unexpected_exit_runs_stop(gui, fake_gnirehtet, monkeypatch):
    script, _marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    monkeypatch.setenv('FAKE_MODE', 'crash')
    stops = []
    monkeypatch.setattr(rt, 'run_stop', lambda exe, serial, env, **k: stops.append(serial))
    gui.start_tethering()
    assert pump(gui.root, lambda: gui.tether_process is None and stops, 10)
    log = gui.status_text.get('1.0', 'end')
    assert 'os error 10048' in log and 'code 3' in log
    assert stops == ['0A1B2C3D4E5F6G']
    assert gui._detected_error == 'gnirehtet port'


def test_vpn_hint_when_no_client(gui, fake_gnirehtet, monkeypatch):
    script, _marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    monkeypatch.setenv('FAKE_MODE', 'noclient')
    monkeypatch.setattr(rt, 'CLIENT_TIMEOUT', 1)
    gui.start_tethering()
    assert pump(gui.root, lambda: gui._tether_state == 'waiting', 10)
    assert 'autorisation VPN' in gui.status_text.get('1.0', 'end')
    assert gui._detected_error == 'gnirehtet vpn'
    gui.stop_tethering(wait=True)
    assert pump(gui.root, lambda: gui.tether_process is None, 5)


def test_on_closing_stops_tethering(gui, fake_gnirehtet):
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui.start_tethering()
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    proc = gui.tether_process
    gui.on_closing()
    assert proc.poll() == 0
    assert 'ctrl-c' in marker.read_text(encoding='utf-8')


def test_adb_busy_blocks_start_and_scrcpy_update_stops_first(gui, fake_gnirehtet, monkeypatch):
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui._adb_busy = True
    gui._sync_tethering_ui()
    assert str(gui.tether_btn.cget('state')) == 'disabled'
    assert 'scrcpy' in gui.tether_btn_tip.text
    gui.start_tethering()
    assert gui.tether_process is None
    gui._adb_busy = False
    gui.start_tethering()
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    proc = gui.tether_process
    order = []
    monkeypatch.setattr(updater, 'stop_scrcpy_processes',
                        lambda folder: order.append(('adb stopped', proc.poll())))
    gui._stop_scrcpy_processes(gui.scrcpy_dir)       # appelé par l'installation / la mise à jour
    assert order == [('adb stopped', 0)]             # gnirehtet déjà arrêté (Ctrl+C)
    assert 'ctrl-c' in marker.read_text(encoding='utf-8')
    assert pump(gui.root, lambda: gui.tether_process is None, 5)


def test_otg_stops_tethering(gui, fake_gnirehtet, monkeypatch):
    script, marker = fake_gnirehtet
    _install_fake(gui, script)
    _devices(gui)
    gui.start_tethering()
    assert pump(gui.root, lambda: gui._tether_state == 'active', 10)
    from android_mirror import ui_advanced
    monkeypatch.setattr(ui_advanced.messagebox, 'askokcancel', lambda *a, **k: True)
    gui.spawn_scrcpy = lambda cmd, own_console=False: None
    gui.launch_otg()
    assert 'ctrl-c' in marker.read_text(encoding='utf-8')
    assert 'mode OTG' in gui.status_text.get('1.0', 'end')
    gui.otg_process = None
