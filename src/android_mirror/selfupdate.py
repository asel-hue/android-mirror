# -*- coding: utf-8 -*-
"""Mise à jour de l'application elle-même depuis les Releases GitHub (sans Tk).

- vérification : dernière release de asel-hue/android-mirror, tag « vX.Y.Z » comparé à
  __version__ ; asset = premier .exe (noms préférés : Android-Mirror.exe, Android.Mirror.exe,
  Android Mirror.exe) ;
- intégrité obligatoire : champ « digest » de l'asset (« sha256:… », fourni par l'API
  GitHub), sinon SHA256SUMS.txt de la release ; sans l'un ni l'autre, pas d'installation
  automatique (l'interface propose d'ouvrir la page de la release) ;
- installation : l'exe en cours est verrouillé, donc un script .cmd (dans le dossier
  temporaire du téléchargement) attend la fin de l'application, remplace l'exe en gardant
  une copie .old pour revenir en arrière si la copie échoue, relance l'exe puis supprime le
  dossier temporaire. Toutes les valeurs (chemins, PID) passent par des variables
  d'environnement : aucune interpolation de chemin dans le script.

Option de test : la variable d'environnement ANDROID_MIRROR_UPDATE_URL remplace l'URL de
l'API (ex. http://127.0.0.1:8000/latest.json) ; les URL http:// ne sont acceptées qu'avec
elle.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error

from . import __version__, install, paths, updater

REPO = "asel-hue/android-mirror"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases"
ENV_URL = "ANDROID_MIRROR_UPDATE_URL"
CHECK_INTERVAL = 24 * 3600            # vérification automatique : au plus une fois par 24 h
PREFERRED_EXE_NAMES = ("android-mirror.exe", "android.mirror.exe", "android mirror.exe")
SUMS_NAME = "sha256sums.txt"
TEMP_PREFIX = "androidmirror_selfupdate_"
SCRIPT_NAME = "AndroidMirror_mise_a_jour.cmd"
NEW_EXE_NAME = "AndroidMirror_nouveau.exe"

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


class SelfUpdateError(Exception):
    """Erreur affichable telle quelle."""


class NoIntegrityError(SelfUpdateError):
    """Ni digest ni SHA256SUMS.txt utilisable : pas d'installation automatique."""


class NotWritableError(SelfUpdateError):
    """Le dossier de l'exe n'est pas inscriptible."""


# --- Vérification ---

def api_url(environ=None):
    """URL de l'API (ANDROID_MIRROR_UPDATE_URL si définie, en http(s))."""
    env = os.environ if environ is None else environ
    override = (env.get(ENV_URL) or '').strip()
    if override:
        if not re.match(r'https?://', override, re.I):
            raise SelfUpdateError(f"{ENV_URL} doit être une URL http(s)://")
        return override
    return API_URL


def _allow_http(environ=None):
    env = os.environ if environ is None else environ
    return bool((env.get(ENV_URL) or '').strip())


def select_exe_asset(assets):
    """Asset .exe de la release : un nom préféré, sinon le premier .exe. None si aucun."""
    exes = [a for a in assets or [] if str(a.get('name', '')).lower().endswith('.exe')
            and a.get('browser_download_url')]
    for wanted in PREFERRED_EXE_NAMES:
        for asset in exes:
            if asset['name'].lower() == wanted:
                return asset
    return exes[0] if exes else None


def select_sums_asset(assets):
    for asset in assets or []:
        if str(asset.get('name', '')).lower() == SUMS_NAME and asset.get('browser_download_url'):
            return asset
    return None


def parse_digest(value):
    """« sha256:<64 hex> » -> hex en minuscules ; None si absent ou autre algorithme."""
    m = re.fullmatch(r'sha256:([0-9a-fA-F]{64})', (value or '').strip())
    return m.group(1).lower() if m else None


