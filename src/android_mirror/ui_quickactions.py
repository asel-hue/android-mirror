# -*- coding: utf-8 -*-
"""Panneau de commandes rapides de l'onglet Écran (mixin de ScrcpyGUI).

Touches Android et volet de notifications via adb (en tâche de fond, journal seulement en
cas d'erreur) ; rotation, écran éteint/allumé et presse-papiers via les raccourcis scrcpy
postés à la fenêtre du miroir (intégrée ou séparée lancée par l'application).
"""

import tkinter as tk
from tkinter import ttk

from . import quickactions as qa
from . import win32
from .theme import ICONS, Tooltip

# Widgets de saisie : leurs propres raccourcis Ctrl (Ctrl+H = effacer…) restent prioritaires
_TEXT_WIDGETS = ('Entry', 'TEntry', 'Text', 'TCombobox', 'Spinbox', 'TSpinbox')


class QuickActionsMixin:
    # --- Construction du panneau ---

    def create_quick_panel(self, parent):
        """Barre verticale compacte à droite du miroir (repliable, état dans config.ini)."""
        px = self.px
        self._mirror_window_cache = {}
        self.quick_panel = ttk.Frame(parent)
        self.quick_panel.pack(side=tk.RIGHT, fill=tk.Y, padx=(px(12), 0))
        head = ttk.Frame(self.quick_panel)
        head.pack(fill=tk.X, pady=(0, px(4)))
        self.quick_title = ttk.Label(head, text="Commandes", style='Muted.TLabel')
        self.quick_toggle_btn = ttk.Button(head, style='Page.Icon.TButton',
                                           command=self.toggle_quick_panel)
        self.quick_toggle_btn.pack(side=tk.RIGHT)
        self.quick_toggle_tip = Tooltip(self.quick_toggle_btn, '')

        self.quick_body = ttk.Frame(self.quick_panel)
        self.quick_buttons = {}
        self._quick_state = {}
        grid_row = 0
        for i, row in enumerate(sorted({a.row for a in qa.ACTIONS})):
            if i:
                ttk.Separator(self.quick_body).grid(row=grid_row, column=0, columnspan=3,
                                                    sticky='ew', pady=px(6))
                grid_row += 1
            for col, action in enumerate(a for a in qa.ACTIONS if a.row == row):
                btn = ttk.Button(self.quick_body, text=ICONS[action.icon], style='Page.Icon.TButton',
                                 command=lambda a=action.id: self.run_quick_action(a))
                btn.grid(row=grid_row, column=col, padx=px(1), pady=px(1), sticky='nsew')
                self.quick_buttons[action.id] = (btn, Tooltip(btn, action.label))
            grid_row += 1
        self._apply_quick_panel_visibility()

    def toggle_quick_panel(self):
        self.config['quick_panel_open'].set(not self.config['quick_panel_open'].get())
        self._apply_quick_panel_visibility()

    def _apply_quick_panel_visibility(self):
        px = self.px
        if self.config['quick_panel_open'].get():
            self.quick_title.pack(side=tk.LEFT, padx=(px(2), px(8)))
            self.quick_body.pack(fill=tk.X)
            self.quick_toggle_btn.configure(text=ICONS['panel_hide'])
            self.quick_toggle_tip.text = "Masquer les commandes rapides"
        else:
            self.quick_title.pack_forget()
            self.quick_body.pack_forget()
            self.quick_toggle_btn.configure(text=ICONS['panel_show'])
            self.quick_toggle_tip.text = "Afficher les commandes rapides"

    # --- État des boutons ---

    def _mirror_window(self):
        """Fenêtre scrcpy active lancée par l'application : intégrée, sinon séparée, sinon
        celle d'un enregistrement (si elle a une fenêtre). None si aucun miroir."""
        proc = getattr(self, 'scrcpy_process', None)
        hwnd = getattr(self, 'scrcpy_hwnd', None)
        if hwnd and proc is not None and proc.poll() is None and win32.is_window(hwnd):
            return hwnd
        cache = getattr(self, '_mirror_window_cache', {})
        for proc in (getattr(self, 'separate_process', None), getattr(self, 'record_process', None)):
            if proc is None or proc.poll() is not None:
                continue
            cached = cache.get(proc.pid)
            if cached and win32.is_window(cached):
                return cached
            found = win32.find_process_window(proc.pid)
            if found:
                self._mirror_window_cache = {proc.pid: found}
                return found
        return None

    def _quick_tooltip(self, action, reason=None):
        mod = self.config['shortcut_mod'].get()
        lines = [action.label]
        keys = []
        if action.scrcpy:
            keys.append(f"scrcpy : {qa.shortcut_text(action.scrcpy, mod)}")
        if action.app_key:
            keys.append(f"Android Mirror : {action.app_key[1]}")
        if keys:
            lines.append(" · ".join(keys))
        if reason:
            lines.append(reason)
        return "\n".join(lines)

    def _quick_action_state(self, action, device_ready, mirror):
        """(actif, raison si inactif) d'une action."""
        if qa.needs_mirror(action):
            return (True, None) if mirror else (False, qa.MIRROR_ONLY_HINT)
        if action.kind == 'clipboard' and mirror:
            return True, None
        return (True, None) if device_ready else (False, "Aucun appareil prêt")

    def _sync_quick_actions(self):
        if not getattr(self, 'quick_buttons', None):
            return
        device_ready = bool(self.get_selected_serial())
        mirror = self._mirror_window()
        for action in qa.ACTIONS:
            enabled, reason = self._quick_action_state(action, device_ready, mirror)
            state = ('normal' if enabled else 'disabled', self._quick_tooltip(action, reason))
            if self._quick_state.get(action.id) == state:
                continue
            self._quick_state[action.id] = state
            btn, tip = self.quick_buttons[action.id]
            btn.configure(state=state[0])
            tip.text = state[1]

    # --- Exécution ---

    def run_quick_action(self, action_id):
        """Exécute une commande rapide (bouton ou raccourci clavier)."""
        action = qa.BY_ID[action_id]
        if action.kind == 'scrcpy':
            hwnd = self._mirror_window()
            if not hwnd:
                self.log(f"{action.label} : {qa.MIRROR_ONLY_HINT.lower()}", 'warning')
                return
            self._send_mirror_shortcut(hwnd, action.payload[0], action.payload[1], action.label)
            return
        if action.kind == 'clipboard':
            self.send_clipboard_to_phone()
            return
        if self._quick_adb_blocked(action.label):
            return
        serial = self.get_selected_serial()
        if not serial:
            self.log(f"{action.label} : aucun appareil prêt", 'warning')
            return
        if action.kind == 'screenshot':
            self.take_screenshot()
            return
        self._run_quick_adb(action.label, qa.action_command(action, self.scrcpy_dir, serial))

    def _quick_adb_blocked(self, label):
        """True (et avertissement) pendant l'installation / la mise à jour de scrcpy : adb est
        arrêté et adb.exe remplacé, une commande relancerait le serveur (fichier verrouillé)."""
        if getattr(self, '_adb_busy', False):
            self.log(f"{label} : impossible pendant l’installation de scrcpy", 'warning')
            return True
        return False

    def _run_quick_adb(self, label, cmd):
        def done(result):
            if qa.command_failed(result):
                self.log(f"{label} : échec ({qa.error_text(result)})", 'error')
        self.run_command(cmd, callback=done, timeout=15,
                         on_error=lambda err: self.log(f"{label} : échec ({err})", 'error'))

    def _send_mirror_shortcut(self, hwnd, letter, shift, label):
        messages = qa.key_messages(self.config['shortcut_mod'].get(), letter, shift)
        if not win32.post_key_messages(hwnd, messages):
            self.log(f"{label} : raccourci non transmis à la fenêtre scrcpy", 'error')

    def send_clipboard_to_phone(self):
        """Presse-papiers du PC -> téléphone : MOD+Maj+V à la fenêtre scrcpy pendant le
        miroir, sinon `adb shell input text` (texte ASCII simple, 500 caractères max)."""
        label = qa.BY_ID['clipboard'].label
        hwnd = self._mirror_window()
        if hwnd:
            self._send_mirror_shortcut(hwnd, 'V', True, label)
            return
        if self._quick_adb_blocked(label):
            return
        serial = self.get_selected_serial()
        if not serial:
            self.log(f"{label} : aucun appareil prêt", 'warning')
            return
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ''
        try:
            args = qa.input_text_args(text)
        except qa.InputTextError as e:
            self.log(str(e), 'warning')
            return
        self._run_quick_adb(label, self.adb_cmd(*args, serial=serial))

    # --- Raccourcis clavier (fenêtre Android Mirror) ---

    def setup_quick_shortcuts(self):
        for action in qa.ACTIONS:
            if not action.app_key:
                continue
            seq = action.app_key[0]
            sequences = [seq]
            if len(seq) == len('<Control-x>'):  # lettre : aussi avec Verr. Maj
                sequences.append(seq[:-2] + seq[-2].upper() + '>')
            for s in sequences:
                self.root.bind(s, lambda e, a=action.id: self._on_quick_shortcut(e, a))

    def _on_quick_shortcut(self, event, action_id):
        try:
            if event.widget.winfo_class() in _TEXT_WIDGETS:
                return None  # Ctrl+H, Ctrl+B… gardent leur sens dans les champs
        except (AttributeError, tk.TclError):
            pass
        self.run_quick_action(action_id)
        return 'break'
