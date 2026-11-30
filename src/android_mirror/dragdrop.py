# -*- coding: utf-8 -*-
"""Glisser-déposer de fichiers depuis l'Explorateur (Win32 via ctypes, sans dépendance).

DragAcceptFiles sur la fenêtre de premier niveau Tk (cadre « wm frame ») et sous-classement
de sa procédure de fenêtre pour traiter WM_DROPFILES. La procédure ne fait que lire les
chemins (DragQueryFileW/DragFinish) et les mettre dans une file ; aucune fonction Tk n'y
est appelée (verrou Tcl détenu par la boucle Tk à ce moment-là). Une boucle `after` du
thread Tk vide la file et appelle le callback.

La fenêtre scrcpy intégrée (SetParent) est d'un autre processus et accepte elle-même les
dépôts (SDL) : ce hook ne s'applique qu'à notre fenêtre et ne la modifie pas.
"""

import ctypes
import sys
from ctypes import wintypes

WM_DROPFILES = 0x0233
WM_COPYDATA = 0x004A
WM_COPYGLOBALDATA = 0x0049
WM_NCDESTROY = 0x0082
GWLP_WNDPROC = -4
MSGFLT_ALLOW = 1
GMEM_MOVEABLE = 0x0002
GMEM_ZEROINIT = 0x0040

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

if sys.platform == 'win32':
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

    # Instances privees : les argtypes ne touchent pas ctypes.windll.user32 (utilise ailleurs)
    _user32 = ctypes.WinDLL('user32', use_last_error=True)
    _shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    if hasattr(_user32, 'SetWindowLongPtrW'):          # 64 bits
        _SetWindowLongPtr = _user32.SetWindowLongPtrW
        _GetWindowLongPtr = _user32.GetWindowLongPtrW
    else:                                               # 32 bits : macros -> *LongW
        _SetWindowLongPtr = _user32.SetWindowLongW
        _GetWindowLongPtr = _user32.GetWindowLongW
    _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _SetWindowLongPtr.restype = ctypes.c_ssize_t
    _GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLongPtr.restype = ctypes.c_ssize_t
    # Premier parametre (WNDPROC precedente) en entier de la taille d'un pointeur : la valeur
    # renvoyee par GetWindowLongPtr peut etre un « handle » de conversion, pas une adresse
    _user32.CallWindowProcW.argtypes = [ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                        WPARAM, LPARAM]
    _user32.CallWindowProcW.restype = LRESULT
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    _user32.SendMessageW.restype = LRESULT
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _ChangeWindowMessageFilterEx = getattr(_user32, 'ChangeWindowMessageFilterEx', None)
    if _ChangeWindowMessageFilterEx is not None:
        _ChangeWindowMessageFilterEx.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.DWORD,
                                                 ctypes.c_void_p]
        _ChangeWindowMessageFilterEx.restype = wintypes.BOOL

    _shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    _shell32.DragAcceptFiles.restype = None
    _shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR,
                                        wintypes.UINT]
    _shell32.DragQueryFileW.restype = wintypes.UINT
    _shell32.DragQueryPoint.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.POINT)]
    _shell32.DragQueryPoint.restype = wintypes.BOOL
    _shell32.DragFinish.argtypes = [ctypes.c_void_p]
    _shell32.DragFinish.restype = None

    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = ctypes.c_void_p
    _kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
else:
    WNDPROC = None

# Procedures de fenetre creees : gardees en vie jusqu'a la fin du processus (si une autre
# sous-classe s'est installee par-dessus, la notre peut encore etre appelee apres uninstall)
_KEEPALIVE = []


class DROPFILES(ctypes.Structure):
    _fields_ = [('pFiles', wintypes.DWORD), ('pt', wintypes.POINT),
                ('fNC', wintypes.BOOL), ('fWide', wintypes.BOOL)]


def read_hdrop(hdrop):
    """(chemins, (x, y) ou None) d'un HDROP ; ne libere pas le handle."""
    count = _shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
    paths = []
    for i in range(count):
        length = _shell32.DragQueryFileW(hdrop, i, None, 0)
        buf = ctypes.create_unicode_buffer(length + 1)
        _shell32.DragQueryFileW(hdrop, i, buf, length + 1)
        paths.append(buf.value)
    pt = wintypes.POINT()
    point = (pt.x, pt.y) if _shell32.DragQueryPoint(hdrop, ctypes.byref(pt)) else None
    return paths, point


def make_hdrop(paths, point=(0, 0)):
    """HGLOBAL contenant une structure DROPFILES (chemins UTF-16, liste double-null).
    Sert aux tests et au diagnostic : le destinataire de WM_DROPFILES le libere (DragFinish)."""
    header = ctypes.sizeof(DROPFILES)
    data = ''.join(p + '\0' for p in paths) + '\0'
    raw = data.encode('utf-16-le')
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, header + len(raw))
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    ptr = _kernel32.GlobalLock(handle)
    try:
        df = DROPFILES(pFiles=header, pt=wintypes.POINT(*point), fNC=False, fWide=True)
        ctypes.memmove(ptr, ctypes.byref(df), header)
        ctypes.memmove(ptr + header, raw, len(raw))
    finally:
        _kernel32.GlobalUnlock(handle)
    return handle