def parse_release(data, current=__version__):
    """Réponse JSON de l'API -> dict décrivant la release (voir check_latest)."""
    tag = str(data.get('tag_name') or '')
    if not re.match(r'v?\d+(\.\d+)*$', tag):
        raise SelfUpdateError(f"Tag de release inattendu : {tag or '(vide)'}")
    version = tag.lstrip('v')
    assets = data.get('assets') or []
    exe = select_exe_asset(assets)
    sums = select_sums_asset(assets)
    digest = parse_digest(exe.get('digest')) if exe else None
    integrity = None
    if exe:
        integrity = 'digest' if digest else ('sums' if sums else None)
    return {
        'version': version,
        'tag': tag,
        'name': data.get('name') or tag,
        'body': (data.get('body') or '')[:500],
        'html_url': data.get('html_url') or RELEASES_URL,
        'asset_name': exe['name'] if exe else None,
        'asset_url': exe['browser_download_url'] if exe else None,
        'asset_size': int(exe.get('size') or 0) if exe else 0,
        'digest': digest,
        'sums_url': sums['browser_download_url'] if sums else None,
        'integrity': integrity,
        'newer': updater.compare_versions(version, current) > 0,
    }


def check_latest(current=__version__, http_get=updater.http_get, environ=None):
    """Interroge l'API GitHub. Retourne parse_release(...) ; lève une exception sinon."""
    try:
        with http_get(api_url(environ), timeout=10) as response:
            data = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise SelfUpdateError("Limite de requêtes GitHub atteinte, réessayez dans une heure.")
        if e.code == 404:
            raise SelfUpdateError("Aucune release publiée pour Android Mirror.")
        raise
    if not isinstance(data, dict):
        raise SelfUpdateError("Réponse inattendue de GitHub.")
    return parse_release(data, current)


def should_check(last, now=None, interval=CHECK_INTERVAL):
    """True si la dernière vérification (horodatage epoch, ou None) date d'au moins
    `interval` secondes. Horodatage invalide ou dans le futur (horloge reculée) -> True."""
    now = time.time() if now is None else now
    try:
        last = float(last)
    except (TypeError, ValueError):
        return True
    if last != last or last > now + 3600:   # NaN, ou horloge reculée
        return True
    return now - last >= interval


def auto_check_due(enabled, last, now=None, frozen=None):
    """Vérification automatique au démarrage : exe uniquement (jamais depuis les sources),
    option activée, et pas déjà faite dans les 24 h."""
    frozen = paths.is_frozen() if frozen is None else frozen
    return bool(frozen and enabled and should_check(last, now))


# --- Téléchargement et vérification ---

def _check_url(url, environ=None):
    if not url or not re.match(r'https://', url, re.I) and not (
            _allow_http(environ) and re.match(r'http://', url, re.I)):
        raise SelfUpdateError(f"URL de téléchargement refusée : {url}")


def expected_hash(info, http_get=updater.http_get, environ=None):
    """SHA-256 attendu (digest de l'API, sinon ligne de SHA256SUMS.txt). Lève
    NoIntegrityError si aucune source d'intégrité n'est disponible."""
    if info.get('digest'):
        return info['digest']
    if info.get('sums_url'):
        _check_url(info['sums_url'], environ)
        with http_get(info['sums_url'], timeout=30) as resp:
            sums = resp.read(1024 * 1024).decode('utf-8', 'replace')
        expected = updater.expected_sha256(sums, info.get('asset_name') or '')
        if expected and re.fullmatch(r'[0-9a-f]{64}', expected):
            return expected
    raise NoIntegrityError("Aucune somme de contrôle SHA-256 n’est publiée pour cet exe : "
                           "installation automatique refusée.")


def download_and_verify(info, temp_dir, progress, http_get=updater.http_get, environ=None):
    """Télécharge l'exe de la release dans temp_dir et vérifie son SHA-256 (et sa taille).
    Retourne le chemin du nouvel exe. Le fichier est supprimé s'il est invalide."""
    if not info.get('asset_url'):
        raise SelfUpdateError("Aucun exe dans cette release.")
    if not info.get('integrity'):
        raise NoIntegrityError("Aucune somme de contrôle SHA-256 n’est publiée pour cet exe : "
                               "installation automatique refusée.")
    _check_url(info['asset_url'], environ)
    progress("Vérification de la somme de contrôle publiée…")
    expected = expected_hash(info, http_get, environ)
    dest = os.path.join(temp_dir, NEW_EXE_NAME)
    progress(f"Téléchargement d’Android Mirror {info['version']}…")
    try:
        digest = updater.download_file(info['asset_url'], dest, progress, http_get=http_get)
        progress("Vérification de l’intégrité (SHA-256)…")
        if digest != expected:
            raise SelfUpdateError("Le fichier téléchargé est corrompu (SHA-256 invalide). "
                                  "Mise à jour annulée.")
        size = os.path.getsize(dest)
        if info.get('asset_size') and size != info['asset_size']:
            raise SelfUpdateError("Taille du fichier téléchargé inattendue. Mise à jour annulée.")
        with open(dest, 'rb') as f:
            if f.read(2) != b'MZ':
                raise SelfUpdateError("Le fichier téléchargé n’est pas un exécutable Windows.")
    except Exception:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise
    return dest


