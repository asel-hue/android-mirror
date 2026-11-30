# -*- coding: utf-8 -*-
"""Mise à jour de l'application (selfupdate.py) : réseau simulé, aucun accès Internet.

Le script .cmd est réellement exécuté (Windows) dans des dossiers temporaires dont les
noms contiennent des espaces et & % ! ^ ( )."""
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import urllib.error

import pytest

from android_mirror import __version__, config as cfgfile, install, selfupdate

EXE_URL = "https://example.invalid/download/Android-Mirror.exe"
SUMS_URL = "https://example.invalid/download/SHA256SUMS.txt"
NEW_EXE = b"MZ" + b"\x90" * 2000 + b"nouvelle version"


class FakeResponse(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))}


def fake_http(files, calls=None):
    def http_get(url, timeout=30):
        if calls is not None:
            calls.append(url)
        if url not in files:
            raise AssertionError(f"URL inattendue : {url}")
        value = files[url]
        if isinstance(value, Exception):
            raise value
        return FakeResponse(value)
    return http_get


def release(tag="v9.0.0", assets=None):
    return {'tag_name': tag, 'name': f"Android Mirror {tag}", 'body': "Notes",
            'html_url': "https://github.com/asel-hue/android-mirror/releases/tag/" + tag,
            'assets': assets if assets is not None else []}


def exe_asset(name="Android-Mirror.exe", digest=None, data=NEW_EXE, url=EXE_URL):
    asset = {'name': name, 'browser_download_url': url, 'size': len(data)}
    if digest is not None:
        asset['digest'] = digest
    return asset


def sha(data):
    return hashlib.sha256(data).hexdigest()


# --- Sélection de l'asset ---

@pytest.mark.parametrize('names, expected', [
    (["Android-Mirror.exe"], "Android-Mirror.exe"),
    (["Android.Mirror.exe"], "Android.Mirror.exe"),
    (["Android Mirror.exe"], "Android Mirror.exe"),
    (["SHA256SUMS.txt", "autre.exe", "Android-Mirror.exe"], "Android-Mirror.exe"),
    (["notes.zip", "Setup.EXE"], "Setup.EXE"),         # repli : premier .exe
    (["source.zip", "SHA256SUMS.txt"], None),          # aucun exe
    ([], None),
])
def test_select_exe_asset(names, expected):
    assets = [{'name': n, 'browser_download_url': f"https://x/{n}"} for n in names]
    found = selfupdate.select_exe_asset(assets)
    assert (found['name'] if found else None) == expected


def test_parse_release_without_exe():
    info = selfupdate.parse_release(release(assets=[{'name': 'src.zip',
                                                     'browser_download_url': 'https://x'}]))
    assert info['asset_url'] is None and info['integrity'] is None
    assert info['newer'] and info['version'] == "9.0.0"


def test_parse_release_rejects_bad_tag():
    with pytest.raises(selfupdate.SelfUpdateError):
        selfupdate.parse_release(release(tag="latest"))


@pytest.mark.parametrize('tag, current, newer', [
    ("v1.2.0", "1.1.0", True), ("v1.1.0", "1.1.0", False), ("v1.0.9", "1.1.0", False),
    ("v1.10.0", "1.9.0", True), ("1.1.1", "1.1", True), ("v2", "1.99.99", True),
])
def test_version_comparison(tag, current, newer):
    assert selfupdate.parse_release(release(tag=tag), current)['newer'] is newer


# --- Intégrité ---

def test_parse_digest():
    h = sha(b"x")
    assert selfupdate.parse_digest("sha256:" + h.upper()) == h
    assert selfupdate.parse_digest("sha512:" + h) is None
    assert selfupdate.parse_digest("sha256:abc") is None
    assert selfupdate.parse_digest(None) is None


