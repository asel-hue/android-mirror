# -*- coding: utf-8 -*-
"""Installation légère de l'exe sur le PC (sans Tk, sans installateur externe).

- installation : copie de l'exe dans %LOCALAPPDATA%\\Programs\\Android Mirror (hors OneDrive)
  et raccourci dans le menu Démarrer ;
- raccourcis Bureau / menu Démarrer (création / suppression) ;
- désinstallation : suppression des raccourcis, puis de l'exe installé par un petit script
  .cmd lancé dans %TEMP% qui attend la fin de l'application. Les données
  (%LOCALAPPDATA%\\AndroidMirror) ne sont supprimées que sur demande explicite.

Les chemins sont toujours passés aux processus externes par variables d'environnement
(aucune interpolation de chemin dans un script).
"""

import os
import shutil
import subprocess
import sys
import tempfile

from . import paths

APP_NAME = "Android Mirror"
EXE_NAME = APP_NAME + ".exe"
SHORTCUT_NAME = APP_NAME + ".lnk"
APP_USER_MODEL_ID = "AndroidMirror.App"   # identique à main.py (regroupement barre des tâches)
UNINSTALL_SCRIPT_NAME = "AndroidMirror_desinstaller.cmd"

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


# --- Chemins ---

def roaming_appdata():
    """%APPDATA% (repli : ~\\AppData\\Roaming)."""
    return os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'),
                                                     'AppData', 'Roaming')


def install_dir():
    """%LOCALAPPDATA%\\Programs\\Android Mirror"""
    return os.path.join(paths.local_appdata(), 'Programs', APP_NAME)


def installed_exe():
    return os.path.join(install_dir(), EXE_NAME)


def start_menu_shortcut():
    """%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Android Mirror.lnk"""
    return os.path.join(roaming_appdata(), 'Microsoft', 'Windows', 'Start Menu', 'Programs',
                        SHORTCUT_NAME)


def desktop_shortcut():
    """Bureau\\Android Mirror.lnk (None si le Bureau est introuvable)."""
    desktop = paths.known_folder('desktop')
    return os.path.join(desktop, SHORTCUT_NAME) if desktop else None


def shortcut_path(kind):
    """kind : 'desktop' ou 'start_menu'."""
    return desktop_shortcut() if kind == 'desktop' else start_menu_shortcut()


def _same_path(a, b):
    return bool(a and b) and (os.path.normcase(os.path.abspath(a))
                              == os.path.normcase(os.path.abspath(b)))


def current_exe():
    """Exe en cours d'exécution (mode gelé PyInstaller uniquement), sinon None."""
    return sys.executable if paths.is_frozen() else None


def can_install():
    """L'installation copie l'exe courant : impossible depuis les sources."""
    return current_exe() is not None


def is_installed():
    return os.path.isfile(installed_exe())


def is_running_installed(exe=None):
    """True si l'exe courant est la copie installée."""
    exe = exe if exe is not None else current_exe()
    return _same_path(exe, installed_exe())


def shortcut_target():
    """Cible des raccourcis : la copie installée si elle existe, sinon l'exe courant."""
    if is_installed():
        return installed_exe()
    return current_exe()


def has_shortcut(kind):
    path = shortcut_path(kind)
    return bool(path) and os.path.isfile(path)


# --- Raccourcis ---

