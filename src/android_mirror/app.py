# -*- coding: utf-8 -*-
"""Fenêtre principale d'Android Mirror (classe ScrcpyGUI)."""

import copy
import os
import re
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from . import capabilities
from . import config as cfgfile
from . import paths
from . import migration, updater
from .theme import COLORS, ICONS, Tooltip, apply_theme, set_dark_titlebar, style_log_tags
from .diagnostics import ERROR_SOLUTIONS
from .ui_tabs import TabsMixin
from .ui_devices import DevicesMixin
from .ui_profiles import ProfilesMixin
from .ui_mirror import MirrorMixin
from .embed import EmbedMixin
from .ui_updates import UpdatesMixin
from .ui_diagnostic import DiagnosticMixin
from .ui_install import InstallMixin
from .ui_selfupdate import AppUpdateMixin
from .ui_quickactions import QuickActionsMixin
from .ui_advanced import AdvancedMixin
from .ui_tethering import TetheringMixin


class ScrcpyGUI(TabsMixin, ProfilesMixin, DevicesMixin, MirrorMixin, EmbedMixin, UpdatesMixin, DiagnosticMixin,
                InstallMixin, AppUpdateMixin, QuickActionsMixin, AdvancedMixin, TetheringMixin):
    # Choix proposes (valeur scrcpy, libelle affiche). 'auto' = option non transmise.
    VIDEO_SOURCES = cfgfile.VIDEO_SOURCES
    CAMERA_FACINGS = cfgfile.CAMERA_FACINGS
    AUDIO_SOURCES = cfgfile.AUDIO_SOURCES
    INPUT_MODES = cfgfile.INPUT_MODES
    SHORTCUT_MODS = cfgfile.SHORTCUT_MODS
    HWDEC_MODES = cfgfile.HWDEC_MODES
    VIDEO_CODECS = cfgfile.VIDEO_CODECS
    AUDIO_CODECS = cfgfile.AUDIO_CODECS
    GAMEPAD_MODES = cfgfile.GAMEPAD_MODES
    CAPTURE_ORIENTATIONS = cfgfile.CAPTURE_ORIENTATIONS
    DISPLAY_ORIENTATIONS = cfgfile.DISPLAY_ORIENTATIONS
    RECORD_ORIENTATIONS = cfgfile.RECORD_ORIENTATIONS
    RENDER_FITS = cfgfile.RENDER_FITS

    # Reglages persistes dans config.ini [settings] (cle config.ini -> cle self.config)
    BOOL_SETTINGS = cfgfile.BOOL_SETTINGS
    STR_SETTINGS = cfgfile.STR_SETTINGS

    # Glisser-deposer (DragAcceptFiles : pas d'evenement de survol, d'ou ce texte d'aide)
    DROP_HINT = "Glissez un APK ou des fichiers sur la fenêtre"

    def __init__(self, root):
        self.root = root
        self.root.title("Android Mirror")
        self.root.resizable(True, True)
        
        # Dossier de l'application (exe, ou racine du depot depuis les sources) et dossier
        # des donnees (config, scrcpy, journaux) : %LOCALAPPDATA%\AndroidMirror par defaut,
        # AndroidMirror_data a cote de l'exe en mode portable (voir paths.py)
        self.app_dir = paths.app_dir()
        self.data_mode = paths.data_mode()
        self.data_dir = paths.data_dir()
        self.legacy_data_dir = paths.legacy_data_dir()
        os.makedirs(self.data_dir, exist_ok=True)

        # Enregistrements / captures par defaut (Videos / Images, ou dossier des donnees)
        self.recordings_dir = paths.default_media_dir('videos', self.data_dir)
        self.screenshots_dir = paths.default_media_dir('pictures', self.data_dir)
        self.logs_dir = os.path.join(self.data_dir, "logs")
        os.makedirs(self.logs_dir, exist_ok=True)

        # Premier lancement apres mise a jour : copie de l'ancien AndroidMirror_data
        # (messages journalises une fois l'interface creee)
        self._startup_messages = []
        if self.data_mode == 'local':
            try:
                result = migration.migrate_legacy_data(
                    self.legacy_data_dir, self.data_dir,
                    {'record_path': self.recordings_dir, 'screenshot_path': self.screenshots_dir},
                    stop_processes=updater.stop_scrcpy_processes)
                if result:
                    self._startup_messages = result['messages']
            except Exception as e:
                self._startup_messages = [(f"Migration de l’ancien dossier de données "
                                           f"impossible : {e}", 'error')]

        self.config_file = os.path.join(self.data_dir, "config.ini")
        
        # Charger la taille de fenetre sauvegardee ou utiliser la taille par defaut
        self.window_geometry = "900x720"
        self.load_window_geometry()
        
        # Sauvegarder la geometrie lors de la fermeture
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Dossier scrcpy dans data_dir (pour installation automatique)
        self.scrcpy_install_dir = os.path.join(self.data_dir, "scrcpy")
        self.scrcpy_dir = self.find_scrcpy_directory()
        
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
            'screenshot_path': tk.StringVar(value=self.screenshots_dir),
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
            # Mise a jour de l'application : verification automatique (24 h, exe uniquement)
            'auto_check_app_update': tk.BooleanVar(value=True),
            # Panneau de commandes rapides de l'onglet Ecran deplie
            'quick_panel_open': tk.BooleanVar(value=True),
        }
        # Options avancees (cartes repliables : video, camera, ecran, audio, manette,
        # alimentation, depannage ; voir config.ADVANCED_DEFAULTS)
        for key, default in cfgfile.ADVANCED_DEFAULTS.items():
            var_type = tk.BooleanVar if isinstance(default, bool) else tk.StringVar
            self.config[key] = var_type(value=default)
        # 5 dernieres IP Wi-Fi utilisees (la plus recente en premier)
        self.recent_ips = []

        # Etat d'execution
        self.supported_options = None   # None = inconnu -> tout est autorise
        self.device_entries = []        # dicts alignes sur devices_listbox
        self._device_signature = None   # pour ne logger que les changements
        self._auto_refresh_running = False
        self._adb_busy = False          # vrai pendant install/mise a jour (adb arrete)
        self.record_process = None
        self.separate_process = None    # dernier scrcpy en fenetre separee
        self.record_file = None
        self.record_start_time = None
        self._record_stopping = False
        self._record_embedded = False   # enregistrement fait par le miroir integre
        self._record_relaunch = False   # relancer le miroir sans --record a la fin
        self._mirror_focused = False    # focus clavier donne a la fenetre scrcpy integree
        self._embed_watch_job = None
        self._focus_hook = None
        self._autosave_job = None
        self._config_loaded = False
        # Etat de l'interface (presentation uniquement)
        self._adb_ok = None             # resultat du dernier `adb devices`
        self._detected_error = None     # cle error_solutions affichee dans le bandeau
        self._last_error_msg = None
        self._infobar_key = None
        self.app_update_info = None     # release plus recente de l'application (selfupdate)
        self._app_update_dismissed = False
        self._placeholder_key = None
        self._log_open = False
        self.log_errors = 0
        
        # Dictionnaire des erreurs connues et solutions
        self.error_solutions = copy.deepcopy(ERROR_SOLUTIONS)
        
        # Profils par telephone (voir profiles.py / ui_profiles.py)
        self._init_profiles()
        self._init_advanced()
        self._init_tethering()
        self.load_config()
        self.setup_styles()
        self._apply_saved_geometry()
        self.create_widgets()
        self.setup_autosave()
        self.setup_shortcuts()
        self.setup_file_drop()
        for message, level in self._startup_messages:
            self.log(message, level)
        self.refresh_devices()
        self.detect_scrcpy_options()
        self.root.after(5000, self._auto_refresh_tick)

        # Vérifier les mises à jour au démarrage (en arrière-plan)
        threading.Thread(target=self.check_update_silent, daemon=True).start()
        # Application elle-meme : exe uniquement, au plus une fois par 24 h
        self.check_app_update_silent()
    
    def find_scrcpy_directory(self):
        """Cherche scrcpy : dossier des donnees (scrcpy/), dossier de l'exe, puis ancien
        AndroidMirror_data/scrcpy (si la migration n'a pas pu le copier)."""
        possible_paths = [
            self.scrcpy_install_dir,
            self.app_dir,
            os.path.join(self.legacy_data_dir, 'scrcpy'),
        ]
        for path in possible_paths:
            if path and os.path.isfile(os.path.join(path, 'scrcpy.exe')):
                return path
        # Si pas trouve, retourner le dossier d'installation (sera cree plus tard)
        return self.scrcpy_install_dir
    
    def is_scrcpy_installed(self):
        """Verifie si scrcpy est installe"""
        if not self.scrcpy_dir:
            return False
        scrcpy_exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
        return os.path.exists(scrcpy_exe)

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
        # Lien discret « Ouvrir » vers la derniere capture / le dernier enregistrement
        self.status_open_btn = ttk.Button(bar, text="Ouvrir", style='Status.Ghost.TButton')
        self.status_open_tip = Tooltip(self.status_open_btn, "")
        self._status_open_job = None
        # Dernier message du journal (extensible, compresse en premier)
        self.status_msg = ttk.Label(bar, text="", style='Status.Muted.TLabel', anchor='w')
        self.status_msg.pack(side=tk.LEFT, fill=tk.X, expand=True)
        # « Internet partagé » (partage de connexion USB, masqué sinon)
        self.create_tether_indicator()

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
            self._sync_quick_actions()
            self._sync_tethering_ui()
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
        caps = self.current_caps() if entry and entry['state'] == 'device' else None
        reason = capabilities.unsupported_reason(caps)
        if reason:
            return ('unsupported:' + name, ICONS['error'], f"{name} n’est pas compatible", reason,
                    [], False)
        if caps is not None and caps.tv:
            return ('ready-tv:' + name, ICONS['tv'], f"{name} (Android TV) est prêt",
                    "Affichez l’écran du téléviseur ici ou dans une fenêtre séparée ; "
                    "la télécommande est à droite.",
                    [launch, ("Fenêtre séparée", 'Placeholder.Ghost.TButton',
                              lambda: self.launch_scrcpy(embedded=False))], False)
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
        if not progress and not compact:
            ttk.Label(self.placeholder, text=self.DROP_HINT, style='Placeholder.Muted.TLabel',
                      justify='center').pack(pady=(px(20), 0))
        self.placeholder.place(relx=0.5, rely=0.5, anchor='center')

    def _infobar_spec(self):
        """(type, message, action, commande, fermable, style_action) ou None.
        fermable : bool (croix = _dismiss_infobar) ou fonction appelee par la croix."""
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
        # Priorite la plus basse : jamais au-dessus d'une erreur ou d'un enregistrement
        info = self.app_update_info
        if info and info.get('newer') and not self._app_update_dismissed:
            return ('info', f"Android Mirror {info['version']} est disponible.", "Mettre à jour",
                    self.app_update_from_banner, self.dismiss_app_update, 'Accent.TButton')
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
                               command=dismissible if callable(dismissible)
                               else self._dismiss_infobar)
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
        """Charge le profil de l'appareil selectionne, rafraichit le selecteur d'appareil
        de l'onglet Ecran et l'etat de l'interface."""
        self._apply_active_profile()
        self._tether_check_devices()     # téléphone du partage de connexion débranché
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
        self._after_devices_changed()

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

    def load_window_geometry(self):
        """Charge la geometrie de la fenetre depuis le fichier de config"""
        self.migrate_old_config()
        geometry = cfgfile.read_window_geometry(self.config_file)
        if geometry is not None:
            self.window_geometry = geometry
    
    def save_window_geometry(self):
        """Sauvegarde la geometrie de la fenetre"""
        try:
            cfgfile.write_window_geometry(self.config_file, self._logical_geometry())
        except Exception:
            pass
    
    def on_closing(self):
        """Gestion de la fermeture de la fenetre"""
        if self.is_recording() and getattr(self, '_record_embedded', False):
            # Enregistrement dans le miroir integre : sa fenetre disparait avec l'application,
            # il ne peut pas continuer -> toujours finalise proprement
            proc, self.record_process = self.record_process, None
            self._graceful_stop(proc)
        elif self.is_recording():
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
        # Partage de connexion : Ctrl+C (gnirehtet retire le VPN du telephone)
        self.stop_tethering(wait=True)
        self.teardown_file_drop()       # procedure de fenetre d'origine restauree
        if self._focus_hook is not None:
            self._focus_hook.uninstall()
        self._cancel_pending_after()
        self.root.destroy()

    def _cancel_pending_after(self):
        """Annule les after() en attente (_ui_tick, _auto_refresh_tick, minuterie REC...) :
        destroy() supprime leurs commandes Tcl, et un after declenche ensuite (evenements
        traites apres la fermeture) afficherait « invalid command name ..._auto_refresh_tick »."""
        try:
            pending = self.root.tk.splitlist(self.root.tk.call('after', 'info'))
        except tk.TclError:
            return
        for after_id in pending:
            try:
                self.root.tk.call('after', 'cancel', after_id)
            except tk.TclError:
                pass

    def log(self, message, level='info', open_path=None):
        """Ajoute un message au journal (tiroir) et a la barre d'etat.
        open_path : fichier (capture, enregistrement) -> liens « Ouvrir » / « Afficher dans le
        dossier » dans le journal et bouton « Ouvrir » discret dans la barre d'etat (20 s)."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_text.configure(state='normal')
        self.status_text.insert(tk.END, f"{timestamp}  ", 'time')
        if open_path:
            self._log_links = getattr(self, '_log_links', 0) + 1
            tag = f"link{self._log_links}"
            self.status_text.insert(tk.END, f"{message}  ", level)
            self.status_text.insert(tk.END, "Ouvrir", ('link', tag))
            self.status_text.insert(tk.END, "  ", level)
            self.status_text.insert(tk.END, "Afficher dans le dossier", ('link', tag + 'd'))
            self.status_text.insert(tk.END, "\n", level)
            self.status_text.tag_bind(tag, '<Button-1>', lambda e, p=open_path: self.open_path(p))
            self.status_text.tag_bind(tag + 'd', '<Button-1>',
                                      lambda e, p=open_path: self.open_path(p, select=True))
            self._show_status_open(open_path)
        else:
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

    def _show_status_open(self, path):
        btn = getattr(self, 'status_open_btn', None)
        if btn is None:
            return
        btn.configure(command=lambda: self.open_path(path))
        self.status_open_tip.text = f"Ouvrir {os.path.basename(path)}"
        if not btn.winfo_manager():
            btn.pack(side=tk.RIGHT, padx=(self.px(4), 0), before=self.log_toggle_btn)
        if self._status_open_job:
            try:
                self.root.after_cancel(self._status_open_job)
            except Exception:
                pass
        self._status_open_job = self.root.after(20000, self._hide_status_open)

    def _hide_status_open(self):
        self._status_open_job = None
        try:
            self.status_open_btn.pack_forget()
        except tk.TclError:
            pass

    def open_path(self, path, select=False):
        """Ouvre un fichier ou dossier (Explorateur) ; select=True : dossier, fichier selectionne."""
        try:
            if select and os.path.exists(path):
                import subprocess
                subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
            else:
                os.startfile(path)
        except OSError as e:
            self.log(f"Impossible d’ouvrir {path} : {e}", 'error')

    def media_folders(self):
        """[(libelle, dossier)] des captures et enregistrements (un seul s'ils sont confondus)."""
        shots = self.config['screenshot_path'].get() or self.screenshots_dir
        videos = self.config['record_path'].get() or self.recordings_dir
        if os.path.normcase(os.path.abspath(shots)) == os.path.normcase(os.path.abspath(videos)):
            return [("Captures et enregistrements", shots)]
        return [("Captures d’écran", shots), ("Enregistrements vidéo", videos)]

    def open_media_folders(self, anchor=None):
        """Ouvre le dossier des captures/enregistrements, ou propose les deux (menu)."""
        folders = self.media_folders()

        def open_dir(path):
            try:
                os.makedirs(path, exist_ok=True)
            except OSError as e:
                self.log(f"Dossier inaccessible : {e}", 'error')
                return
            self.open_path(path)

        if len(folders) == 1:
            open_dir(folders[0][1])
            return
        menu = tk.Menu(self.root, tearoff=0)
        for label, path in folders:
            menu.add_command(label=f"{label}  ({self._short_path(path, 50)})",
                             command=lambda p=path: open_dir(p))
        self._media_menu = menu
        try:
            if anchor is not None:
                x, y = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height()
            else:
                x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def migrate_old_config(self):
        """Migre l'ancien format de config vers le nouveau format INI"""
        cfgfile.migrate_old_config(self.config_file)

    def _allowed_values(self, key):
        return cfgfile.allowed_values(key)

    def load_config(self):
        """Charge la configuration"""
        self.migrate_old_config()
        values = cfgfile.read_settings(self.config_file, self.scrcpy_dir, self._allowed_values)
        settings = {}
        for key, value in values.items():
            if key == 'last_ip':
                settings['ip_address'] = value
            elif key == 'recent_ips':
                self.recent_ips = value
            else:
                settings[key] = value
        # [settings] = profil par defaut ; [profile:*] = profils des telephones
        self.active_profile_key = None
        self._set_vars_quietly(settings)
        self.default_profile = {k: self.config[k].get() for k in self.PROFILE_SETTINGS}
        self.profile_store.load(self.config_file, self._allowed_values)
        self._config_loaded = True
        if hasattr(self, 'devices_listbox'):
            self._apply_active_profile()

    def save_config(self, quiet=False):
        """Sauvegarde la configuration (quiet=True : sauvegarde automatique, sans log de succes)"""
        try:
            settings = {key: self.config[key].get()
                        for key in self.BOOL_SETTINGS + self.STR_SETTINGS}
            # Reglages par appareil : ceux du profil par defaut (les controles affichent
            # peut-etre le profil du telephone selectionne)
            if self.active_profile_key is None:
                self.default_profile = {k: self.config[k].get() for k in self.PROFILE_SETTINGS}
            settings.update(self.default_profile)
            cfgfile.write_settings(self.config_file, settings, profiles=self.profile_store,
                                   record_path=self.config['record_path'].get(),
                                   screenshot_path=self.config['screenshot_path'].get(),
                                   last_ip=self.config['ip_address'].get(),
                                   recent_ips=self.recent_ips)
            if not quiet:
                self.log("Configuration enregistrée", 'success')
        except Exception as e:
            self.log(f"Erreur d’enregistrement de la configuration : {e}", 'error')

    def setup_autosave(self):
        """Sauvegarde automatique (differee) a chaque modification d'un reglage"""
        for key, var in self.config.items():
            var.trace_add('write', lambda *a, key=key: self._on_setting_changed(key))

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
        # Commandes rapides : Ctrl+H accueil, Ctrl+B retour… (voir quickactions.ACTIONS)
        self.setup_quick_shortcuts()

    def show_help(self):
        """Ouvre l'aide"""
        # AIDE.html est embarque dans l'exe (--add-data) ; a la racine du depot en mode source
        help_file = paths.resource_path("AIDE.html")
        if os.path.exists(help_file):
            os.startfile(help_file)
        else:
            messagebox.showinfo("Aide", "Fichier d’aide introuvable.")