def test_integrity_sources():
    digest = exe_asset(digest="sha256:" + sha(NEW_EXE))
    sums = {'name': 'SHA256SUMS.txt', 'browser_download_url': SUMS_URL}
    assert selfupdate.parse_release(release(assets=[digest, sums]))['integrity'] == 'digest'
    assert selfupdate.parse_release(release(assets=[exe_asset(), sums]))['integrity'] == 'sums'
    # digest vide (null dans l'API) ou autre algorithme : repli sur SHA256SUMS.txt
    assert selfupdate.parse_release(release(
        assets=[exe_asset(digest=None), sums]))['integrity'] == 'sums'
    assert selfupdate.parse_release(release(assets=[exe_asset()]))['integrity'] is None


def _download(info, files, tmp_path):
    temp = tmp_path / "dl"
    temp.mkdir(exist_ok=True)
    messages = []
    path = selfupdate.download_and_verify(info, str(temp), messages.append,
                                          http_get=fake_http(files), environ={})
    return path, messages


def test_download_with_valid_digest(tmp_path):
    info = selfupdate.parse_release(release(assets=[exe_asset(digest="sha256:" + sha(NEW_EXE))]))
    path, messages = _download(info, {EXE_URL: NEW_EXE}, tmp_path)
    assert open(path, 'rb').read() == NEW_EXE
    assert any("SHA-256" in m for m in messages)


def test_download_with_invalid_digest_removes_file(tmp_path):
    info = selfupdate.parse_release(release(assets=[exe_asset(digest="sha256:" + "0" * 64)]))
    with pytest.raises(selfupdate.SelfUpdateError, match="corrompu"):
        _download(info, {EXE_URL: NEW_EXE}, tmp_path)
    assert os.listdir(tmp_path / "dl") == []


def test_download_with_sums(tmp_path):
    sums = f"{sha(b'autre')}  autre.exe\n{sha(NEW_EXE)} *Android-Mirror.exe\n".encode()
    info = selfupdate.parse_release(release(assets=[
        exe_asset(), {'name': 'SHA256SUMS.txt', 'browser_download_url': SUMS_URL}]))
    path, _ = _download(info, {EXE_URL: NEW_EXE, SUMS_URL: sums}, tmp_path)
    assert open(path, 'rb').read() == NEW_EXE


def test_sums_with_space_in_name(tmp_path):
    sums = f"{sha(NEW_EXE)}  Android Mirror.exe\r\n".encode()
    info = selfupdate.parse_release(release(assets=[
        exe_asset(name="Android Mirror.exe"),
        {'name': 'sha256sums.txt', 'browser_download_url': SUMS_URL}]))
    path, _ = _download(info, {EXE_URL: NEW_EXE, SUMS_URL: sums}, tmp_path)
    assert os.path.isfile(path)


def test_sums_mismatch(tmp_path):
    sums = f"{'1' * 64}  Android-Mirror.exe\n".encode()
    info = selfupdate.parse_release(release(assets=[
        exe_asset(), {'name': 'SHA256SUMS.txt', 'browser_download_url': SUMS_URL}]))
    with pytest.raises(selfupdate.SelfUpdateError, match="corrompu"):
        _download(info, {EXE_URL: NEW_EXE, SUMS_URL: sums}, tmp_path)


def test_sums_without_entry_refused(tmp_path):
    sums = f"{sha(NEW_EXE)}  autre-fichier.exe\n".encode()
    info = selfupdate.parse_release(release(assets=[
        exe_asset(), {'name': 'SHA256SUMS.txt', 'browser_download_url': SUMS_URL}]))
    calls = []
    with pytest.raises(selfupdate.NoIntegrityError):
        selfupdate.download_and_verify(info, str(tmp_path), lambda m: None,
                                       http_get=fake_http({SUMS_URL: sums}, calls), environ={})
    assert calls == [SUMS_URL]          # l'exe n'a pas été téléchargé


def test_no_integrity_refused_without_download(tmp_path):
    info = selfupdate.parse_release(release(assets=[exe_asset()]))
    calls = []
    with pytest.raises(selfupdate.NoIntegrityError):
        selfupdate.download_and_verify(info, str(tmp_path), lambda m: None,
                                       http_get=fake_http({}, calls), environ={})
    assert calls == []