# --- Remplacement de l'exe ---

def target_exe():
    """Exe à remplacer : celui qui est lancé (sys.executable du chargeur onefile), ou None
    depuis les sources."""
    return install.current_exe()


def can_write_dir(folder):
    """True si l'on peut créer (et supprimer) un fichier dans `folder`."""
    try:
        fd, probe = tempfile.mkstemp(prefix='.am_write_test_', dir=folder)
        os.close(fd)
        os.remove(probe)
        return True
    except OSError:
        return False


def check_target_writable(target):
    """Lève NotWritableError si l'exe ne peut pas être remplacé (dossier protégé,
    fichier en lecture seule)."""
    folder = os.path.dirname(target)
    if not can_write_dir(folder) or (os.path.exists(target) and not os.access(target, os.W_OK)):
        raise NotWritableError(
            f"Impossible de remplacer l’exe : le dossier n’est pas accessible en écriture.\n"
            f"{folder}\n\nTéléchargez la nouvelle version depuis la page des releases, ou "
            "installez Android Mirror dans votre profil (onglet Diagnostic › Installation).")


# Script constant : toutes les valeurs viennent de l'environnement (AM_PID, AM_NEW,
# AM_TARGET, AM_OLD, AM_DIR, AM_TMP, AM_LOG facultatif, AM_RELAUNCH). Les chemins ne sont
# utilisés qu'entre guillemets et sans expansion retardée : &, %, !, ^, ( ) sans effet.
# `timeout` échoue sans console : ping. Ne pas indenter (les lignes sont des étiquettes).
UPDATE_SCRIPT = r"""@echo off
setlocal DisableDelayedExpansion
rem Android Mirror : remplacement de l'exe apres fermeture de l'application
cd /d "%SystemRoot%"
if not defined AM_TARGET goto end
if not defined AM_NEW goto end
if not defined AM_OLD goto end
if not defined AM_TMP goto end
set /a AM_TRIES=0
:wait
tasklist /FI "PID eq %AM_PID%" /NH /FO CSV 2>nul | findstr /L /C:",\"%AM_PID%\"," >nul
if errorlevel 1 goto backup
set /a AM_TRIES+=1
if %AM_TRIES% GEQ 300 goto timeout
ping -n 2 127.0.0.1 >nul
goto wait
:backup
set /a AM_TRIES=0
:backup_retry
if exist "%AM_OLD%" del /f /q "%AM_OLD%" >nul 2>&1
if not exist "%AM_TARGET%" goto copy
move /y "%AM_TARGET%" "%AM_OLD%" >nul 2>&1
if not exist "%AM_TARGET%" goto copy
set /a AM_TRIES+=1
if %AM_TRIES% GEQ 30 goto locked
ping -n 2 127.0.0.1 >nul
goto backup_retry
:copy
copy /y /b "%AM_NEW%" "%AM_TARGET%" >nul 2>&1
if errorlevel 1 goto rollback
if not exist "%AM_TARGET%" goto rollback
del /f /q "%AM_OLD%" >nul 2>&1
call :log "mise a jour installee"
goto launch
:rollback
call :log "echec de la copie : ancienne version restauree"
del /f /q "%AM_TARGET%" >nul 2>&1
move /y "%AM_OLD%" "%AM_TARGET%" >nul 2>&1
goto launch
:locked
call :log "exe verrouille : mise a jour annulee"
goto launch
:timeout
call :log "l'application ne s'est pas fermee : mise a jour annulee"
goto cleanup
:launch
if "%AM_RELAUNCH%"=="1" start "" /D "%AM_DIR%" "%AM_TARGET%"
:cleanup
(goto) 2>nul & rmdir /s /q "%AM_TMP%"
:log
if defined AM_LOG >>"%AM_LOG%" echo %DATE% %TIME% %~1
exit /b 0
:end
exit /b 1
"""


