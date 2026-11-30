#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SCRCPY GUI - Interface graphique Python/Tkinter
Controlez votre appareil Android depuis Windows avec une interface moderne.
Inclut un systeme de diagnostic des erreurs et de mise a jour automatique.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, font as tkfont
import subprocess
import threading
import os
import sys
import re
import json
import hashlib
import ipaddress
import urllib.request
import urllib.error
import zipfile
import shutil
import tempfile
import time
import ctypes
from datetime import datetime

# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
COLORS = {
    # Fonds
    'bg':            '#202020',  # fond de fenêtre (couche "Mica")
    'surface':       '#2B2B2B',  # surface 1 : cartes, onglet actif
    'surface2':      '#323232',  # surface 2 : survol de ligne, zones imbriquées
    'field':         '#1C1C1C',  # champs, Text, Listbox, journal
    'statusbar':     '#1A1A1A',  # barre d'état
    'border':        '#3D3D3D',  # bordure de carte / champ
    'border_strong': '#4A4A4A',  # bordure de bouton
    # Texte (contrastes mesurés WCAG sur bg / surface / surface2)
    'text':          '#FFFFFF',  # 16.3 / 14.2 / 12.8
    'text2':         '#C8C8C8',  # 9.7 / 8.5 / 7.7
    'text_disabled': '#9A9A9A',  # 5.8 / 5.0 / 4.6
    # Accent (bleu Windows 11 sombre)
    'accent':          '#60CDFF',
    'accent_hover':    '#5BBBE8',
    'accent_pressed':  '#4FA8D1',
    'on_accent':       '#000000',  # 11.7 sur accent
    # Boutons standard
    'btn':           '#373737',
    'btn_hover':     '#3F3F3F',
    'btn_pressed':   '#303030',
    'btn_disabled':  '#2B2B2B',
    # Danger
    'danger':          '#C42B1C',  # texte blanc 5.7
    'danger_hover':    '#D13A2B',  # 4.8
    'danger_pressed':  '#A32317',  # 7.5
    # Sémantique (texte / icônes sur fond sombre)
    'success':       '#6CCB5F',
    'warning':       '#FCE100',
    'error':         '#FF99A4',
    'info':          '#99EBFF',
    'rec':           '#FF4D4F',
    # Fonds d'InfoBar (texte blanc >= 11:1)
    'success_bg':    '#393D1B',
    'warning_bg':    '#433519',
    'error_bg':      '#442726',
    'info_bg':       '#2B3A44',
    # Sélection texte
    'select_bg':     '#0F6CBD',
    'select_fg':     '#FFFFFF',
}


# ---------------------------------------------------------------------------
# DPI - à appeler AVANT tk.Tk()
# ---------------------------------------------------------------------------
def enable_dpi_awareness():
    """Rend le processus DPI-aware (net à 125/150/200 %). Retourne True si OK."""
    if sys.platform != 'win32':
        return False
    import ctypes
    try:
        # 2 = PROCESS_PER_MONITOR_DPI_AWARE (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # Vista+ (system aware)
        return True
    except Exception:
        return False


def set_dark_titlebar(root):
    """Barre de titre sombre Windows 10 20H1+/11 (DWMWA_USE_IMMERSIVE_DARK_MODE)."""
    if sys.platform != 'win32':
        return
    import ctypes
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1)
        for attr in (20, 19):  # 20 = Win11/10 20H1+, 19 = anciennes builds
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass


def _pick_family(root, *candidates):
    families = set(tkfont.families(root))
    for name in candidates:
        if name in families:
            return name
    return 'TkDefaultFont'


