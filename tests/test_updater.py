# -*- coding: utf-8 -*-
"""Tests de updater.py avec des fichiers locaux (aucun accès réseau)."""
import hashlib
import io
import json
import os
import shutil
import urllib.error
import zipfile

import pytest

from android_mirror import updater

ZIP_URL = "https://example.invalid/scrcpy-win64-v9.9.zip"
SUMS_URL = "https://example.invalid/SHA256SUMS.txt"


class FakeResponse(io.BytesIO):
    def __init__(self, data, length=True):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))} if length else {}


def make_zip(path, members):
    with zipfile.ZipFile(path, 'w') as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return open(path, 'rb').read()


def fake_http(files):
    def http_get(url, timeout=30):
        if url not in files:
            raise AssertionError(f"URL inattendue : {url}")
        return FakeResponse(files[url])
    return http_get


@pytest.mark.parametrize('v1, v2, sign', [
    ('3.3.4', '3.3.1', 1), ('3.3', '3.3.0', 0), ('2.9.9', '3.0', -1),
    ('v3.10', '3.9', 1), ('3.3.4', '3.3.4', 0)])
def test_compare_versions(v1, v2, sign):
    result = updater.compare_versions(v1, v2)
    assert (result > 0) - (result < 0) == sign


def test_expected_sha256():
    sums = "abc123  scrcpy-linux.tar.gz\nDEF456 *scrcpy-win64-v9.9.zip\n"
    assert updater.expected_sha256(sums, 'scrcpy-win64-v9.9.zip') == 'def456'
    assert updater.expected_sha256(sums, 'autre.zip') is None


def test_download_release_ok(tmp_path):
    data = make_zip(tmp_path / 'src.zip', {'scrcpy-win64-v9.9/scrcpy.exe': b'exe',
                                           'scrcpy-win64-v9.9/adb.exe': b'adb'})
    sums = f"{hashlib.sha256(data).hexdigest()}  scrcpy-win64-v9.9.zip\n".encode()
    work = tmp_path / 'work'
    work.mkdir()
    messages = []
    folder = updater.download_release({'download_url': ZIP_URL, 'sha256_url': SUMS_URL},
                                      str(work), messages.append,
                                      http_get=fake_http({ZIP_URL: data, SUMS_URL: sums}))
    assert os.path.isfile(os.path.join(folder, 'scrcpy.exe'))
    assert any('SHA-256' in m for m in messages) and messages[-1] == "Extraction…"


def test_download_release_bad_sha256_refused(tmp_path):
    data = make_zip(tmp_path / 'src.zip', {'scrcpy.exe': b'exe'})
    sums = ("0" * 64 + "  scrcpy-win64-v9.9.zip\n").encode()
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(Exception, match="SHA-256 invalide"):
        updater.download_release({'download_url': ZIP_URL, 'sha256_url': SUMS_URL}, str(work),
                                 lambda m: None, http_get=fake_http({ZIP_URL: data, SUMS_URL: sums}))
    assert not os.path.exists(work / 'extract')


def test_download_release_zip_slip_refused(tmp_path):
    data = make_zip(tmp_path / 'src.zip', {'scrcpy.exe': b'exe', '../evil.txt': b'pwned'})
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(Exception, match="chemin suspect"):
        updater.download_release({'download_url': ZIP_URL}, str(work), lambda m: None,
                                 http_get=fake_http({ZIP_URL: data}))
    assert not (tmp_path / 'evil.txt').exists()
    assert not (work / 'evil.txt').exists()


def test_download_release_without_scrcpy_exe(tmp_path):
    data = make_zip(tmp_path / 'src.zip', {'readme.txt': b'rien'})
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(Exception, match="introuvable"):
        updater.download_release({'download_url': ZIP_URL}, str(work), lambda m: None,
                                 http_get=fake_http({ZIP_URL: data}))


def test_get_latest_version_parses_assets():
    payload = {'tag_name': 'v3.4', 'name': 'scrcpy 3.4', 'body': 'x' * 900,
               'assets': [{'name': 'scrcpy-linux-x86_64-v3.4.tar.gz', 'browser_download_url': 'L'},
                          {'name': 'scrcpy-win64-v3.4.zip', 'browser_download_url': 'W'},
                          {'name': 'SHA256SUMS.txt', 'browser_download_url': 'S'}]}
    info = updater.get_latest_version(
        http_get=fake_http({updater.GITHUB_API_URL: json.dumps(payload).encode()}))
    assert info['version'] == '3.4'
    assert info['download_url'] == 'W' and info['sha256_url'] == 'S'
    assert len(info['body']) == 500


def test_get_latest_version_rate_limit():
    def http_get(url, timeout=30):
        raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
    with pytest.raises(Exception, match="Limite de requêtes GitHub"):
        updater.get_latest_version(http_get=http_get)


def _install_setup(tmp_path):
    src, dest, backup = tmp_path / 'new', tmp_path / 'dest', tmp_path / 'backup'
    src.mkdir()
    dest.mkdir()
    for name in ('a.exe', 'b.dll', 'c.new'):
        (src / name).write_text('nouveau ' + name)
    (dest / 'a.exe').write_text('ancien a.exe')
    (dest / 'b.dll').write_text('ancien b.dll')
    return src, dest, backup


def test_install_files_ok(tmp_path):
    src, dest, backup = _install_setup(tmp_path)
    updater.install_files(str(src), str(dest), str(backup), lambda m: None)
    assert (dest / 'a.exe').read_text() == 'nouveau a.exe'
    assert (dest / 'c.new').read_text() == 'nouveau c.new'
    assert (backup / 'a.exe').read_text() == 'ancien a.exe'


def test_install_files_rollback_on_locked_file(tmp_path, monkeypatch):
    src, dest, backup = _install_setup(tmp_path)
    real_copy = shutil.copy2
    sleeps = []

    def copy2(s, d, *a, **kw):
        # b.dll reste verrouille (fichier en cours d'utilisation)
        if os.path.basename(d) == 'b.dll' and os.path.dirname(d) == str(dest):
            raise PermissionError(13, 'locked', d)
        return real_copy(s, d, *a, **kw)

    monkeypatch.setattr(updater.shutil, 'copy2', copy2)
    monkeypatch.setattr(updater.time, 'sleep', sleeps.append)
    messages = []
    with pytest.raises(Exception, match="Fichier verrouillé : b.dll"):
        updater.install_files(str(src), str(dest), str(backup), messages.append)
    # a.exe (deja remplace) restaure, b.dll intact, c.new (cree) jamais laisse
    assert (dest / 'a.exe').read_text() == 'ancien a.exe'
    assert (dest / 'b.dll').read_text() == 'ancien b.dll'
    assert not (dest / 'c.new').exists()
    assert len(sleeps) == 9
    assert messages == ["Échec : restauration de l’ancienne version…"]
