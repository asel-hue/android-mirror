# -*- coding: utf-8 -*-
"""Point d'entrée : DPI, icône, journal de plantage et boucle Tk."""

import ctypes
import os
import sys
import tkinter as tk
from tkinter import messagebox
from datetime import datetime

from . import paths
from .paths import DATA_FOLDER_NAME, resource_path
from .app import ScrcpyGUI
from .theme import enable_dpi_awareness


def _write_crash_log(text):
    """Ecrit l'erreur dans AndroidMirror_data/logs (en --windowed il n'y a pas de console)."""
    log_dir = os.path.join(paths.app_dir(), DATA_FOLDER_NAME, "logs")
    try:
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "erreurs.log")
        with open(path, 'a', encoding='utf-8') as f:
            f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} ===\n{text}")
        return path
    except OSError:
        return None


def apply_app_icon(root):
    """Icone de la fenetre, des dialogues et de la barre des taches."""
    ico = resource_path('icon.ico')
    if os.path.exists(ico):
        try:
            root.iconbitmap(default=ico)  # default= : s'applique aussi aux Toplevel (Wi-Fi...)
        except tk.TclError:
            pass


def main():
    import traceback
    if sys.platform == 'win32':
        # Identite propre dans la barre des taches (sinon regroupee sous l'icone de Python)
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AndroidMirror.App")
        except Exception:
            pass
    enable_dpi_awareness()      # OBLIGATOIREMENT avant tk.Tk()
    root = tk.Tk()
    apply_app_icon(root)

    def report(exc, val, tb):
        text = ''.join(traceback.format_exception(exc, val, tb))
        path = _write_crash_log(text)
        try:
            messagebox.showerror("Erreur inattendue",
                                 f"{val}\n\nDétails : {path or 'journal indisponible'}", parent=root)
        except Exception:
            pass
    root.report_callback_exception = report  # exceptions dans les callbacks Tk

    try:
        app = ScrcpyGUI(root)
    except Exception:
        report(*sys.exc_info())  # crash au demarrage : message au lieu d'une fermeture muette
        root.destroy()
        return None
    root.mainloop()
    return app
