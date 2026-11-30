# -*- coding: utf-8 -*-
"""Lancement de scrcpy et arrêt propre (Ctrl+C / WM_CLOSE), sans Tk."""

import ctypes
import os
import subprocess
import sys
import threading
import time

from .win32 import user32


def popen_scrcpy(cmd, cwd, own_console=False, icon_png=None, env=None, errors='replace'):
    """Lance scrcpy (ou gnirehtet), sortie (stdout+stderr) en pipe texte a lire ligne a ligne.
    env : environnement complet (defaut : celui de l'application) ; errors : decodage UTF-8
    ('surrogateescape' pour gnirehtet : voir reverse_tethering.decode_line).
    own_console=True : console propre mais cachee (au lieu de CREATE_NO_WINDOW), necessaire
    pour pouvoir lui envoyer Ctrl+C et l'arreter proprement (enregistrement finalise)."""
    startupinfo = None
    if sys.platform != 'win32':
        flags = 0
    elif own_console:
        flags = 0x00000010  # CREATE_NEW_CONSOLE
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        # L'etat "ignorer Ctrl+C" s'herite : s'assurer que l'enfant pourra le recevoir
        # (si l'app a ete lancee dans un nouveau groupe de processus, il serait ignore)
        try:
            ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
        except Exception:
            pass
    else:
        flags = 0x08000000  # CREATE_NO_WINDOW : pas de console
    env = dict(os.environ if env is None else env)
    if icon_png and os.path.exists(icon_png):
        env['SCRCPY_ICON_PATH'] = icon_png  # fenetre scrcpy separee = icone de l'app (barre des taches)
    return subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        creationflags=flags,
        startupinfo=startupinfo,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors=errors, bufsize=1
    )


def classify_line(line):
    """Niveau de journal d'une ligne de sortie de scrcpy."""
    upper = line.upper()
    if 'ICON' in upper and ('COULD NOT' in upper or 'CANNOT' in upper):
        return 'info'  # icone de fenetre absente : sans consequence
    if upper.startswith('ERROR') or 'EXCEPTION' in upper:
        return 'error'
    if upper.startswith('WARN'):
        return 'warning'
    return 'info'


_console_lock = threading.Lock()


def send_ctrl_c(pid):
    """Envoie Ctrl+C a la console (cachee) du process scrcpy -> scrcpy finalise et quitte."""
    if sys.platform != 'win32':
        return False
    k32 = ctypes.windll.kernel32
    with _console_lock:
        had_console = bool(k32.GetConsoleWindow())
        k32.FreeConsole()
        if not k32.AttachConsole(pid):
            if had_console:
                k32.AttachConsole(-1)  # ATTACH_PARENT_PROCESS
            return False
        try:
            k32.SetConsoleCtrlHandler(None, True)   # ne pas nous interrompre nous-memes
            ok = bool(k32.GenerateConsoleCtrlEvent(0, 0))  # CTRL_C_EVENT
            time.sleep(0.5)
        finally:
            k32.FreeConsole()
            k32.SetConsoleCtrlHandler(None, False)
            if had_console:
                k32.AttachConsole(-1)
        return ok


def post_close(pid):
    """Envoie WM_CLOSE aux fenetres du process (fermeture normale de la fenetre scrcpy)."""
    if sys.platform != 'win32':
        return
    hwnds = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, lparam):
        owner = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            hwnds.append(hwnd)
        return True

    user32.EnumWindows(enum_callback, 0)
    for hwnd in hwnds:
        user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)  # WM_CLOSE
