# -*- coding: utf-8 -*-
"""Installation légère (install.py), fichier de version et affichage de la version.

LOCALAPPDATA / APPDATA / Bureau sont redirigés par isolate_data (conftest) : aucun exe ni
raccourci n'est créé dans le vrai profil."""
import re
import importlib.util
import os
import sys

import pytest

from android_mirror import __version__, install, paths

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fake_lnk(lnk, target, app_id=None):
    os.makedirs(os.path.dirname(lnk), exist_ok=True)
    with open(lnk, 'w', encoding='utf-8') as f:
        f.write(f"{target}|{app_id}")


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Simule l'exe PyInstaller lancé depuis un dossier OneDrive."""
    exe = tmp_path / "OneDrive - X" / "Android Mirror.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ v1")
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(exe))
    return str(exe)


def test_target_paths(isolate_data):
    base = str(isolate_data)
    assert install.install_dir() == os.path.join(base, 'LocalAppData', 'Programs',
                                                 'Android Mirror')
    assert install.installed_exe() == os.path.join(install.install_dir(), 'Android Mirror.exe')
    assert install.start_menu_shortcut() == os.path.join(
        base, 'Roaming', 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Android Mirror.lnk')
    assert install.desktop_shortcut() == os.path.join(base, 'profile', 'Desktop',
                                                      'Android Mirror.lnk')


def test_source_mode_cannot_install():
    assert not paths.is_frozen()
    assert install.current_exe() is None
    assert not install.can_install()
    assert install.shortcut_target() is None
    with pytest.raises(OSError):
        install.install()
    with pytest.raises(OSError):
        install.set_shortcut('desktop', True)


def test_install_copies_exe_and_start_menu(frozen):
    assert install.can_install() and not install.is_installed()
    assert not install.is_running_installed()
    calls = []
    target = install.install(create=lambda lnk, t: (calls.append((lnk, t)), _fake_lnk(lnk, t)))
    assert target == install.installed_exe()
    with open(target, 'rb') as f:
        assert f.read() == b"MZ v1"
    assert calls == [(install.start_menu_shortcut(), target)]
    assert install.is_installed() and install.has_shortcut('start_menu')
    assert not os.path.exists(target + '.new')
    # Les raccourcis visent desormais la copie installee ; on n'y tourne pas encore
    assert install.shortcut_target() == target
    assert not install.is_running_installed()
    # Mise a jour de la copie installee (remplacement)
    with open(frozen, 'wb') as f:
        f.write(b"MZ v2")
    install.install(create=_fake_lnk)
    with open(target, 'rb') as f:
        assert f.read() == b"MZ v2"


def test_running_installed_detected(frozen, monkeypatch):
    target = install.install(create=_fake_lnk)
    monkeypatch.setattr(sys, 'executable', target.upper())   # casse ignoree (Windows)
    assert install.is_running_installed()
    with pytest.raises(OSError):
        install.install(create=_fake_lnk)   # pas de copie sur soi-meme


def test_shortcuts_create_remove(frozen):
    assert not install.has_shortcut('desktop')
    install.set_shortcut('desktop', True, backends=(('fake', _fake_lnk),))
    assert install.has_shortcut('desktop')
    with open(install.desktop_shortcut(), encoding='utf-8') as f:
        assert f.read() == f"{frozen}|AndroidMirror.App"
    assert install.set_shortcut('desktop', False) is True
    assert not install.has_shortcut('desktop')
    assert install.set_shortcut('desktop', False) is False


def test_create_shortcut_falls_back(tmp_path):
    def broken(lnk, target, app_id):
        raise OSError("COM indisponible")
    lnk = str(tmp_path / "sub" / "a.lnk")
    used = install.create_shortcut(lnk, "C:\\x.exe",
                                   backends=(('com', broken), ('powershell', _fake_lnk)))
    assert used == 'powershell' and os.path.isfile(lnk)
    with pytest.raises(OSError):
        install.create_shortcut(str(tmp_path / "b.lnk"), "C:\\x.exe",
                                backends=(('com', broken),))


def test_powershell_script_has_no_interpolated_paths():
    script = install.POWERSHELL_SHORTCUT_SCRIPT
    for var in ('$env:AM_LNK', '$env:AM_TARGET', '$env:AM_WORKDIR'):
        assert var in script
    assert ':\\' not in script and 'Android Mirror.exe' not in script


@pytest.mark.skipif(sys.platform != 'win32', reason="COM Windows")
def test_com_shortcut_real_in_tmp(tmp_path):
    """Vrai raccourci (IShellLink) cree dans tmp_path uniquement."""
    lnk = str(tmp_path / "Android Mirror é.lnk")
    install._create_shortcut_com(lnk, sys.executable, install.APP_USER_MODEL_ID)
    assert os.path.getsize(lnk) > 0


def test_uninstall_script_content():
    script = install.UNINSTALL_SCRIPT
    # Valeurs uniquement par variables d'environnement, aucun chemin en dur
    for var in ('%AM_PID%', '%AM_EXE%', '%AM_DIR%', '%AM_DATA%'):
        assert var in script
    assert ':\\' not in script
    assert 'tasklist /FI "PID eq %AM_PID%"' in script
    assert 'del /f /q "%AM_EXE%"' in script
    assert 'if defined AM_DATA rmdir /s /q "%AM_DATA%"' in script
    assert script.index(':wait') < script.index(':delete') < script.index(':cleanup')
    assert 'timeout ' not in script   # echoue sans console


def test_uninstall_env_keeps_data_by_default():
    env = install.uninstall_env(1234, base_env={'AM_DATA': 'C:\\piege', 'PATH': 'x'})
    assert env['AM_PID'] == '1234' and env['PATH'] == 'x'
    assert env['AM_EXE'] == install.installed_exe()
    assert env['AM_DIR'] == install.install_dir()
    assert 'AM_DATA' not in env


def test_uninstall_env_purge_only_default_data_dir(monkeypatch, isolate_data):
    env = install.uninstall_env(1, purge_data=True, base_env={})
    assert env['AM_DATA'] == os.path.join(str(isolate_data), 'LocalAppData', 'AndroidMirror')
    # Dossier defini par ANDROID_MIRROR_DATA : jamais supprime
    monkeypatch.setenv(paths.ENV_VAR, str(isolate_data / "ailleurs"))
    assert install.purgeable_data_dir() is None
    assert 'AM_DATA' not in install.uninstall_env(1, purge_data=True, base_env={})


def test_schedule_uninstall(frozen, tmp_path, monkeypatch):
    install.install(create=_fake_lnk)
    install.set_shortcut('desktop', True, backends=(('fake', _fake_lnk),))
    monkeypatch.setattr(install.tempfile, 'gettempdir', lambda: str(tmp_path))
    calls = []
    script = install.schedule_uninstall(popen=lambda args, **kw: calls.append((args, kw)))
    assert not install.has_shortcut('desktop') and not install.has_shortcut('start_menu')
    assert install.is_installed()   # supprime par le script, apres fermeture
    assert script == str(tmp_path / install.UNINSTALL_SCRIPT_NAME)
    with open(script, encoding='ascii') as f:
        assert f.read() == install.UNINSTALL_SCRIPT
    (args, kw), = calls
    assert args == ['cmd.exe', '/d', '/c', script]
    assert kw['env']['AM_PID'] == str(os.getppid())   # chargeur --onefile
    assert 'AM_DATA' not in kw['env']
    assert kw['cwd'] == str(tmp_path)


def _load_make_version_file():
    spec = importlib.util.spec_from_file_location(
        'make_version_file', os.path.join(ROOT, 'tools', 'make_version_file.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_make_version_file(tmp_path):
    mvf = _load_make_version_file()
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)  # version courante, quelle qu'elle soit
    assert mvf.read_version() == __version__
    assert mvf.version_tuple("1.1.0") == (1, 1, 0, 0)
    assert mvf.version_tuple("2.0.3rc1") == (2, 0, 3, 0)
    out = mvf.write(str(tmp_path / "build" / "version_info.txt"))
    with open(out, encoding='utf-8') as f:
        text = f.read()
    vt = ", ".join(str(n) for n in mvf.version_tuple(__version__))
    for needle in (f"filevers=({vt})", f"prodvers=({vt})",
                   f"StringStruct('FileVersion', '{__version__}')",
                   f"StringStruct('ProductVersion', '{__version__}')",
                   "StringStruct('FileDescription', 'Android Mirror')",
                   "StringStruct('ProductName', 'Android Mirror')",
                   "StringStruct('CompanyName', 'asel-hue')",
                   "StringStruct('OriginalFilename', 'Android Mirror.exe')",
                   "LegalCopyright"):
        assert needle in text, needle
    # Lisible par PyInstaller s'il est installe
    try:
        from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file
    except ImportError:
        return
    info = load_version_info_from_text_file(out)
    major, minor = mvf.version_tuple(__version__)[:2]
    assert info.ffi.fileVersionMS == (major << 16) | minor


def test_version_and_install_card_in_ui(gui):
    assert gui.app_version_label.cget('text') == f"Android Mirror {__version__}"
    # Mode sources : bouton visible mais desactive, explication affichee
    assert str(gui.install_btn.cget('state')) == 'disabled'
    assert 'sources' in gui.install_status_label.cget('text')
    assert not gui.uninstall_btn.winfo_manager()
    assert gui.shortcut_vars['desktop'].get() is False


def test_install_card_running_installed(gui, frozen, monkeypatch):
    target = install.install(create=_fake_lnk)
    monkeypatch.setattr(sys, 'executable', target)
    gui.refresh_install_card()
    assert not gui.install_btn.winfo_manager()       # deja installe et lance depuis la copie
    assert gui.uninstall_btn.winfo_manager() == 'pack'
    assert gui.shortcut_vars['start_menu'].get() is True
    assert str(gui.purge_data_check.cget('state')) == 'normal'
