# -*- coding: utf-8 -*-
"""Partage de la connexion internet du PC vers le téléphone par USB (reverse tethering)
avec gnirehtet de Genymobile (https://github.com/Genymobile/gnirehtet, Apache 2.0).
Logique pure (sans Tk) : release et téléchargement, commandes, analyse de la sortie.

Faits vérifiés sur gnirehtet v2.5.1 (README et sources relay-rust) :

- asset Windows : ``gnirehtet-rust-win64-v2.5.1.zip`` (891 262 octets) contenant
  ``gnirehtet.exe``, ``gnirehtet.apk`` et ``gnirehtet-run.cmd`` (pas d'adb) ;
  ``SHA256SUMS.txt`` est publié avec la release (le champ ``digest`` de l'API est vide
  pour cette release ancienne) et la somme figure aussi dans le README ;
- ``gnirehtet run [serial] [-d DNS[,DNS2]] [-p PORT] [-r ROUTE[,ROUTE2]]`` : installe
  l'APK si besoin (versionCode 9), démarre le client (``adb reverse
  localabstract:gnirehtet tcp:31416`` puis activité ``…START``) et le relais ; sur
  Ctrl+C, ``gnirehtet stop`` est exécuté (VPN retiré du téléphone) puis exit(0) ;
- ``stop [serial]``, ``tunnel [serial]`` (rétablit ``adb reverse`` après un redémarrage
  d'adb), ``install``, ``relay``… ; DNS par défaut 8.8.8.8, routes par défaut 0.0.0.0/0 ;
- variables d'environnement ``ADB`` (chemin d'adb) et ``GNIREHTET_APK`` (chemin de l'APK) ;
- le relais écoute sur 127.0.0.1:31416 ; IPv4 seulement (TCP et UDP) ; Android 5.0
  (API 21) minimum ; journal « AAAA-MM-JJ HH:MM:SS.mmm NIVEAU Cible: message ».
"""

import ipaddress
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import updater
from .selfupdate import parse_digest

GITHUB_API_URL = "https://api.github.com/repos/Genymobile/gnirehtet/releases/latest"
PROJECT_URL = "https://github.com/Genymobile/gnirehtet"
FOLDER_NAME = "gnirehtet"
EXE_NAME = "gnirehtet.exe"
APK_NAME = "gnirehtet.apk"
VERSION_FILE = "version.txt"
ASSET_PATTERN = re.compile(r'gnirehtet-rust-win64-v(\d+(?:\.\d+)*)\.zip$', re.I)
SUMS_NAME = "sha256sums.txt"
DEFAULT_PORT = 31416
DEFAULT_DNS = "8.8.8.8"
MIN_SDK = 21                    # Android 5.0
CLIENT_TIMEOUT = 30             # s sans client connecté -> autorisation VPN probablement refusée
STOP_TIMEOUT = 8                # s d'attente après Ctrl+C
STOP_COMMAND_TIMEOUT = 15

# Release connue (repli si l'API GitHub est indisponible) : somme publiée dans
# SHA256SUMS.txt et dans le README de gnirehtet v2.5.1
PINNED = {
    'version': '2.5.1',
    'asset_name': 'gnirehtet-rust-win64-v2.5.1.zip',
    'download_url': 'https://github.com/Genymobile/gnirehtet/releases/download/v2.5.1/'
                    'gnirehtet-rust-win64-v2.5.1.zip',
    'size': 891262,
    'sha256': '7f5b1063e7895182aa60def1437e50363c3758144088dcd079037bb7c3c46a1c',
    'sums_url': 'https://github.com/Genymobile/gnirehtet/releases/download/v2.5.1/'
                'SHA256SUMS.txt',
}

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


class TetherError(Exception):
    """Erreur affichable telle quelle."""


# --- Emplacements ---

def install_dir(data_dir):
    """Dossier de gnirehtet : <données>\\gnirehtet (%LOCALAPPDATA%\\AndroidMirror\\gnirehtet)."""
    return os.path.join(data_dir, FOLDER_NAME)


def exe_path(folder):
    return os.path.join(folder, EXE_NAME)


def apk_path(folder):
    return os.path.join(folder, APK_NAME)


def is_installed(folder):
    return os.path.isfile(exe_path(folder)) and os.path.isfile(apk_path(folder))


