# -*- coding: utf-8 -*-
"""Glisser-deposer Win32 reel : fenetre Tk, hook WM_DROPFILES, vrai message construit a la
main (DROPFILES dans un HGLOBAL), restauration de la procedure de fenetre."""
import ctypes
import sys
import tkinter as tk

import pytest

from conftest import _create_root, pump

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason="Windows uniquement")

PATHS = [r"C:\Users\Test\Mes documents\Appli été.apk", r"D:\dossier à envoyer",
         r"\\serveur\partage\photo 1.jpg"]


@pytest.fixture
def root():
    r = _create_root(tk)
    r.geometry("240x120+40+40")
    r.update()
    yield r
    try:
        r.destroy()
    except tk.TclError:
        pass


def test_hdrop_roundtrip():
    from android_mirror import dragdrop
    handle = dragdrop.make_hdrop(PATHS, (12, 34))
    try:
        assert dragdrop.read_hdrop(handle) == (PATHS, (12, 34))
    finally:
        dragdrop._shell32.DragFinish(handle)


def test_drop_send_and_post_then_restore(root):
    from android_mirror import dragdrop
    got = []
    handler = dragdrop.FileDropHandler(root, lambda paths, pt: got.append((paths, pt)))
    hwnd = dragdrop.toplevel_hwnd(root)
    original = dragdrop._GetWindowLongPtr(hwnd, dragdrop.GWLP_WNDPROC)
    assert handler.install()
    assert handler.hwnd == hwnd
    WS_EX_ACCEPTFILES = 0x10
    assert dragdrop._GetWindowLongPtr(hwnd, -20) & WS_EX_ACCEPTFILES
    assert dragdrop._GetWindowLongPtr(hwnd, dragdrop.GWLP_WNDPROC) != original

    # SendMessageW : traite immediatement (procedure appelee), callback differe au thread Tk
    assert dragdrop.send_drop(hwnd, PATHS) == 0
    assert got == []
    assert pump(root, lambda: len(got) == 1, 3)
    assert got[0][0] == PATHS
    # PostMessageW : passe par la boucle de messages de Tk
    assert dragdrop.send_drop(hwnd, [r"C:\un fichier.txt"], post=True)
    assert pump(root, lambda: len(got) == 2, 3)
    assert got[1][0] == [r"C:\un fichier.txt"]
    assert handler.errors == []

    # Les autres messages passent toujours par Tk (la fenetre reste fonctionnelle)
    root.title("Titre modifié")
    root.geometry("260x130")
    root.update()
    assert root.title() == "Titre modifié"

    handler.uninstall()
    assert not handler.installed
    assert dragdrop._GetWindowLongPtr(hwnd, dragdrop.GWLP_WNDPROC) == original
    assert not dragdrop._GetWindowLongPtr(hwnd, -20) & WS_EX_ACCEPTFILES
    handler.uninstall()                         # idempotent
    # Apres restauration : plus de callback, aucun plantage
    dragdrop.send_drop(hwnd, PATHS)
    pump(root, lambda: False, 0.3)
    assert len(got) == 2
    root.update()


def test_reinstalls_when_hook_lost(root):
    """Hook perdu (cadre recree / WM_NCDESTROY) : la boucle du thread Tk le reinstalle."""
    from android_mirror import dragdrop
    got = []
    handler = dragdrop.FileDropHandler(root, lambda paths, pt: got.append(paths))
    assert handler.install()
    handler._detach()                           # comme apres WM_NCDESTROY
    assert not handler.installed
    assert pump(root, lambda: handler.installed, 3)
    dragdrop.send_drop(handler.hwnd, PATHS)
    assert pump(root, lambda: got == [PATHS], 3)
    handler.uninstall()
    pump(root, lambda: False, 0.4)
    assert not handler.installed                # uninstall explicite : pas de reinstallation


def test_destroy_without_uninstall(root):
    """Fenetre detruite avec le hook en place (WM_NCDESTROY) : pas de plantage."""
    from android_mirror import dragdrop
    handler = dragdrop.FileDropHandler(root, lambda *a: None)
    assert handler.install()
    root.destroy()
    assert not handler.installed
    handler.uninstall()
    assert ctypes.windll.user32.IsWindow(handler.hwnd) == 0


def test_gui_drop_reaches_queue(gui, monkeypatch, tmp_path):
    """Application complete : WM_DROPFILES sur la fenetre -> file des transferts (adb mocke)."""
    import subprocess
    from android_mirror import dragdrop, ui_devices
    from conftest import ADB_SAMPLE
    calls = []
    monkeypatch.setattr(ui_devices.subprocess, 'run',
                        lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(
                            cmd, 0, "1 file pushed", ""))
    gui.root.deiconify()
    gui.root.update()
    assert pump(gui.root, lambda: gui.file_drop.installed, 3)
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    f = tmp_path / "fichier déposé.txt"
    f.write_text("x")
    dragdrop.send_drop(gui.file_drop.hwnd, [str(f)], post=True)
    assert pump(gui.root, lambda: calls and not gui.transfer_queue.busy, 5)
    assert calls[0][-2:] == [str(f), '/sdcard/Download/']
    log = gui.status_text.get('1.0', 'end')
    assert "Glisser-déposer : fichier déposé.txt" in log
    assert "Envoyé : /sdcard/Download/fichier déposé.txt" in log
    gui.teardown_file_drop()
    assert not gui.file_drop.installed
