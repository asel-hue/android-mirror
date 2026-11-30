# -*- coding: utf-8 -*-
"""Thème Fluent sombre (ttk), DPI, icônes et infobulles."""

import sys
import tkinter as tk
from tkinter import ttk, font as tkfont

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
    text_widget.tag_configure('link', foreground=c['accent'], underline=True)
    text_widget.tag_bind('link', '<Enter>', lambda e: text_widget.configure(cursor='hand2'))
    text_widget.tag_bind('link', '<Leave>', lambda e: text_widget.configure(cursor=''))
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
         'close': '\ue711', 'keyboard': '\ue765', 'view': '\ue890',
         # Commandes rapides (onglet Ecran)
         'home': '\ue80f', 'back': '\ue72b', 'recents': '\ue7c4', 'power': '\ue7e8',
         'vol_down': '\ue993', 'vol_up': '\ue995', 'mute': '\ue74f', 'notif': '\uea8f',
         'quick_settings': '\ue9e9', 'collapse': '\ue70e', 'rotate': '\ue7ad',
         'screen_off': '\uec8a', 'screen_on': '\ue706', 'clipboard': '\ue77f',
         'panel_hide': '\ue76c', 'panel_show': '\ue76b', 'volume': '\ue767',
         # Android TV : croix directionnelle, Menu, Lecture/Pause
         'dpad_up': '\ue70e', 'dpad_down': '\ue70d', 'dpad_left': '\ue76b',
         'dpad_right': '\ue76c', 'dpad_center': '\ue73e', 'menu': '\ue700',
         'play_pause': '\ue768', 'tv': '\ue7f4',
         # Cam\u00e9ra (lampe, zoom), application dans sa fen\u00eatre, cartes repliables
         'torch': '\ue754', 'zoom_in': '\ue8a3', 'zoom_out': '\ue71f',
         'app_window': '\ue8a7', 'chevron_down': '\ue70d', 'chevron_right': '\ue76c',
         # Partage de connexion (globe)
         'globe': '\ue774'}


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