# ---------------------------------------------------------------------------
# Thème
# ---------------------------------------------------------------------------
def apply_theme(root, colors=COLORS):
    """Configure ttk.Style (clam) + options des widgets tk classiques.

    Retourne un dict {'style', 'fonts', 'px'} :
      - fonts : polices nommées (body, small, strong, section, title, mono, icon)
      - px(n) : convertit une valeur en px "96 dpi" vers l'échelle courante.
    """
    c = colors

    # --- Échelle DPI cohérente -------------------------------------------
    dpi = root.winfo_fpixels('1i')            # 96 à 100 %, 144 à 150 %...
    root.tk.call('tk', 'scaling', dpi / 72.0)  # 1 pt = 1/72 po -> polices nettes
    scale = dpi / 96.0

    def px(n):
        return max(1, int(round(n * scale))) if n else 0

    # --- Typographie -----------------------------------------------------
    ui = _pick_family(root, 'Segoe UI Variable Text', 'Segoe UI')
    ui_display = _pick_family(root, 'Segoe UI Variable Display', 'Segoe UI')
    mono = _pick_family(root, 'Cascadia Mono', 'Consolas', 'Courier New')
    icon = _pick_family(root, 'Segoe Fluent Icons', 'Segoe MDL2 Assets')
    fonts = {
        'body':    tkfont.Font(root, family=ui, size=10),
        'small':   tkfont.Font(root, family=ui, size=9),
        'strong':  tkfont.Font(root, family=ui, size=10, weight='bold'),
        'section': tkfont.Font(root, family=ui_display, size=12, weight='bold'),
        'title':   tkfont.Font(root, family=ui_display, size=18, weight='bold'),
        'mono':    tkfont.Font(root, family=mono, size=10),
        'icon':    tkfont.Font(root, family=icon, size=12),
        'icon_lg': tkfont.Font(root, family=icon, size=32),
    }
    # Polices par défaut Tk (dialogues, menus, Text sans police explicite)
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
        try:
            tkfont.nametofont(name).configure(family=ui, size=10)
        except tk.TclError:
            pass
    try:
        tkfont.nametofont('TkFixedFont').configure(family=mono, size=10)
    except tk.TclError:
        pass

    style = ttk.Style(root)
    style.theme_use('clam')
    root.configure(bg=c['bg'])

    # --- Base commune ----------------------------------------------------
    style.configure('.',
                    background=c['bg'], foreground=c['text'],
                    fieldbackground=c['field'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'],
                    troughcolor=c['field'], focuscolor=c['accent'],
                    selectbackground=c['select_bg'], selectforeground=c['select_fg'],
                    insertcolor=c['text'], arrowcolor=c['text2'],
                    font=fonts['body'], relief='flat')
    style.map('.', foreground=[('disabled', c['text_disabled'])])

    # --- Cadres ----------------------------------------------------------
    style.configure('TFrame', background=c['bg'])
    style.configure('Card.TFrame', background=c['surface'], relief='solid',
                    borderwidth=1, bordercolor=c['border'],
                    lightcolor=c['surface'], darkcolor=c['surface'])
    style.configure('CardBody.TFrame', background=c['surface'], borderwidth=0)
    style.configure('Inset.TFrame', background=c['surface2'])
    style.configure('Placeholder.TFrame', background=c['field'])
    style.configure('StatusBar.TFrame', background=c['statusbar'])
    for kind in ('success', 'warning', 'error', 'info'):
        style.configure(f'InfoBar.{kind}.TFrame', background=c[f'{kind}_bg'],
                        relief='solid', borderwidth=1, bordercolor=c['border'],
                        lightcolor=c[f'{kind}_bg'], darkcolor=c[f'{kind}_bg'])

    # --- Libellés --------------------------------------------------------
    def labels(prefix, bg):
        style.configure(f'{prefix}TLabel', background=bg, foreground=c['text'])
        style.configure(f'{prefix}Muted.TLabel', background=bg,
                        foreground=c['text2'], font=fonts['small'])
        style.configure(f'{prefix}Section.TLabel', background=bg,
                        foreground=c['text'], font=fonts['section'])
        style.configure(f'{prefix}Strong.TLabel', background=bg,
                        foreground=c['text'], font=fonts['strong'])
        style.configure(f'{prefix}Mono.TLabel', background=bg,
                        foreground=c['text2'], font=fonts['mono'])
        style.configure(f'{prefix}Icon.TLabel', background=bg,
                        foreground=c['text2'], font=fonts['icon'])
        for kind in ('success', 'warning', 'error', 'info'):
            style.configure(f'{prefix}{kind.capitalize()}.TLabel', background=bg,
                            foreground=c[kind], font=fonts['strong'])
    labels('', c['bg'])
    labels('Card.', c['surface'])
    labels('Status.', c['statusbar'])
    style.configure('Title.TLabel', background=c['bg'], foreground=c['text'],
                    font=fonts['title'])
    style.configure('Rec.TLabel', background=c['statusbar'],
                    foreground=c['rec'], font=fonts['strong'])
    style.configure('Placeholder.TLabel', background=c['field'],
                    foreground=c['text2'], font=fonts['section'])
    style.configure('Placeholder.Muted.TLabel', background=c['field'],
                    foreground=c['text2'], font=fonts['body'])
    style.configure('PlaceholderIcon.TLabel', background=c['field'],
                    foreground=c['text_disabled'], font=fonts['icon_lg'])
    for kind in ('success', 'warning', 'error', 'info'):
        style.configure(f'InfoBar.{kind}.TLabel', background=c[f'{kind}_bg'],
                        foreground=c['text'])
        style.configure(f'InfoBarIcon.{kind}.TLabel', background=c[f'{kind}_bg'],
                        foreground=c[kind], font=fonts['icon'])

    # --- Boutons ---------------------------------------------------------
    pad = (px(14), px(6))
    style.configure('TButton', background=c['btn'], foreground=c['text'],
                    bordercolor=c['border_strong'], lightcolor=c['btn'],
                    darkcolor=c['btn'], focuscolor=c['btn'], focusthickness=0,
                    padding=pad, anchor='center', relief='flat', borderwidth=1)
    style.map('TButton',
              background=[('disabled', c['btn_disabled']), ('pressed', c['btn_pressed']),
                          ('active', c['btn_hover'])],
              lightcolor=[('disabled', c['btn_disabled']), ('pressed', c['btn_pressed']),
                          ('active', c['btn_hover'])],
              darkcolor=[('disabled', c['btn_disabled']), ('pressed', c['btn_pressed']),
                         ('active', c['btn_hover'])],
              bordercolor=[('disabled', c['border']), ('focus', c['accent'])],
              foreground=[('disabled', c['text_disabled']), ('pressed', c['text2'])])

    def filled(name, base, hover, pressed, fg):
        style.configure(name, background=base, foreground=fg, bordercolor=base,
                        lightcolor=base, darkcolor=base, focuscolor=base,
                        font=fonts['strong'], padding=pad)
        states = [('disabled', c['btn_disabled']), ('pressed', pressed), ('active', hover)]
        style.map(name, background=states, lightcolor=states, darkcolor=states,
                  bordercolor=[('disabled', c['border']), ('focus', c['text']),
                               ('pressed', pressed), ('active', hover)],
                  foreground=[('disabled', c['text_disabled'])])
    filled('Accent.TButton', c['accent'], c['accent_hover'], c['accent_pressed'], c['on_accent'])
    filled('Danger.TButton', c['danger'], c['danger_hover'], c['danger_pressed'], '#FFFFFF')

    def ghost(name, bg):
        style.configure(name, background=bg, foreground=c['text'], bordercolor=bg,
                        lightcolor=bg, darkcolor=bg, focuscolor=bg, padding=pad)
        st = [('disabled', bg), ('pressed', c['btn_pressed']), ('active', c['btn_hover'])]
        style.map(name, background=st, lightcolor=st, darkcolor=st,
                  bordercolor=[('focus', c['accent']), ('pressed', c['btn_pressed']),
                               ('active', c['btn_hover'])],
                  foreground=[('disabled', c['text_disabled']), ('pressed', c['text2'])])
    ghost('Ghost.TButton', c['surface'])      # dans les cartes (cas le plus fréquent)
    ghost('Page.Ghost.TButton', c['bg'])      # sur le fond de page
    ghost('Status.Ghost.TButton', c['statusbar'])
    # Lien hypertexte
    style.configure('Link.TButton', background=c['surface'], foreground=c['accent'],
                    bordercolor=c['surface'], lightcolor=c['surface'],
                    darkcolor=c['surface'], padding=(px(4), px(2)))
    style.map('Link.TButton', foreground=[('pressed', c['accent_pressed']),
                                          ('active', c['accent_hover'])],
              background=[('active', c['surface'])])
    # Bouton icône seule (Segoe Fluent Icons) - variantes Ghost
    for name, bg in (('Icon.TButton', c['surface']), ('Page.Icon.TButton', c['bg'])):
        style.configure(name, background=bg, foreground=c['text'], bordercolor=bg,
                        lightcolor=bg, darkcolor=bg, font=fonts['icon'],
                        # width negatif = largeur MINIMALE : le glyphe garde sa vraie largeur
                        # (width=2 se base sur le "0" de la police d'icones, trop etroit -> tronque)
                        padding=(px(8), px(6)), width=-1, anchor='center')
        st = [('pressed', c['btn_pressed']), ('active', c['btn_hover'])]
        style.map(name, background=st, lightcolor=st, darkcolor=st,
                  bordercolor=st, foreground=[('disabled', c['text_disabled'])])

    # --- Cases à cocher / radios ----------------------------------------
    for name, bg in (('TCheckbutton', c['surface']), ('Page.TCheckbutton', c['bg']),
                     ('TRadiobutton', c['surface']), ('Page.TRadiobutton', c['bg'])):
        style.configure(name, background=bg, foreground=c['text'],
                        indicatorbackground=c['field'], indicatorforeground=c['on_accent'],
                        upperbordercolor=c['text2'], lowerbordercolor=c['text2'],
                        indicatormargin=(0, 0, px(8), 0), indicatorsize=px(14),
                        focuscolor=bg, padding=(0, px(4)))
        style.map(name,
                  background=[('active', bg)],
                  foreground=[('disabled', c['text_disabled'])],
                  indicatorbackground=[('disabled', c['btn_disabled']),
                                       ('selected', c['accent']),
                                       ('active', c['surface2'])],
                  upperbordercolor=[('disabled', c['border']), ('selected', c['accent'])],
                  lowerbordercolor=[('disabled', c['border']), ('selected', c['accent'])])

    # --- Champs ----------------------------------------------------------
    field_pad = (px(8), px(5))
    style.configure('TEntry', fieldbackground=c['field'], foreground=c['text'],
                    bordercolor=c['border'], lightcolor=c['field'], darkcolor=c['field'],
                    insertcolor=c['text'], padding=field_pad)
    style.map('TEntry',
              bordercolor=[('focus', c['accent']), ('hover', c['border_strong'])],
              lightcolor=[('focus', c['accent'])],
              fieldbackground=[('disabled', c['btn_disabled']), ('readonly', c['surface2'])],
              foreground=[('disabled', c['text_disabled'])])

    style.configure('TCombobox', fieldbackground=c['field'], background=c['btn'],
                    foreground=c['text'], bordercolor=c['border'],
                    lightcolor=c['field'], darkcolor=c['field'], arrowcolor=c['text2'],
                    insertcolor=c['text'], padding=field_pad, arrowsize=px(12))
    style.map('TCombobox',
              fieldbackground=[('disabled', c['btn_disabled']), ('readonly', c['field'])],
              background=[('pressed', c['btn_pressed']), ('active', c['btn_hover'])],
              bordercolor=[('focus', c['accent']), ('hover', c['border_strong'])],
              lightcolor=[('focus', c['accent'])],
              arrowcolor=[('disabled', c['text_disabled']), ('active', c['text'])],
              foreground=[('disabled', c['text_disabled'])],
              selectbackground=[('readonly', c['field'])],
              selectforeground=[('readonly', c['text'])])
    # Liste déroulante (widget tk.Listbox interne du Combobox)
    root.option_add('*TCombobox*Listbox.background', c['surface2'])
    root.option_add('*TCombobox*Listbox.foreground', c['text'])
    root.option_add('*TCombobox*Listbox.selectBackground', c['select_bg'])
    root.option_add('*TCombobox*Listbox.selectForeground', c['select_fg'])
    root.option_add('*TCombobox*Listbox.font', fonts['body'])
    root.option_add('*TCombobox*Listbox.borderWidth', 0)
    root.option_add('*TCombobox*Listbox.relief', 'flat')

    style.configure('TSpinbox', fieldbackground=c['field'], background=c['btn'],
                    foreground=c['text'], bordercolor=c['border'], arrowcolor=c['text2'],
                    lightcolor=c['field'], darkcolor=c['field'], padding=field_pad)
    style.map('TSpinbox', bordercolor=[('focus', c['accent'])])

    # --- Barres de défilement -------------------------------------------
    for orient in ('Vertical', 'Horizontal'):
        name = f'{orient}.TScrollbar'
        style.configure(name, background=c['btn'], troughcolor=c['bg'],
                        bordercolor=c['bg'], lightcolor=c['btn'], darkcolor=c['btn'],
                        arrowcolor=c['text2'], gripcount=0, arrowsize=px(12),
                        relief='flat')
        style.map(name,
                  background=[('pressed', c['text_disabled']), ('active', c['border_strong'])],
                  lightcolor=[('pressed', c['text_disabled']), ('active', c['border_strong'])],
                  darkcolor=[('pressed', c['text_disabled']), ('active', c['border_strong'])],
                  arrowcolor=[('disabled', c['border']), ('active', c['text'])])

    # --- Onglets ---------------------------------------------------------
    style.configure('TNotebook', background=c['bg'], borderwidth=0,
                    bordercolor=c['border'], lightcolor=c['bg'], darkcolor=c['bg'],
                    tabmargins=(0, px(4), 0, 0))
    style.configure('TNotebook.Tab', background=c['bg'], foreground=c['text2'],
                    bordercolor=c['bg'], lightcolor=c['bg'], darkcolor=c['bg'],
                    padding=(px(16), px(8)), font=fonts['body'], focuscolor=c['bg'])
    style.map('TNotebook.Tab',
              background=[('selected', c['surface']), ('active', c['surface2'])],
              foreground=[('selected', c['text']), ('active', c['text'])],
              bordercolor=[('selected', c['border']), ('active', c['surface2'])],
              # Onglet actif = même surface que le panneau + texte blanc gras
              # (lightcolor accent = fin liseré haut, discret sous clam)
              lightcolor=[('selected', c['accent']), ('active', c['surface2'])],
              darkcolor=[('selected', c['surface'])],
              font=[('selected', fonts['strong'])],
              expand=[('selected', (0, px(2), 0, 0))])

    # --- Barre de progression -------------------------------------------
    style.configure('Horizontal.TProgressbar', background=c['accent'],
                    troughcolor=c['surface2'], bordercolor=c['surface2'],
                    lightcolor=c['accent'], darkcolor=c['accent'], thickness=px(4))

    # --- Labelframe ------------------------------------------------------
    style.configure('TLabelframe', background=c['surface'], bordercolor=c['border'],
                    lightcolor=c['surface'], darkcolor=c['surface'], relief='solid',
                    borderwidth=1, padding=px(12))
    style.configure('TLabelframe.Label', background=c['surface'],
                    foreground=c['text2'], font=fonts['strong'])

    # --- Séparateur / Treeview ------------------------------------------
    style.configure('TSeparator', background=c['border'])
    style.configure('Treeview', background=c['field'], fieldbackground=c['field'],
                    foreground=c['text'], bordercolor=c['border'], lightcolor=c['field'],
                    darkcolor=c['field'], rowheight=px(28), font=fonts['body'])
    style.map('Treeview', background=[('selected', c['select_bg'])],
              foreground=[('selected', c['select_fg'])])
    style.configure('Treeview.Heading', background=c['surface'], foreground=c['text2'],
                    bordercolor=c['border'], lightcolor=c['surface'],
                    darkcolor=c['surface'], font=fonts['small'], relief='flat')
    style.map('Treeview.Heading', background=[('active', c['surface2'])])

    # --- Widgets tk classiques (Text, Listbox, Canvas, Menu, Toplevel) ----
    for cls in ('Text', 'Listbox'):
        root.option_add(f'*{cls}.background', c['field'])
        root.option_add(f'*{cls}.foreground', c['text'])
        root.option_add(f'*{cls}.selectBackground', c['select_bg'])
        root.option_add(f'*{cls}.selectForeground', c['select_fg'])
        root.option_add(f'*{cls}.highlightThickness', 1)
        root.option_add(f'*{cls}.highlightBackground', c['border'])
        root.option_add(f'*{cls}.highlightColor', c['accent'])
        root.option_add(f'*{cls}.relief', 'flat')
        root.option_add(f'*{cls}.borderWidth', 0)
    root.option_add('*Text.insertBackground', c['text'])
    root.option_add('*Text.font', fonts['mono'])
    root.option_add('*Text.padX', px(8))
    root.option_add('*Text.padY', px(6))
    root.option_add('*Listbox.font', fonts['body'])
    root.option_add('*Listbox.activeStyle', 'none')
    root.option_add('*Canvas.background', c['bg'])
    root.option_add('*Canvas.highlightThickness', 0)
    root.option_add('*Toplevel.background', c['bg'])
    root.option_add('*Menu.background', c['surface2'])
    root.option_add('*Menu.foreground', c['text'])
    root.option_add('*Menu.activeBackground', c['select_bg'])
    root.option_add('*Menu.activeForeground', c['select_fg'])
    root.option_add('*Menu.relief', 'flat')

    return {'style': style, 'fonts': fonts, 'px': px, 'scale': scale}


def style_log_tags(text_widget, colors=COLORS, fonts=None):
    """Tags de couleur standard pour journal / diagnostic (tk.Text)."""
    c = colors
    text_widget.tag_configure('info', foreground=c['text2'])
    text_widget.tag_configure('time', foreground=c['text_disabled'])
    text_widget.tag_configure('success', foreground=c['success'])
    text_widget.tag_configure('ok', foreground=c['success'])
    text_widget.tag_configure('warning', foreground=c['warning'])
    text_widget.tag_configure('error', foreground=c['error'])
    text_widget.tag_configure('solution', foreground=c['info'])
    text_widget.tag_configure('cause', foreground=c['warning'])
    text_widget.tag_configure('version', foreground=c['accent'])
    if fonts:
        text_widget.tag_configure('title', foreground=c['text'], font=fonts['section'],
                                  spacing3=4)
        text_widget.tag_configure('header', foreground=c['accent'], font=fonts['strong'],
                                  spacing1=6)


# Icones Segoe Fluent Icons (repli Segoe MDL2 Assets : memes codepoints)
ICONS = {'play': '\ue768', 'stop': '\ue71a', 'rec': '\ue7c8', 'capture': '\ue722',
         'wifi': '\ue701', 'refresh': '\ue72c', 'settings': '\ue713',
         'update': '\ue896', 'sync': '\ue895', 'apk': '\ue7b8', 'file': '\ue8a5',
         'upload': '\ue898', 'phone': '\ue8ea', 'warning': '\ue7ba', 'error': '\uea39',
         'ok': '\ue930', 'info': '\ue946', 'lock': '\ue72e', 'folder': '\ue8b7',
         'close': '\ue711', 'keyboard': '\ue765', 'view': '\ue890'}


class Tooltip:
    """Infobulle simple (Toplevel sans bordure) affichee au survol."""

    def __init__(self, widget, text, delay=500):
        self.widget, self.text, self.delay = widget, text, delay
        self._job = None
        self._tip = None
        widget.bind('<Enter>', self._schedule, add='+')
        widget.bind('<Leave>', self._hide, add='+')
        widget.bind('<ButtonPress>', self._hide, add='+')

    def _schedule(self, _event=None):
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self._job:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _show(self):
        self._job = None
        if self._tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx()
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.attributes('-topmost', True)
            ttk.Label(tip, text=self.text, style='Tooltip.TLabel').pack()
            tip.wm_geometry(f"+{x}+{y}")
            self._tip = tip
        except tk.TclError:
            self._tip = None

    def _hide(self, _event=None):
        self._cancel()
        if self._tip:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None

# Constantes Windows pour masquer les fenetres
if sys.platform == 'win32':
    # Pour subprocess
    CREATE_NO_WINDOW = 0x08000000
    STARTUPINFO = subprocess.STARTUPINFO()
    STARTUPINFO.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    STARTUPINFO.wShowWindow = subprocess.SW_HIDE
    
    # API Windows pour l'integration de fenetre
    user32 = ctypes.windll.user32
    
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
else:
    CREATE_NO_WINDOW = 0
    STARTUPINFO = None

# Version actuelle de scrcpy installée
CURRENT_VERSION = "3.3.4"
GITHUB_API_URL = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
GITHUB_RELEASES_URL = "https://github.com/Genymobile/scrcpy/releases"

# Nom du dossier pour les fichiers generés par l'application
DATA_FOLDER_NAME = "AndroidMirror_data"


class ScrcpyGUI:
    # Choix proposes (valeur scrcpy, libelle affiche). 'auto' = option non transmise.
    VIDEO_SOURCES = [('display', "Écran"), ('camera', "Caméra")]
    CAMERA_FACINGS = [('back', "Arrière"), ('front', "Avant")]
    AUDIO_SOURCES = [('auto', "Par défaut"),
                     ('output', "Sortie audio (coupe le son du téléphone)"),
                     ('playback', "Lecture (le téléphone garde le son)"),
                     ('mic', "Microphone")]
    INPUT_MODES = [('auto', "Par défaut (SDK)"), ('sdk', "SDK (API Android)"),
                   ('uhid', "UHID (HID simulé)"), ('aoa', "AOA (USB uniquement)")]
    SHORTCUT_MODS = [('auto', "Par défaut (Alt gauche / Win gauche)"),
                     ('lalt', "Alt gauche"), ('lctrl', "Ctrl gauche"),
                     ('ralt', "Alt droit"), ('rctrl', "Ctrl droit"),
                     ('lctrl,lsuper', "Ctrl gauche ou Win gauche")]

    # Reglages persistes dans config.ini [settings] (cle config.ini -> cle self.config)
    BOOL_SETTINGS = ['turn_screen_off', 'stay_awake', 'fullscreen', 'show_touches', 'no_audio',
                     'new_display', 'no_control', 'always_on_top', 'record_no_window']
    STR_SETTINGS = ['max_size', 'bitrate', 'max_fps', 'video_source', 'camera_facing',
                    'audio_source', 'new_display_size', 'start_app', 'keyboard', 'mouse',
                    'shortcut_mod']

    def __init__(self, root):
        self.root = root
        self.root.title("Android Mirror")
        self.root.resizable(True, True)
        
        # Determiner le dossier de l'application (pour les donnees) - AVANT load_window_geometry
        if getattr(sys, 'frozen', False):
            self.app_dir = os.path.dirname(sys.executable)
        else:
            self.app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        
        # Dossier pour les fichiers generes (config, recordings, logs, scrcpy, etc.)
        self.data_dir = os.path.join(self.app_dir, DATA_FOLDER_NAME)
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
        
        self.config_file = os.path.join(self.data_dir, "config.ini")
        
        # Charger la taille de fenetre sauvegardee ou utiliser la taille par defaut
        self.window_geometry = "900x720"
        self.load_window_geometry()
        
        # Sauvegarder la geometrie lors de la fermeture
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Dossier scrcpy dans data_dir (pour installation automatique)
        self.scrcpy_install_dir = os.path.join(self.data_dir, "scrcpy")
        
        # Chercher scrcpy dans l'ordre de priorite:
        # 1. Meme dossier que l'exe
        # 2. Dossier AndroidMirror_data/scrcpy/
        self.scrcpy_dir = self.find_scrcpy_directory()
        
        # Sous-dossiers pour les donnees
        self.recordings_dir = os.path.join(self.data_dir, "recordings")
        self.screenshots_dir = os.path.join(self.data_dir, "screenshots")
        self.logs_dir = os.path.join(self.data_dir, "logs")
        
        for folder in [self.recordings_dir, self.screenshots_dir, self.logs_dir]:
            if not os.path.exists(folder):
                os.makedirs(folder)
        
        # Détecter la version actuelle
        self.current_version = self.detect_current_version()
        
        # Configuration
        self.config = {
            'turn_screen_off': tk.BooleanVar(value=True),
            'stay_awake': tk.BooleanVar(value=True),
            'fullscreen': tk.BooleanVar(value=False),
            'show_touches': tk.BooleanVar(value=False),
            'no_audio': tk.BooleanVar(value=False),
            'max_size': tk.StringVar(value=''),
            'bitrate': tk.StringVar(value='8M'),
            'max_fps': tk.StringVar(value=''),
            'ip_address': tk.StringVar(value=''),
            'record_path': tk.StringVar(value=self.recordings_dir),
            # Source video / audio
            'video_source': tk.StringVar(value='display'),
            'camera_facing': tk.StringVar(value='back'),
            'audio_source': tk.StringVar(value='auto'),
            # Ecran virtuel / application
            'new_display': tk.BooleanVar(value=False),
            'new_display_size': tk.StringVar(value=''),
            'start_app': tk.StringVar(value=''),
            # Entrees / fenetre
            'keyboard': tk.StringVar(value='auto'),
            'mouse': tk.StringVar(value='auto'),
            'no_control': tk.BooleanVar(value=False),
            'always_on_top': tk.BooleanVar(value=False),
            'shortcut_mod': tk.StringVar(value='auto'),
            # Enregistrement
            'record_no_window': tk.BooleanVar(value=False),
        }
        # 5 dernieres IP Wi-Fi utilisees (la plus recente en premier)
        self.recent_ips = []

        # Etat d'execution
        self.supported_options = None   # None = inconnu -> tout est autorise
        self.device_entries = []        # dicts alignes sur devices_listbox
        self._device_signature = None   # pour ne logger que les changements
        self._auto_refresh_running = False
        self._adb_busy = False          # vrai pendant install/mise a jour (adb arrete)
        self.record_process = None
        self.record_file = None
        self.record_start_time = None
        self._record_stopping = False
        self._autosave_job = None
        self._config_loaded = False
        # Etat de l'interface (presentation uniquement)
        self._adb_ok = None             # resultat du dernier `adb devices`
        self._detected_error = None     # cle error_solutions affichee dans le bandeau
        self._last_error_msg = None
        self._infobar_key = None
        self._placeholder_key = None
        self._log_open = False
        self.log_errors = 0
        
        # Dictionnaire des erreurs connues et solutions
        self.error_solutions = {
            "no devices": {
                "description": "Aucun appareil détecté",
                "causes": [
                    "Le téléphone n'est pas connecté",
                    "Le débogage USB n'est pas activé",
                    "Le câble USB est défectueux",
                    "Les drivers USB ne sont pas installés"
                ],
                "solutions": [
                    "1. Vérifiez que le câble USB est bien branché",
                    "2. Activez le 'Mode développeur' sur le téléphone",
                    "3. Activez 'Débogage USB' dans les options développeur",
                    "4. Essayez un autre câble USB (certains ne font que charger)",
                    "5. Installez les drivers USB du fabricant",
                    "6. Redémarrez ADB: Cliquez sur 'Redémarrer ADB'"
                ]
            },
            "unauthorized": {
                "description": "Appareil non autorisé",
                "causes": [
                    "Vous n'avez pas accepté l'autorisation sur le téléphone"
                ],
                "solutions": [
                    "1. Regardez l'écran de votre téléphone",
                    "2. Une popup demande 'Autoriser le débogage USB ?'",
                    "3. Cochez 'Toujours autoriser depuis cet ordinateur'",
                    "4. Appuyez sur 'Autoriser'",
                    "5. Si pas de popup: Options développeur → Révoquer autorisations"
                ]
            },
            "offline": {
                "description": "Appareil hors ligne",
                "causes": [
                    "Problème de communication avec l'appareil",
                    "ADB ne peut pas établir la connexion"
                ],
                "solutions": [
                    "1. Débranchez et rebranchez le câble USB",
                    "2. Redémarrez ADB (bouton ci-dessous)",
                    "3. Redémarrez le téléphone",
                    "4. Désactivez puis réactivez le débogage USB"
                ]
            },
            "connection refused": {
                "description": "Connexion Wi-Fi refusée",
                "causes": [
                    "Le téléphone n'est pas en mode TCP/IP",
                    "Mauvaise adresse IP",
                    "Pare-feu bloque la connexion"
                ],
                "solutions": [
                    "1. Connectez d'abord le téléphone en USB",
                    "2. Exécutez 'adb tcpip 5555'",
                    "3. Vérifiez que l'IP est correcte",
                    "4. Vérifiez que PC et téléphone sont sur le même réseau",
                    "5. Désactivez temporairement le pare-feu Windows"
                ]
            },
            "failed to connect": {
                "description": "Échec de connexion Wi-Fi",
                "causes": [
                    "L'appareil n'est pas joignable sur le réseau"
                ],
                "solutions": [
                    "1. Vérifiez que le téléphone est connecté au Wi-Fi",
                    "2. Vérifiez que le PC est sur le même réseau",
                    "3. Vérifiez l'adresse IP du téléphone",
                    "4. Certains routeurs isolent les appareils (désactivez cette option)"
                ]
            },
            "abstractmethoderror": {
                "description": "Incompatibilité Android 16",
                "causes": [
                    "Votre appareil utilise Android 16 (version bêta/développeur)",
                    "scrcpy n'est pas encore compatible avec cette version"
                ],
                "solutions": [
                    "1. Mettez à jour scrcpy vers la dernière version (bouton ci-dessus)",
                    "2. Essayez: scrcpy --no-audio",
                    "3. Essayez: scrcpy --video-source=camera --no-audio",
                    "4. Attendez une mise à jour de scrcpy compatible Android 16"
                ]
            },
            "error": {
                "description": "Erreur générique",
                "causes": [
                    "Problème non identifié"
                ],
                "solutions": [
                    "1. Lancez le diagnostic complet",
                    "2. Vérifiez les fichiers de scrcpy",
                    "3. Redémarrez ADB",
                    "4. Redémarrez le PC et le téléphone"
                ]
            }
        }
        
        self.load_config()
        self.setup_styles()
        self._apply_saved_geometry()
        self.create_widgets()
        self.setup_autosave()
        self.setup_shortcuts()
        self.refresh_devices()
        self.detect_scrcpy_options()
        self.root.after(5000, self._auto_refresh_tick)

        # Vérifier les mises à jour au démarrage (en arrière-plan)
        threading.Thread(target=self.check_update_silent, daemon=True).start()
    
    def find_scrcpy_directory(self):
        """Cherche scrcpy dans les emplacements standards"""
        # Ordre de priorite:
        # 1. Meme dossier que l'exe
        # 2. Dossier AndroidMirror_data/scrcpy/
        
        possible_paths = [
            self.app_dir,
            self.scrcpy_install_dir,
        ]
        
        for path in possible_paths:
            if path and os.path.exists(path):
                scrcpy_exe = os.path.join(path, 'scrcpy.exe')
                if os.path.exists(scrcpy_exe):
                    return path
        
        # Si pas trouve, retourner le dossier d'installation (sera cree plus tard)
        return self.scrcpy_install_dir
    
    def is_scrcpy_installed(self):
        """Verifie si scrcpy est installe"""
        if not self.scrcpy_dir:
            return False
        scrcpy_exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
        return os.path.exists(scrcpy_exe)
    
    def download_scrcpy(self, callback=None):
        """Telecharge et installe scrcpy dans AndroidMirror_data/scrcpy/"""
        def progress(msg):
            self.root.after(0, lambda m=msg: self.update_download_status(m))

        self._adb_busy = True  # pas d'auto-actualisation pendant l'installation

        def download_thread():
            temp_dir = tempfile.mkdtemp(prefix='androidmirror_install_')
            try:
                progress("Recherche de la dernière version…")
                info = self.get_latest_version()
                if not info.get('download_url'):
                    raise Exception("URL de téléchargement introuvable")
                version = info['version']
                progress(f"Téléchargement de scrcpy {version}…")

                extracted_dir = self._download_release(info, temp_dir, progress)

                progress("Installation…")
                self._stop_scrcpy_processes(self.scrcpy_install_dir)
                self._install_files(extracted_dir, self.scrcpy_install_dir,
                                    os.path.join(temp_dir, 'backup'), progress)

                self.scrcpy_dir = self.scrcpy_install_dir
                self.root.after(0, lambda: self.download_complete(version, callback))

            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.download_error(err, callback))
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
        
        threading.Thread(target=download_thread, daemon=True).start()
    
    def update_download_status(self, message):
        """Met a jour le status de telechargement dans le diagnostic"""
        self._show_progress(message)
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"{message}\n", 'info')
            self.diag_text.see(tk.END)
            self.diag_text.configure(state='disabled')
        self.root.update()
    
    def download_complete(self, version, callback=None):
        """Telechargement termine"""
        self._adb_busy = False
        self.current_version = version
        if hasattr(self, 'version_label'):
            self.version_label.config(text=f"scrcpy {version}")
        if hasattr(self, 'current_version_label'):
            self.current_version_label.config(text=f"{version}")
        if hasattr(self, 'scrcpy_path_label'):
            self.scrcpy_path_label.config(text=self._short_path(self.scrcpy_dir))
        
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"\n[OK] scrcpy {version} installé avec succès.\n", 'ok')
            self.diag_text.insert(tk.END, f"Emplacement : {self.scrcpy_dir}\n", 'info')
            self.diag_text.configure(state='disabled')
        
        self._hide_progress()
        self.log(f"scrcpy {version} installé.", 'success')
        self.refresh_devices()
        self.detect_scrcpy_options()
        
        if callback:
            callback(True)
    
    def download_error(self, error, callback=None):
        """Erreur de telechargement"""
        self._adb_busy = False
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"\n[X] Erreur : {error}\n", 'error')
            self.diag_text.configure(state='disabled')
        
        self._hide_progress()
        self.log(f"Erreur d’installation : {error}", 'error')
        
        if callback:
            callback(False)
        
    def detect_current_version(self):
        """Détecte la version actuelle de scrcpy"""
        try:
            scrcpy_exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
            result = subprocess.run(
                [scrcpy_exe, '--version'],
                capture_output=True, text=True, timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            # Parse "scrcpy 3.3.1 ..."
            match = re.search(r'scrcpy (\d+\.\d+\.?\d*)', result.stdout)
            if match:
                return match.group(1)
        except:
            pass
        return CURRENT_VERSION
        
    def setup_styles(self):
        """Configure le theme visuel (Fluent sombre, voir apply_theme)"""
        self.colors = dict(COLORS)
        # alias de compatibilite pour le code existant
        self.colors.update(card=COLORS['surface'], primary=COLORS['accent'],
                           secondary=COLORS['accent'], muted=COLORS['text2'])
        t = apply_theme(self.root, COLORS)
        self.style, self.fonts, self.px = t['style'], t['fonts'], t['px']
        self.ui_scale = t['scale']
        c, s, px, f = COLORS, self.style, self.px, self.fonts

        # Styles complementaires (infobulle, badge, icones sur fonds colores)
        s.configure('Tooltip.TLabel', background=c['surface2'], foreground=c['text'],
                    font=f['small'], padding=(px(8), px(4)), relief='solid',
                    borderwidth=1, bordercolor=c['border_strong'])
        s.configure('Card.Badge.TLabel', background=c['warning_bg'], foreground=c['warning'],
                    font=f['small'], padding=(px(8), px(2)))
        s.configure('Status.Ghost.TButton', padding=(px(10), px(2)))
        s.configure('Danger.Icon.TButton', background=c['danger'], foreground='#FFFFFF',
                    bordercolor=c['danger'], lightcolor=c['danger'], darkcolor=c['danger'],
                    font=f['icon'], padding=(px(8), px(6)), width=-1, anchor='center')
        st = [('pressed', c['danger_pressed']), ('active', c['danger_hover'])]
        s.map('Danger.Icon.TButton', background=st, lightcolor=st, darkcolor=st, bordercolor=st)

        def ghost(name, bg, icon=False):
            s.configure(name, background=bg, foreground=c['text'], bordercolor=bg,
                        lightcolor=bg, darkcolor=bg, focuscolor=bg,
                        padding=(px(8), px(4)) if icon else (px(14), px(6)))
            if icon:
                s.configure(name, font=f['icon'], width=2)
            states = [('disabled', bg), ('pressed', c['btn_pressed']), ('active', c['btn_hover'])]
            s.map(name, background=states, lightcolor=states, darkcolor=states,
                  bordercolor=[('focus', c['accent']), ('pressed', c['btn_pressed']),
                               ('active', c['btn_hover'])],
                  foreground=[('disabled', c['text_disabled']), ('pressed', c['text2'])])
        ghost('Placeholder.Ghost.TButton', c['field'])
        for kind in ('success', 'warning', 'error', 'info'):
            ghost(f'InfoBarClose.{kind}.TButton', c[f'{kind}_bg'], icon=True)
        set_dark_titlebar(self.root)

    def _apply_saved_geometry(self):
        """Applique la geometrie sauvegardee (taille en px logiques 96 dpi -> px ecran)."""
        px = self.px
        min_w, min_h = 720, 560
        m = re.match(r'^\s*(\d+)x(\d+)((?:[+-]-?\d+){2})?\s*$', self.window_geometry or '')
        if m:
            w, h, pos = int(m.group(1)), int(m.group(2)), m.group(3) or ''
        else:
            w, h, pos = 900, 720, ''
        w, h = max(w, min_w), max(h, min_h)
        self.root.minsize(px(min_w), px(min_h))
        self.root.geometry(f"{px(w)}x{px(h)}{pos}")

    def _logical_geometry(self):
        """Geometrie courante convertie en px logiques (independante de l'echelle d'affichage)."""
        geo = self.root.geometry()
        m = re.match(r'^(\d+)x(\d+)(.*)$', geo)
        scale = getattr(self, 'ui_scale', 1.0) or 1.0
        if not m:
            return geo
        return f"{round(int(m.group(1)) / scale)}x{round(int(m.group(2)) / scale)}{m.group(3)}"

    def create_widgets(self):
        """Crée tous les widgets de l'interface"""
        px = self.px
        # Barre d'etat puis tiroir du journal : packes AVANT le contenu extensible
        self.create_status_bar()
        self.create_log_drawer()

        main_frame = ttk.Frame(self.root, padding=(px(16), px(12), px(16), px(12)))
        main_frame.pack(fill=tk.BOTH, expand=True)
        self.main_frame = main_frame

        # En-tete : titre + bouton "Mise a jour disponible" (cache par defaut)
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill=tk.X, pady=(0, px(12)))
        ttk.Label(header_frame, text="Android Mirror", style='Title.TLabel').pack(side=tk.LEFT)
        version_frame = ttk.Frame(header_frame)
        version_frame.pack(side=tk.RIGHT)
        self.update_indicator = ttk.Button(version_frame, text="Mise à jour disponible",
                                           style='Accent.TButton', command=self.check_update)

        # Bandeau d'alerte (InfoBar) : 0 ou 1, le plus prioritaire
        self.infobar_host = ttk.Frame(main_frame)
        self.infobar_host.pack(fill=tk.X)

        # Notebook (onglets)
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Onglet Ecran (en premier)
        self.tab_embed = ttk.Frame(self.notebook, padding=px(16))
        self.notebook.add(self.tab_embed, text="Écran")
        self.create_embed_tab()

        # Onglet Configuration
        self.tab_main = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_main, text="Configuration")
        self.create_main_tab()

        # Onglet Diagnostic (inclut Mise a jour)
        self.tab_diagnostic = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_diagnostic, text="Diagnostic")
        self.create_diagnostic_tab()

        # Onglet Aide
        self.tab_help = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_help, text="Aide")
        self.create_help_tab()

        self._sync_ui()
        self.root.after(1000, self._ui_tick)

    # --- Barre d'etat et journal ---

    def create_status_bar(self):
        px = self.px
        bar = ttk.Frame(self.root, style='StatusBar.TFrame', padding=(px(16), px(4)))
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_bar = bar
        self.status_dot = ttk.Label(bar, text="●", style='Status.Muted.TLabel')
        self.status_dot.pack(side=tk.LEFT, padx=(0, px(6)))
        self.status_device = ttk.Label(bar, text="Aucun appareil", style='Status.TLabel')
        self.status_device.pack(side=tk.LEFT, padx=(0, px(16)))
        self.version_label = ttk.Label(bar, text=f"scrcpy {self.current_version}",
                                       style='Status.Muted.TLabel')
        self.version_label.pack(side=tk.LEFT, padx=(0, px(16)))
        # A droite : indicateur REC (pendant un enregistrement) et bouton Journal
        self.record_indicator = ttk.Label(bar, text="", style='Rec.TLabel', cursor='hand2')
        self.record_indicator.pack(side=tk.RIGHT, padx=(px(12), 0))
        self.record_indicator.bind('<Button-1>', lambda e: self.notebook.select(self.tab_embed))
        self.log_toggle_btn = ttk.Button(bar, text="Journal", style='Status.Ghost.TButton',
                                         command=self.toggle_log)
        self.log_toggle_btn.pack(side=tk.RIGHT)
        # Dernier message du journal (extensible, compresse en premier)
        self.status_msg = ttk.Label(bar, text="", style='Status.Muted.TLabel', anchor='w')
        self.status_msg.pack(side=tk.LEFT, fill=tk.X, expand=True)

    def create_log_drawer(self):
        """Tiroir du journal (replie par defaut, ouvert par le bouton Journal)."""
        px = self.px
        drawer = ttk.Frame(self.root, padding=(px(16), 0, px(16), px(8)))
        self.log_drawer = drawer
        ttk.Separator(drawer).pack(fill=tk.X, pady=(0, px(8)))
        head = ttk.Frame(drawer)
        head.pack(fill=tk.X, pady=(0, px(6)))
        ttk.Label(head, text="Journal", style='Section.TLabel').pack(side=tk.LEFT)
        close_btn = ttk.Button(head, text=ICONS['close'], style='Page.Icon.TButton',
                               command=self.toggle_log)
        close_btn.pack(side=tk.RIGHT)
        Tooltip(close_btn, "Fermer le journal")
        ttk.Button(head, text="Copier", style='Page.Ghost.TButton',
                   command=self.copy_log).pack(side=tk.RIGHT, padx=(0, px(4)))
        ttk.Button(head, text="Effacer", style='Page.Ghost.TButton',
                   command=self.clear_log).pack(side=tk.RIGHT, padx=(0, px(4)))
        body = ttk.Frame(drawer)
        body.pack(fill=tk.BOTH, expand=True)
        self.status_text = tk.Text(body, height=6, state='disabled', wrap=tk.WORD)
        scroll = ttk.Scrollbar(body, orient='vertical', command=self.status_text.yview)
        self.status_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.status_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        style_log_tags(self.status_text, COLORS, self.fonts)

    def toggle_log(self):
        if self._log_open:
            self.log_drawer.pack_forget()
            self._log_open = False
        else:
            self.log_drawer.pack(side=tk.BOTTOM, fill=tk.X, before=self.main_frame)
            self._log_open = True
            self.status_text.see(tk.END)
        self.log_errors = 0
        self.log_toggle_btn.configure(text="Journal")

    def clear_log(self):
        self.status_text.configure(state='normal')
        self.status_text.delete('1.0', tk.END)
        self.status_text.configure(state='disabled')
        self.status_msg.configure(text="", style='Status.Muted.TLabel')

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.status_text.get('1.0', 'end-1c'))

    # --- Etat de l'interface (bandeau, etat vide, barre d'etat) ---

    def _ui_tick(self):
        try:
            if not self.root.winfo_exists():
                return
            self._sync_ui()
            self.root.after(1000, self._ui_tick)
        except tk.TclError:
            pass

    def _selected_entry(self):
        """Entree de l'appareil selectionne (ou du premier appareil, meme non pret)."""
        serial = self.get_selected_serial()
        for e in self.device_entries:
            if e['serial'] == serial:
                return e
        try:
            sel = self.devices_listbox.curselection()
            if sel and sel[0] < len(self.device_entries):
                return self.device_entries[sel[0]]
        except Exception:
            pass
        return self.device_entries[0] if self.device_entries else None

    @staticmethod
    def _device_name(entry):
        return (entry['model'] or entry['serial']) if entry else ''

    @staticmethod
    def _transport_label(entry):
        return {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulateur': 'Émulateur'}.get(
            entry['transport'], entry['transport']) if entry else ''

    def _mirror_state(self):
        """'attached' | 'starting' | 'stopped' | None"""
        proc = getattr(self, 'scrcpy_process', None)
        if proc is None:
            return None
        if proc.poll() is None:
            return 'attached' if getattr(self, 'scrcpy_hwnd', None) else 'starting'
        return 'stopped'

    def _sync_ui(self):
        """Met a jour les elements d'etat (appele regulierement et apres chaque changement)."""
        try:
            self._sync_status_bar()
            self._sync_placeholder()
            self._refresh_infobar()
            self._sync_diag_state()
            if hasattr(self, 'embed_stop_btn'):
                alive = self._mirror_state() in ('attached', 'starting')
                self.embed_stop_btn.config(state='normal' if alive else 'disabled')
            if hasattr(self, 'run_diag_btn'):
                shown = bool(self.install_scrcpy_btn.winfo_manager())
                style = 'TButton' if shown else 'Accent.TButton'
                if str(self.run_diag_btn.cget('style')) != style:
                    self.run_diag_btn.configure(style=style)
        except tk.TclError:
            pass

    def _sync_status_bar(self):
        if not hasattr(self, 'status_device'):
            return
        entry = self._selected_entry()
        if entry is None:
            dot, text = 'Status.Muted.TLabel', "Aucun appareil"
        else:
            text = f"{self._device_name(entry)} · {self._transport_label(entry)}"
            if entry['state'] == 'device':
                dot = 'Status.Success.TLabel'
            else:
                dot = 'Status.Warning.TLabel'
                text += " · " + {'unauthorized': "non autorisé", 'offline': "hors ligne"}.get(
                    entry['state'], entry['state'])
        self.status_dot.configure(style=dot)
        self.status_device.configure(text=text)
        if self.is_scrcpy_installed():
            self.version_label.configure(text=f"scrcpy {self.current_version}", style='Status.Muted.TLabel')
        else:
            self.version_label.configure(text="scrcpy introuvable", style='Status.Error.TLabel')

    def _placeholder_spec(self):
        """(cle, icone, titre, texte, [(libelle, style, commande)], progression) ou None si masque."""
        state = self._mirror_state()
        entry = self._selected_entry()
        name = self._device_name(entry)
        launch = ("Lancer dans l’app", 'Accent.TButton', lambda: self.launch_scrcpy(embedded=True))
        if state == 'attached':
            return None
        if state == 'starting':
            return ('starting', ICONS['sync'], f"Connexion à {name or 'l’appareil'}…", None, [], True)
        if state == 'stopped':
            detail = self._last_error_msg or "scrcpy s’est fermé."
            return ('stopped:' + detail, ICONS['error'], "Le miroir s’est arrêté", detail,
                    [("Relancer", 'Accent.TButton', lambda: self.launch_scrcpy(embedded=True)),
                     ("Voir le diagnostic", 'Placeholder.Ghost.TButton',
                      lambda: self.notebook.select(self.tab_diagnostic))], False)
        if not self.is_scrcpy_installed():
            return ('noscrcpy', ICONS['update'], "scrcpy n’est pas installé",
                    "Android Mirror a besoin de scrcpy pour afficher l’écran du téléphone.",
                    [("Installer scrcpy", 'Accent.TButton', self.install_scrcpy_from_banner)], False)
        if entry and entry['state'] == 'device':
            return ('ready:' + name, ICONS['phone'], f"{name} est prêt",
                    "Affichez l’écran du téléphone ici ou dans une fenêtre séparée.",
                    [launch, ("Fenêtre séparée", 'Placeholder.Ghost.TButton',
                              lambda: self.launch_scrcpy(embedded=False))], False)
        if entry and entry['state'] == 'unauthorized':
            return ('unauth', ICONS['lock'], "Autorisation requise",
                    "Déverrouillez le téléphone et acceptez « Autoriser le débogage USB ».",
                    [("Réessayer", 'TButton', self.refresh_devices)], False)
        if entry and entry['state'] == 'offline':
            return ('offline', ICONS['warning'], "Le téléphone est hors ligne",
                    "Débranchez et rebranchez le câble, puis redémarrez ADB si besoin.",
                    [("Redémarrer ADB", 'TButton', self.restart_adb)], False)
        return ('nodevice', ICONS['phone'], "Aucun téléphone détecté",
                "Branchez le téléphone en USB et activez le débogage USB, ou connectez-le en Wi-Fi.",
                [("Actualiser", 'TButton', self.refresh_devices),
                 ("Connexion Wi-Fi…", 'Placeholder.Ghost.TButton', self.show_wifi_dialog)], False)

    def _sync_placeholder(self):
        if not hasattr(self, 'placeholder'):
            return
        spec = self._placeholder_spec()
        compact = self.embed_frame.winfo_height() < self.px(280)
        key = (spec[0], compact) if spec else None
        if key == self._placeholder_key:
            return
        self._placeholder_key = key
        for child in self.placeholder.winfo_children():
            child.destroy()
        if spec is None:
            self.placeholder.place_forget()
            return
        px = self.px
        _key, icon, title, text, buttons, progress = spec
        if not compact:
            ttk.Label(self.placeholder, text=icon, style='PlaceholderIcon.TLabel').pack(pady=(0, px(12)))
        ttk.Label(self.placeholder, text=title, style='Placeholder.TLabel',
                  justify='center').pack()
        if text:
            ttk.Label(self.placeholder, text=text, style='Placeholder.Muted.TLabel',
                      wraplength=px(420), justify='center').pack(pady=(px(4), 0))
        if progress:
            bar = ttk.Progressbar(self.placeholder, mode='indeterminate', length=px(200))
            bar.pack(pady=(px(16), 0))
            bar.start(15)
        if buttons:
            row = ttk.Frame(self.placeholder, style='Placeholder.TFrame')
            row.pack(pady=(px(12) if compact else px(16), 0))
            for i, (label, style, cmd) in enumerate(buttons):
                ttk.Button(row, text=label, style=style, command=cmd).pack(
                    side=tk.LEFT, padx=(px(8) if i else 0, 0))
        self.placeholder.place(relx=0.5, rely=0.5, anchor='center')

    def _infobar_spec(self):
        """(type, message, action, commande, fermable, style_action) ou None."""
        if not self.is_scrcpy_installed():
            return ('error', "scrcpy n’est pas installé.", "Installer scrcpy",
                    self.install_scrcpy_from_banner, False, 'TButton')
        if self._adb_ok is False:
            return ('error', "ADB ne répond pas.", "Redémarrer ADB", self.restart_adb, False, 'TButton')
        unauth = [e for e in self.device_entries if e['state'] == 'unauthorized']
        if unauth:
            return ('warning',
                    f"Autorisez le débogage USB sur le téléphone ({self._device_name(unauth[0])}).",
                    "Réessayer", self.refresh_devices, False, 'TButton')
        if any(e['state'] == 'offline' for e in self.device_entries):
            return ('warning', "Le téléphone est hors ligne. Débranchez et rebranchez le câble.",
                    "Redémarrer ADB", self.restart_adb, False, 'TButton')
        if self._detected_error == 'no devices':
            return ('error', "scrcpy ne trouve aucun téléphone. Rebranchez le câble ou redémarrez ADB.",
                    "Redémarrer ADB", self._restart_adb_from_banner, True, 'TButton')
        if self._detected_error in self.error_solutions:
            desc = self.error_solutions[self._detected_error]['description']
            last = getattr(self, '_last_error_line', None)
            if self._detected_error == 'error' and last:
                desc = last.replace('scrcpy: ', '')[:110]  # le vrai message plutot que "Erreur generique"
            return ('error', f"Erreur détectée : {desc}", "Voir la solution",
                    self._show_detected_error, True, 'TButton')
        if self.is_recording() and self._mirror_state() != 'attached':
            name = os.path.basename(self.record_file or '')
            return ('info', f"Enregistrement en cours ({name}).", "Arrêter",
                    self.stop_recording, False, 'Danger.TButton')
        return None

    def _refresh_infobar(self):
        if not hasattr(self, 'infobar_host'):
            return
        spec = self._infobar_spec()
        key = spec[:3] if spec else None
        if key == self._infobar_key:
            return
        self._infobar_key = key
        for child in self.infobar_host.winfo_children():
            child.destroy()
        if not spec:
            # Un cadre vide garde sa derniere taille : forcer sa hauteur a ~0
            self.infobar_host.configure(height=1)
            return
        px = self.px
        kind, message, action, command, dismissible, action_style = spec
        bar = ttk.Frame(self.infobar_host, style=f'InfoBar.{kind}.TFrame', padding=(px(12), px(6)))
        bar.pack(fill=tk.X, pady=(0, px(12)))
        icon = {'error': ICONS['error'], 'warning': ICONS['warning'],
                'info': ICONS['info'], 'success': ICONS['ok']}[kind]
        ttk.Label(bar, text=icon, style=f'InfoBarIcon.{kind}.TLabel').pack(side=tk.LEFT, padx=(0, px(10)))
        if dismissible:
            close = ttk.Button(bar, text=ICONS['close'], style=f'InfoBarClose.{kind}.TButton',
                               command=self._dismiss_infobar)
            close.pack(side=tk.RIGHT, padx=(px(4), 0))
            Tooltip(close, "Masquer")
        ttk.Button(bar, text=action, style=action_style, command=command).pack(side=tk.RIGHT)
        ttk.Label(bar, text=message, style=f'InfoBar.{kind}.TLabel').pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, px(12)))

    def _dismiss_infobar(self):
        self._detected_error = None
        self._refresh_infobar()

    def _restart_adb_from_banner(self):
        self._detected_error = None
        self._refresh_infobar()
        self.restart_adb()

    def _show_detected_error(self):
        key = self._detected_error
        self._detected_error = None
        self.notebook.select(self.tab_diagnostic)
        if key:
            self.show_specific_error(key)
        self._refresh_infobar()

    def install_scrcpy_from_banner(self):
        self.notebook.select(self.tab_diagnostic)
        if str(self.install_scrcpy_btn.cget('state')) != 'disabled':
            self.install_scrcpy_clicked()

    def _set_state_row(self, key, level, value):
        dot, label = self.diag_state_rows[key]
        style = {'success': 'Card.Success.TLabel', 'warning': 'Card.Warning.TLabel',
                 'error': 'Card.Error.TLabel'}.get(level, 'Card.Muted.TLabel')
        if str(dot.cget('style')) != style:
            dot.configure(style=style)
        if label.cget('text') != value:
            label.configure(text=value)

    def _sync_diag_state(self):
        if not getattr(self, 'diag_state_rows', None):
            return
        if self.is_scrcpy_installed():
            self._set_state_row('scrcpy', 'success', f"scrcpy {self.current_version}")
        else:
            self._set_state_row('scrcpy', 'error', "Introuvable")
        if not os.path.exists(os.path.join(self.scrcpy_dir, 'adb.exe')):
            self._set_state_row('adb', 'error', "Introuvable")
        elif self._adb_ok is False:
            self._set_state_row('adb', 'error', "Ne répond pas")
        elif self._adb_ok:
            self._set_state_row('adb', 'success', "Opérationnel")
        else:
            self._set_state_row('adb', 'muted', "Non vérifié")
        entry = self._selected_entry()
        if entry is None:
            self._set_state_row('device', 'muted', "Aucun")
        elif entry['state'] == 'device':
            self._set_state_row('device', 'success',
                                f"{self._device_name(entry)} ({self._transport_label(entry)})")
        elif entry['state'] == 'unauthorized':
            self._set_state_row('device', 'warning', "Non autorisé")
        else:
            self._set_state_row('device', 'warning', "Hors ligne" if entry['state'] == 'offline'
                                else entry['state'])
        path = self.config['record_path'].get()
        if path and os.path.isdir(path):
            self._set_state_row('folder', 'success', "Accessible")
        else:
            self._set_state_row('folder', 'warning', "Absent (créé au premier enregistrement)")

    # --- Liste des appareils <-> selecteur de l'onglet Ecran ---

    def _after_devices_changed(self):
        """Rafraichit le selecteur d'appareil de l'onglet Ecran et l'etat de l'interface."""
        if hasattr(self, 'devices_empty_label'):
            if self.devices_listbox.size():
                self.devices_empty_label.place_forget()
            else:
                self.devices_empty_label.place(relx=0.5, rely=0.5, anchor='center')
        if hasattr(self, 'device_combo'):
            ready = [e for e in self.device_entries if e['state'] == 'device']
            self._device_combo_map = {
                f"{self._device_name(e)} · {self._transport_label(e)}": e['serial'] for e in ready}
            labels = list(self._device_combo_map)
            self.device_combo.configure(values=labels)
            serial = self.get_selected_serial()
            current = next((lbl for lbl, s in self._device_combo_map.items() if s == serial), None)
            self.device_combo.set(current or "Aucun appareil prêt")
            if len(labels) > 1:
                if not self.device_row.winfo_manager():
                    self.device_row.pack(fill=tk.X, pady=(0, self.px(12)), before=self.embed_frame)
            elif self.device_row.winfo_manager():
                self.device_row.pack_forget()
        self._sync_ui()

    def _on_device_combo(self, _event=None):
        serial = self._device_combo_map.get(self.device_combo.get())
        for i, e in enumerate(self.device_entries):
            if e['serial'] == serial and i < self.devices_listbox.size():
                self.devices_listbox.selection_clear(0, tk.END)
                self.devices_listbox.selection_set(i)
                self.devices_listbox.see(i)
                break
        self.device_combo.selection_clear()
        self._sync_ui()

    def _toggle_recording(self):
        if self.is_recording():
            self.stop_recording()
        else:
            self.start_recording(self.record_format.get().lower())

    @staticmethod
    def _short_path(path, limit=44):
        """Tronque un chemin au milieu : 'C:\\Users\\…\\scrcpy'."""
        path = str(path or '')
        if len(path) <= limit:
            return path
        head = 18
        return path[:head] + '…' + path[-(limit - head - 1):]

    def create_scrollable_tab(self, tab):
        """Cree un conteneur scrollable pour un onglet"""
        px = self.px
        canvas = tk.Canvas(tab, bg=self.colors['bg'], highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas, padding=(px(16), px(16), px(12), px(4)))

        # Configurer le scroll
        def configure_scroll(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
        scrollable_frame.bind("<Configure>", configure_scroll)

        # Adapter la largeur du frame au canvas
        def configure_width(event):
            canvas.itemconfig(window_id, width=event.width)
        window_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.bind("<Configure>", configure_width)

        canvas.configure(yscrollcommand=scrollbar.set)

        # Stocker reference du canvas pour le scroll global
        if not hasattr(self, '_scroll_canvases'):
            self._scroll_canvases = []
            # Handler global de mousewheel
            def global_mousewheel(event):
                # Trouver le canvas sous la souris
                widget = event.widget
                while widget:
                    if widget in self._scroll_canvases:
                        widget.yview_scroll(int(-1*(event.delta/120)), "units")
                        return
                    try:
                        widget = widget.master
                    except:
                        break
            self.root.bind_all("<MouseWheel>", global_mousewheel)

        self._scroll_canvases.append(canvas)

        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        return scrollable_frame, canvas

    @staticmethod
    def _text_hint(widget, text):
        widget.configure(state='normal')
        widget.insert('1.0', text, 'time')
        widget.configure(state='disabled')

    def _form_grid(self, parent, pady_top=0):
        """Grille 'libelle | champ' d'une carte (colonne libelle a largeur fixe)."""
        grid = ttk.Frame(parent, style='CardBody.TFrame')
        grid.pack(fill=tk.X, pady=(pady_top, 0))
        grid.columnconfigure(0, minsize=self.px(220))
        grid.columnconfigure(1, weight=1)
        return grid

    def _form_row(self, grid, row, label, widget, sticky='w', last=False):
        px = self.px
        ttk.Label(grid, text=label, style='Card.TLabel').grid(
            row=row, column=0, sticky='w', padx=(0, px(8)), pady=(0, 0 if last else px(8)))
        widget.grid(row=row, column=1, sticky=sticky, pady=(0, 0 if last else px(8)))
        return widget

    def _muted(self, parent, text, pady=(0, 0)):
        lbl = ttk.Label(parent, text=text, style='Card.Muted.TLabel',
                        wraplength=self.px(600), justify='left')
        lbl.pack(anchor='w', fill=tk.X, pady=pady)
        return lbl

    def _make_value_combo(self, parent, key, values, empty_label, width):
        """Combobox editable liee a self.config[key] ; la valeur vide s'affiche `empty_label`."""
        var = self.config[key]
        combo = ttk.Combobox(parent, values=[empty_label] + list(values), width=width)

        def to_value(text):
            text = text.strip()
            return '' if text.lower() == empty_label.lower() else text

        def sync_from_var(*_):
            if to_value(combo.get()) != var.get():
                combo.set(var.get() or empty_label)

        def sync_to_var(_event=None):
            value = to_value(combo.get())
            if value != var.get():
                var.set(value)

        def on_focus_out(_event=None):
            sync_to_var()
            combo.set(var.get() or empty_label)

        combo.bind('<<ComboboxSelected>>', sync_to_var)
        combo.bind('<KeyRelease>', sync_to_var)
        combo.bind('<FocusOut>', on_focus_out)
        var.trace_add('write', sync_from_var)
        combo.set(var.get() or empty_label)
        return combo

    def create_main_tab(self):
        """Crée l'onglet de configuration"""
        px = self.px
        tab = self.tab_main

        scrollable_frame, canvas = self.create_scrollable_tab(tab)

        # === Appareils ===
        devices_frame = self.create_card(scrollable_frame, "Appareils",
                                         "Sélectionnez le téléphone à utiliser.")
        list_frame = ttk.Frame(devices_frame, style='CardBody.TFrame')
        list_frame.pack(fill=tk.X)
        self.devices_listbox = tk.Listbox(list_frame, height=3, exportselection=False)
        self.devices_listbox.pack(fill=tk.X)
        self.devices_listbox.bind('<<ListboxSelect>>', lambda e: self._after_devices_changed())
        self.devices_empty_label = ttk.Label(list_frame, text="Aucun appareil détecté",
                                             style='Placeholder.Muted.TLabel')
        self.devices_empty_label.place(relx=0.5, rely=0.5, anchor='center')

        btn_frame = ttk.Frame(devices_frame, style='CardBody.TFrame')
        btn_frame.pack(fill=tk.X, pady=(px(12), 0))
        ttk.Button(btn_frame, text="Connexion Wi-Fi…", command=self.show_wifi_dialog).pack(side=tk.LEFT)
        refresh_btn = ttk.Button(btn_frame, text="Actualiser", style='Ghost.TButton',
                                 command=self.refresh_devices)
        refresh_btn.pack(side=tk.LEFT, padx=(px(8), 0))
        Tooltip(refresh_btn, "Actualiser la liste (F5)")
        ttk.Button(btn_frame, text="Déconnecter", style='Ghost.TButton',
                   command=self.disconnect_device).pack(side=tk.LEFT, padx=(px(8), 0))
        ttk.Button(btn_frame, text="Redémarrer ADB", style='Ghost.TButton',
                   command=self.restart_adb).pack(side=tk.LEFT, padx=(px(8), 0))

        # Transfert de fichiers (remplace le glisser-deposer : tkinterdnd2 non disponible)
        files_frame = ttk.Frame(devices_frame, style='CardBody.TFrame')
        files_frame.pack(fill=tk.X, pady=(px(12), 0))
        ttk.Button(files_frame, text="Installer un APK…", command=self.install_apk).pack(side=tk.LEFT)
        ttk.Button(files_frame, text="Envoyer un fichier…", command=self.push_files).pack(
            side=tk.LEFT, padx=(px(8), 0))
        ttk.Label(files_frame, text="Les fichiers vont dans /sdcard/Download/",
                  style='Card.Muted.TLabel').pack(side=tk.LEFT, padx=(px(12), 0))

        # === Lancement ===
        launch_frame = self.create_card(scrollable_frame, "Lancement")
        launch_btn_frame = ttk.Frame(launch_frame, style='CardBody.TFrame')
        launch_btn_frame.pack(fill=tk.X)
        for col in range(3):
            launch_btn_frame.columnconfigure(col, weight=1, uniform="btn")
        ttk.Button(launch_btn_frame, text="Lancer dans l’app", style='Accent.TButton',
                   command=lambda: self.launch_scrcpy(embedded=True)).grid(
            row=0, column=0, sticky='ew', padx=(0, px(8)))
        ttk.Button(launch_btn_frame, text="Fenêtre séparée", command=self.launch_scrcpy).grid(
            row=0, column=1, sticky='ew', padx=(0, px(8)))
        ttk.Button(launch_btn_frame, text="Mode présentation", style='Ghost.TButton',
                   command=self.launch_presentation).grid(row=0, column=2, sticky='ew')

        # === Source video et audio ===
        source_frame = self.create_card(scrollable_frame, "Source vidéo et audio")
        src_grid = self._form_grid(source_frame)
        radios = ttk.Frame(src_grid, style='CardBody.TFrame')
        for i, (value, label) in enumerate(self.VIDEO_SOURCES):
            ttk.Radiobutton(radios, text=label, value=value,
                            variable=self.config['video_source']).pack(
                side=tk.LEFT, padx=(px(16) if i else 0, 0))
        self._form_row(src_grid, 0, "Vidéo", radios)
        self.camera_facing_combo = self._make_choice(src_grid, 'camera_facing', self.CAMERA_FACINGS, 14)
        self._form_row(src_grid, 1, "Caméra", self.camera_facing_combo)
        self.audio_source_combo = self._make_choice(src_grid, 'audio_source', self.AUDIO_SOURCES, 36)
        self._form_row(src_grid, 2, "Audio", self.audio_source_combo, last=True)
        self._muted(source_frame, "La caméra nécessite Android 12 ou plus. « Sans audio » "
                                  "(Affichage et qualité) désactive l’audio.", pady=(px(12), 0))

        # === Ecran virtuel et application ===
        vd_frame = self.create_card(scrollable_frame, "Écran virtuel et application")
        ttk.Checkbutton(vd_frame, text="Créer un écran virtuel",
                        variable=self.config['new_display']).pack(anchor='w', pady=(0, px(8)))
        vd_grid = self._form_grid(vd_frame)
        self.new_display_entry = ttk.Entry(vd_grid, textvariable=self.config['new_display_size'], width=22)
        self._form_row(vd_grid, 0, "Résolution (facultative)", self.new_display_entry)
        self._form_row(vd_grid, 1, "Application à lancer (package)",
                       ttk.Entry(vd_grid, textvariable=self.config['start_app'], width=36), last=True)
        self._muted(vd_frame, "Ex. de résolution : 1920x1080 ou 1920x1080/420 (vide = taille de l’écran).\n"
                              "Ex. d’application : org.mozilla.firefox, ?firefox (par nom), "
                              "+package (forcer l’arrêt avant).", pady=(px(12), 0))

        # === Clavier, souris et fenetre ===
        input_frame = self.create_card(scrollable_frame, "Clavier, souris et fenêtre")
        self.readonly_badge = ttk.Label(input_frame.header, text="Lecture seule", style='Card.Badge.TLabel')
        in_grid = self._form_grid(input_frame)
        self.keyboard_combo = self._make_choice(in_grid, 'keyboard', self.INPUT_MODES, 26)
        self._form_row(in_grid, 0, "Clavier", self.keyboard_combo)
        self.mouse_combo = self._make_choice(in_grid, 'mouse', self.INPUT_MODES, 26)
        self._form_row(in_grid, 1, "Souris", self.mouse_combo)
        self._form_row(in_grid, 2, "Touche de raccourci (MOD)",
                       self._make_choice(in_grid, 'shortcut_mod', self.SHORTCUT_MODS, 36))
        ttk.Checkbutton(in_grid, text="Lecture seule (aucun contrôle)",
                        variable=self.config['no_control']).grid(
            row=3, column=0, columnspan=2, sticky='w')
        ttk.Checkbutton(in_grid, text="Toujours au premier plan (fenêtre séparée)",
                        variable=self.config['always_on_top']).grid(
            row=4, column=0, columnspan=2, sticky='w')
        self._muted(input_frame, "UHID/AOA : configurez une fois la disposition du clavier physique sur le "
                                 "téléphone (MOD+K). AOA ne fonctionne qu’en USB.", pady=(px(8), 0))

        # Griser les champs camera / ecran virtuel / entrees selon les choix
        self.config['video_source'].trace_add('write', lambda *a: self._update_source_widgets())
        self.config['new_display'].trace_add('write', lambda *a: self._update_source_widgets())
        self.config['no_control'].trace_add('write', lambda *a: self._update_source_widgets())
        self._update_source_widgets()

        # === Affichage et qualite ===
        options_frame = self.create_card(scrollable_frame, "Affichage et qualité")
        checks_frame = ttk.Frame(options_frame, style='CardBody.TFrame')
        checks_frame.pack(fill=tk.X)
        checks_frame.columnconfigure(0, weight=1, uniform='opt')
        checks_frame.columnconfigure(1, weight=1, uniform='opt')
        checks = [("Éteindre l’écran du téléphone", 'turn_screen_off'),
                  ("Garder le téléphone éveillé", 'stay_awake'),
                  ("Plein écran", 'fullscreen'),
                  ("Afficher les touches", 'show_touches'),
                  ("Sans audio", 'no_audio')]
        for i, (label, key) in enumerate(checks):
            ttk.Checkbutton(checks_frame, text=label, variable=self.config[key]).grid(
                row=i // 2, column=i % 2, sticky='w', padx=(0, px(16)))
        params = self._form_grid(options_frame, pady_top=px(12))
        self._form_row(params, 0, "Résolution max.",
                       self._make_value_combo(params, 'max_size', ['1920', '1280', '1024', '800'],
                                              "Native", 12))
        self._form_row(params, 1, "Débit vidéo",
                       ttk.Combobox(params, textvariable=self.config['bitrate'],
                                    values=['2M', '4M', '8M', '16M', '32M'], width=12))
        self._form_row(params, 2, "Images/s max.",
                       self._make_value_combo(params, 'max_fps', ['15', '30', '60'], "Illimité", 12),
                       last=True)

        # === Enregistrement ===
        record_frame = self.create_card(scrollable_frame, "Enregistrement")
        rec_grid = self._form_grid(record_frame)
        path_frame = ttk.Frame(rec_grid, style='CardBody.TFrame')
        ttk.Entry(path_frame, textvariable=self.config['record_path']).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(path_frame, text="Parcourir…", command=self.browse_folder).pack(
            side=tk.LEFT, padx=(px(8), 0))
        self._form_row(rec_grid, 0, "Dossier", path_frame, sticky='ew')
        self.record_format = tk.StringVar(value='MP4')
        self._form_row(rec_grid, 1, "Format",
                       ttk.Combobox(rec_grid, textvariable=self.record_format, values=['MP4', 'MKV'],
                                    state='readonly', width=8))
        ttk.Checkbutton(rec_grid, text="Enregistrer sans afficher (pas de fenêtre)",
                        variable=self.config['record_no_window']).grid(
            row=2, column=0, columnspan=2, sticky='w')

        record_btn_frame = ttk.Frame(record_frame, style='CardBody.TFrame')
        record_btn_frame.pack(fill=tk.X, pady=(px(12), 0))
        self.record_mp4_btn = ttk.Button(record_btn_frame, text="Enregistrer", command=self._toggle_recording)
        self.record_mp4_btn.pack(side=tk.LEFT)
        self.record_stop_btn = ttk.Button(record_btn_frame, text="Arrêter l’enregistrement",
                                          style='Danger.TButton', state='disabled',
                                          command=self.stop_recording)
        ttk.Button(record_btn_frame, text="Capture d’écran", style='Ghost.TButton',
                   command=self.take_screenshot).pack(side=tk.LEFT, padx=(px(8), 0))

        ttk.Label(scrollable_frame, text="Les réglages sont enregistrés automatiquement.",
                  style='Muted.TLabel').pack(anchor='w', pady=(0, px(12)))

    def create_diagnostic_tab(self):
        """Crée l'onglet de diagnostic (inclut mise a jour)"""
        px = self.px
        tab = self.tab_diagnostic

        scrollable_frame, canvas = self.create_scrollable_tab(tab)

        # === Etat du systeme + diagnostic ===
        header_frame = self.create_card(scrollable_frame, "État du système")
        state_grid = ttk.Frame(header_frame, style='CardBody.TFrame')
        state_grid.pack(fill=tk.X)
        state_grid.columnconfigure(1, minsize=px(200))
        self.diag_state_rows = {}
        for row, (key, label) in enumerate((('scrcpy', "scrcpy"), ('adb', "ADB"),
                                            ('device', "Appareil"),
                                            ('folder', "Dossier d’enregistrement"))):
            dot = ttk.Label(state_grid, text="●", style='Card.Muted.TLabel')
            dot.grid(row=row, column=0, sticky='w', padx=(0, px(8)), pady=(0, px(4)))
            ttk.Label(state_grid, text=label, style='Card.TLabel').grid(
                row=row, column=1, sticky='w', pady=(0, px(4)))
            value = ttk.Label(state_grid, text="", style='Card.TLabel')
            value.grid(row=row, column=2, sticky='w', pady=(0, px(4)))
            self.diag_state_rows[key] = (dot, value)

        btn_frame = ttk.Frame(header_frame, style='CardBody.TFrame')
        btn_frame.pack(fill=tk.X, pady=(px(12), 0))
        self.run_diag_btn = ttk.Button(btn_frame, text="Lancer le diagnostic", style='Accent.TButton',
                                       command=self.run_full_diagnostic)
        self.run_diag_btn.pack(side=tk.LEFT)
        # Bouton pour installer scrcpy (visible si non installe)
        self.install_scrcpy_btn = ttk.Button(btn_frame, text="Installer scrcpy", style='Accent.TButton',
                                             command=self.install_scrcpy_clicked)
        if not self.is_scrcpy_installed():
            self.install_scrcpy_btn.pack(side=tk.LEFT, padx=(px(8), 0))

        # Resultats du diagnostic
        self.diag_text = tk.Text(header_frame, height=10, state='disabled', wrap=tk.WORD)
        self.diag_text.pack(fill=tk.BOTH, pady=(px(12), 0), expand=True)
        style_log_tags(self.diag_text, COLORS, self.fonts)
        self._text_hint(self.diag_text, "Le diagnostic vérifie les fichiers de scrcpy, ADB, l’appareil "
                                        "connecté et le dossier d’enregistrement.")

        # === Mise a jour ===
        update_frame = self.create_card(scrollable_frame, "Mise à jour de scrcpy")
        version_row = ttk.Frame(update_frame, style='CardBody.TFrame')
        version_row.pack(fill=tk.X)
        ttk.Label(version_row, text="Version installée", style='Card.TLabel').pack(side=tk.LEFT)
        self.current_version_label = ttk.Label(version_row, text=f"{self.current_version}",
                                               style='Card.Strong.TLabel')
        self.current_version_label.pack(side=tk.LEFT, padx=(px(12), 0))

        update_btn_row = ttk.Frame(update_frame, style='CardBody.TFrame')
        update_btn_row.pack(fill=tk.X, pady=(px(12), 0))
        self.update_btn = ttk.Button(update_btn_row, text="Rechercher des mises à jour",
                                     command=self.check_update)
        self.update_btn.pack(side=tk.LEFT)
        ttk.Button(update_btn_row, text="Notes de version (GitHub)", style='Link.TButton',
                   command=lambda: os.startfile(GITHUB_RELEASES_URL)).pack(side=tk.LEFT, padx=(px(12), 0))

        # Bouton de mise a jour (cache par defaut) + progression
        self.update_btn_frame = ttk.Frame(update_frame, style='CardBody.TFrame')
        self.update_btn_frame.pack(fill=tk.X)
        self.do_update_btn = ttk.Button(self.update_btn_frame, text="Télécharger et installer",
                                        style='Accent.TButton',
                                        command=self.download_and_install_update)
        self.update_progressbar = ttk.Progressbar(update_frame, mode='determinate', maximum=100)

        # Resultat mise a jour
        self.update_result_text = tk.Text(update_frame, height=5, state='disabled', wrap=tk.WORD)
        self.update_result_text.pack(fill=tk.X, pady=(px(12), 0))
        style_log_tags(self.update_result_text, COLORS, self.fonts)
        self._text_hint(self.update_result_text, "La recherche compare la version installée à la "
                                                 "dernière version publiée sur GitHub.")

        # === Solutions ===
        solutions_frame = self.create_card(scrollable_frame, "Solutions aux erreurs courantes")
        error_select_frame = ttk.Frame(solutions_frame, style='CardBody.TFrame')
        error_select_frame.pack(fill=tk.X)
        ttk.Label(error_select_frame, text="Problème", style='Card.TLabel').pack(side=tk.LEFT)
        self.error_combo = ttk.Combobox(error_select_frame, values=[
            "Aucun appareil détecté",
            "Appareil non autorisé",
            "Appareil hors ligne",
            "Connexion Wi-Fi refusée",
            "Échec de connexion Wi-Fi",
            "Incompatibilité Android 16"
        ], width=30, state='readonly')
        self.error_combo.set("Choisir un problème…")
        self.error_combo.pack(side=tk.LEFT, padx=(px(12), 0))
        self.error_combo.bind('<<ComboboxSelected>>', self.show_error_solution)

        self.solution_text = tk.Text(solutions_frame, height=7, state='disabled', wrap=tk.WORD)
        self.solution_text.pack(fill=tk.BOTH, pady=(px(12), 0), expand=True)
        style_log_tags(self.solution_text, COLORS, self.fonts)
        self._text_hint(self.solution_text, "Choisissez un problème pour afficher ses causes "
                                            "et les solutions.")

    def load_window_geometry(self):
        """Charge la geometrie de la fenetre depuis le fichier de config"""
        self.migrate_old_config()
        try:
            if os.path.exists(self.config_file):
                import configparser
                config = configparser.ConfigParser()
                config.read(self.config_file, encoding='utf-8')
                if config.has_option('window', 'geometry'):
                    self.window_geometry = config.get('window', 'geometry')
        except:
            pass
    
    def save_window_geometry(self):
        """Sauvegarde la geometrie de la fenetre"""
        try:
            import configparser
            config = configparser.ConfigParser()
            if os.path.exists(self.config_file):
                config.read(self.config_file, encoding='utf-8')
            
            if not config.has_section('window'):
                config.add_section('window')
            
            config.set('window', 'geometry', self._logical_geometry())
            
            with open(self.config_file, 'w', encoding='utf-8') as f:
                config.write(f)
        except:
            pass
    
    def on_closing(self):
        """Gestion de la fermeture de la fenetre"""
        if self.is_recording():
            if messagebox.askyesno("Enregistrement en cours",
                                   "Un enregistrement est en cours.\n\n"
                                   "L’arrêter proprement (fichier finalisé) avant de quitter ?\n"
                                   "Non : il continue après la fermeture de l’application."):
                proc, self.record_process = self.record_process, None
                self._graceful_stop(proc)
        if self._autosave_job:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
            self._autosave_job = None
        self.save_config(quiet=True)
        self.save_window_geometry()
        # Ne pas laisser un scrcpy orphelin (ecran du telephone reste eteint)
        self.stop_embedded_scrcpy(quiet=True)
        self.root.destroy()
        
    def create_help_tab(self):
        """Crée l'onglet d'aide"""
        px = self.px
        scrollable_frame, canvas = self.create_scrollable_tab(self.tab_help)

        # Raccourcis clavier
        shortcuts_frame = self.create_card(scrollable_frame, "Raccourcis clavier")
        groups = [
            ("Dans Android Mirror", None, [
                ("F5", "Actualiser les appareils"),
                ("Ctrl+L", "Lancer en fenêtre séparée"),
                ("Ctrl+E", "Lancer dans l’application")]),
            ("Dans la fenêtre scrcpy · Navigation",
             "MOD = Alt gauche ou Win gauche par défaut, modifiable dans "
             "Configuration › Clavier, souris et fenêtre.", [
                ("MOD+H ou clic molette", "Bouton Accueil"),
                ("MOD+B ou clic droit", "Bouton Retour"),
                ("MOD+S", "Applications récentes"),
                ("MOD+M", "Menu")]),
            ("Affichage", None, [
                ("MOD+F", "Plein écran / fenêtre"),
                ("MOD+G", "Redimensionner 1:1"),
                ("MOD+W", "Supprimer les bandes noires"),
                ("MOD+Gauche / MOD+Droite", "Pivoter l’affichage"),
                ("MOD+R", "Pivoter l’écran du téléphone"),
                ("MOD+Z / MOD+Maj+Z", "Figer / reprendre l’affichage")]),
            ("Contrôle du téléphone", None, [
                ("MOD+P", "Bouton Marche/Arrêt"),
                ("MOD+O", "Éteindre l’écran du téléphone"),
                ("MOD+Maj+O", "Allumer l’écran du téléphone"),
                ("MOD+Haut / MOD+Bas", "Volume + / −"),
                ("MOD+N / MOD+Maj+N", "Ouvrir / fermer les notifications"),
                ("MOD+K", "Réglages du clavier physique (UHID/AOA)")]),
            ("Presse-papiers", None, [
                ("MOD+C / MOD+X", "Copier / couper (téléphone)"),
                ("MOD+V", "Coller le presse-papiers du PC"),
                ("MOD+Maj+V", "Taper le presse-papiers comme du texte"),
                ("Ctrl+C / Ctrl+V", "Transmis au téléphone (copie synchronisée)")]),
            ("Souris et fichiers", None, [
                ("Ctrl+clic-glisser", "Pincer pour zoomer / pivoter"),
                ("Glisser un APK", "Installer l’APK"),
                ("Glisser un autre fichier", "Copier dans /sdcard/Download/")]),
        ]
        grid = ttk.Frame(shortcuts_frame, style='CardBody.TFrame')
        grid.pack(fill=tk.X)
        grid.columnconfigure(0, minsize=px(230))
        grid.columnconfigure(1, weight=1)
        row = 0
        for g, (title, note, items) in enumerate(groups):
            ttk.Label(grid, text=title, style='Card.Strong.TLabel').grid(
                row=row, column=0, columnspan=2, sticky='w', pady=(px(16) if g else 0, px(4)))
            row += 1
            if note:
                ttk.Label(grid, text=note, style='Card.Muted.TLabel', wraplength=px(600),
                          justify='left').grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, px(6)))
                row += 1
            for key, action in items:
                ttk.Label(grid, text=key, style='Card.Mono.TLabel').grid(
                    row=row, column=0, sticky='w', padx=(0, px(12)), pady=px(2))
                ttk.Label(grid, text=action, style='Card.TLabel').grid(
                    row=row, column=1, sticky='w', pady=px(2))
                row += 1

        # Emplacements
        paths_frame = self.create_card(scrollable_frame, "Emplacements")
        pgrid = ttk.Frame(paths_frame, style='CardBody.TFrame')
        pgrid.pack(fill=tk.X)
        pgrid.columnconfigure(0, minsize=px(170))
        pgrid.columnconfigure(1, weight=1)

        ttk.Label(pgrid, text="Dossier de scrcpy", style='Card.TLabel').grid(
            row=0, column=0, sticky='w', pady=(0, px(8)))
        self.scrcpy_path_label = ttk.Label(pgrid, text=self._short_path(self.scrcpy_dir),
                                           style='Card.Mono.TLabel')
        self.scrcpy_path_label.grid(row=0, column=1, sticky='w', padx=(0, px(12)), pady=(0, px(8)))
        Tooltip(self.scrcpy_path_label, self.scrcpy_dir)
        ttk.Button(pgrid, text="Ouvrir le dossier", style='Ghost.TButton',
                   command=lambda: os.startfile(self.scrcpy_dir) if os.path.exists(self.scrcpy_dir) else None
                   ).grid(row=0, column=2, sticky='e', pady=(0, px(8)))

        ttk.Label(pgrid, text="Dossier des données", style='Card.TLabel').grid(row=1, column=0, sticky='w')
        data_label = ttk.Label(pgrid, text=self._short_path(self.data_dir), style='Card.Mono.TLabel')
        data_label.grid(row=1, column=1, sticky='w', padx=(0, px(12)))
        Tooltip(data_label, self.data_dir)
        ttk.Button(pgrid, text="Ouvrir le dossier", style='Ghost.TButton',
                   command=lambda: os.startfile(self.data_dir)).grid(row=1, column=2, sticky='e')

        # Documentation
        doc_frame = self.create_card(scrollable_frame, "Documentation",
                                     "Guide complet d’Android Mirror et de scrcpy (page HTML).")
        ttk.Button(doc_frame, text="Ouvrir la documentation complète",
                   command=self.show_help).pack(anchor='w')

    def create_embed_tab(self):
        """Cree l'onglet avec la vue integree de scrcpy"""
        px = self.px
        tab = self.tab_embed

        # Barre d'outils
        controls_frame = ttk.Frame(tab)
        controls_frame.pack(fill=tk.X, pady=(0, px(12)))

        ttk.Button(controls_frame, text="Lancer dans l’app", style='Accent.TButton',
                   command=lambda: self.launch_scrcpy(embedded=True)).pack(side=tk.LEFT)
        ttk.Button(controls_frame, text="Fenêtre séparée",
                   command=lambda: self.launch_scrcpy(embedded=False)).pack(side=tk.LEFT, padx=(px(8), 0))
        self.embed_stop_btn = ttk.Button(controls_frame, text="Arrêter", style='Danger.TButton',
                                         command=self.stop_embedded_scrcpy, state='disabled')
        self.embed_stop_btn.pack(side=tk.LEFT, padx=(px(8), 0))
        ttk.Separator(controls_frame, orient='vertical').pack(side=tk.LEFT, fill=tk.Y,
                                                              padx=px(12), pady=px(4))

        def icon_button(icon, tip, command):
            btn = ttk.Button(controls_frame, text=icon, style='Page.Icon.TButton', command=command)
            btn.pack(side=tk.LEFT, padx=(0, px(4)))
            return btn, Tooltip(btn, tip)

        icon_button(ICONS['capture'], "Capture d’écran", self.take_screenshot)
        self.toolbar_rec_btn, self.toolbar_rec_tip = icon_button(
            ICONS['rec'], "Enregistrer l’écran", self._toggle_recording)
        icon_button(ICONS['apk'], "Installer un APK…", self.install_apk)
        icon_button(ICONS['upload'], "Envoyer un fichier…", self.push_files)

        # Selecteur d'appareil (synchronise avec la liste de l'onglet Configuration)
        # (rangee affichee seulement quand plusieurs appareils sont prets)
        self._device_combo_map = {}
        self.device_row = ttk.Frame(tab)
        ttk.Label(self.device_row, text="Appareil", style='Muted.TLabel').pack(side=tk.LEFT)
        self.device_combo = ttk.Combobox(self.device_row, state='readonly', width=36)
        self.device_combo.set("Aucun appareil prêt")
        self.device_combo.pack(side=tk.LEFT, padx=(px(8), 0))
        self.device_combo.bind('<<ComboboxSelected>>', self._on_device_combo)

        # Zone d'affichage pour scrcpy
        self.embed_frame = ttk.Frame(tab)
        self.embed_frame.pack(fill=tk.BOTH, expand=True)

        # Canvas qui contiendra la fenetre scrcpy (SetParent)
        self.embed_canvas = tk.Canvas(self.embed_frame, bg=COLORS['field'], highlightthickness=1,
                                      highlightbackground=COLORS['border'],
                                      highlightcolor=COLORS['border'])
        self.embed_canvas.pack(fill=tk.BOTH, expand=True)

        # Etat vide (masque des que la fenetre scrcpy est integree)
        self.placeholder = ttk.Frame(self.embed_canvas, style='Placeholder.TFrame')
        self.embed_frame.bind('<Configure>', lambda e: self._sync_placeholder())
        self._placeholder_key = '?'

    def create_card(self, parent, title, description=None):
        """Crée une carte avec titre ; retourne le corps de la carte (attribut .header = ligne de titre)"""
        px = self.px
        card = ttk.Frame(parent, style='Card.TFrame', padding=px(16))
        card.pack(fill=tk.X, pady=(0, px(12)))
        header = ttk.Frame(card, style='CardBody.TFrame')
        header.pack(fill=tk.X)
        ttk.Label(header, text=title, style='Card.Section.TLabel').pack(side=tk.LEFT)
        if description:
            ttk.Label(card, text=description, style='Card.Muted.TLabel',
                      wraplength=px(640), justify='left').pack(anchor='w', pady=(px(2), 0))
        body = ttk.Frame(card, style='CardBody.TFrame')
        body.pack(fill=tk.X, pady=(px(12) if description else px(8), 0))
        body.header = header
        body.card = card
        return body

    def log(self, message, level='info'):
        """Ajoute un message au journal (tiroir) et a la barre d'etat"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_text.configure(state='normal')
        self.status_text.insert(tk.END, f"{timestamp}  ", 'time')
        self.status_text.insert(tk.END, f"{message}\n", level)
        self.status_text.see(tk.END)
        self.status_text.configure(state='disabled')

        # Dernier message dans la barre d'etat (tronque), couleur selon le niveau
        first = str(message).splitlines()[0] if message else ''
        short = first if len(first) <= 90 else first[:89] + '…'
        style = {'error': 'Status.Error.TLabel', 'warning': 'Status.Warning.TLabel',
                 'success': 'Status.Success.TLabel'}.get(level, 'Status.Muted.TLabel')
        self.status_msg.configure(text=short, style=style)
        if level == 'error':
            self._last_error_msg = short
            if not self._log_open:
                self.log_errors += 1
                self.log_toggle_btn.configure(text=f"Journal ({self.log_errors})")

        # Analyser le message pour détecter les erreurs
        self.analyze_for_errors(message)

    # Messages reels de scrcpy/adb -> cle de error_solutions
    ERROR_ALIASES = (
        ("could not find any adb device", "no devices"),
        ("no devices/emulators found", "no devices"),
        ("device not found", "no devices"),
        ("device unauthorized", "unauthorized"),
        ("device offline", "offline"),
    )
    # Lignes qui suivent une erreur deja signalee : ne pas ecraser le diagnostic precis
    ERROR_NOISE = ("server connection failed",)

    def analyze_for_errors(self, message):
        """Analyse un message pour détecter les erreurs et suggérer des solutions"""
        message_lower = message.lower()
        if any(n in message_lower for n in self.ERROR_NOISE) and self._detected_error:
            return

        keys = [alias for text, alias in self.ERROR_ALIASES if text in message_lower]
        keys += [k for k in self.error_solutions if k in message_lower]
        for error_key in keys:
            if error_key == 'error':
                # Generique : seulement pour les vraies lignes d'erreur, en gardant le texte exact
                if not re.search(r'\berror\b', message_lower):
                    continue
                self._last_error_line = message
            # Pas de changement d'onglet force : bandeau "Erreur detectee" + solution prete
            self.show_specific_error(error_key)
            self._detected_error = error_key
            self._refresh_infobar()
            break

    def show_specific_error(self, error_key):
        """Affiche la solution pour une erreur spécifique"""
        if error_key not in self.error_solutions:
            return
            
        error_info = self.error_solutions[error_key]
        
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        
        self.diag_text.insert(tk.END, "Erreur détectée\n\n", 'title')
        self.diag_text.insert(tk.END, f"Problème : {error_info['description']}\n\n", 'error')
        last = getattr(self, '_last_error_line', None)
        if error_key == 'error' and last:
            self.diag_text.insert(tk.END, f"Message : {last}\n\n", 'warning')
        
        self.diag_text.insert(tk.END, "Causes possibles :\n", 'header')
        for cause in error_info['causes']:
            self.diag_text.insert(tk.END, f"  - {cause}\n", 'warning')
        
        self.diag_text.insert(tk.END, "\nSolutions :\n", 'header')
        for solution in error_info['solutions']:
            self.diag_text.insert(tk.END, f"  {solution}\n", 'solution')
        
        self.diag_text.configure(state='disabled')
        
    def show_error_solution(self, event=None):
        """Affiche la solution pour l'erreur sélectionnée"""
        selection = self.error_combo.get()
        
        error_map = {
            "Aucun appareil détecté": "no devices",
            "Appareil non autorisé": "unauthorized",
            "Appareil hors ligne": "offline",
            "Connexion Wi-Fi refusée": "connection refused",
            "Échec de connexion Wi-Fi": "failed to connect",
            "Incompatibilité Android 16": "abstractmethoderror"
        }
        
        if selection in error_map:
            error_key = error_map[selection]
            error_info = self.error_solutions[error_key]
            
            self.solution_text.configure(state='normal')
            self.solution_text.delete('1.0', tk.END)
            
            self.solution_text.insert(tk.END, f"{error_info['description']}\n\n", 'title')
            
            self.solution_text.insert(tk.END, "Causes possibles :\n", 'cause')
            for cause in error_info['causes']:
                self.solution_text.insert(tk.END, f"  - {cause}\n")
            
            self.solution_text.insert(tk.END, "\nSolutions :\n", 'solution')
            for solution in error_info['solutions']:
                self.solution_text.insert(tk.END, f"  {solution}\n")
            
            self.solution_text.configure(state='disabled')
    
    # === FONCTIONS DE MISE À JOUR ===
    
    def check_update_silent(self):
        """Vérifie les mises à jour silencieusement au démarrage"""
        try:
            latest = self.get_latest_version()
            if latest and self.compare_versions(latest['version'], self.current_version) > 0:
                # Mise à jour disponible - afficher l'indicateur
                self.root.after(0, lambda: self.update_indicator.pack(side=tk.LEFT))
        except:
            pass
    
    def check_update(self):
        """Vérifie si une mise à jour est disponible"""
        # Le resultat s'affiche dans l'onglet Diagnostic : y aller (sinon le bouton
        # du bandeau semble ne rien faire quand on est sur un autre onglet)
        if hasattr(self, 'tab_diagnostic'):
            self.notebook.select(self.tab_diagnostic)
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Vérification en cours…\n", 'info')
        self.update_result_text.configure(state='disabled')

        def check_thread():
            try:
                latest = self.get_latest_version()
                self.root.after(0, lambda: self.display_update_result(latest))
            except Exception as e:
                err = str(e) or e.__class__.__name__  # `e` n'existe plus quand la lambda s'execute
                self.root.after(0, lambda: self.display_update_error(err))
        
        threading.Thread(target=check_thread, daemon=True).start()
    
    def get_latest_version(self):
        """Récupère la dernière version depuis GitHub"""
        try:
            with self._http_get(GITHUB_API_URL, timeout=10) as response:
                data = json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                raise Exception("Limite de requêtes GitHub atteinte, réessayez dans une heure.")
            raise

        version = data['tag_name'].lstrip('v')

        # Trouver le fichier Windows 64 bits et le fichier de sommes SHA-256
        download_url = sha256_url = None
        for asset in data.get('assets', []):
            name = asset['name'].lower()
            if re.match(r'scrcpy-win64-v[\d.]+\.zip$', name):
                download_url = asset['browser_download_url']
            elif name == 'sha256sums.txt':
                sha256_url = asset['browser_download_url']

        return {
            'version': version,
            'download_url': download_url,
            'sha256_url': sha256_url,
            'name': data.get('name') or data['tag_name'],
            'body': (data.get('body') or '')[:500],
            'published_at': data.get('published_at')
        }
    
    def compare_versions(self, v1, v2):
        """Compare deux versions. Retourne >0 si v1 > v2, <0 si v1 < v2, 0 si égales"""
        def parse(v):
            return [int(x) for x in re.findall(r'\d+', v)]
        
        p1, p2 = parse(v1), parse(v2)
        
        for i in range(max(len(p1), len(p2))):
            n1 = p1[i] if i < len(p1) else 0
            n2 = p2[i] if i < len(p2) else 0
            if n1 != n2:
                return n1 - n2
        return 0
    
    def display_update_result(self, latest):
        """Affiche le résultat de la vérification"""
        self.latest_version_info = latest
        
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        
        comparison = self.compare_versions(latest['version'], self.current_version)
        
        if comparison > 0:
            self.update_result_text.insert(tk.END, "Mise à jour disponible\n\n", 'title')
            self.update_result_text.insert(tk.END, f"Version actuelle :  {self.current_version}\n", 'info')
            self.update_result_text.insert(tk.END, f"Nouvelle version :  {latest['version']}\n\n", 'version')
            self.update_result_text.insert(tk.END, f"{latest['name']}\n\n", 'info')
            
            if latest['body']:
                self.update_result_text.insert(tk.END, "Notes de version :\n", 'info')
                self.update_result_text.insert(tk.END, f"{latest['body'][:300]}...\n", 'info')
            
            # Afficher le bouton de mise à jour
            self.do_update_btn.pack(side=tk.LEFT, pady=(self.px(12), 0))
            self.update_indicator.pack(side=tk.LEFT)
            
        elif comparison == 0:
            self.update_result_text.insert(tk.END, "scrcpy est à jour\n\n", 'title')
            self.update_result_text.insert(tk.END, f"Version installée : {self.current_version}\n", 'version')
            self.update_result_text.insert(tk.END, f"Dernière version :  {latest['version']}\n", 'info')
            self.do_update_btn.pack_forget()
            self.update_indicator.pack_forget()
            
        else:
            self.update_result_text.insert(tk.END, "Version de développement\n\n", 'warning')
            self.update_result_text.insert(tk.END, f"Version installée : {self.current_version}\n", 'version')
            self.update_result_text.insert(tk.END, f"Version stable :    {latest['version']}\n", 'info')
            self.update_result_text.insert(tk.END, "\nVous utilisez une version plus récente que la version stable.\n", 'info')
            self.do_update_btn.pack_forget()
        
        self.update_result_text.configure(state='disabled')
    
    def display_update_error(self, error):
        """Affiche une erreur de vérification"""
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Échec de la vérification\n\n", 'error')
        self.update_result_text.insert(tk.END, f"Impossible de vérifier les mises à jour :\n{error}\n\n", 'info')
        self.update_result_text.insert(tk.END, "Vérifiez votre connexion Internet ou consultez :\n", 'info')
        self.update_result_text.insert(tk.END, GITHUB_RELEASES_URL, 'version')
        self.update_result_text.configure(state='disabled')
    
    # --- Helpers de telechargement (utilises par l'installation ET la mise a jour) ---

    def _http_get(self, url, timeout=30):
        req = urllib.request.Request(url, headers={'User-Agent': 'android-mirror-gui'})
        return urllib.request.urlopen(req, timeout=timeout)

    def _download_release(self, info, temp_dir, progress):
        """Telecharge le zip, verifie le SHA-256 et l'extrait.
        Retourne le dossier qui contient scrcpy.exe. `progress(msg)` est appele depuis le thread."""
        zip_file = os.path.join(temp_dir, 'scrcpy.zip')
        sha = hashlib.sha256()

        with self._http_get(info['download_url'], timeout=60) as resp, open(zip_file, 'wb') as out:
            total = int(resp.headers.get('Content-Length') or 0)
            done, last_pct = 0, -10
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    if pct >= last_pct + 10:
                        last_pct = pct
                        progress(f"Téléchargement… {pct} % ({done // 1048576} / {total // 1048576} Mo)")

        if total and done != total:
            raise Exception(f"Téléchargement incomplet ({done}/{total} octets)")

        # Verification d'integrite avec SHA256SUMS.txt publie par scrcpy
        if info.get('sha256_url'):
            progress("Vérification de l’intégrité (SHA-256)…")
            with self._http_get(info['sha256_url']) as resp:
                sums = resp.read().decode('utf-8', 'replace')
            asset_name = info['download_url'].rsplit('/', 1)[-1]
            expected = None
            for line in sums.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[-1].lstrip('*') == asset_name:
                    expected = parts[0].lower()
                    break
            if expected and expected != sha.hexdigest():
                raise Exception("Le fichier téléchargé est corrompu (SHA-256 invalide). Mise à jour annulée.")

        progress("Extraction…")
        extract_root = os.path.join(temp_dir, 'extract')
        root_real = os.path.realpath(extract_root)
        with zipfile.ZipFile(zip_file, 'r') as zf:
            for member in zf.namelist():  # protection zip-slip
                target = os.path.realpath(os.path.join(extract_root, member))
                if not (target == root_real or target.startswith(root_real + os.sep)):
                    raise Exception(f"Archive invalide (chemin suspect : {member})")
            zf.extractall(extract_root)

        for dirpath, _dirs, files in os.walk(extract_root):
            if 'scrcpy.exe' in files:
                return dirpath
        raise Exception("scrcpy.exe introuvable dans l’archive")

    def _stop_scrcpy_processes(self, folder):
        """Arrete scrcpy/adb lances depuis `folder` (sinon Windows verrouille les fichiers).
        N'affecte pas les autres installations de scrcpy/adb du systeme. Appele depuis un thread."""
        if hasattr(self, 'scrcpy_process') and self.scrcpy_process:
            try:
                self.scrcpy_process.terminate()
            except Exception:
                pass
            self.scrcpy_process = None
            self.scrcpy_hwnd = None

        flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        adb = os.path.join(folder, 'adb.exe')
        if os.path.exists(adb):
            try:
                subprocess.run([adb, 'kill-server'], cwd=folder, capture_output=True,
                               timeout=10, creationflags=flags)
            except Exception:
                pass

        if sys.platform == 'win32':
            # Le dossier est passe par variable d'environnement (pas d'interpolation dans le script)
            def norm(path):
                # Windows renvoie le chemin tel qu'il a ete lance (court "ANTOIN~1" ou long)
                path = os.path.realpath(path)
                buf = ctypes.create_unicode_buffer(32768)
                if ctypes.windll.kernel32.GetLongPathNameW(path, buf, 32768):
                    path = buf.value
                return os.path.normcase(path)

            target = norm(folder).rstrip(os.sep) + os.sep
            try:
                out = subprocess.run(
                    ['powershell', '-NoProfile', '-NonInteractive', '-Command',
                     "Get-Process scrcpy,adb -ErrorAction SilentlyContinue | "
                     "ForEach-Object { \"$($_.Id)|$($_.Path)\" }"],
                    capture_output=True, text=True, timeout=20, creationflags=flags).stdout
                for line in out.splitlines():
                    pid, _, path = line.strip().partition('|')
                    if pid.isdigit() and path and norm(path).startswith(target):
                        subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True,
                                       timeout=10, creationflags=flags)
            except Exception:
                pass
        time.sleep(1)

    def _install_files(self, src_dir, dest_dir, backup_dir, progress):
        """Copie tous les fichiers de src_dir vers dest_dir avec sauvegarde et rollback."""
        os.makedirs(dest_dir, exist_ok=True)
        os.makedirs(backup_dir, exist_ok=True)
        names = [n for n in os.listdir(src_dir) if os.path.isfile(os.path.join(src_dir, n))]
        replaced, created = [], []
        try:
            for name in names:
                dst = os.path.join(dest_dir, name)
                existed = os.path.exists(dst)
                if existed:
                    shutil.copy2(dst, os.path.join(backup_dir, name))
                for attempt in range(10):  # fichier encore verrouille juste apres l'arret du process
                    try:
                        shutil.copy2(os.path.join(src_dir, name), dst)
                        break
                    except PermissionError:
                        if attempt == 9:
                            raise Exception(f"Fichier verrouillé : {name}. Fermez scrcpy/adb puis réessayez.")
                        time.sleep(0.5)
                (replaced if existed else created).append(name)
        except Exception:
            progress("Échec : restauration de l’ancienne version…")
            for name in replaced:
                try:
                    shutil.copy2(os.path.join(backup_dir, name), os.path.join(dest_dir, name))
                except Exception:
                    pass
            for name in created:
                try:
                    os.remove(os.path.join(dest_dir, name))
                except Exception:
                    pass
            raise

    def _read_version(self, folder):
        """Lit la version de scrcpy.exe dans `folder` (sans toucher a Tk)."""
        try:
            result = subprocess.run(
                [os.path.join(folder, 'scrcpy.exe'), '--version'],
                capture_output=True, text=True, timeout=10, cwd=folder,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
            match = re.search(r'scrcpy (\d+\.\d+(?:\.\d+)?)', result.stdout or '')
            if match:
                return match.group(1)
        except Exception:
            pass
        return None

    def download_and_install_update(self):
        """Télécharge, vérifie et installe la mise à jour de scrcpy"""
        if not getattr(self, 'latest_version_info', None) or not self.latest_version_info.get('download_url'):
            messagebox.showerror("Erreur", "Aucune mise à jour disponible ou URL de téléchargement manquante.")
            return

        if self.is_recording():
            messagebox.showwarning("Enregistrement en cours",
                                   "Arrêtez l’enregistrement avant de mettre à jour scrcpy "
                                   "(sinon le fichier vidéo serait perdu).")
            return

        info = dict(self.latest_version_info)
        version = info['version']
        dest_dir = self.scrcpy_dir

        if not messagebox.askyesno("Confirmation",
            f"Voulez-vous télécharger et installer scrcpy {version} ?\n\n"
            "Le miroir en cours sera arrêté et ADB redémarré pendant l’installation."):
            return

        self._adb_busy = True  # pas d'auto-actualisation pendant la mise a jour
        self.do_update_btn.config(state='disabled', text="Mise à jour en cours…")
        self._show_progress("")
        self.update_result_text.configure(state='normal', height=8)
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Mise à jour en cours…\n\n", 'title')
        self.update_result_text.configure(state='disabled')

        def progress(msg):
            self.root.after(0, lambda m=msg: self.update_progress(m))

        def update_thread():
            temp_dir = tempfile.mkdtemp(prefix='androidmirror_update_')
            try:
                extracted_dir = self._download_release(info, temp_dir, progress)
                progress("Arrêt de scrcpy et d’ADB…")
                self._stop_scrcpy_processes(dest_dir)
                progress("Installation des fichiers…")
                self._install_files(extracted_dir, dest_dir, os.path.join(temp_dir, 'backup'), progress)
                new_version = self._read_version(dest_dir) or version
                self.root.after(0, lambda: self.update_complete(new_version))
            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.update_error(err))
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)

        threading.Thread(target=update_thread, daemon=True).start()

    def _show_progress(self, message):
        """Barre de progression de la carte Mise a jour (pourcentage lu dans le message)."""
        bar = getattr(self, 'update_progressbar', None)
        if bar is None:
            return
        if not bar.winfo_manager():
            bar['value'] = 0
            bar.pack(fill=tk.X, pady=(self.px(12), 0), before=self.update_result_text)
        m = re.search(r'(\d+)\s*%', message or '')
        if m:
            bar['value'] = min(100, int(m.group(1)))

    def _hide_progress(self):
        bar = getattr(self, 'update_progressbar', None)
        if bar is not None:
            bar.pack_forget()

    def update_progress(self, message):
        """Met à jour la progression"""
        self._show_progress(message)
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"{message}\n", 'info')
        self.update_result_text.see(tk.END)
        self.update_result_text.configure(state='disabled')

    def update_error(self, error):
        """Affiche une erreur de mise à jour"""
        self._adb_busy = False
        self.do_update_btn.config(state='normal', text="Télécharger et installer")
        self._hide_progress()
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"\nErreur : {error}\n", 'error')
        self.update_result_text.configure(state='disabled')
        self.log(f"Échec de la mise à jour : {error}", 'error')
        messagebox.showerror("Erreur", f"Erreur lors de la mise à jour :\n{error}")
        self.refresh_devices()  # relance le serveur ADB arrete pendant la tentative

    def update_complete(self, new_version):
        """Mise à jour terminée"""
        self._adb_busy = False
        self.do_update_btn.config(state='normal', text="Télécharger et installer")
        self._hide_progress()
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"\nMise à jour terminée : scrcpy {new_version}\n", 'title')
        self.update_result_text.insert(tk.END, "Vous pouvez relancer le miroir.\n", 'info')
        self.update_result_text.see(tk.END)
        self.update_result_text.configure(state='disabled')
        self.log(f"scrcpy mis à jour vers {new_version}", 'success')
        self.refresh_devices()  # redemarre le serveur ADB
        self.detect_scrcpy_options()  # les options supportees ont pu changer

        # Mettre à jour la version affichée
        self.current_version = new_version
        self.version_label.config(text=f"scrcpy {new_version}")
        self.current_version_label.config(text=f"{new_version}")
        self.do_update_btn.pack_forget()
        self.update_indicator.pack_forget()
        
        messagebox.showinfo("Mise à jour terminée", f"Mise à jour vers scrcpy {new_version} terminée.")
        
    # === AUTRES FONCTIONS ===
        
    def install_scrcpy_clicked(self):
        """Bouton installer scrcpy clique"""
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        self.diag_text.insert(tk.END, "Installation de scrcpy…\n\n", 'title')
        self.diag_text.configure(state='disabled')
        
        self.install_scrcpy_btn.config(state='disabled', text="Installation…")
        self.notebook.select(self.tab_diagnostic)
        
        def on_complete(success):
            self.install_scrcpy_btn.config(state='normal', text="Installer scrcpy")
            if success:
                self.install_scrcpy_btn.pack_forget()
            self._sync_ui()
        
        self.download_scrcpy(callback=on_complete)
    
    def run_full_diagnostic(self):
        """Lance un diagnostic complet du systeme"""
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        
        self.diag_text.insert(tk.END, "Diagnostic complet en cours…\n\n", 'title')
        self.root.update()
        
        issues = []
        
        # 1. Vérifier les fichiers scrcpy
        self.diag_text.insert(tk.END, "Vérification des fichiers de scrcpy\n", 'header')
        
        required_files = ['scrcpy.exe', 'adb.exe', 'scrcpy-server']
        for file in required_files:
            filepath = os.path.join(self.scrcpy_dir, file)
            if os.path.exists(filepath):
                self.diag_text.insert(tk.END, f"  [OK] {file} trouvé\n", 'ok')
            else:
                self.diag_text.insert(tk.END, f"  [X] {file} manquant\n", 'error')
                issues.append(f"Fichier manquant : {file}")
        
        # 2. Vérifier ADB
        self.diag_text.insert(tk.END, "\nVérification d’ADB\n", 'header')
        self.root.update()
        
        try:
            adb_path = os.path.join(self.scrcpy_dir, 'adb.exe')
            result = subprocess.run(
                [adb_path, 'version'],
                capture_output=True, text=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            if result.returncode == 0:
                version_line = result.stdout.split('\n')[0]
                self.diag_text.insert(tk.END, f"  [OK] {version_line}\n", 'ok')
            else:
                self.diag_text.insert(tk.END, f"  [X] ADB ne fonctionne pas\n", 'error')
                issues.append("ADB ne fonctionne pas correctement")
        except Exception as e:
            self.diag_text.insert(tk.END, f"  [X] Erreur ADB : {e}\n", 'error')
            issues.append(f"Erreur ADB : {e}")
        
        # 3. Vérifier les appareils
        self.diag_text.insert(tk.END, "\nRecherche des appareils\n", 'header')
        self.root.update()
        
        try:
            adb_path = os.path.join(self.scrcpy_dir, 'adb.exe')
            result = subprocess.run(
                [adb_path, 'devices', '-l'],
                capture_output=True, text=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            
            devices_found = 0
            
            for line in result.stdout.split('\n')[1:]:
                if 'device' in line and 'devices' not in line:
                    if 'unauthorized' in line:
                        self.diag_text.insert(tk.END, f"  [!] Appareil non autorisé : {line.split()[0]}\n", 'warning')
                        issues.append("Appareil non autorisé : acceptez sur le téléphone")
                    elif 'offline' in line:
                        self.diag_text.insert(tk.END, f"  [!] Appareil hors ligne : {line.split()[0]}\n", 'warning')
                        issues.append("Appareil hors ligne")
                    else:
                        self.diag_text.insert(tk.END, f"  [OK] Appareil connecté : {line.strip()}\n", 'ok')
                        devices_found += 1
            
            if devices_found == 0 and not any('autorisé' in i or 'hors ligne' in i for i in issues):
                self.diag_text.insert(tk.END, "  [!] Aucun appareil détecté\n", 'warning')
                issues.append("Aucun appareil connecté")
                
        except Exception as e:
            self.diag_text.insert(tk.END, f"  [X] Erreur : {e}\n", 'error')
            issues.append(f"Erreur lors de la recherche : {e}")
        
        # 4. Vérifier le dossier recordings
        self.diag_text.insert(tk.END, "\nVérification du dossier d’enregistrement\n", 'header')
        
        record_path = self.config['record_path'].get()
        if os.path.exists(record_path):
            self.diag_text.insert(tk.END, f"  [OK] Dossier présent : {record_path}\n", 'ok')
        else:
            try:
                os.makedirs(record_path)
                self.diag_text.insert(tk.END, f"  [OK] Dossier créé : {record_path}\n", 'ok')
            except Exception as e:
                self.diag_text.insert(tk.END, f"  [X] Impossible de créer le dossier : {e}\n", 'error')
                issues.append("Impossible de créer le dossier d’enregistrement")
        
        # Résumé
        self.diag_text.insert(tk.END, "\n" + "─" * 40 + "\n", 'time')
        self.diag_text.insert(tk.END, "Résumé\n", 'title')
        
        if not issues:
            self.diag_text.insert(tk.END, "\n[OK] Tout est correctement configuré.\n", 'ok')
            self.diag_text.insert(tk.END, "Vous pouvez lancer le miroir.\n", 'ok')
            # Cacher le bouton d'installation
            self.install_scrcpy_btn.pack_forget()
        else:
            self.diag_text.insert(tk.END, f"\n[!] {len(issues)} problème(s) détecté(s) :\n\n", 'warning')
            for issue in issues:
                self.diag_text.insert(tk.END, f"  - {issue}\n", 'error')
            
            # Si scrcpy manquant, afficher le bouton d'installation
            if not self.is_scrcpy_installed():
                self.diag_text.insert(tk.END, "\n[INFO] Cliquez sur « Installer scrcpy » pour le télécharger automatiquement.\n", 'solution')
                self.install_scrcpy_btn.pack(side=tk.LEFT, padx=(self.px(8), 0))
            else:
                self.diag_text.insert(tk.END, "\nConsultez les solutions ci-dessous.\n", 'solution')
        
        self.diag_text.configure(state='disabled')
        self._sync_ui()
        
    def adb_cmd(self, *args, serial=None):
        """Commande adb en liste d'arguments (chemin absolu, pas de shell).
        serial=None -> appareil selectionne ; serial=False -> aucun -s."""
        adb = os.path.join(self.scrcpy_dir, 'adb.exe')
        if not os.path.exists(adb):
            adb = 'adb'
        if serial is None:
            serial = self.get_selected_serial()
        return [adb] + (['-s', serial] if serial else []) + list(args)

    def get_selected_serial(self):
        """Serial de l'appareil selectionne (ou du premier appareil pret)."""
        try:
            count = self.devices_listbox.size()
            sel = self.devices_listbox.curselection()
        except Exception:
            return None
        entries = list(self.device_entries)
        if len(entries) != count:
            # Liste remplie autrement (ancien format "serial  etat ...") : relire le texte
            entries = self.parse_adb_devices(
                "\n".join(self.devices_listbox.get(i) for i in range(count)))
            if len(entries) != count:
                return None
        candidates = [entries[i] for i in sel if i < len(entries)] + entries
        for entry in candidates:
            if entry['state'] == 'device':
                return entry['serial']
        return None

    @staticmethod
    def parse_adb_devices(output):
        """Analyse la sortie de `adb devices -l` -> liste de dicts
        {serial, state, model, transport}. Ignore l'en-tete et les lignes '* daemon ...'."""
        entries = []
        for raw in (output or '').splitlines():
            line = raw.strip()
            if not line or line.startswith('*') or line.lower().startswith('list of devices'):
                continue
            # Format: "<serial> <etat> product:x model:Pixel_7 device:y transport_id:1"
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            if state == 'no' and len(parts) > 2 and parts[2] == 'permissions':
                state = 'no permissions'
            props = {}
            for token in parts[2:]:
                key, sep, value = token.partition(':')
                if sep:
                    props[key] = value
            model = props.get('model', '').replace('_', ' ')
            if serial.startswith('emulator-'):
                transport = 'emulateur'
            elif ':' in serial or '._adb-tls-connect' in serial or serial.startswith('adb-'):
                transport = 'wifi'
            else:
                transport = 'usb'
            entries.append({'serial': serial, 'state': state, 'model': model, 'transport': transport})
        return entries

    @staticmethod
    def format_device(entry):
        """Libelle affiche, ex. 'Pixel 7 · R58N12ABCDE (USB)'."""
        states = {'unauthorized': 'non autorisé', 'offline': 'hors ligne',
                  'authorizing': 'autorisation…', 'no permissions': 'sans permission'}
        transports = {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulateur': 'Émulateur'}
        label = f"{entry['model']} · {entry['serial']}" if entry['model'] else entry['serial']
        label += f" ({transports.get(entry['transport'], entry['transport'])})"
        if entry['state'] != 'device':
            label += f" [{states.get(entry['state'], entry['state'])}]"
        return label

    def _populate_devices(self, entries, previous=None):
        """Remplit la liste (thread Tk) en conservant la selection si possible."""
        self.device_entries = list(entries)
        self._device_signature = [(e['serial'], e['state']) for e in entries]
        self.devices_listbox.delete(0, tk.END)
        for entry in entries:
            self.devices_listbox.insert(tk.END, self.format_device(entry))
        ready = [i for i, e in enumerate(entries) if e['state'] == 'device']
        keep = [i for i in ready if entries[i]['serial'] == previous]
        if keep or ready:
            self.devices_listbox.selection_set((keep or ready)[0])
        elif entries:
            self.devices_listbox.selection_set(0)
        self._after_devices_changed()
        return ready

    def run_command(self, cmd, callback=None, binary=False, timeout=60):
        """Exécute une commande (liste d'arguments) en arrière-plan"""
        def worker():
            try:
                result = subprocess.run(cmd, capture_output=True, text=not binary,
                                       stdin=subprocess.DEVNULL,
                                       cwd=self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None,
                                       timeout=timeout,
                                       creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                if callback:
                    self.root.after(0, lambda: callback(result))
            except Exception as e:
                err = str(e)
                self.root.after(0, lambda: self.log(f"Erreur : {err}", 'error'))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

    def refresh_devices(self, event=None):
        """Actualise la liste des appareils"""
        if self._adb_busy:
            # Pendant une installation/mise a jour, relancer adb verrouillerait adb.exe
            self.log("Actualisation impossible pendant l’installation de scrcpy", 'warning')
            return
        self.log("Recherche des appareils…")

        def on_result(result):
            self._adb_ok = result.returncode == 0
            previous = self.get_selected_serial()
            entries = self.parse_adb_devices(result.stdout)
            for e in entries:
                if e['state'] == 'unauthorized':
                    self.log("Appareil non autorisé détecté.", 'warning')
                elif e['state'] == 'offline':
                    self.log("Appareil hors ligne détecté.", 'warning')
            ready = self._populate_devices(entries, previous)

            if ready:
                self.log(f"{len(ready)} appareil(s) prêt(s)", 'success')
                if len(ready) > 1:
                    self.log("Plusieurs appareils : sélectionnez celui à utiliser dans la liste.", 'info')
            else:
                self.log("Aucun appareil prêt", 'warning')

        self.run_command(self.adb_cmd('devices', '-l', serial=False), on_result)

    def _auto_refresh_tick(self):
        """Actualisation legere toutes les 5 s ; ne logge que les changements."""
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        self.root.after(5000, self._auto_refresh_tick)
        if self._auto_refresh_running or self._adb_busy:
            return
        self._auto_refresh_running = True
        cmd = self.adb_cmd('devices', '-l', serial=False)
        cwd = self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None

        def worker():
            output = None
            try:
                output = subprocess.run(
                    cmd, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL, cwd=cwd,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0).stdout
            except Exception:
                pass  # silencieux : pas de spam du journal
            try:
                self.root.after(0, lambda: self._auto_refresh_done(output))
            except Exception:
                pass  # fenetre fermee entre-temps

        threading.Thread(target=worker, daemon=True).start()

    def _auto_refresh_done(self, output):
        self._auto_refresh_running = False
        if output is None or self._adb_busy:
            return
        if self._adb_ok is not True:
            self._adb_ok = True  # adb repond de nouveau : retirer le bandeau "ADB ne repond pas"
            self._sync_ui()
        entries = self.parse_adb_devices(output)
        signature = [(e['serial'], e['state']) for e in entries]
        if signature == self._device_signature:
            return
        old = dict(self._device_signature or [])
        new = dict(signature)
        for e in entries:
            if e['serial'] not in old:
                self.log(f"Appareil connecté : {self.format_device(e)}", 'success')
            elif old[e['serial']] != e['state']:
                self.log(f"État modifié : {self.format_device(e)}", 'info')
        for serial in old:
            if serial not in new:
                self.log(f"Appareil déconnecté : {serial}", 'warning')
        self._populate_devices(entries, self.get_selected_serial())

    def install_apk(self):
        """Installe un APK sur l'appareil selectionne (adb install -r)"""
        serial = self.get_selected_serial()
        if not serial:
            self.log("Aucun appareil prêt pour installer un APK", 'warning')
            return
        path = filedialog.askopenfilename(title="Installer un APK",
                                          filetypes=[("Applications Android", "*.apk"), ("Tous", "*.*")])
        if not path:
            return
        name = os.path.basename(path)
        self.log(f"Installation de {name} sur {serial}…", 'info')

        def on_result(result):
            out = ((result.stdout or '') + (result.stderr or '')).strip()
            if result.returncode == 0 and 'Success' in out:
                self.log(f"APK installé : {name}", 'success')
            else:
                last = out.splitlines()[-1] if out else f"code {result.returncode}"
                self.log(f"Échec de l’installation de {name} : {last}", 'warning')

        self.run_command(self.adb_cmd('install', '-r', path, serial=serial), on_result, timeout=600)

    def push_files(self):
        """Envoie un ou plusieurs fichiers vers /sdcard/Download/"""
        serial = self.get_selected_serial()
        if not serial:
            self.log("Aucun appareil prêt pour envoyer un fichier", 'warning')
            return
        paths = filedialog.askopenfilenames(title="Envoyer vers /sdcard/Download/")
        for path in paths or ():
            name = os.path.basename(path)
            self.log(f"Envoi de {name} vers /sdcard/Download/…", 'info')

            def on_result(result, name=name):
                out = ((result.stdout or '') + (result.stderr or '')).strip()
                if result.returncode == 0:
                    self.log(f"Fichier envoyé : /sdcard/Download/{name}", 'success')
                else:
                    last = out.splitlines()[-1] if out else f"code {result.returncode}"
                    self.log(f"Échec de l’envoi de {name} : {last}", 'warning')

            self.run_command(self.adb_cmd('push', path, '/sdcard/Download/', serial=serial),
                             on_result, timeout=600)

    def restart_adb(self):
        """Redémarre le serveur ADB"""
        self.log("Redémarrage du serveur ADB…")

        def on_kill(result):
            self.log("Serveur ADB arrêté")

            def on_start(result):
                self.log("Serveur ADB démarré", 'success')
                self.refresh_devices()

            self.root.after(1000, lambda: self.run_command(self.adb_cmd('start-server', serial=False), on_start))

        self.run_command(self.adb_cmd('kill-server', serial=False), on_kill)
        
    def _remember_ip(self, ip):
        """Memorise une IP Wi-Fi (5 dernieres, la plus recente en premier)"""
        ip = (ip or '').strip()
        if not ip:
            return
        self.recent_ips = [ip] + [x for x in self.recent_ips if x != ip]
        self.recent_ips = self.recent_ips[:5]
        self._schedule_autosave()

    def show_wifi_dialog(self):
        """Affiche le dialogue de connexion Wi-Fi (classique tcpip + appairage Android 11+)"""
        px = self.px
        dialog = tk.Toplevel(self.root)
        dialog.title("Connexion Wi-Fi")
        dialog.configure(bg=self.colors['bg'])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        set_dark_titlebar(dialog)
        dialog.grab_set()
        outer = ttk.Frame(dialog, padding=(px(16), px(16), px(16), px(12)))
        outer.pack(fill=tk.BOTH, expand=True)

        def close_dialog():
            if dialog.winfo_exists():
                dialog.destroy()

        def after_connect_factory(host):
            def after_connect(result):
                output = (result.stdout or '').strip() or (result.stderr or '').strip()
                low = output.lower()
                if 'connected' in low and 'cannot' not in low and 'failed' not in low:
                    self.log(f"Connecté à {host}", 'success')
                    self._remember_ip(host.split(':')[0])
                    close_dialog()
                else:
                    self.log(output or "Échec de connexion", 'error')
                self.refresh_devices()
            return after_connect

        # --- Mode classique : USB puis adb tcpip 5555 ---
        classic = self.create_card(outer, "Mode classique",
                                   "Téléphone branché en USB, puis connexion Wi-Fi sur le port 5555.")
        row = ttk.Frame(classic, style='CardBody.TFrame')
        row.pack(fill=tk.X)
        row.columnconfigure(0, minsize=px(180))
        ttk.Label(row, text="Adresse IP du téléphone", style='Card.TLabel').grid(
            row=0, column=0, sticky='w', padx=(0, px(8)))
        ip_combo = ttk.Combobox(row, textvariable=self.config['ip_address'],
                                values=list(self.recent_ips), width=22)
        ip_combo.grid(row=0, column=1, sticky='w')

        def connect():
            ip = self.config['ip_address'].get().strip()
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                messagebox.showerror("Adresse invalide", f"« {ip} » n’est pas une adresse IP valide.", parent=dialog)
                return
            self.log(f"Connexion à {ip}…")

            def after_tcpip(result):
                if result.returncode != 0:
                    self.log("adb tcpip a échoué (téléphone branché en USB ?) : tentative de connexion directe", 'warning')
                # adbd redemarre en mode TCP : lui laisser le temps avant de se connecter
                self.root.after(2000, lambda: self.run_command(
                    self.adb_cmd('connect', f"{ip}:5555", serial=False), after_connect_factory(ip)))

            self.run_command(self.adb_cmd('tcpip', '5555'), after_tcpip)

        def detect_ip():
            def on_result(result):
                # Ligne type: "192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.42"
                found = []
                for line in (result.stdout or '').splitlines():
                    parts = line.split()
                    if 'src' in parts and parts.index('src') + 1 < len(parts):
                        candidate = parts[parts.index('src') + 1]
                        try:
                            ipaddress.ip_address(candidate)
                        except ValueError:
                            continue
                        found.append((0 if 'wlan' in line else 1, candidate))
                if found:
                    ip = sorted(found)[0][1]
                    self.config['ip_address'].set(ip)
                    self.log(f"IP détectée : {ip}", 'success')
                else:
                    self.log("Impossible de détecter l’IP (téléphone connecté au Wi-Fi ?)", 'warning')

            self.run_command(self.adb_cmd('shell', 'ip', 'route'), on_result)

        btns = ttk.Frame(classic, style='CardBody.TFrame')
        btns.pack(fill=tk.X, pady=(px(12), 0))
        ttk.Button(btns, text="Détecter l’IP", command=detect_ip).pack(side=tk.LEFT)
        ttk.Button(btns, text="Connecter", style='Accent.TButton',
                   command=connect).pack(side=tk.LEFT, padx=(px(8), 0))

        # --- Appairage Android 11+ (Debogage sans fil) ---
        pair = self.create_card(outer, "Appairage sans fil (Android 11 ou plus)",
                                "Sur le téléphone : Options pour les développeurs › Débogage sans fil › "
                                "« Associer l’appareil avec un code d’association ».")
        pair.card.winfo_children()[1].configure(wraplength=px(460))
        grid = ttk.Frame(pair, style='CardBody.TFrame')
        grid.pack(fill=tk.X)
        grid.columnconfigure(0, minsize=px(180))
        pair_addr = tk.StringVar(value=(self.recent_ips[0] + ':') if self.recent_ips else '')
        pair_code = tk.StringVar()
        connect_port = tk.StringVar()
        for r, (label, widget) in enumerate((
                ("IP:port d’association", ttk.Combobox(grid, textvariable=pair_addr, width=22,
                                                       values=[ip + ':' for ip in self.recent_ips])),
                ("Code (6 chiffres)", ttk.Entry(grid, textvariable=pair_code, width=10)),
                ("Port de connexion", ttk.Entry(grid, textvariable=connect_port, width=10)))):
            ttk.Label(grid, text=label, style='Card.TLabel').grid(
                row=r, column=0, sticky='w', padx=(0, px(8)), pady=(0, px(8)))
            widget.grid(row=r, column=1, sticky='w', pady=(0, px(8)))
        ttk.Label(pair, text="Le port de connexion est celui affiché sur l’écran « Débogage sans fil » "
                             "(différent du port d’association).",
                  style='Card.Muted.TLabel', wraplength=px(460), justify='left').pack(anchor='w')

        def parse_port(text):
            text = text.strip()
            if text.isdigit() and 0 < int(text) < 65536:
                return text
            return None

        def do_pair():
            host, _, port = pair_addr.get().strip().rpartition(':')
            try:
                ipaddress.ip_address(host)
            except ValueError:
                messagebox.showerror("Adresse invalide", "Format attendu : IP:port (ex. 192.168.1.42:37123).",
                                     parent=dialog)
                return
            if not parse_port(port):
                messagebox.showerror("Port invalide", "Port d'association invalide.", parent=dialog)
                return
            code = pair_code.get().strip()
            if not (code.isdigit() and len(code) == 6):
                messagebox.showerror("Code invalide", "Le code d'association comporte 6 chiffres.", parent=dialog)
                return
            cport = connect_port.get().strip()
            if cport and not parse_port(cport):
                messagebox.showerror("Port invalide", "Port de connexion invalide.", parent=dialog)
                return
            self.log(f"Appairage avec {host}:{port}…")

            def after_pair(result):
                output = ((result.stdout or '') + (result.stderr or '')).strip()
                if result.returncode == 0 and 'successfully paired' in output.lower():
                    self.log(f"Appairé avec {host}", 'success')
                    self._remember_ip(host)
                    if cport:
                        self.log(f"Connexion à {host}:{cport}…")
                        self.run_command(self.adb_cmd('connect', f"{host}:{cport}", serial=False),
                                         after_connect_factory(f"{host}:{cport}"))
                    else:
                        self.log("Indiquez le port de connexion puis cliquez sur \"Connecter (port)\"", 'info')
                else:
                    self.log(f"Échec de l’appairage : {output.splitlines()[-1] if output else result.returncode}",
                             'warning')

            self.run_command(self.adb_cmd('pair', f"{host}:{port}", code, serial=False), after_pair)

        def do_connect_port():
            host = pair_addr.get().strip().rpartition(':')[0] or pair_addr.get().strip()
            cport = parse_port(connect_port.get())
            try:
                ipaddress.ip_address(host)
            except ValueError:
                messagebox.showerror("Adresse invalide", "Renseignez l’IP du téléphone.", parent=dialog)
                return
            if not cport:
                messagebox.showerror("Port invalide", "Port de connexion invalide.", parent=dialog)
                return
            self.log(f"Connexion à {host}:{cport}…")
            self.run_command(self.adb_cmd('connect', f"{host}:{cport}", serial=False),
                             after_connect_factory(f"{host}:{cport}"))

        pbtns = ttk.Frame(pair, style='CardBody.TFrame')
        pbtns.pack(fill=tk.X, pady=(px(12), 0))
        ttk.Button(pbtns, text="Appairer et connecter", style='Accent.TButton',
                   command=do_pair).pack(side=tk.LEFT)
        ttk.Button(pbtns, text="Connecter (port)", command=do_connect_port).pack(side=tk.LEFT, padx=(px(8), 0))

        ttk.Button(outer, text="Fermer", command=close_dialog).pack(anchor='e')

    def disconnect_device(self):
        """Déconnecte les appareils Wi-Fi ; propose de refermer le port 5555 via USB"""
        usb = [e for e in self.device_entries if e['transport'] == 'usb' and e['state'] == 'device']
        self.log("Déconnexion des appareils Wi-Fi…")

        def after_disconnect(result):
            if usb:
                names = ", ".join(self.format_device(e) for e in usb)
                if messagebox.askyesno(
                        "Sécurité",
                        "Refermer le port ADB Wi-Fi (5555) du téléphone branché en USB ?\n\n"
                        f"{names}\n\n"
                        "(adb usb : la connexion USB est relancée, un miroir en cours sur cet appareil "
                        "sera interrompu)"):
                    for e in usb:
                        serial = e['serial']

                        def on_usb(r, serial=serial):
                            if r.returncode == 0:
                                self.log(f"{serial} : ADB repasse en mode USB (port 5555 fermé)", 'success')
                            else:
                                self.log(f"{serial} : adb usb a échoué", 'warning')
                            self.root.after(2000, self.refresh_devices)

                        self.run_command(self.adb_cmd('usb', serial=serial), on_usb)
                    return
            self.refresh_devices()

        self.run_command(self.adb_cmd('disconnect', serial=False), after_disconnect)

    # --- Detection des options supportees par scrcpy.exe ---

    @staticmethod
    def parse_scrcpy_help(text):
        """Extrait les options longues (--xxx) de `scrcpy --help`."""
        return set(re.findall(r'(?m)^\s+(?:-\w, )?--([a-z0-9][a-z0-9-]*)', text or ''))

    def detect_scrcpy_options(self):
        """Lance `scrcpy --help` dans un thread et memorise les options supportees."""
        exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
        cwd = self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None

        def worker():
            options = None
            try:
                result = subprocess.run(
                    [exe, '--help'], capture_output=True, text=True, encoding='utf-8', errors='replace',
                    timeout=15, cwd=cwd, stdin=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                parsed = self.parse_scrcpy_help((result.stdout or '') + (result.stderr or ''))
                if len(parsed) > 20:  # sortie plausible
                    options = parsed
            except Exception:
                pass

            def apply():
                self.supported_options = options
                if options is None:
                    self.log("Options scrcpy non détectées : aucune vérification de compatibilité", 'warning')
            try:
                self.root.after(0, apply)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def is_option_supported(self, arg):
        """True si l'option (ex. '--new-display=1920x1080') est connue de scrcpy installe."""
        if self.supported_options is None:
            return True
        name = arg.split('=', 1)[0]
        if not name.startswith('--'):
            return True  # chemin de l'exe ou option courte
        return name[2:] in self.supported_options

    def build_scrcpy_command(self, extra_args=None, embedded=False):
        """Construit la commande scrcpy (liste d'arguments, jamais de split sur des chemins).
        N'ajoute une option que si la version installee la supporte (warning sinon)."""
        cmd = os.path.join(self.scrcpy_dir, "scrcpy.exe")
        args = []
        cfg = self.config

        serial = self.get_selected_serial()
        if serial:
            args.append(f"--serial={serial}")

        camera = cfg['video_source'].get() == 'camera'
        no_control = cfg['no_control'].get()
        # scrcpy desactive le controle en mode camera : filtrer les options qui en ont besoin
        # (sinon "Cannot request to turn screen off if control is disabled" et scrcpy quitte)
        drop_control_opts = no_control or camera

        if camera:
            args.append("--video-source=camera")
            facing = cfg['camera_facing'].get()
            if facing in ('front', 'back'):
                args.append(f"--camera-facing={facing}")

        if no_control:
            args.append("--no-control")
        if cfg['turn_screen_off'].get():
            args.append("--turn-screen-off")
        if cfg['stay_awake'].get():
            args.append("--stay-awake")
        if cfg['fullscreen'].get():
            args.append("--fullscreen")
        if cfg['show_touches'].get():
            args.append("--show-touches")

        if cfg['no_audio'].get():
            args.append("--no-audio")
        else:
            audio = cfg['audio_source'].get()
            if audio not in ('', 'auto'):
                args.append(f"--audio-source={audio}")

        size = cfg['max_size'].get().strip()
        if size:
            args.append(f"--max-size={size}")
        bitrate = cfg['bitrate'].get().strip()
        if bitrate:
            if bitrate.isdigit():  # ancienne config "8" -> 8M
                bitrate += 'M'
            args.append(f"--video-bit-rate={bitrate}")
        fps = cfg['max_fps'].get().strip()
        if fps:
            args.append(f"--max-fps={fps}")

        # Ecran virtuel (uniquement avec la source ecran)
        if cfg['new_display'].get():
            if camera:
                self.log("Écran virtuel ignoré : incompatible avec la source caméra", 'warning')
            else:
                res = cfg['new_display_size'].get().strip().replace(' ', '')
                if not res:
                    args.append("--new-display")
                elif re.fullmatch(r'(\d{2,5}x\d{2,5})?(/\d{2,4})?', res):
                    args.append(f"--new-display={res}")
                else:
                    self.log(f"Résolution d’écran virtuel invalide « {res} » (ex. 1920x1080) : taille par défaut",
                             'warning')
                    args.append("--new-display")

        app = cfg['start_app'].get().strip()
        if app:
            if re.fullmatch(r'\+?\??[^\s=][^\r\n]*', app):
                args.append(f"--start-app={app}")
            else:
                self.log(f"Nom d’application invalide : « {app} »", 'warning')

        for key, opt in (('keyboard', '--keyboard'), ('mouse', '--mouse')):
            mode = cfg[key].get()
            if mode in ('sdk', 'uhid', 'aoa'):
                args.append(f"{opt}={mode}")

        mod = cfg['shortcut_mod'].get()
        if mod not in ('', 'auto'):
            args.append(f"--shortcut-mod={mod}")

        if cfg['always_on_top'].get() and not embedded:
            args.append("--always-on-top")

        for arg in (extra_args or []):
            if arg not in args:  # evite les doublons (ex: --fullscreen en mode presentation)
                args.append(arg)

        # Lecture seule / camera : scrcpy refuse les options qui necessitent le controle
        if drop_control_opts:
            needs_control = ('--turn-screen-off', '--stay-awake', '--show-touches', '--start-app',
                             '--keyboard', '--mouse')
            dropped = [a for a in args if a.split('=', 1)[0] in needs_control]
            if dropped:
                args = [a for a in args if a not in dropped]
                reason = "Lecture seule" if no_control else "Source caméra (contrôle désactivé)"
                self.log(f"{reason} : options ignorées " + " ".join(a.split('=', 1)[0] for a in dropped),
                         'info')

        # Sans fenetre, la souris SDK est impossible ("SDK mouse mode requires video playback")
        if '--no-window' in args and '--mouse=sdk' in args:
            args.remove('--mouse=sdk')

        # Options non supportees par la version installee
        unsupported = [a for a in args if not self.is_option_supported(a)]
        if unsupported:
            names = " ".join(a.split('=', 1)[0] for a in unsupported)
            self.log(f"Options non supportées par scrcpy {self.current_version}, ignorées : {names}", 'warning')
            args = [a for a in args if a not in unsupported]

        return [cmd] + args

    def spawn_scrcpy(self, cmd, own_console=False):
        """Lance scrcpy et relaie sa sortie dans le journal.
        La sortie DOIT etre lue : un pipe plein bloque scrcpy (miroir gele).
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
        env = os.environ.copy()
        icon_png = resource_path('icon_512.png')
        if os.path.exists(icon_png):
            env['SCRCPY_ICON_PATH'] = icon_png  # fenetre scrcpy separee = icone de l'app (barre des taches)
        proc = subprocess.Popen(
            cmd,
            cwd=self.scrcpy_dir,
            env=env,
            creationflags=flags,
            startupinfo=startupinfo,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1
        )

        def reader():
            try:
                for line in proc.stdout:
                    line = line.rstrip()
                    if not line:
                        continue
                    upper = line.upper()
                    if 'ICON' in upper and ('COULD NOT' in upper or 'CANNOT' in upper):
                        level = 'info'  # icone de fenetre absente : sans consequence
                    elif upper.startswith('ERROR') or 'EXCEPTION' in upper:
                        level = 'error'
                    elif upper.startswith('WARN'):
                        level = 'warning'
                    else:
                        level = 'info'
                    self.root.after(0, lambda l=line, lv=level: self.log(f"scrcpy: {l}", lv))
            except Exception:
                pass
            code = proc.wait()
            if code not in (0, None) and code > 0 and not getattr(proc, 'am_stopped_by_user', False):
                self.root.after(0, lambda: self.log(f"scrcpy s’est arrêté (code {code})", 'warning'))

        threading.Thread(target=reader, daemon=True).start()
        return proc

    def launch_scrcpy(self, embedded=False, extra_args=None):
        """Lance scrcpy"""
        if not self.get_selected_serial():
            # Sans appareil pret, scrcpy echoue avec "Could not find any ADB device"
            self.log("Aucun téléphone prêt : branchez-le (débogage USB autorisé) puis réessayez.", 'warning')
            self._detected_error = 'no devices'
            self._refresh_infobar()
            self.refresh_devices()
            return
        embedded = embedded and hasattr(self, 'embed_frame')
        cmd = self.build_scrcpy_command(extra_args, embedded=embedded)

        if embedded:
            # Mode integre: lancer scrcpy puis capturer sa fenetre
            self.launch_scrcpy_embedded(cmd)
        else:
            # Mode normal: fenetre separee, sans console
            self.log(f"Lancement : {subprocess.list2cmdline(cmd)}", 'info')
            try:
                self.spawn_scrcpy(cmd)
                self.log("scrcpy lancé", 'success')
            except Exception as e:
                self.log(f"Erreur : {e}", 'error')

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

    def launch_presentation(self):
        """Lance en mode présentation (sans modifier les reglages enregistres)"""
        self.launch_scrcpy(extra_args=['--fullscreen', '--turn-screen-off', '--stay-awake'])

    def is_recording(self):
        proc = self.record_process
        return proc is not None and proc.poll() is None

    def start_recording(self, format='mp4'):
        """Demarre l'enregistrement (un seul a la fois, arret via STOP)"""
        if self.is_recording():
            self.log("Un enregistrement est déjà en cours (arrêtez-le d’abord)", 'warning')
            return
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        record_dir = self.config['record_path'].get() or self.recordings_dir
        try:
            os.makedirs(record_dir, exist_ok=True)
        except OSError as e:
            self.log(f"Dossier d’enregistrement inaccessible : {e}", 'error')
            return
        filename = os.path.join(record_dir, f"scrcpy_{timestamp}.{format}")

        # Argument separe : le chemin peut contenir des espaces (ex. "Mes Documents")
        extra = [f"--record={filename}"]
        if self.config['record_no_window'].get():
            extra.append("--no-window")
        cmd = self.build_scrcpy_command(extra)
        if "--no-window" in extra and "--no-window" not in cmd:
            self.log("Enregistrement sans fenêtre indisponible : la fenêtre sera affichée", 'warning')
        self.log(f"Enregistrement : {filename}", 'info')
        try:
            self.record_process = self.spawn_scrcpy(cmd, own_console=True)
        except Exception as e:
            self.log(f"Erreur : {e}", 'error')
            return
        self.record_file = filename
        self.record_start_time = time.time()
        self._record_stopping = False
        self._set_recording_ui(True)
        self._update_record_timer()

    def _set_recording_ui(self, recording):
        if not hasattr(self, 'record_stop_btn'):
            return
        self.record_stop_btn.config(state='normal' if recording else 'disabled')
        self.record_mp4_btn.config(state='disabled' if recording else 'normal')
        if recording:
            self.record_stop_btn.pack(side=tk.LEFT, padx=(self.px(8), 0), after=self.record_mp4_btn)
        else:
            self.record_stop_btn.pack_forget()
        if hasattr(self, 'toolbar_rec_btn'):
            self.toolbar_rec_btn.config(text=ICONS['stop'] if recording else ICONS['rec'],
                                        style='Danger.Icon.TButton' if recording else 'Page.Icon.TButton')
            self.toolbar_rec_tip.text = "Arrêter l’enregistrement" if recording else "Enregistrer l’écran"
        if not recording:
            self.record_indicator.config(text="")
        self._sync_ui()

    def _update_record_timer(self):
        """Indicateur '● REC 00:12' rafraichi chaque seconde ; detecte la fin du process."""
        proc = self.record_process
        if proc is None:
            return
        if proc.poll() is not None:
            self._record_finished(proc.returncode)
            return
        elapsed = int(time.time() - (self.record_start_time or time.time()))
        h, rem = divmod(elapsed, 3600)
        m, s = divmod(rem, 60)
        stamp = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
        label = "● Arrêt…" if self._record_stopping else f"● REC {stamp}"
        self.record_indicator.config(text=label)
        self.root.after(1000, self._update_record_timer)

    def _record_finished(self, code):
        filename = self.record_file
        forced = getattr(self, '_record_forced', False)
        self.record_process = None
        self.record_start_time = None
        self._record_stopping = False
        self._record_forced = False
        self._set_recording_ui(False)
        if not (filename and os.path.exists(filename) and os.path.getsize(filename) > 0):
            self.log(f"Enregistrement terminé sans fichier (code {code})", 'warning')
        elif forced:
            self.log(f"scrcpy a dû être arrêté de force : le fichier peut être illisible ({filename})", 'warning')
        else:
            self.log(f"Enregistrement terminé : {filename}", 'success')

    def stop_recording(self):
        """Arret propre de l'enregistrement (finalise le MP4), dans un thread"""
        proc = self.record_process
        if not self.is_recording() or self._record_stopping:
            return
        self._record_stopping = True
        self.record_stop_btn.config(state='disabled')
        self.log("Arrêt de l’enregistrement (finalisation du fichier)…", 'info')
        threading.Thread(target=self._graceful_stop, args=(proc,), daemon=True).start()
        # _update_record_timer detecte la fin du process et met l'interface a jour

    def _graceful_stop(self, proc, timeout=10):
        """Arrete scrcpy proprement pour que le fichier soit finalise.
        Sous Windows, terminate() = TerminateProcess (arret brutal : MP4 illisible),
        on demande donc d'abord la fermeture comme Ctrl+C / fermeture de fenetre,
        puis terminate() + wait, puis kill en dernier recours. Sans acces Tk."""
        if proc is None or proc.poll() is not None:
            return
        if sys.platform == 'win32':
            if not self._send_ctrl_c(proc.pid):
                self._post_close(proc.pid)
            try:
                proc.wait(timeout=timeout)
                return
            except subprocess.TimeoutExpired:
                self._post_close(proc.pid)  # 2e chance : WM_CLOSE sur la fenetre
                try:
                    proc.wait(timeout=3)
                    return
                except subprocess.TimeoutExpired:
                    pass
        if proc is getattr(self, 'record_process', None):
            self._record_forced = True  # arret brutal : MP4 probablement non finalise
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    _console_lock = threading.Lock()

    def _send_ctrl_c(self, pid):
        """Envoie Ctrl+C a la console (cachee) du process scrcpy -> scrcpy finalise et quitte."""
        if sys.platform != 'win32':
            return False
        k32 = ctypes.windll.kernel32
        with self._console_lock:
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

    def _post_close(self, pid):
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

    def take_screenshot(self):
        """Prend une capture d'écran"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(self.screenshots_dir, f"screenshot_{timestamp}.png")

        def on_result(result):
            data = result.stdout or b''
            if result.returncode == 0 and data.startswith(b'\x89PNG'):
                with open(filename, 'wb') as f:
                    f.write(data)
                self.log(f"Capture enregistrée : {filename}", 'success')
                os.startfile(filename)
            else:
                err = (result.stderr or b'').decode('utf-8', 'replace').strip()
                self.log(f"Erreur lors de la capture {err}".strip(), 'error')

        self.run_command(self.adb_cmd('exec-out', 'screencap', '-p'), on_result, binary=True)
        
    def browse_folder(self):
        """Parcourir pour sélectionner un dossier"""
        folder = filedialog.askdirectory(initialdir=self.config['record_path'].get())
        if folder:
            self.config['record_path'].set(folder)
            
    def migrate_old_config(self):
        """Migre l'ancien format de config vers le nouveau format INI"""
        if not os.path.exists(self.config_file):
            return
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                content = f.read()
            # Si le fichier a deja des sections, pas besoin de migrer
            if content.strip().startswith('['):
                return
            # Migrer l'ancien format
            old_config = {}
            for line in content.split('\n'):
                if '=' in line:
                    key, value = line.strip().split('=', 1)
                    old_config[key.lower()] = value
            # L'ancien format stockait le debit en Mbit/s sans unite ("8")
            bitrate = old_config.get('bitrate', '8M').strip() or '8M'
            if bitrate.isdigit():
                bitrate += 'M'
            # Ecrire nouveau format
            import configparser
            config = configparser.ConfigParser()
            config['settings'] = {
                'turn_screen_off': old_config.get('turn_screen_off', 'true'),
                'stay_awake': old_config.get('stay_awake', 'true'),
                'max_size': old_config.get('max_size', ''),
                'bitrate': bitrate,
                'record_path': old_config.get('record_path', ''),
                'last_ip': old_config.get('last_ip', '')
            }
            config['window'] = {'geometry': '750x700'}
            with open(self.config_file, 'w', encoding='utf-8') as f:
                config.write(f)
        except:
            pass

    def _allowed_values(self, key):
        choices = {'video_source': self.VIDEO_SOURCES, 'camera_facing': self.CAMERA_FACINGS,
                   'audio_source': self.AUDIO_SOURCES, 'keyboard': self.INPUT_MODES,
                   'mouse': self.INPUT_MODES, 'shortcut_mod': self.SHORTCUT_MODS}.get(key)
        return [v for v, _ in choices] if choices else None

    def load_config(self):
        """Charge la configuration"""
        self.migrate_old_config()
        if os.path.exists(self.config_file):
            try:
                import configparser
                config = configparser.ConfigParser(interpolation=None)
                config.read(self.config_file, encoding='utf-8')
                if config.has_section('settings'):
                    for key in self.BOOL_SETTINGS:
                        if config.has_option('settings', key):
                            self.config[key].set(config.get('settings', key).strip().lower() == 'true')
                    for key in self.STR_SETTINGS:
                        if config.has_option('settings', key):
                            value = config.get('settings', key).strip()
                            allowed = self._allowed_values(key)
                            if allowed and value not in allowed:
                                continue  # valeur inconnue : garder le defaut
                            if key == 'bitrate' and value.isdigit():
                                value += 'M'  # corrige les configs migrees avec "8"
                            self.config[key].set(value)
                    if config.has_option('settings', 'last_ip'):
                        self.config['ip_address'].set(config.get('settings', 'last_ip'))
                    if config.has_option('settings', 'recent_ips'):
                        ips = [x.strip() for x in config.get('settings', 'recent_ips').split(',')]
                        self.recent_ips = [x for x in ips if x][:5]
                    if config.has_option('settings', 'record_path'):
                        value = config.get('settings', 'record_path')
                        if value and not os.path.isabs(value):
                            value = os.path.join(self.scrcpy_dir, value)
                        if value:
                            self.config['record_path'].set(value)
            except Exception as e:
                print(f"Erreur chargement config: {e}")
        self._config_loaded = True

    def save_config(self, quiet=False):
        """Sauvegarde la configuration (quiet=True : sauvegarde automatique, sans log de succes)"""
        try:
            import configparser
            config = configparser.ConfigParser(interpolation=None)
            # Charger existant pour preserver window geometry
            if os.path.exists(self.config_file):
                try:
                    config.read(self.config_file, encoding='utf-8')
                except:
                    pass
            if not config.has_section('settings'):
                config.add_section('settings')
            for key in self.BOOL_SETTINGS:
                config.set('settings', key, 'true' if self.config[key].get() else 'false')
            for key in self.STR_SETTINGS:
                config.set('settings', key, str(self.config[key].get()).replace('\n', ' '))
            config.set('settings', 'record_path', self.config['record_path'].get())
            config.set('settings', 'last_ip', self.config['ip_address'].get())
            config.set('settings', 'recent_ips', ','.join(self.recent_ips[:5]))
            with open(self.config_file, 'w', encoding='utf-8') as f:
                config.write(f)
            if not quiet:
                self.log("Configuration enregistrée", 'success')
        except Exception as e:
            self.log(f"Erreur d’enregistrement de la configuration : {e}", 'error')

    def setup_autosave(self):
        """Sauvegarde automatique (differee) a chaque modification d'un reglage"""
        for var in self.config.values():
            var.trace_add('write', lambda *a: self._schedule_autosave())

    def _schedule_autosave(self):
        if not self._config_loaded:
            return
        if self._autosave_job:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
        self._autosave_job = self.root.after(800, self._autosave)

    def _autosave(self):
        self._autosave_job = None
        self.save_config(quiet=True)

    def setup_shortcuts(self):
        """Raccourcis de l'application (fenetre principale uniquement)"""
        self.root.bind('<F5>', lambda e: self.refresh_devices())
        for seq in ('<Control-l>', '<Control-L>'):
            self.root.bind(seq, lambda e: (self.launch_scrcpy(embedded=False), 'break')[1])
        for seq in ('<Control-e>', '<Control-E>'):
            self.root.bind(seq, lambda e: (self.launch_scrcpy(embedded=True), 'break')[1])

    def _make_choice(self, parent, key, choices, width):
        """Combobox en lecture seule affichant des libelles, liee a self.config[key] (valeur scrcpy)."""
        labels = [label for _, label in choices]
        to_label = dict(choices)
        to_value = {label: value for value, label in choices}
        combo = ttk.Combobox(parent, values=labels, state='readonly', width=width)
        var = self.config[key]

        def sync_from_var(*_):
            combo.set(to_label.get(var.get(), labels[0]))

        def sync_to_var(event=None):
            value = to_value.get(combo.get())
            if value is not None and value != var.get():
                var.set(value)

        combo.bind('<<ComboboxSelected>>', sync_to_var)
        var.trace_add('write', sync_from_var)
        sync_from_var()
        return combo

    def _update_source_widgets(self):
        """Active/desactive les champs selon la source video et l'ecran virtuel"""
        camera = self.config['video_source'].get() == 'camera'
        try:
            self.camera_facing_combo.config(state='readonly' if camera else 'disabled')
            self.new_display_entry.config(
                state='normal' if (self.config['new_display'].get() and not camera) else 'disabled')
        except (AttributeError, tk.TclError):
            pass
        # Lecture seule : clavier/souris sans effet -> grises + badge a cote du titre
        try:
            read_only = self.config['no_control'].get()
            for combo in (self.keyboard_combo, self.mouse_combo):
                combo.config(state='disabled' if read_only else 'readonly')
            if read_only:
                self.readonly_badge.pack(side=tk.LEFT, padx=(self.px(12), 0))
            else:
                self.readonly_badge.pack_forget()
        except (AttributeError, tk.TclError):
            pass

    def show_help(self):
        """Ouvre l'aide"""
        help_file = os.path.join(self.scrcpy_dir, "AIDE.html")
        if os.path.exists(help_file):
            os.startfile(help_file)
        else:
            messagebox.showinfo("Aide", "Fichier d’aide introuvable.")


def _write_crash_log(text):
    """Ecrit l'erreur dans AndroidMirror_data/logs (en --windowed il n'y a pas de console)."""
    base = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) \
        else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log_dir = os.path.join(base, DATA_FOLDER_NAME, "logs")
    try:
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "erreurs.log")
        with open(path, 'a', encoding='utf-8') as f:
            f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} ===\n{text}")
        return path
    except OSError:
        return None


def resource_path(name):
    """Fichier embarque dans l'exe (PyInstaller --add-data) ou a cote des sources."""
    base = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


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
        return
    root.mainloop()


if __name__ == "__main__":
    main()
