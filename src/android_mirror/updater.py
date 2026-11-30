# -*- coding: utf-8 -*-
"""Téléchargement, vérification et installation de scrcpy (sans Tk).

Les fonctions longues signalent leur avancement par `progress(message)`."""

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
# urllib.request (http.client, ssl, email...) et zipfile : importés à l'usage, pour ne pas
# ralentir le démarrage de l'application

# Version de scrcpy supposée si `scrcpy --version` ne répond pas
CURRENT_VERSION = "3.3.4"
GITHUB_API_URL = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
GITHUB_RELEASES_URL = "https://github.com/Genymobile/scrcpy/releases"

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


def http_get(url, timeout=30):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': 'android-mirror-gui'})
    return urllib.request.urlopen(req, timeout=timeout)


def get_latest_version(http_get=http_get):
    """Récupère la dernière version depuis GitHub"""
    try:
        with http_get(GITHUB_API_URL, timeout=10) as response:
            data = json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Exception("Limite de requêtes GitHub atteinte, réessayez dans une heure.")
        raise

    version = data['tag_name'].lstrip('v')

    # Trouver le fichier Windows 64 bits et le fichier de sommes SHA-256
    download_url = sha256_url = None
    for asset in data.get('assets', []):
        name = asset['name'].lower()
        if re.match(r'scrcpy-win64-v[\d.]+\.zip$', name):
            download_url = asset['browser_download_url']
        elif name == 'sha256sums.txt':
            sha256_url = asset['browser_download_url']

    return {
        'version': version,
        'download_url': download_url,
        'sha256_url': sha256_url,
        'name': data.get('name') or data['tag_name'],
        'body': (data.get('body') or '')[:500],
        'published_at': data.get('published_at')
    }


def compare_versions(v1, v2):
    """Compare deux versions. Retourne >0 si v1 > v2, <0 si v1 < v2, 0 si égales"""
    def parse(v):
        return [int(x) for x in re.findall(r'\d+', v)]

    p1, p2 = parse(v1), parse(v2)

    for i in range(max(len(p1), len(p2))):
        n1 = p1[i] if i < len(p1) else 0
        n2 = p2[i] if i < len(p2) else 0
        if n1 != n2:
            return n1 - n2
    return 0


def expected_sha256(sums, asset_name):
    """Somme attendue pour `asset_name` dans un SHA256SUMS.txt (format `sha256sum` :
    « <hex> <espace(s)>[*]<nom> », le nom pouvant contenir des espaces), ou None."""
    for line in sums.splitlines():
        m = re.match(r'\s*([0-9a-fA-F]+)\s+\*?(.+?)\s*$', line)
        if m and m.group(2) == asset_name:
            return m.group(1).lower()
    return None


def safe_extract(zip_file, extract_root):
    """Extrait l'archive en refusant les chemins qui sortent de extract_root (zip-slip)."""
    root_real = os.path.realpath(extract_root)
    import zipfile
    with zipfile.ZipFile(zip_file, 'r') as zf:
        for member in zf.namelist():  # protection zip-slip
            target = os.path.realpath(os.path.join(extract_root, member))
            if not (target == root_real or target.startswith(root_real + os.sep)):
                raise Exception(f"Archive invalide (chemin suspect : {member})")
        zf.extractall(extract_root)


def _size(done, total):
    """« 3 / 12 Mo » (ou en Ko sous 1 Mo : petites archives comme gnirehtet)."""
    if total < 1048576:
        return f"{done // 1024} / {total // 1024} Ko"
    return f"{done // 1048576} / {total // 1048576} Mo"


def download_file(url, dest, progress, http_get=http_get):
    """Télécharge `url` dans `dest` en signalant la progression (par paliers de 10 %).
    Retourne le SHA-256 (hexadécimal) du fichier. Lève une exception si incomplet."""
    sha = hashlib.sha256()
    with http_get(url, timeout=60) as resp, open(dest, 'wb') as out:
        total = int(resp.headers.get('Content-Length') or 0)
        done, last_pct = 0, -10
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            out.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            if total:
                pct = done * 100 // total
                if pct >= last_pct + 10:
                    last_pct = pct
                    progress(f"Téléchargement… {pct} % ({_size(done, total)})")

    if total and done != total:
        raise Exception(f"Téléchargement incomplet ({done}/{total} octets)")
    return sha.hexdigest()