def test_download_rejects_non_exe_and_bad_size(tmp_path):
    data = b"<html>pas un exe</html>"
    info = selfupdate.parse_release(release(assets=[
        exe_asset(digest="sha256:" + sha(data), data=data)]))
    with pytest.raises(selfupdate.SelfUpdateError, match="exécutable"):
        _download(info, {EXE_URL: data}, tmp_path)
    info = selfupdate.parse_release(release(assets=[exe_asset(digest="sha256:" + sha(NEW_EXE))]))
    info['asset_size'] += 1
    with pytest.raises(selfupdate.SelfUpdateError, match="Taille"):
        _download(info, {EXE_URL: NEW_EXE}, tmp_path)


def test_http_url_only_with_override(tmp_path):
    url = "http://127.0.0.1:1/Android-Mirror.exe"
    info = selfupdate.parse_release(release(assets=[
        exe_asset(url=url, digest="sha256:" + sha(NEW_EXE))]))
    with pytest.raises(selfupdate.SelfUpdateError, match="refusée"):
        selfupdate.download_and_verify(info, str(tmp_path), lambda m: None,
                                       http_get=fake_http({url: NEW_EXE}), environ={})
    path = selfupdate.download_and_verify(
        info, str(tmp_path), lambda m: None, http_get=fake_http({url: NEW_EXE}),
        environ={selfupdate.ENV_URL: "http://127.0.0.1:1/latest.json"})
    assert os.path.isfile(path)


# --- Vérification (API) ---

def test_check_latest_default_and_override_url():
    data = json.dumps(release(tag="v" + __version__)).encode()
    calls = []
    info = selfupdate.check_latest(http_get=fake_http({selfupdate.API_URL: data}, calls),
                                   environ={})
    assert calls == [selfupdate.API_URL] and info['newer'] is False
    local = "http://127.0.0.1:8765/latest.json"
    info = selfupdate.check_latest("1.0.0", http_get=fake_http({local: data}),
                                   environ={selfupdate.ENV_URL: local})
    assert info['newer'] is True
    with pytest.raises(selfupdate.SelfUpdateError):
        selfupdate.api_url({selfupdate.ENV_URL: "file:///C:/x.json"})


def test_check_latest_rate_limit():
    err = urllib.error.HTTPError(selfupdate.API_URL, 403, "rate", {}, None)
    with pytest.raises(selfupdate.SelfUpdateError, match="Limite"):
        selfupdate.check_latest(http_get=fake_http({selfupdate.API_URL: err}), environ={})


# --- Délai de 24 h et mode sources ---

def test_should_check_throttle():
    now = 1_000_000.0
    assert selfupdate.should_check(None, now)
    assert selfupdate.should_check("pas un nombre", now)
    assert not selfupdate.should_check(now - 3600, now)
    assert not selfupdate.should_check(now - 24 * 3600 + 1, now)
    assert selfupdate.should_check(now - 24 * 3600, now)
    assert selfupdate.should_check(now + 2 * 86400, now)   # horloge reculée


def test_auto_check_due():
    now = 1_000_000.0
    assert selfupdate.auto_check_due(True, None, now, frozen=True)
    assert not selfupdate.auto_check_due(True, None, now, frozen=False)    # sources
    assert not selfupdate.auto_check_due(False, None, now, frozen=True)    # désactivée
    assert not selfupdate.auto_check_due(True, now - 60, now, frozen=True)  # < 24 h


def test_source_mode_never_checks():
    assert not selfupdate.auto_check_due(True, None)         # pas d'exe gelé dans les tests
    assert selfupdate.target_exe() is None
    with pytest.raises(selfupdate.SelfUpdateError):
        selfupdate.schedule_update("x.exe", "y", popen=lambda *a, **k: pytest.fail("lancé"))


def test_last_check_persisted(tmp_path):
    ini = str(tmp_path / "config.ini")
    assert cfgfile.read_app_update_check(ini) is None
    cfgfile.write_window_geometry(ini, "800x600")
    cfgfile.write_app_update_check(ini, 1234.9)
    assert cfgfile.read_app_update_check(ini) == 1234
    assert cfgfile.read_window_geometry(ini) == "800x600"


# --- Script de remplacement ---

