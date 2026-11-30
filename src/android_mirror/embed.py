# -*- coding: utf-8 -*-
"""Intégration de la fenêtre scrcpy dans l'application (Win32 SetParent, mixin de ScrcpyGUI).

- Taille : scrcpy redimensionne lui-même sa fenêtre quand l'orientation de la vidéo change
  (rotation du téléphone, MOD+Gauche/Droite). Une surveillance légère (toutes les
  WATCH_MS ms pendant le miroir) recale la fenêtre sur toute la zone d'affichage
  (MoveWindow) et redessine le canevas pour effacer les restes de l'ancienne image ;
  scrcpy centre lui-même l'image (bandes noires) dans sa fenêtre.
- Clavier : la fenêtre scrcpy est l'enfant d'une fenêtre d'un autre processus ; le focus
  clavier restait dans Tk. Un clic dans le miroir (WM_PARENTNOTIFY reçu par le canevas)
  ou l'affichage de l'onglet Écran donne le focus à scrcpy (AttachThreadInput + SetFocus) ;
  un clic ailleurs dans l'application le rend à Tk. Tant que scrcpy a le focus, les
  touches vont à scrcpy : les raccourcis Ctrl de l'application ne les interceptent pas.
"""

import ctypes
import os
import sys
import threading
import time
import tkinter as tk

from . import win32
from .win32 import (user32, GWL_STYLE, WS_CHILD, WS_VISIBLE, WS_POPUP, WS_CAPTION,
                    WS_THICKFRAME, WS_BORDER, SWP_FRAMECHANGED, SWP_SHOWWINDOW, HWND_TOP)

WATCH_MS = 300
WM_PARENTNOTIFY = 0x0210
WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN = 0x0201, 0x0204, 0x0207


def embed_geometry_ok(rect, width, height, parent, expected_parent, style):
    """True si la fenêtre intégrée occupe exactement la zone (0, 0, width, height) de son
    parent attendu, en fenêtre enfant (rect = window_rect_in_parent)."""
    if not rect or parent != expected_parent:
        return False
    if not style & WS_CHILD or style & (WS_CAPTION | WS_THICKFRAME):
        return False
    return tuple(rect) == (0, 0, width, height)


class ParentNotifyHook:
    """Sous-classe la procédure de fenêtre du canevas pour détecter un clic dans la fenêtre
    enfant scrcpy (WM_PARENTNOTIFY + WM_*BUTTONDOWN). Le rappel ne fait que du Win32
    (aucun appel Tk : la procédure peut être appelée pendant la boucle Tk)."""

    def __init__(self, on_click):
        self.on_click = on_click
        self.hwnd = 0
        self._proc = None
        self._old = 0
        self.errors = []

    def install(self, hwnd):
        if sys.platform != 'win32' or not hwnd or self._proc is not None:
            return self._proc is not None
        from . import dragdrop as dd
        proc = dd.WNDPROC(self._wndproc)
        dd._KEEPALIVE.append(proc)
        old = dd._SetWindowLongPtr(hwnd, dd.GWLP_WNDPROC, ctypes.cast(proc, ctypes.c_void_p).value)
        if not old:
            return False
        self.hwnd, self._proc, self._old = hwnd, proc, old
        return True

    def uninstall(self):
        if self._proc is None:
            return
        from . import dragdrop as dd
        hwnd, proc, old = self.hwnd, self._proc, self._old
        self._proc = None
        if dd._user32.IsWindow(hwnd):
            if dd._GetWindowLongPtr(hwnd, dd.GWLP_WNDPROC) == ctypes.cast(proc, ctypes.c_void_p).value:
                dd._SetWindowLongPtr(hwnd, dd.GWLP_WNDPROC, old)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        from . import dragdrop as dd
        try:
            if (msg == WM_PARENTNOTIFY and self._proc is not None
                    and (wparam & 0xFFFF) in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN)):
                self.on_click()
        except Exception as e:  # jamais d'exception hors de la procédure de fenêtre
            try:
                self.errors.append(repr(e))
            except Exception:
                pass
        return dd._user32.CallWindowProcW(self._old, hwnd, msg, wparam, lparam)


