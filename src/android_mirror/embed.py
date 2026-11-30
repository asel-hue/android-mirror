# -*- coding: utf-8 -*-
"""Intégration de la fenêtre scrcpy dans l'application (Win32 SetParent, mixin de ScrcpyGUI)."""

import ctypes
import os
import sys
import threading
import time

from .win32 import (user32, GWL_STYLE, WS_CHILD, WS_VISIBLE, WS_POPUP, WS_CAPTION,
                    WS_THICKFRAME, WS_BORDER, SWP_FRAMECHANGED, SWP_SHOWWINDOW, HWND_TOP)


class EmbedMixin:
    def launch_scrcpy_embedded(self, cmd):
        """Lance scrcpy en mode integre dans l'application"""
        self.log("Lancement dans l’application…", 'info')

        # Basculer vers l'onglet avec la vue integree
        self.notebook.select(self.tab_embed)

        # Arreter uniquement l'instance integree precedente (pas les autres scrcpy :
        # un enregistrement en cours serait coupe et le fichier illisible)
        self.stop_embedded_scrcpy(quiet=True)

        try:
            self.scrcpy_process = self.spawn_scrcpy(cmd)

            self.log(f"Processus scrcpy démarré (PID : {self.scrcpy_process.pid})", 'info')
            self._sync_ui()
            
            # Attendre et capturer la fenetre dans un thread
            threading.Thread(target=self.embed_scrcpy_window, daemon=True).start()
            
        except Exception as e:
            self.log(f"Erreur : {e}", 'error')
    
    def embed_scrcpy_window(self):
        """Trouve et integre la fenetre scrcpy"""
        if sys.platform != 'win32':
            self.log("Le mode intégré n’est disponible que sous Windows", 'warning')
            return
        
        # Obtenir le PID du processus scrcpy
        if not hasattr(self, 'scrcpy_process') or not self.scrcpy_process:
            self.root.after(0, lambda: self.log("Processus scrcpy introuvable", 'warning'))
            return
        
        scrcpy_pid = self.scrcpy_process.pid
        
        # Attendre que la fenetre scrcpy apparaisse (jusqu'a 10 secondes)
        max_attempts = 100
        scrcpy_hwnd = None
        
        # Fonction pour obtenir le PID d'une fenetre
        def get_window_pid(hwnd):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return pid.value
        
        # Obtenir notre propre PID pour l'exclure
        our_pid = os.getpid()
        
        for attempt in range(max_attempts):
            time.sleep(0.1)
            
            # Chercher toutes les fenetres visibles
            results = []
            
            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def enum_callback(hwnd, lparam):
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buff, length + 1)
                        title = buff.value
                        window_pid = get_window_pid(hwnd)
                        
                        # Exclure notre propre application
                        if window_pid == our_pid:
                            return True
                        
                        # Chercher la fenetre scrcpy par le PID du processus qu'on a lance
                        if window_pid == scrcpy_pid:
                            results.append((hwnd, title, window_pid))
                return True
            
            user32.EnumWindows(enum_callback, 0)
            
            if results:
                scrcpy_hwnd = results[0][0]
                break
            
            # Verifier si le processus est toujours en cours (None si "Arreter" clique entre-temps)
            proc = self.scrcpy_process
            if proc is None:
                return
            if proc.poll() is not None:
                self.root.after(0, lambda: self.log("scrcpy s’est fermé", 'error'))
                return
        
        if not scrcpy_hwnd:
            self.root.after(0, lambda: self.log("Fenêtre scrcpy introuvable (délai dépassé)", 'warning'))
            return
        
        self.scrcpy_hwnd = scrcpy_hwnd
        self.root.after(0, lambda: self.attach_window_to_frame(scrcpy_hwnd))
    
    def attach_window_to_frame(self, hwnd):
        """Attache la fenetre scrcpy au frame tkinter"""
        try:
            # Masquer l'etat vide
            self.placeholder.place_forget()
            
            # Obtenir le handle du frame
            frame_hwnd = self.embed_canvas.winfo_id()
            
            self.log(f"Intégration de la fenêtre (HWND : {hwnd})…", 'info')
            
            # Retirer les bordures et le style de la fenetre scrcpy
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            new_style = (style & ~WS_POPUP & ~WS_CAPTION & ~WS_THICKFRAME & ~WS_BORDER) | WS_CHILD | WS_VISIBLE
            user32.SetWindowLongW(hwnd, GWL_STYLE, new_style)
            
            # Reparenter la fenetre
            result = user32.SetParent(hwnd, frame_hwnd)
            
            if result == 0:
                self.log("Erreur : SetParent a échoué", 'error')
                return
            
            # Forcer le rafraichissement du style
            user32.SetWindowPos(hwnd, HWND_TOP, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_SHOWWINDOW | 0x0001 | 0x0002)
            
            # Redimensionner pour remplir le frame
            self.resize_embedded_window()
            
            # Lier le redimensionnement
            self.embed_canvas.bind('<Configure>', lambda e: self.resize_embedded_window())
            
            self.log("scrcpy intégré dans l’application", 'success')
            self._sync_ui()
            
        except Exception as e:
            self.log(f"Erreur d’intégration : {e}", 'error')
    
    def resize_embedded_window(self):
        """Redimensionne la fenetre scrcpy integree"""
        if hasattr(self, 'scrcpy_hwnd') and self.scrcpy_hwnd:
            try:
                width = self.embed_canvas.winfo_width()
                height = self.embed_canvas.winfo_height()
                if width > 1 and height > 1:
                    user32.MoveWindow(self.scrcpy_hwnd, 0, 0, width, height, True)
            except:
                pass
    
    def stop_embedded_scrcpy(self, quiet=False):
        """Arrete scrcpy integre (et seulement lui)"""
        proc = getattr(self, 'scrcpy_process', None)
        self.scrcpy_process = None
        self.scrcpy_hwnd = None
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
