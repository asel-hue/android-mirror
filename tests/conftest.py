# -*- coding: utf-8 -*-
"""Fixtures communes. `src/` est ajouté au chemin par pytest.ini (pythonpath)."""

import os
import time

import pytest

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Sortie de `adb devices -l` : USB, Wi-Fi (IP et mDNS), non autorisé, émulateur hors ligne
ADB_SAMPLE = """* daemon not running; starting now at tcp:5037
* daemon started successfully
List of devices attached
0A1B2C3D4E5F6G         device product:panther model:Pixel_7 device:panther transport_id:1
192.168.1.50:5555      device product:x model:Galaxy_S21 device:y transport_id:2
adb-R5CT-abc._adb-tls-connect._tcp device product:x model:Tab_S8 device:z transport_id:3
ZY22ABC                unauthorized usb:1-1 transport_id:4
emulator-5554          offline transport_id:5
"""


REAL_APP_DIR = None  # paths.app_dir d'origine (renseigne par isolate_data)


@pytest.fixture(autouse=True)
def isolate_data(request, tmp_path_factory, monkeypatch):
    """Aucun test n'ecrit dans les vrais dossiers de donnees : %LOCALAPPDATA% (dont
    Programs/Android Mirror), %APPDATA% (menu Demarrer), profil, Bureau, Videos/Images et
    dossier de l'application (donc AndroidMirror_data) sont rediriges vers un dossier
    temporaire. Marqueur `real_app_dir` : garder le vrai paths.app_dir (tests
    de resolution des chemins en lecture seule)."""
    from android_mirror import paths
    global REAL_APP_DIR
    REAL_APP_DIR = REAL_APP_DIR or paths.app_dir
    base = tmp_path_factory.mktemp("isolated")
    monkeypatch.delenv(paths.ENV_VAR, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(base / "LocalAppData"))
    monkeypatch.setenv("APPDATA", str(base / "Roaming"))
    monkeypatch.setenv("USERPROFILE", str(base / "profile"))
    folders = {'videos': str(base / "profile" / "Videos"),
               'pictures': str(base / "profile" / "Pictures"),
               'desktop': str(base / "profile" / "Desktop")}
    monkeypatch.setattr(paths, "known_folder", lambda kind: folders[kind])
    if request.node.get_closest_marker("real_app_dir") is None:
        monkeypatch.setattr(paths, "app_dir", lambda: str(base / "app"))
    return base


@pytest.fixture(scope="session")
def help_options():
    """Options de `scrcpy --help` (scrcpy 3.3.4)."""
    from android_mirror.scrcpy_cmd import parse_scrcpy_help
    with open(os.path.join(DATA, "scrcpy_help_options.txt"), encoding="utf-8") as f:
        return parse_scrcpy_help(f.read())


def pump(root, cond, timeout):
    """Fait tourner la vraie boucle Tk (mainloop : les threads peuvent appeler after())
    jusqu'a cond() ou expiration. Retourne cond()."""
    end = time.time() + timeout

    def check():
        if cond() or time.time() >= end:
            root.quit()
        else:
            root.after(50, check)

    root.after(50, check)
    root.mainloop()
    return cond()


def _create_root(tk, attempts=3):
    """tk.Tk() (avec quelques essais : l'init Tcl peut echouer ponctuellement)."""
    for attempt in range(attempts):
        try:
            return tk.Tk()
        except tk.TclError as e:
            error = e
            time.sleep(0.5)
    pytest.skip(f"pas d'affichage disponible : {error}")


@pytest.fixture
def gui(tmp_path, monkeypatch):
    """Instance de ScrcpyGUI dans une fenêtre masquée.

    Application dans tmp_path, données dans tmp_path/LocalAppData/AndroidMirror (aucun
    config.ini réel n'est lu ni écrit) ; vérification
    de mise à jour, actualisation automatique, appels adb/scrcpy et sauvegarde automatique
    neutralisés. Sauté s'il n'y a pas d'affichage."""
    import tkinter as tk
    root = _create_root(tk)
    root.withdraw()

    from android_mirror import paths
    from android_mirror.app import ScrcpyGUI as G
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setattr(G, "check_update_silent", lambda self: None)
    monkeypatch.setattr(G, "_auto_refresh_tick", lambda self: None)
    monkeypatch.setattr(G, "_schedule_autosave", lambda self: None)
    monkeypatch.setattr(G, "save_window_geometry", lambda self: None)
    monkeypatch.setattr(G, "refresh_devices", lambda self, event=None: None)
    monkeypatch.setattr(G, "detect_scrcpy_options", lambda self: None)
    # Aucune commande adb reelle (un vrai telephone peut etre branche) : subprocess.run de
    # run_command est remplace par un faux (appels dans app.adb_calls, echec "device not
    # found") ; les tests peuvent le remplacer. Lecture de ro.serialno et reconnexion
    # Wi-Fi automatiques neutralisees (test_profiles.py les reactive explicitement).
    import subprocess
    from android_mirror import ui_devices
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "error: device not found")

    monkeypatch.setattr(ui_devices.subprocess, "run", fake_run)
    monkeypatch.setattr(G, "_resolve_wifi_serials", lambda self, entries: None)
    monkeypatch.setattr(G, "_maybe_reconnect", lambda self, entries: [])
    # Lecture des caracteristiques (getprop / pm list features) neutralisee :
    # test_capabilities.py la reactive (G._real_probe_device_caps)
    G._real_probe_device_caps = G._probe_device_caps
    monkeypatch.setattr(G, "_probe_device_caps", lambda self, entry: None)

    app = G(root)
    app.adb_calls = calls
    yield app
    try:
        root.destroy()
    except tk.TclError:
        pass
