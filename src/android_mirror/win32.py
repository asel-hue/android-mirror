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


# --- Fenetre scrcpy integree : taille et focus clavier -------------------------------

RDW_INVALIDATE, RDW_ERASE, RDW_ALLCHILDREN, RDW_UPDATENOW, RDW_FRAME = 0x1, 0x4, 0x80, 0x100, 0x400


class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long),
                ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.c_ulong), ('flags', ctypes.c_ulong),
                ('hwndActive', ctypes.c_void_p), ('hwndFocus', ctypes.c_void_p),
                ('hwndCapture', ctypes.c_void_p), ('hwndMenuOwner', ctypes.c_void_p),
                ('hwndMoveSize', ctypes.c_void_p), ('hwndCaret', ctypes.c_void_p),
                ('rcCaret', RECT)]


def window_rect_in_parent(hwnd, parent):
    """(x, y, largeur, hauteur) de hwnd dans les coordonnees client de parent, ou None."""
    if not user32 or not hwnd or not parent:
        return None
    rect = RECT()
    if not user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect)):
        return None
    pt = (ctypes.c_long * 2)(rect.left, rect.top)
    user32.ScreenToClient(ctypes.c_void_p(parent), pt)
    return pt[0], pt[1], rect.right - rect.left, rect.bottom - rect.top


def get_parent(hwnd):
    if not user32 or not hwnd:
        return None
    return user32.GetParent(ctypes.c_void_p(hwnd)) or None


def get_style(hwnd):
    if not user32 or not hwnd:
        return 0
    return user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_STYLE) & 0xFFFFFFFF


def move_window(hwnd, x, y, width, height):
    if not user32 or not hwnd:
        return False
    return bool(user32.MoveWindow(ctypes.c_void_p(hwnd), x, y, width, height, True))


def redraw(hwnd):
    """Efface et redessine hwnd et ses enfants (restes d'image apres un redimensionnement)."""
    if not user32 or not hwnd:
        return False
    return bool(user32.RedrawWindow(ctypes.c_void_p(hwnd), None, None,
                                    RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN
                                    | RDW_UPDATENOW | RDW_FRAME))


def window_thread_id(hwnd):
    if not user32 or not hwnd:
        return 0
    return user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), None)


def current_thread_id():
    if sys.platform != 'win32':
        return 0
    return ctypes.windll.kernel32.GetCurrentThreadId()


def focused_window(thread_id):
    """HWND ayant le focus clavier dans le thread `thread_id` (GetGUIThreadInfo), ou None."""
    if not user32 or not thread_id:
        return None
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(GUITHREADINFO)
    if not user32.GetGUIThreadInfo(ctypes.c_ulong(thread_id), ctypes.byref(info)):
        return None
    return info.hwndFocus


def focus_window(hwnd):
    """Donne le focus clavier a hwnd, meme s'il appartient a un autre thread/processus
    (fenetre scrcpy integree) : AttachThreadInput(thread courant, thread de hwnd) +
    SetFocus(hwnd) puis detachement. True si le focus est bien sur hwnd."""
    if not user32 or not hwnd or not is_window(hwnd):
        return False
    ours = current_thread_id()
    theirs = window_thread_id(hwnd)
    attached = False
    try:
        if theirs and theirs != ours:
            attached = bool(user32.AttachThreadInput(ctypes.c_ulong(ours), ctypes.c_ulong(theirs), True))
        user32.SetFocus(ctypes.c_void_p(hwnd))
    finally:
        if attached:
            user32.AttachThreadInput(ctypes.c_ulong(ours), ctypes.c_ulong(theirs), False)
    return focused_window(theirs or ours) == hwnd
