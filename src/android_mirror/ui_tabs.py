# -*- coding: utf-8 -*-
"""Construction des onglets et des contrôles de formulaire (mixin de ScrcpyGUI)."""

import os
import tkinter as tk
from tkinter import ttk, filedialog

from . import __version__, capabilities, quickactions
from .install import APP_NAME
from .theme import COLORS, ICONS, Tooltip, style_log_tags
from .updater import GITHUB_RELEASES_URL


class TabsMixin:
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

    def _make_value_combo(self, parent, key, values, empty_label, width, parse=None):
        """Combobox editable liee a self.config[key] ; la valeur vide s'affiche `empty_label`.
        `parse(texte)` : valeur a enregistrer pour un libelle (ex. « 2 (1920x1080) » -> « 2 »)."""
        var = self.config[key]
        combo = ttk.Combobox(parent, values=[empty_label] + list(values), width=width)

        def to_value(text):
            text = text.strip()
            if text.lower() == empty_label.lower():
                return ''
            return parse(text) if parse else text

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
        # Profil du telephone selectionne : nom, Renommer / Oublier, reconnexion Wi-Fi
        self.create_profile_row(devices_frame)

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

        # Transfert de fichiers (boutons, ou glisser-deposer sur la fenetre : dragdrop.py)
        files_frame = ttk.Frame(devices_frame, style='CardBody.TFrame')
        files_frame.pack(fill=tk.X, pady=(px(12), 0))
        ttk.Button(files_frame, text="Installer un APK…", command=self.install_apk).pack(side=tk.LEFT)
        ttk.Button(files_frame, text="Envoyer un fichier…", command=self.push_files).pack(
            side=tk.LEFT, padx=(px(8), 0))
        ttk.Label(files_frame, text=f"{self.DROP_HINT} · fichiers et dossiers vont dans /sdcard/Download/",
                  style='Card.Muted.TLabel', wraplength=px(360), justify='left').pack(
            side=tk.LEFT, padx=(px(12), 0))

        # === Partage de connexion internet (USB, gnirehtet ; carte repliable) ===
        self.create_tethering_card(scrollable_frame)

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
        self._gated = {}  # option -> [(widget, Tooltip, etat actif)] grises selon l'appareil
        for i, (value, label) in enumerate(self.VIDEO_SOURCES):
            radio = ttk.Radiobutton(radios, text=label, value=value,
                                    variable=self.config['video_source'])
            radio.pack(side=tk.LEFT, padx=(px(16) if i else 0, 0))
            if value == 'camera':
                self._gated['camera'] = [(radio, Tooltip(radio, ''), 'normal')]
        self._form_row(src_grid, 0, "Vidéo", radios)
        self.camera_facing_combo = self._make_choice(src_grid, 'camera_facing', self.CAMERA_FACINGS, 14)
        self._form_row(src_grid, 1, "Caméra", self.camera_facing_combo)
        self.audio_source_combo = self._make_choice(src_grid, 'audio_source', self.AUDIO_SOURCES, 36)
        self._form_row(src_grid, 2, "Audio", self.audio_source_combo, last=True)
        self._gated['audio'] = [(self.audio_source_combo, Tooltip(self.audio_source_combo, ''),
                                 'readonly')]
        self._muted(source_frame, "La caméra nécessite Android 12 ou plus. « Sans audio » "
                                  "(Affichage et qualité) désactive l’audio.", pady=(px(12), 0))

        # === Ecran virtuel et application ===
        vd_frame = self.create_card(scrollable_frame, "Écran virtuel et application")
        vd_check = ttk.Checkbutton(vd_frame, text="Créer un écran virtuel",
                                   variable=self.config['new_display'])
        vd_check.pack(anchor='w', pady=(0, px(8)))
        self._gated['new_display'] = [(vd_check, Tooltip(vd_check, ''), 'normal')]
        vd_grid = self._form_grid(vd_frame)
        self.new_display_entry = ttk.Entry(vd_grid, textvariable=self.config['new_display_size'], width=22)
        self._form_row(vd_grid, 0, "Résolution (facultative)", self.new_display_entry)
        vd_opts = [self._setting_check('new_display', True, "Cochez « Créer un écran virtuel »"),
                   self._display_check(), self._gate_check('new_display')]
        flex = ttk.Checkbutton(vd_grid, text="Redimensionnable (suit la taille de la fenêtre)",
                               variable=self.config['flex_display'])
        flex.grid(row=1, column=1, sticky='w')
        self._gate(flex, "L’écran virtuel prend la taille de la fenêtre et s’adapte quand vous "
                         "la redimensionnez (--flex-display) : l’application s’affiche sans "
                         "bandes noires.",
                   vd_opts + [self._control_check(), self._opt_check('flex-display')])
        deco = ttk.Checkbutton(vd_grid, text="Sans barre système ni fond d’écran",
                               variable=self.config['no_vd_system_decorations'])
        deco.grid(row=2, column=1, sticky='w', pady=(0, px(8)))
        self._gate(deco, "N’affiche ni barre d’état, ni barre de navigation, ni fond d’écran "
                         "sur l’écran virtuel (--no-vd-system-decorations).",
                   vd_opts + [self._opt_check('no-vd-system-decorations')])
        app_frame = ttk.Frame(vd_grid, style='CardBody.TFrame')
        app_combo = self._make_app_picker(app_frame)
        app_combo.pack(side=tk.LEFT)
        apps_btn = self._list_button(app_frame, "Charger la liste des applications du téléphone "
                                                "(scrcpy --list-apps, lecture seule)",
                                     lambda: self.load_apps(force=True))
        apps_btn.pack(side=tk.LEFT, padx=(px(4), 0))
        self._form_row(vd_grid, 3, "Application à lancer", app_frame, last=True)
        self._gate(app_combo, "Tapez une partie du nom pour filtrer la liste (bouton ↻ pour la "
                              "charger), ou un package (org.mozilla.firefox), ?nom ou +package "
                              "(forcer l’arrêt avant).",
                   [self._control_check(), self._opt_check('start-app')])
        app_btns = ttk.Frame(vd_frame, style='CardBody.TFrame')
        app_btns.pack(fill=tk.X, pady=(px(12), 0))
        open_app = ttk.Button(app_btns, text="Ouvrir l’application dans sa fenêtre",
                              command=self.launch_app_window)
        open_app.pack(side=tk.LEFT)
        self._gate(open_app, "Ouvre l’application choisie seule, dans une fenêtre séparée "
                             "redimensionnable (écran virtuel : le téléphone reste utilisable). "
                             "Fermer la fenêtre ferme l’application.",
                   [self._control_check(), self._gate_check('new_display'),
                    self._opt_check('new-display'), self._opt_check('start-app')])
        self._muted(vd_frame, "Ex. de résolution : 1920x1080 ou 1920x1080/420 (vide = taille de l’écran).",
                    pady=(px(8), 0))

        # === Clavier, souris et fenetre ===
        input_frame = self.create_card(scrollable_frame, "Clavier, souris et fenêtre")
        self.readonly_badge = ttk.Label(input_frame.header, text="Lecture seule", style='Card.Badge.TLabel')
        in_grid = self._form_grid(input_frame)
        self.keyboard_combo = self._make_choice(in_grid, 'keyboard', self.INPUT_MODES, 44)
        self._form_row(in_grid, 0, "Clavier", self.keyboard_combo)
        self.keyboard_tip = Tooltip(self.keyboard_combo, '')
        self.mouse_combo = self._make_choice(in_grid, 'mouse', self.INPUT_MODES, 44)
        self._form_row(in_grid, 1, "Souris", self.mouse_combo)
        self._form_row(in_grid, 2, "Touche de raccourci (MOD)",
                       self._make_choice(in_grid, 'shortcut_mod', self.SHORTCUT_MODS, 36))
        ttk.Checkbutton(in_grid, text="Lecture seule (aucun contrôle)",
                        variable=self.config['no_control']).grid(
            row=3, column=0, columnspan=2, sticky='w')
        ttk.Checkbutton(in_grid, text="Toujours au premier plan (fenêtre séparée)",
                        variable=self.config['always_on_top']).grid(
            row=4, column=0, columnspan=2, sticky='w')
        self._muted(input_frame, "Clavier UHID recommandé (accents et AZERTY corrects) : configurez une "
                                 "fois la disposition du clavier physique sur le téléphone (MOD+K). "
                                 "AOA n’est pas proposé : sous Windows il ne fonctionne qu’en mode "
                                 "OTG, sans miroir.", pady=(px(8), 0))

        # Griser les champs camera / ecran virtuel / entrees selon les choix
        for key in ('video_source', 'new_display', 'no_control', 'no_audio'):
            self.config[key].trace_add('write', lambda *a: self._update_source_widgets())
        # « Garder l'ecran allume » (--keep-active) et « Garder le telephone eveille »
        # (--stay-awake) : l'un decoche l'autre (voir scrcpy_cmd)
        self.config['keep_active'].trace_add('write', lambda *a: self._exclusive_awake('keep_active'))
        self.config['stay_awake'].trace_add('write', lambda *a: self._exclusive_awake('stay_awake'))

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
            cb = ttk.Checkbutton(checks_frame, text=label, variable=self.config[key])
            cb.grid(row=i // 2, column=i % 2, sticky='w', padx=(0, px(16)))
            if key == 'stay_awake':
                Tooltip(cb, "Garde le téléphone allumé pendant le miroir quand il est en charge "
                            "(USB), puis rétablit son réglage (--stay-awake).\nSur batterie : "
                            "« Garder l’écran allumé » (Options avancées › Alimentation).")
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

        # === Options avancees (cartes repliables, fermees par defaut) ===
        self.create_advanced_cards(scrollable_frame)
        self._update_source_widgets()

        # === Enregistrement ===
        record_frame = self.create_card(scrollable_frame, "Enregistrement")
        rec_grid = self._form_grid(record_frame)
        path_frame = ttk.Frame(rec_grid, style='CardBody.TFrame')
        ttk.Entry(path_frame, textvariable=self.config['record_path']).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(path_frame, text="Parcourir…", command=self.browse_folder).pack(
            side=tk.LEFT, padx=(px(8), 0))
        self._form_row(rec_grid, 0, "Dossier", path_frame, sticky='ew')
        shot_frame = ttk.Frame(rec_grid, style='CardBody.TFrame')
        ttk.Entry(shot_frame, textvariable=self.config['screenshot_path']).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(shot_frame, text="Dossier des captures…",
                   command=self.browse_screenshot_folder).pack(side=tk.LEFT, padx=(px(8), 0))
        self._form_row(rec_grid, 1, "Captures", shot_frame, sticky='ew')
        self.record_format = tk.StringVar(value='MP4')
        self._form_row(rec_grid, 2, "Format",
                       ttk.Combobox(rec_grid, textvariable=self.record_format, values=['MP4', 'MKV'],
                                    state='readonly', width=8))
        self._muted(record_frame, "Pendant un miroir dans l’application, l’enregistrement le relance "
                                  "avec enregistrement (courte reconnexion) ; sans miroir, il se fait "
                                  "en arrière-plan, sans fenêtre.", pady=(px(8), 0))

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

        # === Mise a jour de l'application (releases GitHub d'Android Mirror) ===
        self.create_app_update_card(scrollable_frame)

        # === Installation (copie hors OneDrive, raccourcis, desinstallation) ===
        self.create_install_card(scrollable_frame)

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
            ("Dans Android Mirror · Commandes rapides",
             "Agissent sur le téléphone sélectionné (aussi via la barre de droite de l’onglet "
             "Écran). Sans effet quand le curseur est dans un champ de saisie.",
             [(a.app_key[1], a.label) for a in quickactions.ACTIONS if a.app_key]),
            ("Clavier et miroir intégré",
             "Les touches vont soit au téléphone, soit à Android Mirror (raccourcis ci-dessus). "
             "Android TV : le panneau de droite devient une télécommande (flèches, OK, Menu, "
             "Lecture/Pause).", [
                ("Clic dans le miroir", "Le clavier du PC écrit sur le téléphone"),
                ("Clic ailleurs dans l’app", "Le clavier revient à Android Mirror"),
                ("Onglet Écran", "Rend le clavier au miroir s’il est affiché")]),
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
            ("Source caméra", "Aussi via les boutons Lampe et Zoom des Commandes (onglet Écran).", [
                ("MOD+T / MOD+Maj+T", "Allumer / éteindre la lampe"),
                ("MOD+Haut / MOD+Bas", "Zoom avant / arrière")]),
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

        # Options avancees (resume ; detail dans les infobulles de Configuration)
        adv_frame = self.create_card(scrollable_frame, "Options avancées",
                                     "Configuration › Options avancées : cartes repliables, "
                                     "réglages propres à chaque téléphone.")
        tips = [("Application dans sa fenêtre",
                 "Écran virtuel › ↻ charge la liste des applications ; tapez un nom pour "
                 "filtrer, puis « Ouvrir l’application dans sa fenêtre »."),
                ("Image noire ou saccadée", "Vidéo avancée › Décodage vidéo : Processeur. "
                                            "Codec : revenez à H.264."),
                ("Téléphone qui se met en veille", "Alimentation › Garder l’écran allumé "
                                                   "(sur batterie aussi)."),
                ("Écran externe, pliable", "Écran et orientation › Écran à afficher (↻)."),
                ("Clavier sans débogage USB", "Manette et OTG › Lancer le mode OTG (pas de "
                                              "vidéo, pilote WinUSB requis)."),
                ("Option grisée", "Survolez-la : l’infobulle indique la raison (version de "
                                  "scrcpy ou d’Android, autre réglage).")]
        agrid = ttk.Frame(adv_frame, style='CardBody.TFrame')
        agrid.pack(fill=tk.X)
        agrid.columnconfigure(0, minsize=px(230))
        agrid.columnconfigure(1, weight=1)
        for r, (title, text) in enumerate(tips):
            ttk.Label(agrid, text=title, style='Card.Strong.TLabel').grid(
                row=r, column=0, sticky='nw', padx=(0, px(12)), pady=px(2))
            ttk.Label(agrid, text=text, style='Card.TLabel', wraplength=px(420),
                      justify='left').grid(row=r, column=1, sticky='w', pady=px(2))

        # Partage de connexion internet (gnirehtet)
        tether_frame = self.create_card(
            scrollable_frame, "Partage de connexion internet (USB)",
            "Configuration › Partage de connexion internet : le téléphone utilise la connexion "
            "du PC par le câble USB.")
        tether_tips = [
            ("Première utilisation", "« Installer le partage de connexion » télécharge "
                                     "gnirehtet (Genymobile, moins de 1 Mo, vérifié par "
                                     "SHA-256), puis « Activer »."),
            ("Autorisation VPN", "Au premier lancement, le téléphone demande d’autoriser une "
                                 "connexion VPN : touchez OK. Une icône de clé s’affiche "
                                 "ensuite dans sa barre d’état."),
            ("USB uniquement", "Indisponible pour un téléphone connecté en Wi-Fi. Le partage "
                               "s’arrête au débranchement et à la fermeture de l’application."),
            ("Pare-feu", "Si Windows demande d’autoriser gnirehtet (relais local, port "
                         "31416), acceptez."),
            ("Pas d’internet ?", "Désactivez l’autre VPN du téléphone, puis Désactiver / "
                                 "Activer. Le journal (préfixe gnirehtet:) et l’onglet "
                                 "Diagnostic indiquent la cause.")]
        tgrid = ttk.Frame(tether_frame, style='CardBody.TFrame')
        tgrid.pack(fill=tk.X)
        tgrid.columnconfigure(0, minsize=px(230))
        tgrid.columnconfigure(1, weight=1)
        for r, (title, text) in enumerate(tether_tips):
            ttk.Label(tgrid, text=title, style='Card.Strong.TLabel').grid(
                row=r, column=0, sticky='nw', padx=(0, px(12)), pady=px(2))
            ttk.Label(tgrid, text=text, style='Card.TLabel', wraplength=px(420),
                      justify='left').grid(row=r, column=1, sticky='w', pady=px(2))
        ttk.Label(tether_frame, text="gnirehtet : Copyright © 2017 Genymobile, licence "
                                     "Apache 2.0 (github.com/Genymobile/gnirehtet).",
                  style='Card.Muted.TLabel').pack(anchor='w', pady=(px(8), 0))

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
        ttk.Button(pgrid, text="Ouvrir le dossier des données", style='Ghost.TButton',
                   command=self._open_data_dir).grid(row=1, column=2, sticky='e')
        ttk.Label(pgrid, text=self._data_mode_text(), style='Card.Muted.TLabel').grid(
            row=2, column=1, columnspan=2, sticky='w', pady=(px(2), 0))

        # Documentation
        doc_frame = self.create_card(scrollable_frame, "Documentation",
                                     "Guide complet d’Android Mirror et de scrcpy (page HTML).")
        ttk.Button(doc_frame, text="Ouvrir la documentation complète",
                   command=self.show_help).pack(anchor='w')

        # A propos (version de l'application)
        about_frame = self.create_card(scrollable_frame, "À propos")
        self.app_version_label = ttk.Label(about_frame, text=f"{APP_NAME} {__version__}",
                                           style='Card.Strong.TLabel')
        self.app_version_label.pack(anchor='w')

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

        icon_button(ICONS['capture'], "Capture d’écran du téléphone (enregistrée sur le PC)",
                    self.take_screenshot)
        self.toolbar_rec_btn, self.toolbar_rec_tip = icon_button(
            ICONS['rec'], "Enregistrer l’écran", self._toggle_recording)
        self.media_btn, _tip = icon_button(ICONS['folder'], "Ouvrir les captures et enregistrements",
                                           lambda: self.open_media_folders(self.media_btn))
        icon_button(ICONS['apk'], f"Installer un APK… ({self.DROP_HINT.lower()})", self.install_apk)
        icon_button(ICONS['upload'], "Envoyer un fichier… (ou glissez-le sur la fenêtre)",
                    self.push_files)
        ttk.Label(controls_frame, text="ou glissez-les sur la fenêtre",
                  style='Muted.TLabel').pack(side=tk.LEFT, padx=(px(4), 0))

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

        # Commandes rapides (barre verticale a droite du miroir, repliable)
        self.create_quick_panel(self.embed_frame)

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

    def browse_folder(self):
        """Parcourir pour sélectionner un dossier"""
        folder = filedialog.askdirectory(initialdir=self.config['record_path'].get())
        if folder:
            self.config['record_path'].set(folder)

    def browse_screenshot_folder(self):
        """Choisir le dossier des captures d'écran"""
        folder = filedialog.askdirectory(initialdir=self.config['screenshot_path'].get())
        if folder:
            self.config['screenshot_path'].set(folder)

    def _data_mode_text(self):
        return {'portable': "Mode portable (à côté de l’exe)",
                'env': "Défini par la variable ANDROID_MIRROR_DATA"}.get(
            getattr(self, 'data_mode', 'local'), "Configuration, scrcpy et journaux (non synchronisé par OneDrive)")

    def _open_data_dir(self):
        os.makedirs(self.data_dir, exist_ok=True)
        os.startfile(self.data_dir)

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

    def _exclusive_awake(self, key):
        """Coche de --keep-active ou --stay-awake : décoche l'autre (pas pendant le
        chargement d'un profil)."""
        if getattr(self, '_applying_profile', False) or not self.config[key].get():
            return
        other = 'stay_awake' if key == 'keep_active' else 'keep_active'
        if self.config[other].get():
            self.config[other].set(False)

    def _update_source_widgets(self):
        """Active/desactive les champs selon la source video et l'ecran virtuel"""
        camera = self.config['video_source'].get() == 'camera'
        try:
            self.camera_facing_combo.config(state='readonly' if camera else 'disabled')
            self.new_display_entry.config(
                state='normal' if (self.config['new_display'].get() and not camera) else 'disabled')
        except (AttributeError, tk.TclError):
            pass
        # Options indisponibles sur l'appareil selectionne (version d'Android) : grisees,
        # infobulle « Necessite Android X » (voir capabilities.feature_gates)
        caps = self.current_caps() if hasattr(self, 'current_caps') else None
        gates = capabilities.feature_gates(caps)
        for option, widgets in getattr(self, '_gated', {}).items():
            ok, reason = gates[option]
            if option == 'audio' and self.config['no_audio'].get():
                ok, reason = False, "« Sans audio » est coché (Affichage et qualité)"
            for widget, tip, active in widgets:
                try:
                    widget.config(state=active if ok else 'disabled')
                except tk.TclError:
                    pass
                tip.text = reason or ''
        try:
            self.new_display_entry.config(state='normal' if (
                self.config['new_display'].get() and self.config['video_source'].get() != 'camera'
                and gates['new_display'][0]) else 'disabled')
        except (AttributeError, tk.TclError):
            pass
        if hasattr(self, '_adv_gated'):
            self._update_advanced_widgets()
        if hasattr(self, 'keyboard_tip'):
            tip = "UHID recommandé : simule un clavier physique (accents, AZERTY)."
            if not gates['uhid'][0]:
                tip += f"\nUHID indisponible sur cet appareil ({gates['uhid'][1]}) : SDK utilisé."
            self.keyboard_tip.text = tip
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
