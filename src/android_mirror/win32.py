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