def test_script_uses_only_environment_values():
    script = selfupdate.UPDATE_SCRIPT
    assert "DisableDelayedExpansion" in script
    for var in ('AM_PID', 'AM_NEW', 'AM_TARGET', 'AM_OLD', 'AM_DIR', 'AM_TMP'):
        assert f"%{var}%" in script
    # chaque chemin est entre guillemets
    for var in ('AM_NEW', 'AM_TARGET', 'AM_OLD', 'AM_DIR', 'AM_TMP', 'AM_LOG'):
        assert script.count(f"%{var}%") == script.count(f'"%{var}%"'), var
    # copie .old puis restauration en cas d'échec de la copie
    assert 'move /y "%AM_TARGET%" "%AM_OLD%"' in script
    assert ':rollback' in script and 'move /y "%AM_OLD%" "%AM_TARGET%"' in script
    assert 'start "" /D "%AM_DIR%" "%AM_TARGET%"' in script
    assert script.isascii()


def test_update_env_cleans_pyinstaller_vars(tmp_path):
    meipass = str(tmp_path / "_MEI1234")
    base = {'PATH': r'C:\Windows', '_PYI_APPLICATION_HOME_DIR': meipass,
            '_PYI_ARCHIVE_FILE': r'C:\a.exe', '_MEIPASS2': meipass,
            'TCL_LIBRARY': os.path.join(meipass, 'tcl'), 'AM_DATA': 'x'}
    target = str(tmp_path / "A & B %x%" / "Android Mirror.exe")
    env = selfupdate.update_env(4242, "n.exe", target, "tmpdir", log="l.log",
                                base_env=base, meipass=meipass)
    assert env['PATH'] == r'C:\Windows'
    assert not any(k.startswith(('_PYI', '_MEI')) for k in env)
    assert 'TCL_LIBRARY' not in env and 'AM_DATA' not in env
    assert env['PYINSTALLER_RESET_ENVIRONMENT'] == '1'
    assert env['AM_PID'] == '4242' and env['AM_TARGET'] == target
    assert env['AM_OLD'] == target + '.old'
    assert env['AM_DIR'] == os.path.dirname(target) and env['AM_RELAUNCH'] == '1'
    with pytest.raises(ValueError):
        selfupdate.update_env("12 & calc", "n", target, "t", base_env={})


def test_validate_paths(tmp_path):
    temp = tmp_path / (selfupdate.TEMP_PREFIX + "abc")
    temp.mkdir()
    new = temp / selfupdate.NEW_EXE_NAME
    new.write_bytes(NEW_EXE)
    target = str(tmp_path / "Android Mirror.exe")
    selfupdate.validate_paths(str(new), target, str(temp))
    with pytest.raises(selfupdate.SelfUpdateError):        # dossier non créé par mkdtemp
        selfupdate.validate_paths(str(new), target, str(tmp_path))
    with pytest.raises(selfupdate.SelfUpdateError):        # exe hors du dossier temporaire
        selfupdate.validate_paths(target, target, str(temp))
    with pytest.raises(selfupdate.SelfUpdateError):
        selfupdate.validate_paths(str(new), "relatif.exe", str(temp))


def test_schedule_update_refuses_read_only_folder(tmp_path, monkeypatch):
    temp = tmp_path / (selfupdate.TEMP_PREFIX + "ro")
    temp.mkdir()
    new = temp / selfupdate.NEW_EXE_NAME
    new.write_bytes(NEW_EXE)
    target = tmp_path / "Program Files" / "Android Mirror.exe"
    target.parent.mkdir()
    target.write_bytes(b"MZ old")
    monkeypatch.setattr(selfupdate, 'can_write_dir', lambda folder: False)
    with pytest.raises(selfupdate.NotWritableError, match="écriture"):
        selfupdate.schedule_update(str(new), str(temp), target=str(target), pid=1,
                                   popen=lambda *a, **k: pytest.fail("lancé"))


