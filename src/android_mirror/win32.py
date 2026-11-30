# -*- coding: utf-8 -*-
"""Constantes et API Windows (masquage des consoles, intégration de fenêtre)."""

import ctypes
import subprocess
import sys

# Constantes pour SetWindowLong/SetParent
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
HWND_TOP = 0

# Constantes Windows pour masquer les fenetres
if sys.platform == 'win32':
    # Pour subprocess
    CREATE_NO_WINDOW = 0x08000000
    STARTUPINFO = subprocess.STARTUPINFO()
    STARTUPINFO.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    STARTUPINFO.wShowWindow = subprocess.SW_HIDE

    # API Windows pour l'integration de fenetre
    user32 = ctypes.windll.user32
else:
    CREATE_NO_WINDOW = 0
    STARTUPINFO = None
    user32 = None


# --- Fenetres et clavier (commandes rapides) -----------------------------------------

def is_window(hwnd):
    """True si hwnd designe encore une fenetre existante."""
    if not user32 or not hwnd:
        return False
    try:
        return bool(user32.IsWindow(ctypes.c_void_p(hwnd)))
    except Exception:
        return False


def find_process_window(pid):
    """Premiere fenetre visible avec titre appartenant au processus pid (ex. fenetre scrcpy
    separee), ou None."""
    if not user32 or not pid:
        return None
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            owner = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid:
                found.append(hwnd)
                return False
        return True

    try:
        user32.EnumWindows(callback, 0)
    except Exception:
        return None
    return found[0] if found else None


def post_key_messages(hwnd, messages):
    """Poste les messages clavier [(message, wParam, lParam)] (voir
    quickactions.key_messages) dans la file de la fenetre (PostMessageW : pas de
    changement de premier plan, fonctionne aussi pour la fenetre scrcpy integree).
    Retourne True si tous ont ete postes."""
    if not user32 or not hwnd:
        return False
    ok = True
    for msg, wparam, lparam in messages:
        if not user32.PostMessageW(ctypes.c_void_p(hwnd), ctypes.c_uint(msg),
                                   ctypes.c_size_t(wparam), ctypes.c_ssize_t(lparam)):
            ok = False
    return ok