def send_drop(hwnd, paths, post=False):
    """Envoie un WM_DROPFILES synthetique a hwnd (tests / verification)."""
    handle = make_hdrop(paths)
    if post:
        return _user32.PostMessageW(hwnd, WM_DROPFILES, handle, 0)
    return _user32.SendMessageW(hwnd, WM_DROPFILES, handle, 0)


def toplevel_hwnd(root):
    """HWND du cadre Win32 de la fenetre Tk de premier niveau (0 si pas encore cree)."""
    try:
        hwnd = int(root.wm_frame(), 16)
    except Exception:
        hwnd = 0
    if not hwnd:
        try:
            hwnd = _user32.GetParent(root.winfo_id()) or 0
        except Exception:
            hwnd = 0
    return hwnd


class FileDropHandler:
    """Accepte les fichiers deposes sur la fenetre `root` et appelle callback(paths, point)
    dans le thread Tk."""

    POLL_MS = 100

    def __init__(self, root, callback):
        self.root = root
        self.callback = callback
        self.hwnd = 0
        self._proc = None
        self._old = 0
        self._queue = []        # list.append/pop : atomiques sous le GIL
        self._poll_job = None
        self.errors = []

    @property
    def installed(self):
        return bool(self._proc)

    def install(self):
        """Installe le hook ; False si indisponible (autre OS, fenetre non creee)."""
        if sys.platform != 'win32' or self.installed:
            return self.installed
        self.root.update_idletasks()
        hwnd = toplevel_hwnd(self.root)
        if not hwnd or not _user32.IsWindow(hwnd):
            return False
        proc = WNDPROC(self._wndproc)
        _KEEPALIVE.append(proc)
        ctypes.set_last_error(0)
        old = _SetWindowLongPtr(hwnd, GWLP_WNDPROC, ctypes.cast(proc, ctypes.c_void_p).value)
        if not old:
            err = ctypes.get_last_error()
            if err:
                self.errors.append(f"SetWindowLongPtrW : erreur {err}")
                return False
        self.hwnd, self._proc, self._old = hwnd, proc, old
        # Application lancee en administrateur : laisser passer les messages de l'Explorateur
        # (UIPI). Sans effet ni erreur pour un processus normal.
        if _ChangeWindowMessageFilterEx is not None:
            for msg in (WM_DROPFILES, WM_COPYDATA, WM_COPYGLOBALDATA):
                try:
                    _ChangeWindowMessageFilterEx(hwnd, msg, MSGFLT_ALLOW, None)
                except Exception:
                    pass
        _shell32.DragAcceptFiles(hwnd, True)
        self._schedule_poll()
        return True

    def uninstall(self):
        """Restaure la procedure d'origine (si personne ne s'est installe par-dessus)."""
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        self._detach()

    def _detach(self):
        if not self._proc:
            return
        hwnd, proc, old = self.hwnd, self._proc, self._old
        self._proc = None
        if _user32.IsWindow(hwnd):
            try:
                _shell32.DragAcceptFiles(hwnd, False)
            except Exception:
                pass
            current = _GetWindowLongPtr(hwnd, GWLP_WNDPROC)
            if current == ctypes.cast(proc, ctypes.c_void_p).value:
                _SetWindowLongPtr(hwnd, GWLP_WNDPROC, old)
            # sinon : une autre sous-classe nous enchaine encore ; proc reste dans _KEEPALIVE
            # et continue de deleguer a l'ancienne procedure

    def _wndproc(self, hwnd, msg, wparam, lparam):
        old = self._old
        try:
            if msg == WM_DROPFILES and self._proc is not None:
                try:
                    paths, point = read_hdrop(wparam)
                finally:
                    _shell32.DragFinish(wparam)
                if paths:
                    self._queue.append((paths, point))
                return 0
            if msg == WM_NCDESTROY and self._proc is not None:
                # Fenetre detruite sans uninstall : remettre la procedure d'origine
                self._proc = None
                _SetWindowLongPtr(hwnd, GWLP_WNDPROC, old)
        except Exception as e:  # jamais d'exception hors de la procedure de fenetre
            try:
                self.errors.append(repr(e))
            except Exception:
                pass
        return _user32.CallWindowProcW(old, hwnd, msg, wparam, lparam)

    def _schedule_poll(self):
        try:
            self._poll_job = self.root.after(self.POLL_MS, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self):
        self._poll_job = None
        while self._queue:
            paths, point = self._queue.pop(0)
            try:
                self.callback(paths, point)
            except Exception:
                self.root.report_callback_exception(*sys.exc_info())
        try:
            if not self.root.winfo_exists():
                return
            # Cadre Win32 recree par Tk (ou detruit : WM_NCDESTROY) : se reinstaller dessus
            hwnd = toplevel_hwnd(self.root)
            if hwnd and (self._proc is None or hwnd != self.hwnd):
                self._detach()
                if self.install():
                    return              # install() a replanifie la boucle
        except Exception:
            return
        self._schedule_poll()
