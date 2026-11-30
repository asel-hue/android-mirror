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

    Données redirigées vers tmp_path (aucun config.ini réel n'est lu ni écrit) ; vérification
    de mise à jour, actualisation automatique, appels adb/scrcpy et sauvegarde automatique
    neutralisés. Sauté s'il n'y a pas d'affichage."""
    import tkinter as tk
    root = _create_root(tk)
    root.withdraw()

    from android_mirror import paths
    from android_mirror.app import ScrcpyGUI as G
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    monkeypatch.setattr(G, "check_update_silent", lambda self: None)
    monkeypatch.setattr(G, "_auto_refresh_tick", lambda self: None)
    monkeypatch.setattr(G, "_schedule_autosave", lambda self: None)
    monkeypatch.setattr(G, "save_window_geometry", lambda self: None)
    monkeypatch.setattr(G, "refresh_devices", lambda self, event=None: None)
    monkeypatch.setattr(G, "detect_scrcpy_options", lambda self: None)

    app = G(root)
    yield app
    try:
        root.destroy()
    except tk.TclError:
        pass
