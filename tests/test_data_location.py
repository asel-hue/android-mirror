# -*- coding: utf-8 -*-
"""Emplacement des données (paths.py), migration de l'ancien AndroidMirror_data
(migration.py) et ordre de recherche de scrcpy. Tout se passe dans tmp_path."""
import configparser
import os
import shutil
import sys
from types import SimpleNamespace

import pytest

from android_mirror import migration, paths


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Exe simulé dans tmp_path/app ; LOCALAPPDATA dans tmp_path/LocalAppData."""
    app = tmp_path / "app"
    app.mkdir()
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(app / 'Android Mirror.exe'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'LocalAppData'))
    return app


# --- Résolution du dossier des données ---

@pytest.mark.real_app_dir
def test_data_dir_default_localappdata(frozen, tmp_path):
    assert paths.data_mode() == 'local'
    assert paths.data_dir() == str(tmp_path / 'LocalAppData' / 'AndroidMirror')
    assert paths.legacy_data_dir() == str(frozen / 'AndroidMirror_data')


@pytest.mark.real_app_dir
def test_data_dir_portable_txt(frozen):
    (frozen / 'portable.txt').write_text('')
    assert paths.data_mode() == 'portable'
    assert paths.data_dir() == str(frozen / 'AndroidMirror_data')


@pytest.mark.real_app_dir
def test_data_dir_portable_marker_in_data_folder(frozen):
    (frozen / 'AndroidMirror_data').mkdir()
    (frozen / 'AndroidMirror_data' / 'portable').write_text('')
    assert paths.data_mode() == 'portable'
    assert paths.data_dir() == str(frozen / 'AndroidMirror_data')
    # Enregistrements / captures restent dans le dossier des données
    assert paths.default_media_dir('videos') == str(frozen / 'AndroidMirror_data' / 'recordings')


@pytest.mark.real_app_dir
def test_data_dir_env_var(frozen, tmp_path, monkeypatch):
    (frozen / 'portable.txt').write_text('')   # la variable a priorité
    monkeypatch.setenv('ANDROID_MIRROR_DATA', str(tmp_path / 'custom'))
    assert paths.data_mode() == 'env'
    assert paths.data_dir() == str(tmp_path / 'custom')
    assert paths.default_media_dir('pictures') == str(tmp_path / 'custom' / 'screenshots')
    # Relatif : par rapport au dossier de l'application (ancien comportement des sources)
    monkeypatch.setenv('ANDROID_MIRROR_DATA', 'AndroidMirror_data')
    assert paths.data_dir() == str(frozen / 'AndroidMirror_data')


@pytest.mark.real_app_dir
def test_source_mode_without_env_uses_localappdata(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    if paths.is_portable():
        pytest.skip("dépôt en mode portable")
    assert paths.data_dir() == os.path.join(os.environ['LOCALAPPDATA'], 'AndroidMirror')


# --- Vidéos / Images et OneDrive ---

@pytest.mark.parametrize('path, expected', [
    (r'C:\Users\a\OneDrive - Contoso\Vidéos', True),
    (r'C:\Users\a\onedrive\Pictures', True),
    (r'C:\Users\a\Videos', False),
    ('', False),
])
def test_is_onedrive_path(path, expected):
    assert paths.is_onedrive_path(path) is expected


def test_media_dir_known_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, 'known_folder', lambda kind: {
        'videos': r'C:\Users\a\Videos', 'pictures': r'C:\Users\a\Pictures'}[kind])
    assert paths.default_media_dir('videos', 'D') == os.path.join(r'C:\Users\a\Videos',
                                                                  'Android Mirror')
    assert paths.default_media_dir('pictures', 'D') == os.path.join(r'C:\Users\a\Pictures',
                                                                    'Android Mirror')


def test_media_dir_onedrive_redirected(monkeypatch):
    monkeypatch.setattr(paths, 'known_folder', lambda kind: {
        'videos': r'C:\Users\a\OneDrive - Contoso\Vidéos',
        'pictures': r'C:\Users\a\OneDrive\Images'}[kind])
    assert paths.default_media_dir('videos', r'C:\Local\AM') == os.path.join(r'C:\Local\AM',
                                                                             'recordings')
    assert paths.default_media_dir('pictures', r'C:\Local\AM') == os.path.join(r'C:\Local\AM',
                                                                               'screenshots')


def test_media_dir_known_folder_missing(monkeypatch):
    monkeypatch.setattr(paths, 'known_folder', lambda kind: None)
    assert paths.default_media_dir('videos', 'X') == os.path.join('X', 'recordings')


@pytest.mark.skipif(sys.platform != 'win32', reason="Windows uniquement")
def test_known_folder_real_windows_api(monkeypatch):
    """Vraie API (lecture seule) : renvoie un chemin absolu."""
    monkeypatch.undo()  # retire le faux known_folder de isolate_data
    for kind in ('videos', 'pictures'):
        path = paths.known_folder(kind)
        assert path and os.path.isabs(path)


# --- Migration ---

def make_legacy(folder, record_path=None, screenshot_path=None):
    """Faux ancien AndroidMirror_data : config.ini, scrcpy\\, recordings\\."""
    folder.mkdir(parents=True, exist_ok=True)
    cfg = configparser.ConfigParser(interpolation=None)
    cfg['settings'] = {'bitrate': '16M', 'last_ip': '192.168.1.10',
                       'record_path': record_path if record_path is not None
                       else str(folder / 'recordings')}
    if screenshot_path is not None:
        cfg['settings']['screenshot_path'] = screenshot_path
    cfg['window'] = {'geometry': '900x720'}
    with open(folder / 'config.ini', 'w', encoding='utf-8') as f:
        cfg.write(f)
    (folder / 'scrcpy').mkdir()
    (folder / 'scrcpy' / 'scrcpy.exe').write_bytes(b'MZ scrcpy')
    (folder / 'scrcpy' / 'adb.exe').write_bytes(b'MZ adb')
    (folder / 'recordings').mkdir()
    (folder / 'recordings' / 'video.mp4').write_bytes(b'mp4')
    return folder


def read_cfg(path):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(path, encoding='utf-8')
    return cfg


DEFAULTS = {'record_path': r'C:\Users\a\Videos\Android Mirror',
            'screenshot_path': r'C:\Users\a\Pictures\Android Mirror'}


def test_migration_copies_and_rewrites(tmp_path):
    legacy = make_legacy(tmp_path / 'app' / 'AndroidMirror_data',
                         screenshot_path=str(tmp_path / 'app' / 'AndroidMirror_data' / 'shots'))
    new = tmp_path / 'LocalAppData' / 'AndroidMirror'
    result = migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS)

    assert result['scrcpy_copied'] is True
    assert (new / 'scrcpy' / 'scrcpy.exe').read_bytes() == b'MZ scrcpy'
    assert (new / 'scrcpy' / 'adb.exe').exists()
    assert not (new / 'scrcpy.tmp').exists()
    assert not (new / 'recordings').exists()            # enregistrements non copiés
    assert (legacy / 'recordings' / 'video.mp4').exists()  # ... ni supprimés
    assert (legacy / 'config.ini').exists() and (legacy / 'scrcpy' / 'scrcpy.exe').exists()
    cfg = read_cfg(new / 'config.ini')
    assert cfg.get('settings', 'record_path') == DEFAULTS['record_path']
    assert cfg.get('settings', 'screenshot_path') == DEFAULTS['screenshot_path']
    assert cfg.get('settings', 'last_ip') == '192.168.1.10'
    assert cfg.get('window', 'geometry') == '900x720'
    marker = (legacy / migration.MARKER_FILE).read_text(encoding='utf-8')
    assert str(new) in marker
    text, level = result['messages'][-1]
    assert level == 'success'
    assert text == (f"Données déplacées vers {new}, l'ancien dossier AndroidMirror_data "
                    f"peut être supprimé")


def test_migration_idempotent(tmp_path):
    legacy = make_legacy(tmp_path / 'old')
    new = tmp_path / 'new'
    assert migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS)
    (new / 'config.ini').write_text('[settings]\nbitrate = 4M\n', encoding='utf-8')
    # 2e lancement : rien n'est refait (config.ini présent et marqueur écrit)
    assert migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS) is None
    assert read_cfg(new / 'config.ini').get('settings', 'bitrate') == '4M'
    # Même si config.ini a été supprimé entre-temps, le marqueur empêche une 2e copie
    (new / 'config.ini').unlink()
    assert migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS) is None


def test_migration_keeps_custom_record_path(tmp_path):
    legacy = make_legacy(tmp_path / 'old', record_path=r'D:\Mes vidéos')
    new = tmp_path / 'new'
    migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS)
    assert read_cfg(new / 'config.ini').get('settings', 'record_path') == r'D:\Mes vidéos'


def test_migration_skipped(tmp_path):
    new = tmp_path / 'new'
    assert migration.migrate_legacy_data(str(tmp_path / 'absent'), str(new), DEFAULTS) is None
    assert not new.exists()
    legacy = make_legacy(tmp_path / 'old')
    new.mkdir()
    (new / 'config.ini').write_text('[settings]\n', encoding='utf-8')
    assert migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS) is None
    assert not (legacy / migration.MARKER_FILE).exists()
    # Même dossier (portable) : rien à faire
    assert migration.migrate_legacy_data(str(legacy), str(legacy), DEFAULTS) is None


def test_migration_locked_adb_stops_server_then_retries(tmp_path, monkeypatch):
    legacy = make_legacy(tmp_path / 'old')
    new = tmp_path / 'new'
    real_copytree = shutil.copytree
    calls = {'copy': 0, 'stopped': []}

    def copytree(src, dst, **kw):
        calls['copy'] += 1
        if calls['copy'] == 1:
            raise PermissionError(32, "Le processus ne peut pas accéder au fichier", 'adb.exe')
        return real_copytree(src, dst, **kw)

    monkeypatch.setattr(migration.shutil, 'copytree', copytree)
    result = migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS,
                                           stop_processes=calls['stopped'].append)
    assert calls['stopped'] == [str(legacy / 'scrcpy')]
    assert result['scrcpy_copied'] is True
    assert (new / 'scrcpy' / 'adb.exe').exists()


def test_migration_scrcpy_copy_fails(tmp_path, monkeypatch):
    legacy = make_legacy(tmp_path / 'old')
    new = tmp_path / 'new'

    def copytree(src, dst, **kw):
        os.makedirs(dst, exist_ok=True)  # copie partielle
        raise PermissionError(32, "verrouillé", 'adb.exe')

    monkeypatch.setattr(migration.shutil, 'copytree', copytree)
    stopped = []
    result = migration.migrate_legacy_data(str(legacy), str(new), DEFAULTS,
                                           stop_processes=stopped.append)
    assert stopped == [str(legacy / 'scrcpy')]
    assert result['scrcpy_copied'] is False
    assert not (new / 'scrcpy').exists() and not (new / 'scrcpy.tmp').exists()
    assert (new / 'config.ini').exists()
    assert result['messages'][-1][1] == 'warning'
    assert 'Ne supprimez pas' in (legacy / migration.MARKER_FILE).read_text(encoding='utf-8')


# --- Recherche de scrcpy ---

def test_find_scrcpy_directory_order(tmp_path):
    from android_mirror.app import ScrcpyGUI
    app = tmp_path / 'app'
    legacy = app / 'AndroidMirror_data'
    install = tmp_path / 'data' / 'scrcpy'
    me = SimpleNamespace(app_dir=str(app), legacy_data_dir=str(legacy),
                         scrcpy_install_dir=str(install))
    find = ScrcpyGUI.find_scrcpy_directory

    assert find(me) == str(install)              # rien : dossier d'installation
    (legacy / 'scrcpy').mkdir(parents=True)
    (legacy / 'scrcpy' / 'scrcpy.exe').write_bytes(b'')
    assert find(me) == str(legacy / 'scrcpy')    # 3. ancien AndroidMirror_data\scrcpy
    (app / 'scrcpy.exe').write_bytes(b'')
    assert find(me) == str(app)                  # 2. dossier de l'exe
    install.mkdir(parents=True)
    (install / 'scrcpy.exe').write_bytes(b'')
    assert find(me) == str(install)              # 1. nouveau dossier des données


def test_gui_migrates_legacy_folder(tmp_path, monkeypatch):
    """Instanciation réelle avec un ancien AndroidMirror_data à côté de l'« exe »."""
    tk = pytest.importorskip('tkinter')
    from conftest import _create_root
    from android_mirror.app import ScrcpyGUI as G
    app_dir = tmp_path / 'app'
    legacy = make_legacy(app_dir / 'AndroidMirror_data')
    monkeypatch.setattr(paths, 'app_dir', lambda: str(app_dir))
    for name in ('check_update_silent', '_auto_refresh_tick', '_schedule_autosave',
                 'save_window_geometry', 'detect_scrcpy_options'):
        monkeypatch.setattr(G, name, lambda self: None)
    monkeypatch.setattr(G, 'refresh_devices', lambda self, event=None: None)
    root = _create_root(tk)
    root.withdraw()
    try:
        gui = G(root)
        data = os.path.join(os.environ['LOCALAPPDATA'], 'AndroidMirror')
        assert gui.data_dir == data
        assert gui.scrcpy_dir == os.path.join(data, 'scrcpy')
        assert gui.config['bitrate'].get() == '16M'
        assert gui.config['record_path'].get() == gui.recordings_dir
        assert (legacy / migration.MARKER_FILE).exists()
        log = gui.status_text.get('1.0', 'end')
        assert "l'ancien dossier AndroidMirror_data peut être supprimé" in log
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
