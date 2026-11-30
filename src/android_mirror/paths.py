# -*- coding: utf-8 -*-
"""Emplacements de l'application : dossier de l'app, données, ressources embarquées.

Dossier des données (config.ini, scrcpy\\, logs\\), par ordre de priorité :
1. variable d'environnement ANDROID_MIRROR_DATA (chemin absolu, ou relatif au dossier de
   l'application : ANDROID_MIRROR_DATA=AndroidMirror_data redonne l'ancien comportement
   depuis les sources) ;
2. mode portable : fichier `portable.txt` à côté de l'exe, ou fichier `portable` dans
   `AndroidMirror_data\\` -> données dans `AndroidMirror_data\\` à côté de l'exe ;
3. par défaut : %LOCALAPPDATA%\\AndroidMirror (hors du dossier de l'exe, qui peut être
   synchronisé par OneDrive).

Enregistrements et captures : Vidéos\\Android Mirror et Images\\Android Mirror (dossiers
dans le dossier des données en mode portable / variable d'environnement).
"""

import os
import sys

# Ancien dossier des données (à côté de l'exe) : mode portable et migration
DATA_FOLDER_NAME = "AndroidMirror_data"
# Nom du dossier des données sous %LOCALAPPDATA%
LOCAL_FOLDER_NAME = "AndroidMirror"
# Sous-dossier créé dans Vidéos / Images
MEDIA_FOLDER_NAME = "Android Mirror"
ENV_VAR = "ANDROID_MIRROR_DATA"
PORTABLE_FILE = "portable.txt"          # à côté de l'exe
PORTABLE_MARKER = "portable"            # ou dans AndroidMirror_data\

# GUID des dossiers connus Windows (SHGetKnownFolderPath)
KNOWN_FOLDERS = {
    'videos': '{18989B1D-99B5-455B-841C-AB7C74E4DDFC}',     # FOLDERID_Videos
    'pictures': '{33E28130-4E1E-4676-835A-98395C3BC3BB}',   # FOLDERID_Pictures
    'desktop': '{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}',    # FOLDERID_Desktop
}
_KNOWN_FALLBACK = {'videos': 'Videos', 'pictures': 'Pictures', 'desktop': 'Desktop'}
# Sous-dossier de repli dans le dossier des données
_MEDIA_SUBDIR = {'videos': 'recordings', 'pictures': 'screenshots'}


def is_frozen():
    """True dans l'exe PyInstaller."""
    return bool(getattr(sys, 'frozen', False))


def source_root():
    """Racine du dépôt (dossier "Android Mirror") : src/android_mirror/paths.py -> ../../"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def app_dir():
    """Dossier de l'application : à côté de l'exe (gelé) ou racine du dépôt (sources)."""
    if is_frozen():
        return os.path.dirname(sys.executable)
    return source_root()


def legacy_data_dir():
    """Ancien dossier des données : AndroidMirror_data à côté de l'exe."""
    return os.path.join(app_dir(), DATA_FOLDER_NAME)


def is_portable():
    """Mode portable : portable.txt à côté de l'exe ou AndroidMirror_data\\portable."""
    base = app_dir()
    return (os.path.isfile(os.path.join(base, PORTABLE_FILE))
            or os.path.isfile(os.path.join(base, DATA_FOLDER_NAME, PORTABLE_MARKER)))


def local_appdata():
    """%LOCALAPPDATA% (repli : ~\\AppData\\Local)."""
    return os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'),
                                                          'AppData', 'Local')


def data_mode():
    """'env' (ANDROID_MIRROR_DATA), 'portable' ou 'local' (%LOCALAPPDATA%)."""
    if os.environ.get(ENV_VAR, '').strip():
        return 'env'
    if is_portable():
        return 'portable'
    return 'local'


def data_dir():
    """Dossier des données (config.ini, scrcpy, journaux)."""
    mode = data_mode()
    if mode == 'env':
        return os.path.abspath(os.path.join(app_dir(), os.environ[ENV_VAR].strip()))
    if mode == 'portable':
        return legacy_data_dir()
    return os.path.normpath(os.path.join(local_appdata(), LOCAL_FOLDER_NAME))


def known_folder(kind):
    """Chemin d'un dossier connu ('videos', 'pictures' ou 'desktop') via SHGetKnownFolderPath
    (suit les redirections), repli %USERPROFILE%\\Videos / Pictures. None si introuvable."""
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                            ('Data3', wintypes.WORD), ('Data4', ctypes.c_ubyte * 8)]

            guid = GUID()
            ctypes.oledll.ole32.CLSIDFromString(KNOWN_FOLDERS[kind], ctypes.byref(guid))
            out = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD,
                                                     wintypes.HANDLE,
                                                     ctypes.POINTER(ctypes.c_wchar_p)]
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None,
                                            ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path:
                    return path
        except Exception:
            pass
    profile = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    return os.path.join(profile, _KNOWN_FALLBACK[kind]) if profile else None


def is_onedrive_path(path):
    """True si le chemin est dans un dossier OneDrive (synchronisé dans le cloud)."""
    return 'onedrive' in os.path.normcase(str(path or '')).lower()


def default_media_dir(kind, base_data_dir=None):
    """Dossier par défaut des enregistrements ('videos') ou des captures ('pictures').

    Vidéos\\Android Mirror / Images\\Android Mirror. Exception : la « sauvegarde des
    dossiers » de OneDrive peut rediriger Vidéos et Images dans OneDrive ; les enregistrements
    de l'écran du téléphone (données potentiellement personnelles et volumineuses) seraient
    alors envoyés dans le cloud. Dans ce cas, et en mode portable / ANDROID_MIRROR_DATA, on
    utilise <dossier des données>\\recordings ou \\screenshots (non synchronisé en mode
    par défaut). L'utilisateur peut toujours choisir un autre dossier dans l'interface."""
    base = base_data_dir or data_dir()
    fallback = os.path.join(base, _MEDIA_SUBDIR[kind])
    if data_mode() != 'local':
        return fallback
    folder = known_folder(kind)
    if not folder or is_onedrive_path(folder):
        return fallback
    return os.path.join(folder, MEDIA_FOLDER_NAME)


def resource_path(name):
    """Fichier embarque dans l'exe (PyInstaller --add-data) ou a la racine du depot."""
    base = getattr(sys, '_MEIPASS', None) or source_root()
    return os.path.join(base, name)