def _create_shortcut_com(lnk, target, app_id):
    """Raccourci via IShellLinkW (ctypes) + AppUserModelID via IPropertyStore."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                    ('Data3', wintypes.WORD), ('Data4', ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [('fmtid', GUID), ('pid', wintypes.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [('vt', ctypes.c_ushort), ('r1', ctypes.c_ushort), ('r2', ctypes.c_ushort),
                    ('r3', ctypes.c_ushort), ('pwszVal', ctypes.c_wchar_p),
                    ('pad', ctypes.c_void_p)]

    ole32 = ctypes.oledll.ole32

    def guid(text):
        g = GUID()
        ole32.CLSIDFromString(text, ctypes.byref(g))
        return g

    def method(obj, index, *argtypes):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
        fn = proto(vtbl[index])
        return lambda *args: fn(obj, *args)

    def release(obj):
        if obj:
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
                ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(obj)

    hr = ctypes.windll.ole32.CoInitializeEx(None, 2)   # COINIT_APARTMENTTHREADED
    link = store = persist = None
    try:
        link = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(guid('{00021401-0000-0000-C000-000000000046}')),
                               None, 1,   # CLSCTX_INPROC_SERVER
                               ctypes.byref(guid('{000214F9-0000-0000-C000-000000000046}')),
                               ctypes.byref(link))
        link = link.value
        # IShellLinkW : 20 SetPath, 9 SetWorkingDirectory, 17 SetIconLocation, 7 SetDescription
        method(link, 20, ctypes.c_wchar_p)(target)
        method(link, 9, ctypes.c_wchar_p)(os.path.dirname(target))
        method(link, 17, ctypes.c_wchar_p, ctypes.c_int)(target, 0)
        method(link, 7, ctypes.c_wchar_p)(APP_NAME)
        if app_id:
            store = ctypes.c_void_p()
            method(link, 0, ctypes.c_void_p, ctypes.c_void_p)(
                ctypes.byref(guid('{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}')), ctypes.byref(store))
            store = store.value
            key = PROPERTYKEY(guid('{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}'), 5)
            value = PROPVARIANT(vt=31, pwszVal=app_id)   # VT_LPWSTR
            method(store, 6, ctypes.c_void_p, ctypes.c_void_p)(ctypes.byref(key),
                                                              ctypes.byref(value))
            method(store, 7)()   # Commit
        persist = ctypes.c_void_p()
        method(link, 0, ctypes.c_void_p, ctypes.c_void_p)(
            ctypes.byref(guid('{0000010B-0000-0000-C000-000000000046}')), ctypes.byref(persist))
        persist = persist.value
        method(persist, 6, ctypes.c_wchar_p, wintypes.BOOL)(lnk, True)   # IPersistFile::Save
    finally:
        for obj in (persist, store, link):
            release(obj)
        if hr in (0, 1):   # S_OK / S_FALSE : à équilibrer
            ctypes.windll.ole32.CoUninitialize()


# Repli sans AppUserModelID : les chemins arrivent par variables d'environnement
POWERSHELL_SHORTCUT_SCRIPT = (
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:AM_LNK); "
    "$s.TargetPath = $env:AM_TARGET; "
    "$s.WorkingDirectory = $env:AM_WORKDIR; "
    "$s.IconLocation = $env:AM_TARGET + ',0'; "
    "$s.Description = 'Android Mirror'; "
    "$s.Save()"
)


def _create_shortcut_powershell(lnk, target, app_id=None):
    env = dict(os.environ, AM_LNK=lnk, AM_TARGET=target, AM_WORKDIR=os.path.dirname(target))
    result = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
                             'Bypass', '-Command', POWERSHELL_SHORTCUT_SCRIPT],
                            env=env, capture_output=True, text=True, timeout=30,
                            creationflags=_NO_WINDOW)
    if result.returncode != 0 or not os.path.isfile(lnk):
        raise OSError((result.stderr or result.stdout or "PowerShell a échoué").strip())


def create_shortcut(lnk, target, app_id=APP_USER_MODEL_ID, backends=None):
    """Crée (ou remplace) le raccourci `lnk` vers `target`, avec l'icône de l'exe et
    l'AppUserModelID (COM) ; repli PowerShell WScript.Shell sans AppUserModelID.
    Retourne le nom de la méthode utilisée ('com' ou 'powershell')."""
    os.makedirs(os.path.dirname(lnk), exist_ok=True)
    backends = backends or (('com', _create_shortcut_com),
                            ('powershell', _create_shortcut_powershell))
    error = None
    for name, backend in backends:
        try:
            backend(lnk, target, app_id)
            if os.path.isfile(lnk):
                return name
        except Exception as e:
            error = e
    raise OSError(f"Impossible de créer le raccourci {lnk} : {error}")


def remove_shortcut(lnk):
    """Supprime le raccourci s'il existe. Retourne True s'il a été supprimé."""
    if lnk and os.path.isfile(lnk):
        os.remove(lnk)
        return True
    return False


def set_shortcut(kind, enabled, target=None, **kw):
    """Crée ou supprime le raccourci 'desktop' / 'start_menu'."""
    lnk = shortcut_path(kind)
    if not lnk:
        raise OSError("Dossier du raccourci introuvable")
    if not enabled:
        return remove_shortcut(lnk)
    target = target or shortcut_target()
    if not target:
        raise OSError("Raccourci disponible uniquement depuis l'exe (pas depuis les sources)")
    create_shortcut(lnk, target, **kw)
    return True


# --- Installation ---

def install(src_exe=None, start_menu=True, create=create_shortcut):
    """Copie l'exe courant vers installed_exe() (copie temporaire puis remplacement) et crée
    le raccourci du menu Démarrer. Retourne le chemin de l'exe installé."""
    src = src_exe or current_exe()
    if not src:
        raise OSError("L'installation n'est possible que depuis l'exe (pas depuis les sources).")
    target = installed_exe()
    if _same_path(src, target):
        raise OSError("L'application est déjà lancée depuis le dossier d'installation.")
    os.makedirs(install_dir(), exist_ok=True)
    tmp = target + '.new'
    shutil.copy2(src, tmp)
    try:
        os.replace(tmp, target)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise OSError("Impossible de remplacer la copie installée : fermez l'autre fenêtre "
                      "Android Mirror puis réessayez.")
    if start_menu:
        create(start_menu_shortcut(), target)
    # Raccourci Bureau existant : le faire pointer vers la copie installée
    desktop = desktop_shortcut()
    if desktop and os.path.isfile(desktop):
        try:
            create(desktop, target)
        except OSError:
            pass
    return target