def test_schedule_update_popen_arguments(tmp_path, monkeypatch):
    temp = tmp_path / (selfupdate.TEMP_PREFIX + "p")
    temp.mkdir()
    new = temp / selfupdate.NEW_EXE_NAME
    new.write_bytes(NEW_EXE)
    target = tmp_path / "Android Mirror.exe"
    target.write_bytes(b"MZ old")
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(target))
    calls = []
    script = selfupdate.schedule_update(str(new), str(temp), popen=lambda *a, **k: calls.append((a, k)))
    (args, kwargs), = calls
    assert args[0] == 'cmd.exe /d /s /c ""%AM_SCRIPT%""'   # aucun chemin dans la ligne
    env = kwargs['env']
    assert env['AM_SCRIPT'] == script and os.path.dirname(script) == str(temp)
    assert env['AM_TARGET'] == str(target) and env['AM_PID'] == str(os.getppid())
    assert kwargs['creationflags'] & subprocess.CREATE_NO_WINDOW
    assert install.wait_pid() == os.getppid()


# --- Exécution réelle du script (Windows) ---

SPECIAL = "Dossier & 100% !bang^ (x) %PATH%"


def _dead_pid():
    proc = subprocess.Popen(['cmd.exe', '/c', 'exit 0'], creationflags=subprocess.CREATE_NO_WINDOW)
    proc.wait()
    return proc.pid


def _run_script(tmp_path, new_bytes=NEW_EXE, make_new=True):
    app_dir = tmp_path / SPECIAL
    app_dir.mkdir()
    target = app_dir / "Android Mirror.exe"
    target.write_bytes(b"MZ ancienne version")
    temp = tmp_path / (selfupdate.TEMP_PREFIX + "a&b %TEMP% !c!")
    temp.mkdir()
    new = temp / selfupdate.NEW_EXE_NAME
    if make_new:
        new.write_bytes(new_bytes)
    log = tmp_path / "logs & co" / "maj.log"
    log.parent.mkdir()
    script = selfupdate.write_update_script(str(temp))
    env = selfupdate.update_env(_dead_pid(), str(new), str(target), str(temp), log=str(log),
                                relaunch=False)
    proc = selfupdate.launch_script(script, env)
    proc.wait(timeout=60)
    for _ in range(50):          # rmdir final juste après la fin de cmd
        if not temp.exists():
            break
        time.sleep(0.1)
    return target, temp, log


@pytest.mark.skipif(sys.platform != 'win32', reason="script cmd Windows")
def test_script_replaces_exe_with_special_paths(tmp_path):
    target, temp, log = _run_script(tmp_path)
    assert target.read_bytes() == NEW_EXE
    assert not os.path.exists(str(target) + '.old')
    assert not temp.exists()                    # dossier temporaire (et script) supprimés
    assert "mise a jour installee" in log.read_text()


@pytest.mark.skipif(sys.platform != 'win32', reason="script cmd Windows")
def test_script_rolls_back_when_copy_fails(tmp_path):
    target, temp, log = _run_script(tmp_path, make_new=False)   # copie impossible
    assert target.read_bytes() == b"MZ ancienne version"
    assert not os.path.exists(str(target) + '.old')
    assert not temp.exists()
    assert "restauree" in log.read_text()


# --- Interface (fenêtre masquée) ---

def _info(tag="v9.9.9", integrity=True):
    assets = [exe_asset(digest="sha256:" + sha(NEW_EXE) if integrity else None)]
    return selfupdate.parse_release(release(tag=tag, assets=assets))


def test_ui_source_mode_no_startup_check(gui, monkeypatch):
    monkeypatch.setattr(type(gui), '_fetch_app_release',
                        lambda self: pytest.fail("vérification depuis les sources"))
    assert gui.check_app_update_silent() is False


