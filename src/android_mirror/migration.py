# -*- coding: utf-8 -*-
"""Migration de l'ancien dossier AndroidMirror_data (à côté de l'exe) vers le nouveau
dossier des données (%LOCALAPPDATA%\\AndroidMirror). Fonctions sans Tk.

On COPIE (sans rien supprimer) config.ini et scrcpy\\ ; les enregistrements et captures
restent dans l'ancien dossier. Un fichier MIGRATED_TO.txt est écrit dans l'ancien dossier :
la migration n'est faite qu'une fois."""

import configparser
import os
import shutil
from datetime import datetime

MARKER_FILE = "MIGRATED_TO.txt"
# Chemins de config.ini qui pointaient dans l'ancien dossier -> nouveaux défauts
_PATH_KEYS = ('record_path', 'screenshot_path')


def needs_migration(legacy_dir, new_dir):
    """Ancien dossier présent, non encore migré, et nouveau dossier sans config.ini."""
    if not legacy_dir or not os.path.isdir(legacy_dir):
        return False
    if os.path.normcase(os.path.abspath(legacy_dir)) == os.path.normcase(os.path.abspath(new_dir)):
        return False
    if os.path.exists(os.path.join(legacy_dir, MARKER_FILE)):
        return False
    return not os.path.exists(os.path.join(new_dir, 'config.ini'))


def _is_inside(path, folder):
    try:
        path = os.path.normcase(os.path.abspath(path))
        folder = os.path.normcase(os.path.abspath(folder))
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # lecteurs differents
        return False


def rewrite_paths(config_file, legacy_dir, defaults):
    """Dans config.ini, remplace les chemins (record_path, screenshot_path) qui pointaient
    dans l'ancien dossier (ou relatifs) par `defaults[cle]`. Retourne les clés modifiées."""
    config = configparser.ConfigParser(interpolation=None)
    config.read(config_file, encoding='utf-8')
    if not config.has_section('settings'):
        return []
    changed = []
    for key in _PATH_KEYS:
        if key not in defaults or not config.has_option('settings', key):
            continue
        value = config.get('settings', key).strip()
        if value and (not os.path.isabs(value) or _is_inside(value, legacy_dir)):
            config.set('settings', key, defaults[key])
            changed.append(key)
    if changed:
        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)
    return changed


def _copy_scrcpy(src, dest, stop_processes):
    """Copie src -> dest via un dossier temporaire (pas de copie partielle). En cas
    d'échec (adb.exe verrouillé), arrête les processus de src puis réessaie une fois."""
    tmp = dest + '.tmp'
    for attempt in range(2):
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            shutil.copytree(src, tmp)
            if os.path.isdir(dest):
                shutil.copytree(tmp, dest, dirs_exist_ok=True)
                shutil.rmtree(tmp, ignore_errors=True)
            else:
                os.replace(tmp, dest)
            return None
        except OSError as e:
            error = e
            if attempt == 0 and stop_processes:
                try:
                    stop_processes(src)  # ex. `adb kill-server` lance depuis l'ancien dossier
                except Exception:
                    pass
    shutil.rmtree(tmp, ignore_errors=True)
    return error


def migrate_legacy_data(legacy_dir, new_dir, defaults, stop_processes=None):
    """Copie config.ini et scrcpy\\ de legacy_dir vers new_dir si needs_migration().

    `defaults` : {'record_path': ..., 'screenshot_path': ...} (nouveaux dossiers par défaut).
    `stop_processes(folder)` : arrête scrcpy/adb lancés depuis folder (si adb.exe verrouillé).
    Retourne None (rien à faire) ou {'messages': [(texte, niveau)], 'scrcpy_copied': bool}."""
    if not needs_migration(legacy_dir, new_dir):
        return None
    os.makedirs(new_dir, exist_ok=True)
    messages = []
    old_config = os.path.join(legacy_dir, 'config.ini')
    if os.path.isfile(old_config):
        new_config = os.path.join(new_dir, 'config.ini')
        shutil.copy2(old_config, new_config)
        try:
            rewrite_paths(new_config, legacy_dir, defaults)
        except Exception as e:
            messages.append((f"Migration : chemins de config.ini non mis à jour ({e})", 'warning'))

    scrcpy_copied = None   # None : pas de scrcpy dans l'ancien dossier
    old_scrcpy = os.path.join(legacy_dir, 'scrcpy')
    new_scrcpy = os.path.join(new_dir, 'scrcpy')
    if os.path.isdir(old_scrcpy) and not os.path.isfile(os.path.join(new_scrcpy, 'scrcpy.exe')):
        error = _copy_scrcpy(old_scrcpy, new_scrcpy, stop_processes)
        scrcpy_copied = error is None
        if error:
            messages.append((f"Migration : copie de scrcpy impossible ({error}) ; scrcpy reste "
                             f"utilisé depuis {old_scrcpy}", 'warning'))

    note = (f"Données d'Android Mirror déplacées le {datetime.now():%Y-%m-%d %H:%M} vers :\n"
            f"{new_dir}\n\n")
    if scrcpy_copied is False:
        note += ("scrcpy n'a pas pu être copié : il est encore utilisé depuis ce dossier "
                 "(scrcpy\\). Ne supprimez pas ce dossier avant de l'avoir réinstallé.\n")
    else:
        note += ("config.ini et scrcpy\\ ont été copiés. Ce dossier peut être supprimé "
                 "(déplacez d'abord les enregistrements et captures à conserver).\n")
    try:
        with open(os.path.join(legacy_dir, MARKER_FILE), 'w', encoding='utf-8') as f:
            f.write(note)
    except OSError as e:
        messages.append((f"Migration : marqueur {MARKER_FILE} non écrit ({e})", 'warning'))

    if scrcpy_copied is False:
        messages.append((f"Données déplacées vers {new_dir} (scrcpy reste dans l'ancien dossier "
                         f"AndroidMirror_data, à conserver)", 'warning'))
    else:
        messages.append((f"Données déplacées vers {new_dir}, l'ancien dossier "
                         f"AndroidMirror_data peut être supprimé", 'success'))
    return {'messages': messages, 'scrcpy_copied': scrcpy_copied}
