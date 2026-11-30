# -*- coding: utf-8 -*-
"""Profils par téléphone et reconnexion Wi-Fi automatique (mixin de ScrcpyGUI).

Logique pure : profiles.py. Ici : chargement du profil de l'appareil sélectionné dans
les contrôles de Configuration (sans boucle de sauvegarde automatique), Renommer /
Oublier, lecture de ro.serialno des appareils Wi-Fi, `adb connect` automatique."""

import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from . import adb, capabilities, profiles
from .theme import Tooltip


class ProfilesMixin:
    PROFILE_SETTINGS = profiles.PROFILE_SETTINGS

    def _init_profiles(self):
        """État des profils (avant load_config)."""
        self.profile_store = profiles.ProfileStore()
        self.reconnect_scheduler = profiles.ReconnectScheduler()
        self.default_profile = {}          # réglages par appareil du profil par défaut
        self.active_profile_key = None     # None = profil par défaut
        self._applying_profile = False     # vrai pendant le chargement d'un profil
        self._serialno_pending = set()     # serials Wi-Fi dont ro.serialno est en cours
        self._wifi_connected_by_user = set()  # 'IP:port' connectés depuis le dialogue Wi-Fi
        self._caps_probed = set()          # serials dont les caractéristiques ont été lues
        self.auto_reconnect_var = tk.BooleanVar(value=False)
        self.auto_reconnect_var.trace_add('write', lambda *a: self._on_auto_reconnect_changed())

    # --- Nom affiché ---

    def _device_name(self, entry):
        """Nom personnalisé du profil, sinon modèle, sinon serial."""
        store = getattr(self, 'profile_store', None)
        if store is None:
            return (entry['model'] or entry['serial']) if entry else ''
        return store.display_name(entry)

    def _device_label(self, entry):
        """Libellé de la liste ('Pixel pro · 2C06… (USB)')."""
        profile = self.profile_store.get(self.profile_store.key_for(entry))
        if profile is not None and profile.name:
            entry = dict(entry, model=profile.name)
        return self.format_device(entry)

    # --- Profil actif ---

    def _selected_ready_entry(self):
        serial = self.get_selected_serial()
        return next((e for e in self.device_entries if e['serial'] == serial), None)

    def _profile_target(self):
        """Dict des réglages par appareil en cours d'édition (profil actif ou défaut)."""
        profile = self.profile_store.get(self.active_profile_key)
        return profile.settings if profile is not None else self.default_profile

    def _on_setting_changed(self, key):
        """Trace d'un réglage : mise à jour du profil actif puis sauvegarde différée.
        Rien pendant le chargement d'un profil (pas de boucle de sauvegarde)."""
        if self._applying_profile:
            return
        if key in self.PROFILE_SETTINGS:
            try:
                self._profile_target()[key] = self.config[key].get()
            except tk.TclError:
                pass
        self._schedule_autosave()

    def _set_vars_quietly(self, values):
        self._applying_profile = True
        try:
            for key, value in values.items():
                if key in self.config:
                    self.config[key].set(value)
        finally:
            self._applying_profile = False

    def _apply_active_profile(self):
        """Charge dans les contrôles le profil de l'appareil sélectionné (créé à partir du
        profil par défaut s'il est nouveau). Appelé à chaque changement de sélection."""
        entry = self._selected_ready_entry()
        key = self.profile_store.key_for(entry) if entry else None
        created = False
        if key and self.profile_store.get(key) is None:
            # Nouvel appareil (et migration : le premier appareil vu hérite des réglages
            # globaux actuels)
            self.profile_store.create(key, model=entry.get('model', ''),
                                      defaults=self.default_profile)
            created = True
        if key != self.active_profile_key:
            self.active_profile_key = key
            profile = self.profile_store.get(key)
            values = dict(self.default_profile)
            if profile is not None:
                values.update(profile.settings)
            self._set_vars_quietly(values)
            self._applying_profile = True
            try:
                self.auto_reconnect_var.set(bool(profile and profile.auto_reconnect))
            finally:
                self._applying_profile = False
        if created:
            self._schedule_autosave()
        self._sync_profile_widgets()
        if entry is not None:
            self._probe_device_caps(entry)
        self._on_caps_changed()

    # --- Caractéristiques de l'appareil (version d'Android, TV, caméra) ---

    def current_caps(self):
        """DeviceCaps de l'appareil sélectionné (mémorisées dans son profil), ou None."""
        profile = self.profile_store.get(self.active_profile_key)
        return profile.caps if profile is not None else None

    def _probe_device_caps(self, entry):
        """Lit en tâche de fond (une fois par session et par appareil, lecture seule)
        getprop + pm list features, puis mémorise le résultat dans le profil."""
        serial = entry['serial']
        if serial in self._caps_probed:
            return
        self._caps_probed.add(serial)

        def done(output):
            caps = capabilities.parse_probe(output) if output else None
            if caps is None:
                return
            key = self.profile_store.key_for(entry)
            profile = self.profile_store.get(key)
            if profile is None:
                return
            changed = profile.caps != caps
            profile.caps = caps
            if changed:
                self._schedule_autosave()
                reason = capabilities.unsupported_reason(caps)
                if reason:
                    self.log(reason, 'error')
                elif caps.tv:
                    self.log(f"{profile.display_name()} : Android TV "
                             f"({capabilities.android_label(caps.sdk)})", 'info')
            if key == self.active_profile_key:
                self._on_caps_changed()

        self.run_command(self.adb_cmd(*capabilities.PROBE_ARGS, serial=serial),
                         lambda r: done(r.stdout if r.returncode == 0 else None),
                         timeout=15, on_error=lambda _err: None)

    def _on_caps_changed(self):
        """Panneau de commandes (TV / téléphone) et options grisées selon l'appareil."""
        for name in ('_rebuild_quick_panel', '_update_source_widgets', '_on_device_lists_changed'):
            func = getattr(self, name, None)
            if func is not None:
                try:
                    func()
                except tk.TclError:
                    pass

    def _sync_profile_widgets(self):
        if not hasattr(self, 'profile_label'):
            return
        profile = self.profile_store.get(self.active_profile_key)
        if profile is not None:
            text = f"Réglages de : {profile.display_name()}"
            state = 'normal'
        else:
            text = "Réglages de : profil par défaut (aucun téléphone prêt)"
            state = 'disabled'
        try:
            if self.profile_label.cget('text') != text:
                self.profile_label.configure(text=text)
            for btn in (self.rename_btn, self.forget_btn):
                btn.configure(state=state)
        except tk.TclError:
            pass

    def _relabel_devices(self):
        """Réécrit les libellés de la liste (après renommage / résolution Wi-Fi)."""
        try:
            sel = self.devices_listbox.curselection()
            for i, entry in enumerate(self.device_entries):
                if i >= self.devices_listbox.size():
                    break
                label = self._device_label(entry)
                if self.devices_listbox.get(i) != label:
                    self.devices_listbox.delete(i)
                    self.devices_listbox.insert(i, label)
            for i in sel:
                self.devices_listbox.selection_set(i)
        except tk.TclError:
            pass
        self._after_devices_changed()

    # --- Carte Appareils : Renommer / Oublier / reconnexion ---

    def create_profile_row(self, parent):
        px = self.px
        row = ttk.Frame(parent, style='CardBody.TFrame')
        row.pack(fill=tk.X, pady=(px(12), 0))
        self.profile_label = ttk.Label(row, text="", style='Card.Strong.TLabel')
        self.profile_label.pack(side=tk.LEFT)
        self.forget_btn = ttk.Button(row, text="Oublier ce téléphone", style='Ghost.TButton',
                                     command=self.forget_profile)
        self.forget_btn.pack(side=tk.RIGHT)
        self.rename_btn = ttk.Button(row, text="Renommer…", command=self.rename_profile)
        self.rename_btn.pack(side=tk.RIGHT, padx=(0, px(8)))
        Tooltip(self.rename_btn, "Nom affiché dans la liste, la barre d’état et l’onglet Écran")
        check = ttk.Checkbutton(parent, text="Reconnexion Wi-Fi automatique (ce téléphone, "
                                             "dernière adresse Wi-Fi connue)",
                                variable=self.auto_reconnect_var)
        check.pack(anchor='w', pady=(px(8), 0))
        Tooltip(check, "Toutes les 30 s au plus si le téléphone est absent (jamais d’adb tcpip "
                       "automatique : le mode Wi-Fi doit avoir été activé une fois).")
        self._sync_profile_widgets()

    def rename_profile(self):
        profile = self.profile_store.get(self.active_profile_key)
        if profile is None:
            self.log("Aucun téléphone prêt à renommer.", 'warning')
            return
        name = simpledialog.askstring("Renommer le téléphone", "Nom affiché :",
                                      initialvalue=profile.display_name(), parent=self.root)
        if name is None:
            return
        name = ' '.join(name.split())[:40]
        profile.name = name or profile.model
        self.log(f"Téléphone renommé : {profile.display_name()}", 'success')
        self._schedule_autosave()
        self._relabel_devices()

    def forget_profile(self):
        key = self.active_profile_key
        profile = self.profile_store.get(key)
        if profile is None:
            return
        if not messagebox.askyesno(
                "Oublier ce téléphone",
                f"Supprimer le profil « {profile.display_name()} » ?\n\n"
                "Son nom, ses réglages et sa dernière adresse Wi-Fi seront effacés ; "
                "le téléphone reprendra les réglages par défaut.", parent=self.root):
            return
        self.profile_store.delete(key)
        self.reconnect_scheduler.forget(key)
        self.active_profile_key = None
        self.log(f"Profil « {profile.display_name()} » supprimé", 'success')
        self._apply_active_profile()  # recrée un profil vierge (réglages par défaut)
        self._schedule_autosave()
        self._relabel_devices()

    def _on_auto_reconnect_changed(self):
        if self._applying_profile:
            return
        profile = self.profile_store.get(self.active_profile_key)
        if profile is None:
            return  # préférence appliquée à la prochaine connexion Wi-Fi réussie
        profile.auto_reconnect = bool(self.auto_reconnect_var.get())
        if profile.auto_reconnect:
            self.reconnect_scheduler.forget(profile.key)
            if not profile.last_wifi:
                self.log(f"{profile.display_name()} : reconnexion automatique activée dès la "
                         "prochaine connexion Wi-Fi", 'info')
        self._schedule_autosave()

    # --- Correspondance Wi-Fi <-> profil (ro.serialno) ---

    def _resolve_wifi_serials(self, entries):
        """Lit ro.serialno (lecture seule) des appareils Wi-Fi pas encore résolus."""
        for entry in entries:
            serial = entry['serial']
            if not self.profile_store.needs_serialno(entry) or serial in self._serialno_pending:
                continue
            self._serialno_pending.add(serial)

            def done(output, entry=entry):
                self._serialno_resolved(entry, profiles.parse_serialno(output))

            self.run_command(self.adb_cmd('shell', 'getprop', 'ro.serialno', serial=serial),
                             lambda r, done=done: done(r.stdout if r.returncode == 0 else None),
                             timeout=10, on_error=lambda _err, done=done: done(None))

    def _serialno_resolved(self, entry, serialno):
        serial = entry['serial']
        self._serialno_pending.discard(serial)
        key = serialno or profiles.model_key(entry.get('model'))
        self.profile_store.remember_serialno(serial, key)
        if key:
            profile = self.profile_store.get_or_create(key, entry.get('model', ''),
                                                       self.default_profile)
            if not profile.model and entry.get('model'):
                profile.model = entry['model']
            if profiles.is_ip_port(serial):
                profile.last_wifi = serial
                profile.add_alias(serial)
                if serial in self._wifi_connected_by_user:
                    self._wifi_connected_by_user.discard(serial)
                    profile.auto_reconnect = bool(self.auto_reconnect_var.get())
            self._schedule_autosave()
        self._relabel_devices()

    def _remember_wifi_connection(self, address, key=None):
        """Connexion Wi-Fi réussie depuis le dialogue : 'IP:port' mémorisé dans le profil
        (`key` connu en mode classique : appareil USB sélectionné), sinon à la résolution
        de ro.serialno du nouvel appareil Wi-Fi."""
        if not profiles.is_ip_port(address):
            return
        profile = self.profile_store.get(key) if key else None
        if profile is None:
            self._wifi_connected_by_user.add(address)
            return
        profile.last_wifi = address
        profile.add_alias(address)
        profile.auto_reconnect = bool(self.auto_reconnect_var.get())
        self.reconnect_scheduler.forget(profile.key)
        self._schedule_autosave()

    # --- Reconnexion automatique ---

    def _maybe_reconnect(self, entries):
        """`adb connect IP:port` en tâche de fond pour les profils absents (jamais tcpip)."""
        if self._adb_busy:
            return []
        now = time.time()
        targets = profiles.reconnect_targets(self.profile_store, entries,
                                             self.reconnect_scheduler, now)
        for key, address in targets:
            self.reconnect_scheduler.started(key, now)

            def finish(ok, key=key, address=address):
                failures = self.reconnect_scheduler.finished(key, ok, time.time())
                profile = self.profile_store.get(key)
                name = profile.display_name() if profile else address
                if ok:
                    self.log(f"Reconnecté en Wi-Fi : {name} ({address})", 'success')
                    self.refresh_devices()
                elif failures == 1:
                    # Une seule ligne par série d'échecs (pas de spam du journal)
                    self.log(f"{name} injoignable en Wi-Fi ({address}) : nouvelles tentatives "
                             "automatiques espacées", 'info')

            self.run_command(
                self.adb_cmd('connect', address, serial=False),
                lambda r, finish=finish: finish(
                    r.returncode == 0 and adb.connect_succeeded((r.stdout or '') + (r.stderr or ''))),
                timeout=profiles.RECONNECT_TIMEOUT, on_error=lambda _err, finish=finish: finish(False))
        return targets