def test_ui_startup_check_throttled(gui, monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    from conftest import pump
    calls = []
    monkeypatch.setattr(type(gui), '_fetch_app_release',
                        lambda self: (calls.append(1), _info())[1])
    assert gui.check_app_update_silent() is True
    assert pump(gui.root, lambda: gui.app_update_info is not None, 5)
    assert cfgfile.read_app_update_check(gui.config_file) is not None
    assert gui.check_app_update_silent() is False            # < 24 h
    gui.config['auto_check_app_update'].set(False)
    assert gui.check_app_update_silent(now=time.time() + 2 * 86400) is False
    assert calls == [1]


def test_ui_banner_low_priority(gui, monkeypatch):
    monkeypatch.setattr(type(gui), 'is_scrcpy_installed', lambda self: True)
    gui._adb_ok = True
    gui._on_app_update_checked(_info(), silent=True)
    spec = gui._infobar_spec()
    assert spec[0] == 'info' and spec[1] == "Android Mirror 9.9.9 est disponible."
    assert spec[2] == "Mettre à jour" and callable(spec[4])
    gui._detected_error = 'no devices'                        # une erreur passe devant
    assert gui._infobar_spec()[0] == 'error'
    gui._detected_error = None
    gui.dismiss_app_update()
    assert gui._infobar_spec() is None
    gui._on_app_update_checked(_info(tag="v0.0.1"), silent=False)
    assert gui._infobar_spec() is None
    assert "à jour" in gui.app_update_status.cget('text')


def test_ui_install_refused_while_recording(gui, monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    gui.app_update_info = _info()
    monkeypatch.setattr(type(gui), 'is_recording', lambda self: True)
    shown = []
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, 'showwarning', lambda *a, **k: shown.append(a))
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: pytest.fail("confirmation"))
    gui.install_app_update()
    assert shown and not gui._app_update_busy


def test_ui_install_without_integrity_offers_release_page(gui, monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    gui.app_update_info = _info(integrity=False)
    opened = []
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: True)
    monkeypatch.setattr(selfupdate, 'make_temp_dir', lambda: pytest.fail("téléchargement"))
    import webbrowser
    monkeypatch.setattr(webbrowser, 'open', lambda url: opened.append(url))
    gui.install_app_update()
    assert opened == [gui.app_update_info['html_url']]


def test_ui_manual_check(gui, monkeypatch):
    from conftest import pump
    monkeypatch.setattr(type(gui), '_fetch_app_release', lambda self: _info())
    gui.check_app_update_clicked()
    assert pump(gui.root, lambda: gui.app_update_info is not None, 5)
    assert "9.9.9 est disponible" in gui.app_update_status.cget('text')
    # depuis les sources : pas de bouton « Mettre à jour », seulement la page de la release
    assert not gui.app_update_install_btn.winfo_manager()
    assert gui.app_update_page_btn.winfo_manager()

    def fail(self):
        raise OSError("hors ligne")
    monkeypatch.setattr(type(gui), '_fetch_app_release', fail)
    gui.check_app_update_clicked()
    assert pump(gui.root, lambda: "hors ligne" in gui.app_update_status.cget('text'), 5)
    assert str(gui.app_update_check_btn.cget('state')) == 'normal'


def test_ui_install_refused_while_scrcpy_installing(gui, monkeypatch, tmp_path):
    """Mise a jour de scrcpy en cours (_adb_busy) : la fermeture de l'application couperait
    l'installation des fichiers de scrcpy -> refus, avant et apres le telechargement."""
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    gui.app_update_info = _info()
    gui._adb_busy = True
    shown = []
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, 'showwarning', lambda *a, **k: shown.append(a))
    monkeypatch.setattr(messagebox, 'showerror', lambda *a, **k: shown.append(a))
    monkeypatch.setattr(messagebox, 'askyesno', lambda *a, **k: pytest.fail("confirmation"))
    gui.install_app_update()
    assert len(shown) == 1 and not gui._app_update_busy
    # telechargement termine alors qu'une installation de scrcpy a demarre entre-temps
    temp_dir = tmp_path / (selfupdate.TEMP_PREFIX + "x")
    temp_dir.mkdir()
    monkeypatch.setattr(selfupdate, 'schedule_update', lambda *a, **k: pytest.fail("script"))
    monkeypatch.setattr(type(gui), 'on_closing', lambda self: pytest.fail("fermeture"))
    gui._app_update_ready(str(temp_dir / 'new.exe'), str(temp_dir), str(tmp_path / 'a.exe'), '9.9.9')
    assert len(shown) == 2 and not temp_dir.exists()
    gui._adb_busy = False
