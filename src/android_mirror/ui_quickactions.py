# -*- coding: utf-8 -*-
"""Panneau de commandes rapides de l'onglet Écran (mixin de ScrcpyGUI).

Touches Android et volet de notifications via adb (en tâche de fond, journal seulement en
cas d'erreur) ; rotation, écran éteint/allumé et presse-papiers via les raccourcis scrcpy
postés à la fenêtre du miroir (intégrée ou séparée lancée par l'application). Couper le
son : bascule du volume média (`cmd media_session volume`). Android TV : croix
directionnelle à la place du volet de notifications (quickactions.TV_ACTIONS).
"""

import tkinter as tk
from tkinter import ttk

from . import capabilities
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
        self._quick_actions = []
        self._quick_is_tv = None
        self._mute_memory = {}      # serial -> volume média mémorisé avant « Couper le son »
        self._mute_busy = False
        self._torch_lit = False     # lampe de la caméra (état supposé, voir launch_scrcpy)
        self._rebuild_quick_panel()
        self._apply_quick_panel_visibility()
        # Source caméra : boutons Lampe et Zoom en plus (quickactions.CAMERA_ACTIONS)
        self.config['video_source'].trace_add('write', lambda *a: self._rebuild_quick_panel())

    def _rebuild_quick_panel(self):
        """(Re)crée les boutons : croix directionnelle pour Android TV, sinon téléphone
        (avec Lampe et Zoom quand la source vidéo est la caméra)."""
        if not hasattr(self, 'quick_body'):
            return
        caps = self.current_caps() if hasattr(self, 'current_caps') else None
        is_tv = bool(caps is not None and caps.tv)
        camera = self.config['video_source'].get() == 'camera'
        if (is_tv, camera) == self._quick_is_tv:
            return
        self._quick_is_tv = (is_tv, camera)
        px = self.px
        for child in self.quick_body.winfo_children():
            child.destroy()
        self.quick_buttons = {}
        self._quick_state = {}
        self._quick_actions = qa.actions_for(caps, camera=camera)
        self.quick_title.configure(text="Télécommande" if is_tv else "Commandes")
        grid_row = 0
        for i, row in enumerate(sorted({a.row for a in self._quick_actions})):
            if i:
                ttk.Separator(self.quick_body).grid(row=grid_row, column=0, columnspan=3,
                                                    sticky='ew', pady=px(6))
                grid_row += 1
            for col, action in enumerate(a for a in self._quick_actions if a.row == row):
                btn = ttk.Button(self.quick_body, text=ICONS[action.icon], style='Page.Icon.TButton')
                if action.kind == 'power':
                    btn.configure(command=lambda b=btn: self.show_power_menu(b))
                else:
                    btn.configure(command=lambda a=action.id: self.run_quick_action(a))
                btn.grid(row=grid_row, column=col, padx=px(1), pady=px(1), sticky='nsew')
                self.quick_buttons[action.id] = (btn, Tooltip(btn, action.label))
            grid_row += 1
        self._sync_quick_actions()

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
        if action.kind == 'mute':
            lines = [self._mute_label()]
            note = self._mute_audio_note()
            if note:
                lines.append(note)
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
        if action.kind == 'open_media':
            return True, None
        if qa.needs_control(action) and self.config['no_control'].get():
            return False, "Indisponible en lecture seule"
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
        for action in self._quick_actions:
            enabled, reason = self._quick_action_state(action, device_ready, mirror)
            icon = ICONS[action.icon]
            if action.kind == 'mute' and not self._is_muted():
                icon = ICONS['volume']  # son actif : haut-parleur ; muet : haut-parleur barré
            state = ('normal' if enabled else 'disabled', self._quick_tooltip(action, reason), icon)
            if self._quick_state.get(action.id) == state:
                continue
            self._quick_state[action.id] = state
            btn, tip = self.quick_buttons[action.id]
            btn.configure(state=state[0], text=icon)
            tip.text = state[1]

    # --- Exécution ---

    def run_quick_action(self, action_id):
        """Exécute une commande rapide (bouton ou raccourci clavier)."""
        action = qa.BY_ID[action_id]
        if action.kind == 'torch':
            hwnd = self._mirror_window()
            if not hwnd:
                self.log(f"{action.label} : {qa.MIRROR_ONLY_HINT.lower()}", 'warning')
                return
            letter, shift = qa.torch_shortcut(self._torch_lit)
            self._send_mirror_shortcut(hwnd, letter, shift, action.label)
            self._torch_lit = not self._torch_lit
            return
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
        if action.kind == 'open_media':
            self.open_media_folders()
            return
        if self._quick_adb_blocked(action.label):
            return
        serial = self.get_selected_serial()
        if not serial:
            self.log(f"{action.label} : aucun appareil prêt", 'warning')
            return
        if action.kind == 'mute':
            self.toggle_media_mute(serial)
            return
        self._run_quick_adb(action.label, qa.action_command(action, self.scrcpy_dir, serial,
                                                            self.current_caps()))

    # --- Couper / rétablir le son (flux média) ---

    def _is_muted(self):
        serial = self.get_selected_serial() if hasattr(self, 'devices_listbox') else None
        return serial in getattr(self, '_mute_memory', {})

    def _mute_label(self):
        if self._is_muted():
            vol = self._mute_memory.get(self.get_selected_serial())
            return f"Son coupé (média) : cliquer pour le rétablir (volume {vol})"
        return "Couper le son (média du téléphone)"

    def _mute_audio_note(self):
        """Infobulle : pendant un miroir avec transfert audio, le son sort sur le PC."""
        if not self._mirror_window():
            return None
        settings = {k: v.get() for k, v in self.config.items()}
        if capabilities.audio_forwarded(settings, self.current_caps()):
            return ("Le son du téléphone est transféré au PC par scrcpy : il sort sur les "
                    "haut-parleurs du PC (réglez aussi le volume Windows).")
        return None

    def toggle_media_mute(self, serial):
        """Lit le volume média (STREAM_MUSIC), puis le met à 0 en le mémorisant, ou restaure
        la valeur mémorisée (KEYCODE_VOLUME_MUTE ne coupe pas le média sur Android)."""
        if self._mute_busy:
            return
        self._mute_busy = True
        caps = self.current_caps()
        label = qa.BY_ID['mute'].label

        def fail(text):
            self._mute_busy = False
            self.log(f"{label} : échec ({text})", 'error')

        def on_get(result):
            parsed = capabilities.parse_volume(f"{result.stdout or ''}\n{result.stderr or ''}")
            if parsed is None:
                fail(qa.error_text(result) if qa.command_failed(result) else "volume illisible")
                return
            current, maximum = parsed
            target, remember, muted = capabilities.mute_toggle_plan(
                current, maximum, self._mute_memory.get(serial))

            def on_set(res):
                self._mute_busy = False
                if qa.command_failed(res):
                    fail(qa.error_text(res))
                    return
                if muted:
                    self._mute_memory[serial] = remember
                    self.log(f"Son média coupé (volume {current}/{maximum} mémorisé)", 'info')
                else:
                    self._mute_memory.pop(serial, None)
                    self.log(f"Son média rétabli (volume {target}/{maximum})", 'info')
                self._sync_quick_actions()

            self.run_command(self.adb_cmd(*capabilities.volume_set_args(caps, target),
                                          serial=serial),
                             callback=on_set, timeout=15, on_error=fail)

        self.run_command(self.adb_cmd(*capabilities.volume_get_args(caps), serial=serial),
                         callback=on_get, timeout=15, on_error=fail)

    # --- Marche/Arrêt : verrouiller, redémarrer, éteindre ---

    def show_power_menu(self, widget):
        """Menu déroulant sous le bouton Marche/Arrêt."""
        c = getattr(self, 'colors', {})
        menu = tk.Menu(self.root, tearoff=0, bg=c.get('surface', '#2B2B2B'),
                       fg=c.get('text', '#FFFFFF'), activebackground=c.get('accent', '#60CDFF'),
                       activeforeground='#000000', bd=0)
        for item in qa.POWER_MENU:
            if item is None:
                menu.add_separator()
                continue
            item_id, label = item[0], item[1]
            menu.add_command(label=label, command=lambda i=item_id: self.run_power_action(i))
        try:
            menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            menu.grab_release()

    def run_power_action(self, item_id):
        """Verrouiller / redémarrer / éteindre (avec confirmation pour les deux derniers)."""
        _id, label, args, confirm = qa.POWER_MENU_BY_ID[item_id]
        if self._quick_adb_blocked(label):
            return
        serial = self.get_selected_serial()
        if not serial:
            self.log(f"{label} : aucun appareil prêt", 'warning')
            return
        if confirm:
            from tkinter import messagebox
            entry = next((e for e in getattr(self, 'device_entries', [])
                          if e.get('serial') == serial), None)
            name = self._device_name(entry) if entry and hasattr(self, '_device_name') else serial
            if not messagebox.askyesno(label.rstrip('…'), f"{name}\n\n{confirm}", parent=self.root,
                                       icon='warning', default='no'):
                return
            if self.is_recording():
                self.log(f"{label} : arrêtez d’abord l’enregistrement en cours", 'warning')
                return
        cmd = self.adb_cmd(*args, serial=serial)
        if item_id != 'shutdown':
            self._run_quick_adb(label, cmd)
            if item_id != 'lock':
                self.log(f"{label.rstrip('…')} : commande envoyée", 'info')
            return

        def done(result):
            if not qa.command_failed(result):
                self.log("Extinction du téléphone demandée", 'info')
                return
            # Repli si `reboot -p` est refusé par cette version d'Android
            self._run_quick_adb(label, self.adb_cmd(*qa.SHUTDOWN_FALLBACK, serial=serial))
            self.log("Extinction du téléphone demandée (méthode de repli)", 'info')
        self.run_command(cmd, callback=done, timeout=15,
                         on_error=lambda err: self.log(f"{label} : échec ({err})", 'error'))

    def _quick_adb_blocked(self, label):
        """True (et avertissement) pendant l'installation / la mise à jour de scrcpy : adb est
        arrêté et adb.exe remplacé, une commande relancerait le serveur (fichier verrouillé)."""
        if getattr(self, '_adb_busy', False):
            self.log(f"{label} : impossible pendant l’installation de scrcpy", 'warning')
            return True
        if hasattr(self, '_otg_active') and self._otg_active():
            self.log(f"{label} : impossible en mode OTG (ADB en pause)", 'warning')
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
        for action in {a.id: a for a in qa.ACTIONS + qa.TV_ACTIONS}.values():
            if not action.app_key:
                continue
            seq = action.app_key[0]
            sequences = [seq]
            if len(seq) == len('<Control-x>'):  # lettre : aussi avec Verr. Maj
                sequences.append(seq[:-2] + seq[-2].upper() + '>')
            for s in sequences:
                self.root.bind(s, lambda e, a=action.id: self._on_quick_shortcut(e, a))

    def _on_quick_shortcut(self, event, action_id):
        if action_id not in self.quick_buttons:
            return None  # action absente du panneau de cet appareil (ex. Android TV)
        try:
            if event.widget.winfo_class() in _TEXT_WIDGETS:
                return None  # Ctrl+H, Ctrl+B… gardent leur sens dans les champs
        except (AttributeError, tk.TclError):
            pass
        self.run_quick_action(action_id)
        return 'break'