class EmbedMixin:
    def launch_scrcpy_embedded(self, cmd, own_console=False):
        """Lance scrcpy en mode integre dans l'application ; retourne le processus (ou None).
        own_console=True : arret propre possible par Ctrl+C (enregistrement)."""
        self.log("Lancement dans l’application…", 'info')

        # Basculer vers l'onglet avec la vue integree
        self.notebook.select(self.tab_embed)

        # Arreter uniquement l'instance integree precedente (pas les autres scrcpy :
        # un enregistrement en cours serait coupe et le fichier illisible)
        self.stop_embedded_scrcpy(quiet=True)

        try:
            self.scrcpy_process = self.spawn_scrcpy(cmd, own_console=own_console)

            self.log(f"Processus scrcpy démarré (PID : {self.scrcpy_process.pid})", 'info')
            self._sync_ui()

            # Attendre et capturer la fenetre dans un thread
            threading.Thread(target=self.embed_scrcpy_window, daemon=True).start()
            return self.scrcpy_process
        except Exception as e:
            self.log(f"Erreur : {e}", 'error')
            return None

    def embed_scrcpy_window(self):
        """Trouve et integre la fenetre scrcpy"""
        if sys.platform != 'win32':
            self.log("Le mode intégré n’est disponible que sous Windows", 'warning')
            return

        proc = getattr(self, 'scrcpy_process', None)
        if not proc:
            self.root.after(0, lambda: self.log("Processus scrcpy introuvable", 'warning'))
            return

        scrcpy_pid = proc.pid
        our_pid = os.getpid()
        scrcpy_hwnd = None

        def get_window_pid(hwnd):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return pid.value

        # Attendre que la fenetre scrcpy apparaisse (jusqu'a 10 secondes)
        for _attempt in range(100):
            time.sleep(0.1)
            results = []

            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def enum_callback(hwnd, lparam):
                if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
                    window_pid = get_window_pid(hwnd)
                    if window_pid != our_pid and window_pid == scrcpy_pid:
                        results.append(hwnd)
                return True

            user32.EnumWindows(enum_callback, 0)
            if results:
                scrcpy_hwnd = results[0]
                break

            # Processus remplace ("Arreter" ou relance) ou termine entre-temps
            if getattr(self, 'scrcpy_process', None) is not proc:
                return
            if proc.poll() is not None:
                self.root.after(0, lambda: self.log("scrcpy s’est fermé", 'error'))
                return

        if not scrcpy_hwnd:
            self.root.after(0, lambda: self.log("Fenêtre scrcpy introuvable (délai dépassé)", 'warning'))
            return
        if getattr(self, 'scrcpy_process', None) is not proc:
            return

        self.scrcpy_hwnd = scrcpy_hwnd
        self.root.after(0, lambda: self.attach_window_to_frame(scrcpy_hwnd))

    def _apply_child_style(self, hwnd):
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        new_style = (style & ~WS_POPUP & ~WS_CAPTION & ~WS_THICKFRAME & ~WS_BORDER) | WS_CHILD | WS_VISIBLE
        user32.SetWindowLongW(hwnd, GWL_STYLE, new_style)

    def attach_window_to_frame(self, hwnd):
        """Attache la fenetre scrcpy au frame tkinter"""
        try:
            self.placeholder.place_forget()
            frame_hwnd = self.embed_canvas.winfo_id()
            self.log(f"Intégration de la fenêtre (HWND : {hwnd})…", 'info')

            # Retirer les bordures et le style de la fenetre scrcpy
            self._apply_child_style(hwnd)

            # Reparenter la fenetre
            if user32.SetParent(hwnd, frame_hwnd) == 0:
                self.log("Erreur : SetParent a échoué", 'error')
                return

            # Forcer le rafraichissement du style
            user32.SetWindowPos(hwnd, HWND_TOP, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_SHOWWINDOW | 0x0001 | 0x0002)

            self.resize_embedded_window()
            self.embed_canvas.bind('<Configure>', lambda e: self.resize_embedded_window())
            self._install_mirror_focus()
            self._start_embed_watch()

            self.log("scrcpy intégré dans l’application", 'success')
            self._sync_ui()
            self.focus_mirror()
        except Exception as e:
            self.log(f"Erreur d’intégration : {e}", 'error')

    def resize_embedded_window(self):
        """Redimensionne la fenetre scrcpy integree sur toute la zone, puis redessine le
        canevas (efface les restes d'une image plus grande / decalee)."""
        hwnd = getattr(self, 'scrcpy_hwnd', None)
        if not hwnd:
            return
        try:
            width = self.embed_canvas.winfo_width()
            height = self.embed_canvas.winfo_height()
            if width > 1 and height > 1:
                win32.move_window(hwnd, 0, 0, width, height)
                win32.redraw(self.embed_canvas.winfo_id())
        except Exception:
            pass

    # --- Surveillance de la taille (rotation) ---

    def _start_embed_watch(self):
        if getattr(self, '_embed_watch_job', None) is None:
            self._embed_watch_job = self.root.after(WATCH_MS, self._embed_watch)

    def _embed_watch(self):
        """Toutes les WATCH_MS ms pendant le miroir : si scrcpy a deplace / redimensionne sa
        fenetre (changement d'orientation) ou remis un style de fenetre principale, la
        recaler sur la zone d'affichage."""
        self._embed_watch_job = None
        hwnd = getattr(self, 'scrcpy_hwnd', None)
        proc = getattr(self, 'scrcpy_process', None)
        if not hwnd or proc is None or proc.poll() is not None or not win32.is_window(hwnd):
            return
        try:
            canvas = self.embed_canvas.winfo_id()
            width, height = self.embed_canvas.winfo_width(), self.embed_canvas.winfo_height()
            rect = win32.window_rect_in_parent(hwnd, canvas)
            parent = win32.get_parent(hwnd)
            style = win32.get_style(hwnd)
            if width > 1 and height > 1 and not embed_geometry_ok(rect, width, height, parent,
                                                                    canvas, style):
                self._embed_fixes = getattr(self, '_embed_fixes', 0) + 1
                if parent != canvas:
                    user32.SetParent(hwnd, canvas)
                if not style & WS_CHILD or style & (WS_CAPTION | WS_THICKFRAME):
                    self._apply_child_style(hwnd)
                self.resize_embedded_window()
        except (tk.TclError, OSError):
            return
        self._embed_watch_job = self.root.after(WATCH_MS, self._embed_watch)

    # --- Focus clavier ---

    def _install_mirror_focus(self):
        if getattr(self, '_focus_hook', None) is None:
            self._focus_hook = ParentNotifyHook(self._on_mirror_clicked)
            self.root.bind_all('<Button-1>', self._on_app_click, add='+')
            self.notebook.bind('<<NotebookTabChanged>>', self._on_tab_changed, add='+')
        self._focus_hook.install(self.embed_canvas.winfo_id())

    def _on_mirror_clicked(self):
        """Clic dans la fenetre scrcpy (procedure de fenetre du canevas : Win32 uniquement)."""
        hwnd = getattr(self, 'scrcpy_hwnd', None)
        if hwnd:
            self._mirror_focused = win32.focus_window(hwnd)

    def focus_mirror(self):
        """Donne le focus clavier a la fenetre scrcpy integree. True si c'est le cas."""
        hwnd = getattr(self, 'scrcpy_hwnd', None)
        if not hwnd or self._mirror_state() != 'attached':
            return False
        self._mirror_focused = win32.focus_window(hwnd)
        return self._mirror_focused

    def release_mirror_focus(self, widget=None):
        """Rend le focus clavier a Tk (clic ailleurs dans l'application)."""
        if not getattr(self, '_mirror_focused', False):
            return
        self._mirror_focused = False
        try:
            win32.focus_window(self.root.winfo_id())
            (widget or self.root).focus_set()
        except tk.TclError:
            pass

    def _on_app_click(self, event):
        try:
            if event.widget is not self.embed_canvas:
                self.release_mirror_focus(event.widget)
        except Exception:
            pass

    def _on_tab_changed(self, _event=None):
        try:
            if self.notebook.select() == str(self.tab_embed):
                self.root.after(50, self.focus_mirror)
            else:
                self.release_mirror_focus()
        except tk.TclError:
            pass

    def stop_embedded_scrcpy(self, quiet=False):
        """Arrete scrcpy integre (et seulement lui). S'il enregistre : arret propre
        (fichier finalise) sans relance du miroir."""
        proc = getattr(self, 'scrcpy_process', None)
        if (proc is not None and proc is getattr(self, 'record_process', None)
                and proc.poll() is None):
            if not quiet:
                self.stop_recording(relaunch=False)
                return
        self.scrcpy_process = None
        self.scrcpy_hwnd = None
        self._mirror_focused = False
        if proc and proc.poll() is None:
            proc.am_stopped_by_user = True  # pas d'avertissement "code 1" : arret volontaire
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            if not quiet:
                self.log("scrcpy arrêté", 'info')
        self._sync_ui()