def installed_version(folder):
    """Version notée à l'installation (version.txt), ou None."""
    try:
        with open(os.path.join(folder, VERSION_FILE), encoding='utf-8') as f:
            value = f.read().strip()
        return value if re.fullmatch(r'\d+(\.\d+)*', value) else None
    except OSError:
        return None


# --- Release GitHub ---

def select_asset(assets):
    """Asset Windows (Rust, 64 bits) de la release, ou None."""
    for asset in assets or []:
        name = str(asset.get('name') or '')
        if ASSET_PATTERN.match(name) and asset.get('browser_download_url'):
            return asset
    return None


def parse_release(data):
    """Réponse JSON de l'API releases/latest -> dict (version, URL, taille, intégrité)."""
    assets = data.get('assets') or []
    asset = select_asset(assets)
    if asset is None:
        raise TetherError("Aucune archive Windows dans la dernière release de gnirehtet.")
    version = ASSET_PATTERN.match(asset['name']).group(1)
    sums = next((a for a in assets if str(a.get('name', '')).lower() == SUMS_NAME
                 and a.get('browser_download_url')), None)
    return {
        'version': version,
        'asset_name': asset['name'],
        'download_url': asset['browser_download_url'],
        'size': int(asset.get('size') or 0),
        'digest': parse_digest(asset.get('digest')),
        'sums_url': sums['browser_download_url'] if sums else None,
    }


def pinned_release():
    info = dict(PINNED)
    info['digest'] = PINNED['sha256']
    return info


def get_release_info(http_get=updater.http_get):
    """Dernière release (API GitHub) ; repli sur la release connue si l'API ne répond pas
    (limite de requêtes, réseau filtré)."""
    import json
    try:
        with http_get(GITHUB_API_URL, timeout=15) as resp:
            return parse_release(json.loads(resp.read().decode('utf-8')))
    except TetherError:
        raise
    except Exception:
        return pinned_release()


def expected_sha256(info, http_get=updater.http_get):
    """SHA-256 attendu : champ digest de l'API, sinon somme connue (release épinglée),
    sinon SHA256SUMS.txt de la release. Lève TetherError si aucune source."""
    if info.get('digest'):
        return info['digest']
    if info.get('asset_name') == PINNED['asset_name']:
        return PINNED['sha256']
    url = info.get('sums_url')
    if url and url.lower().startswith('https://'):
        with http_get(url, timeout=30) as resp:
            sums = resp.read(1024 * 1024).decode('utf-8', 'replace')
        value = updater.expected_sha256(sums, info.get('asset_name') or '')
        if value and re.fullmatch(r'[0-9a-f]{64}', value):
            return value
    raise TetherError("Aucune somme de contrôle SHA-256 publiée pour gnirehtet : "
                      "installation refusée.")


def download_and_install(folder, progress, http_get=updater.http_get, info=None):
    """Télécharge l'archive, vérifie HTTPS, taille et SHA-256, l'extrait (protection
    zip-slip) et copie gnirehtet.exe / gnirehtet.apk dans `folder` (restauration en cas
    d'échec). Retourne la version installée. Appelé depuis un thread."""
    progress("Recherche de la dernière version de gnirehtet…")
    info = info or get_release_info(http_get)
    url = info.get('download_url') or ''
    if not url.lower().startswith('https://'):
        raise TetherError(f"URL de téléchargement refusée : {url}")
    expected = expected_sha256(info, http_get)
    temp_dir = tempfile.mkdtemp(prefix='androidmirror_gnirehtet_')
    try:
        zip_file = os.path.join(temp_dir, 'gnirehtet.zip')
        progress(f"Téléchargement de gnirehtet {info['version']}…")
        digest = updater.download_file(url, zip_file, progress, http_get=http_get)
        if info.get('size') and os.path.getsize(zip_file) != info['size']:
            raise TetherError("Taille de l’archive gnirehtet inattendue : installation annulée.")
        progress("Vérification de l’intégrité (SHA-256)…")
        if digest != expected:
            raise TetherError("L’archive gnirehtet est corrompue (SHA-256 invalide) : "
                              "installation annulée.")
        progress("Extraction…")
        extract_root = os.path.join(temp_dir, 'extract')
        updater.safe_extract(zip_file, extract_root)
        source = None
        for dirpath, _dirs, files in os.walk(extract_root):
            if EXE_NAME in files and APK_NAME in files:
                source = dirpath
                break
        if source is None:
            raise TetherError("gnirehtet.exe ou gnirehtet.apk introuvable dans l’archive.")
        staging = os.path.join(temp_dir, 'files')
        os.makedirs(staging)
        for name in (EXE_NAME, APK_NAME):
            shutil.copy2(os.path.join(source, name), os.path.join(staging, name))
        with open(os.path.join(staging, VERSION_FILE), 'w', encoding='utf-8') as f:
            f.write(info['version'])
        progress("Installation…")
        updater.install_files(staging, folder, os.path.join(temp_dir, 'backup'), progress)
        return info['version']
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# --- Options et commandes ---