def download_release(info, temp_dir, progress, http_get=http_get):
    """Telecharge le zip, verifie le SHA-256 et l'extrait.
    Retourne le dossier qui contient scrcpy.exe. `progress(msg)` est appele depuis le thread."""
    zip_file = os.path.join(temp_dir, 'scrcpy.zip')
    digest = download_file(info['download_url'], zip_file, progress, http_get=http_get)

    # Verification d'integrite avec SHA256SUMS.txt publie par scrcpy
    if info.get('sha256_url'):
        progress("Vérification de l’intégrité (SHA-256)…")
        with http_get(info['sha256_url']) as resp:
            sums = resp.read().decode('utf-8', 'replace')
        asset_name = info['download_url'].rsplit('/', 1)[-1]
        expected = expected_sha256(sums, asset_name)
        if expected and expected != digest:
            raise Exception("Le fichier téléchargé est corrompu (SHA-256 invalide). Mise à jour annulée.")

    progress("Extraction…")
    extract_root = os.path.join(temp_dir, 'extract')
    safe_extract(zip_file, extract_root)

    for dirpath, _dirs, files in os.walk(extract_root):
        if 'scrcpy.exe' in files:
            return dirpath
    raise Exception("scrcpy.exe introuvable dans l’archive")


def stop_scrcpy_processes(folder):
    """Arrete scrcpy/adb lances depuis `folder` (sinon Windows verrouille les fichiers).
    N'affecte pas les autres installations de scrcpy/adb du systeme. Appele depuis un thread."""
    flags = _NO_WINDOW
    adb = os.path.join(folder, 'adb.exe')
    if os.path.exists(adb):
        try:
            subprocess.run([adb, 'kill-server'], cwd=folder, capture_output=True,
                           timeout=10, creationflags=flags)
        except Exception:
            pass

    if sys.platform == 'win32':
        # Le dossier est passe par variable d'environnement (pas d'interpolation dans le script)
        def norm(path):
            # Windows renvoie le chemin tel qu'il a ete lance (court "ANTOIN~1" ou long)
            path = os.path.realpath(path)
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetLongPathNameW(path, buf, 32768):
                path = buf.value
            return os.path.normcase(path)

        target = norm(folder).rstrip(os.sep) + os.sep
        try:
            out = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-Command',
                 "Get-Process scrcpy,adb -ErrorAction SilentlyContinue | "
                 "ForEach-Object { \"$($_.Id)|$($_.Path)\" }"],
                capture_output=True, text=True, timeout=20, creationflags=flags).stdout
            for line in out.splitlines():
                pid, _, path = line.strip().partition('|')
                if pid.isdigit() and path and norm(path).startswith(target):
                    subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True,
                                   timeout=10, creationflags=flags)
        except Exception:
            pass
    time.sleep(1)


def install_files(src_dir, dest_dir, backup_dir, progress):
    """Copie tous les fichiers de src_dir vers dest_dir avec sauvegarde et rollback."""
    os.makedirs(dest_dir, exist_ok=True)
    os.makedirs(backup_dir, exist_ok=True)
    names = [n for n in os.listdir(src_dir) if os.path.isfile(os.path.join(src_dir, n))]
    replaced, created = [], []
    try:
        for name in names:
            dst = os.path.join(dest_dir, name)
            existed = os.path.exists(dst)
            if existed:
                shutil.copy2(dst, os.path.join(backup_dir, name))
            for attempt in range(10):  # fichier encore verrouille juste apres l'arret du process
                try:
                    shutil.copy2(os.path.join(src_dir, name), dst)
                    break
                except PermissionError:
                    if attempt == 9:
                        raise Exception(f"Fichier verrouillé : {name}. Fermez scrcpy/adb puis réessayez.")
                    time.sleep(0.5)
            (replaced if existed else created).append(name)
    except Exception:
        progress("Échec : restauration de l’ancienne version…")
        for name in replaced:
            try:
                shutil.copy2(os.path.join(backup_dir, name), os.path.join(dest_dir, name))
            except Exception:
                pass
        for name in created:
            try:
                os.remove(os.path.join(dest_dir, name))
            except Exception:
                pass
        raise


def read_version(folder):
    """Lit la version de scrcpy.exe dans `folder` (sans toucher a Tk)."""
    try:
        result = subprocess.run(
            [os.path.join(folder, 'scrcpy.exe'), '--version'],
            capture_output=True, text=True, timeout=10, cwd=folder,
            creationflags=_NO_WINDOW)
        match = re.search(r'scrcpy (\d+\.\d+(?:\.\d+)?)', result.stdout or '')
        if match:
            return match.group(1)
    except Exception:
        pass
    return None