def launch(exe):
    """Lance l'exe (détaché, dossier de travail = son dossier)."""
    return subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True,
                            creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))


# --- Désinstallation ---

# Script constant : toutes les valeurs viennent de variables d'environnement
# (AM_PID, AM_EXE, AM_DIR, AM_DATA). `timeout` échoue sans console : ping.
UNINSTALL_SCRIPT = r"""@echo off
setlocal
rem Android Mirror : suppression de la copie installee apres fermeture de l'application
set /a AM_TRIES=0
:wait
tasklist /FI "PID eq %AM_PID%" /NH /FO CSV 2>nul | findstr /L /C:",\"%AM_PID%\"," >nul
if errorlevel 1 goto delete
set /a AM_TRIES+=1
if %AM_TRIES% GEQ 300 goto delete
ping -n 2 127.0.0.1 >nul
goto wait
:delete
set /a AM_TRIES=0
:delete_retry
if exist "%AM_EXE%" del /f /q "%AM_EXE%" >nul 2>&1
if not exist "%AM_EXE%" goto cleanup
set /a AM_TRIES+=1
if %AM_TRIES% GEQ 60 goto cleanup
ping -n 2 127.0.0.1 >nul
goto delete_retry
:cleanup
rmdir "%AM_DIR%" >nul 2>&1
if defined AM_DATA rmdir /s /q "%AM_DATA%" >nul 2>&1
(goto) 2>nul & del /f /q "%~f0"
"""


def purgeable_data_dir():
    """Dossier des données supprimable avec « supprimer aussi mes réglages » : uniquement le
    dossier par défaut %LOCALAPPDATA%\\AndroidMirror (jamais un dossier portable ou défini par
    ANDROID_MIRROR_DATA). None sinon."""
    if paths.data_mode() != 'local':
        return None
    data = paths.data_dir()
    expected = os.path.join(paths.local_appdata(), paths.LOCAL_FOLDER_NAME)
    return data if _same_path(data, expected) else None


def wait_pid():
    """PID du processus dont la fin libère l'exe : en mode gelé --onefile, le chargeur
    PyInstaller (processus parent) garde l'exe ouvert jusqu'à la fin de l'application."""
    return os.getppid() if paths.is_frozen() else os.getpid()


def uninstall_env(pid, purge_data=False, base_env=None):
    """Variables d'environnement du script de désinstallation."""
    env = dict(os.environ if base_env is None else base_env)
    env.pop('AM_DATA', None)
    env.update(AM_PID=str(int(pid)), AM_EXE=installed_exe(),
               AM_DIR=install_dir())
    if purge_data:
        data = purgeable_data_dir()
        if data:
            env['AM_DATA'] = data
    return env


def write_uninstall_script(folder=None):
    """Écrit le script dans %TEMP% et retourne son chemin."""
    folder = folder or tempfile.gettempdir()
    path = os.path.join(folder, UNINSTALL_SCRIPT_NAME)
    with open(path, 'w', encoding='ascii', newline='\r\n') as f:
        f.write(UNINSTALL_SCRIPT)
    return path


def schedule_uninstall(purge_data=False, popen=subprocess.Popen):
    """Supprime les raccourcis puis lance le script qui supprimera l'exe installé (et, sur
    demande, les données) une fois l'application fermée. L'appelant doit ensuite quitter."""
    for kind in ('start_menu', 'desktop'):
        try:
            remove_shortcut(shortcut_path(kind))
        except OSError:
            pass
    script = write_uninstall_script()
    env = uninstall_env(wait_pid(), purge_data)
    popen(['cmd.exe', '/d', '/c', script], env=env, cwd=os.path.dirname(script),
          close_fds=True, creationflags=_NO_WINDOW | getattr(subprocess,
                                                              'CREATE_NEW_PROCESS_GROUP', 0))
    return script