def write_update_script(temp_dir):
    path = os.path.join(temp_dir, SCRIPT_NAME)
    with open(path, 'w', encoding='ascii', newline='\r\n') as f:
        f.write(UPDATE_SCRIPT)
    return path


def _clean_env(base_env, meipass=None):
    """Environnement sans les variables du chargeur PyInstaller (sinon le nouvel exe,
    au même chemin, croirait être l'enfant de l'ancien et chercherait son dossier
    d'extraction, supprimé) ni celles qui pointent dans ce dossier (TCL_LIBRARY...)."""
    meipass = os.path.normcase(meipass) if meipass else None
    env = {}
    for key, value in base_env.items():
        upper = key.upper()
        if upper.startswith('_PYI_') or upper.startswith('_MEIPASS'):
            continue
        if meipass and os.path.normcase(str(value)).startswith(meipass):
            continue
        if upper.startswith('AM_'):
            continue
        env[key] = value
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    return env


def update_env(pid, new_exe, target, temp_dir, log=None, relaunch=True, base_env=None,
               meipass=None):
    """Variables d'environnement du script de mise à jour."""
    env = _clean_env(os.environ if base_env is None else base_env,
                     getattr(sys, '_MEIPASS', None) if meipass is None else meipass)
    env.update(AM_PID=str(int(pid)), AM_NEW=new_exe, AM_TARGET=target,
               AM_OLD=target + '.old', AM_DIR=os.path.dirname(target), AM_TMP=temp_dir,
               AM_RELAUNCH='1' if relaunch else '0')
    if log:
        env['AM_LOG'] = log
    return env


def _inside(path, folder):
    path = os.path.normcase(os.path.abspath(path))
    folder = os.path.normcase(os.path.abspath(folder)).rstrip(os.sep) + os.sep
    return path.startswith(folder)


def validate_paths(new_exe, target, temp_dir):
    """Garde-fous avant de lancer le script (qui supprime temp_dir avec rmdir /s)."""
    if not os.path.basename(os.path.normpath(temp_dir)).startswith(TEMP_PREFIX):
        raise SelfUpdateError("Dossier temporaire inattendu.")
    if not _inside(new_exe, temp_dir) or not os.path.isfile(new_exe):
        raise SelfUpdateError("Nouvel exe introuvable.")
    if not os.path.isabs(target) or not target.lower().endswith('.exe'):
        raise SelfUpdateError(f"Exe cible invalide : {target}")
    if _inside(target, temp_dir):
        raise SelfUpdateError("Exe cible invalide.")
    for value in (new_exe, target, temp_dir):
        if '"' in value or '\n' in value or '\r' in value:
            raise SelfUpdateError(f"Chemin invalide : {value!r}")


def launch_script(script, env, popen=subprocess.Popen):
    """Lance le script sans fenêtre. Le chemin du script passe aussi par l'environnement
    (AM_SCRIPT) : `cmd /s /c ""%AM_SCRIPT%""` reste sûr avec &, %, ! dans le chemin."""
    env = dict(env, AM_SCRIPT=script)
    return popen('cmd.exe /d /s /c ""%AM_SCRIPT%""', env=env,
                 cwd=os.environ.get('SystemRoot') or None, close_fds=True,
                 creationflags=_NO_WINDOW | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))


def schedule_update(new_exe, temp_dir, target=None, pid=None, log=None, relaunch=True,
                    popen=subprocess.Popen):
    """Écrit et lance le script qui remplacera `target` par `new_exe` après la fin du
    processus `pid` (par défaut : chargeur onefile). L'appelant doit ensuite quitter."""
    target = target or target_exe()
    if not target:
        raise SelfUpdateError("La mise à jour automatique n’est possible que depuis l’exe.")
    validate_paths(new_exe, target, temp_dir)
    check_target_writable(target)
    script = write_update_script(temp_dir)
    env = update_env(install.wait_pid() if pid is None else pid, new_exe, target, temp_dir,
                     log=log, relaunch=relaunch)
    launch_script(script, env, popen=popen)
    return script


def make_temp_dir():
    return tempfile.mkdtemp(prefix=TEMP_PREFIX)