def normalize_dns(text):
    """« 1.1.1.1, 9.9.9.9 » -> « 1.1.1.1,9.9.9.9 » (IPv4 : gnirehtet ne gère pas IPv6).
    Vide -> '' (8.8.8.8 de gnirehtet). Lève ValueError si une adresse est invalide."""
    items = [x for x in re.split(r'[\s,;]+', text or '') if x]
    for item in items:
        try:
            ipaddress.IPv4Address(item)
        except ValueError:
            raise ValueError(f"Serveur DNS invalide : {item} (adresse IPv4 attendue)")
    return ','.join(items)


def normalize_routes(text):
    """« 192.168.0.0/16 10.0.0.0/8 » -> « 192.168.0.0/16,10.0.0.0/8 » (CIDR IPv4).
    Vide -> '' (tout le trafic, 0.0.0.0/0). Lève ValueError si une route est invalide."""
    items = [x for x in re.split(r'[\s,;]+', text or '') if x]
    for item in items:
        try:
            ipaddress.IPv4Network(item, strict=False)
        except ValueError:
            raise ValueError(f"Route invalide : {item} (format 192.168.0.0/16 attendu)")
        if '/' not in item:
            raise ValueError(f"Route invalide : {item} (préfixe /N manquant)")
    return ','.join(items)


def build_env(adb, apk, base_env=None):
    """Environnement de gnirehtet : adb de l'application (ADB) et APK téléchargé
    (GNIREHTET_APK), pour ne pas dépendre du PATH ni du dossier courant."""
    env = dict(os.environ if base_env is None else base_env)
    env['ADB'] = adb
    env['GNIREHTET_APK'] = apk
    return env


def run_command(exe, serial, dns='', routes='', port=None):
    """`gnirehtet run <serial> [-d DNS] [-r ROUTES] [-p PORT]` (options déjà validées)."""
    if not serial:
        raise ValueError("serial requis")
    cmd = [exe, 'run', serial]
    if dns:
        cmd += ['-d', dns]
    if routes:
        cmd += ['-r', routes]
    if port and int(port) != DEFAULT_PORT:
        cmd += ['-p', str(int(port))]
    return cmd


def stop_command(exe, serial):
    """`gnirehtet stop <serial>` : arrête le client (retire le VPN du téléphone)."""
    return [exe, 'stop', serial]


def tunnel_command(exe, serial):
    """`gnirehtet tunnel <serial>` : rétablit `adb reverse` (après redémarrage d'adb)."""
    return [exe, 'tunnel', serial]


def can_tether(entry, caps=None):
    """(possible, raison) pour l'appareil `entry` (dict de adb.parse_adb_devices).
    USB uniquement : le tunnel passe par adb, une connexion adb Wi-Fi utiliserait le
    réseau qu'on veut justement fournir."""
    if not entry:
        return False, "Aucun appareil sélectionné"
    if entry.get('state') != 'device':
        return False, "L’appareil n’est pas prêt (autorisation ou connexion)"
    if entry.get('transport') == 'wifi':
        return False, "Fonctionne seulement en USB : branchez le câble (appareil connecté en Wi-Fi)"
    sdk = getattr(caps, 'sdk', None) if caps is not None else None
    if sdk and sdk < MIN_SDK:
        return False, "Nécessite Android 5.0 ou plus"
    return True, None


# --- Sortie de gnirehtet ---

_LINE = re.compile(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?\s+'
                   r'(ERROR|WARN|INFO|DEBUG|TRACE)\s+(.*)$')

# (motif en minuscules, événement) : premier trouvé
_EVENTS = (
    ('relay server started', 'relay_started'),
    ('starting relay server', 'relay_starting'),
    ('installing gnirehtet client', 'installing'),
    ('starting client', 'client_starting'),
    ('disconnected', 'client_disconnected'),
    ('connected', 'client_connected'),
    ('interrupted', 'interrupted'),
    ('stopping client', 'client_stopping'),
    ('os error 10048', 'port_busy'),
    ('address already in use', 'port_busy'),
    ('une seule utilisation de chaque adresse', 'port_busy'),
    ('install_failed_older_sdk', 'old_android'),
    ('install_failed', 'install_failed'),
    ('failed to install', 'install_failed'),
    ('"install"', 'install_failed'),
    ('cannot start client', 'start_failed'),
    ('execution error', 'error'),
)


def decode_line(text):
    """Ligne lue en UTF-8 avec 'surrogateescape' -> texte lisible. gnirehtet écrit en UTF-8
    (messages Windows localisés compris : « Une seule utilisation… ») ; une sortie d'adb
    relayée dans une autre page de code est décodée en ANSI plutôt que perdue."""
    try:
        raw = text.encode('utf-8', 'surrogateescape')
    except UnicodeError:
        return text
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('mbcs' if sys.platform == 'win32' else 'latin-1', 'replace')


def parse_line(line):
    """Ligne de sortie -> (niveau, texte, événement). Le texte est débarrassé de
    l'horodatage ; le niveau suit celui de gnirehtet (ERROR -> 'error'…) ; l'événement
    sert à suivre l'état (relais démarré, client connecté…) ou est None."""
    raw = decode_line(line or '').strip()
    m = _LINE.match(raw)
    if m:
        level = {'ERROR': 'error', 'WARN': 'warning'}.get(m.group(1), 'info')
        text = m.group(2)
    else:
        text = raw
        upper = raw.upper()
        level = 'error' if ('FAILURE' in upper or upper.startswith('ADB: ERROR')
                            or 'FAILED' in upper) else 'info'
    lower = text.lower()
    event = None
    for pattern, name in _EVENTS:
        if pattern in lower:
            event = name
            break
    if event == 'client_connected' and 'client #' not in lower:
        event = None    # « connected » hors « Client #n connected »
    if event == 'client_disconnected' and 'client #' not in lower:
        event = None
    if event in ('port_busy', 'install_failed', 'old_android', 'start_failed', 'error'):
        level = 'error'
    return level, text, event


# Messages produits par l'application (reconnus par diagnostics.py)
VPN_HINT = ("gnirehtet: aucun client connecté : autorisation VPN refusée ou en attente "
            "sur le téléphone ?")


def describe_exit(code, stopped_by_user):
    """Message de fin de gnirehtet (None si arrêt normal demandé)."""
    if stopped_by_user:
        return None
    if code in (0, None):
        return "Partage de connexion arrêté (gnirehtet s’est fermé)."
    return f"Partage de connexion arrêté : gnirehtet s’est fermé (code {code})."


# --- Processus ---

def stop_process(proc, send_ctrl_c, timeout=STOP_TIMEOUT):
    """Arrête gnirehtet : Ctrl+C dans sa console cachée (il exécute alors `stop` et
    retire le VPN), puis terminate/kill si besoin. Retourne True si l'arrêt a été propre
    (Ctrl+C suivi d'une sortie normale). Sans Tk, appelable depuis un thread."""
    if proc is None or proc.poll() is not None:
        return True
    clean = False
    try:
        if send_ctrl_c(proc.pid):
            try:
                proc.wait(timeout=timeout)
                clean = proc.returncode == 0
            except subprocess.TimeoutExpired:
                pass
    except Exception:
        pass
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    return clean


def run_stop(exe, serial, env, run=subprocess.run, cwd=None):
    """Exécute `gnirehtet stop <serial>` (VPN retiré du téléphone). Retourne le code."""
    try:
        result = run(stop_command(exe, serial), env=env, cwd=cwd, capture_output=True,
                     text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL,
                     timeout=STOP_COMMAND_TIMEOUT, creationflags=_NO_WINDOW)
        return result.returncode
    except Exception:
        return None

