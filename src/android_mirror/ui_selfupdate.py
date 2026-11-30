# -*- coding: utf-8 -*-
"""Mise à jour de l'application elle-même (mixin de ScrcpyGUI) : vérification silencieuse
au démarrage (bandeau), section de la carte Installation (onglet Diagnostic) et
installation (téléchargement vérifié, script de remplacement, fermeture).

La logique (release GitHub, intégrité, script .cmd, délai de 24 h) est dans selfupdate.py."""

import os
import shutil
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from . import __version__, paths, selfupdate
from . import config as cfgfile


class AppUpdateMixin:
    # --- Section de la carte Installation ---

    def create_app_update_card(self, parent):
        """Carte « Mise à jour d'Android Mirror » (onglet Diagnostic, avant Installation) :
        version, bouton « Rechercher une mise à jour de l'application », option de
        vérification automatique."""
        px = self.px
        body = self.create_card(parent, "Mise à jour d’Android Mirror",
                                "Nouvelles versions publiées sur GitHub (exe vérifié par "
                                "SHA-256, remplacé puis relancé automatiquement).")
        self._app_update_busy = False
        row = ttk.Frame(body, style='CardBody.TFrame')
        row.pack(fill=tk.X)
        ttk.Label(row, text="Version de l’application", style='Card.TLabel').pack(side=tk.LEFT)
        self.app_update_version_label = ttk.Label(row, text=__version__,
                                                  style='Card.Strong.TLabel')
        self.app_update_version_label.pack(side=tk.LEFT, padx=(px(12), 0))

        buttons = ttk.Frame(body, style='CardBody.TFrame')
        buttons.pack(fill=tk.X, pady=(px(8), 0))
        self.app_update_check_btn = ttk.Button(
            buttons, text="Rechercher une mise à jour de l’application",
            command=self.check_app_update_clicked)
        self.app_update_check_btn.pack(side=tk.LEFT)
        self.app_update_install_btn = ttk.Button(buttons, text="Mettre à jour",
                                                 style='Accent.TButton',
                                                 command=self.install_app_update)
        self.app_update_page_btn = ttk.Button(buttons, text="Page de la release",
                                              style='Link.TButton',
                                              command=self.open_app_release_page)
        self.app_update_status = ttk.Label(body, text="", style='Card.Muted.TLabel',
                                           wraplength=px(640), justify='left')
        self.app_update_status.pack(anchor='w', pady=(px(6), 0))
        ttk.Checkbutton(body, text="Rechercher automatiquement les mises à jour de "
                                   "l’application (au plus une fois par jour)",
                        variable=self.config['auto_check_app_update']).pack(
            anchor='w', pady=(px(6), 0))
        self._render_app_update_section()

    def _set_app_update_status(self, text):
        label = getattr(self, 'app_update_status', None)
        if label is not None:
            label.configure(text=text)

    def _render_app_update_section(self):
        """Boutons « Mettre à jour » / « Page de la release » selon la dernière release."""
        if not hasattr(self, 'app_update_install_btn'):
            return
        px = self.px
        info = self.app_update_info
        self.app_update_install_btn.pack_forget()
        self.app_update_page_btn.pack_forget()
        busy = getattr(self, '_app_update_busy', False)
        self.app_update_check_btn.configure(state='disabled' if busy else 'normal')
        if not info or not info.get('newer'):
            return
        if paths.is_frozen() and info.get('integrity'):
            self.app_update_install_btn.configure(state='disabled' if busy else 'normal')
            self.app_update_install_btn.pack(side=tk.LEFT, padx=(px(8), 0))
        self.app_update_page_btn.pack(side=tk.LEFT, padx=(px(12), 0))

    def _describe_app_release(self, info):
        if not info.get('newer'):
            return f"Android Mirror est à jour (version {__version__}, dernière publiée : {info['version']})."
        text = f"Android Mirror {info['version']} est disponible (version actuelle : {__version__})."
        if not info.get('asset_url'):
            return text + " Aucun exe dans cette release : voir la page de la release."
        if not info.get('integrity'):
            return text + (" Aucune somme de contrôle SHA-256 n’est publiée : installation "
                           "automatique désactivée, téléchargez-la depuis la page de la release.")
        if not paths.is_frozen():
            return text + " Mise à jour automatique disponible uniquement depuis l’exe."
        return text

    # --- Vérification ---

    def _fetch_app_release(self):
        """Dernière release (appelé depuis un thread)."""
        return selfupdate.check_latest(__version__, http_get=self._http_get)

    def check_app_update_silent(self, now=None):
        """Au démarrage : exe uniquement, option activée, au plus une fois par 24 h. Les
        erreurs (hors ligne...) sont ignorées."""
        last = cfgfile.read_app_update_check(self.config_file)
        if not selfupdate.auto_check_due(self.config['auto_check_app_update'].get(), last, now):
            return False

        def worker():
            try:
                info = self._fetch_app_release()
            except Exception:
                return
            self.root.after(0, lambda: self._on_app_update_checked(info, silent=True))

        threading.Thread(target=worker, daemon=True).start()
        return True

    def check_app_update_clicked(self):
        if getattr(self, '_app_update_busy', False):
            return
        self._app_update_busy = True
        self._render_app_update_section()
        self._set_app_update_status("Vérification en cours…")

        def worker():
            try:
                info = self._fetch_app_release()
            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self._on_app_update_error(
                    f"Impossible de vérifier les mises à jour : {err}"))
                return
            self.root.after(0, lambda: self._on_app_update_checked(info, silent=False))

        threading.Thread(target=worker, daemon=True).start()

    def _on_app_update_checked(self, info, silent):
        self._app_update_busy = False
        cfgfile.write_app_update_check(self.config_file, time.time())
        self.app_update_info = info
        if not silent:
            self._app_update_dismissed = False   # recherche manuelle : réafficher le bandeau
        if info.get('newer'):
            self.log(f"Android Mirror {info['version']} est disponible.", 'info')
        self._set_app_update_status(self._describe_app_release(info))
        self._render_app_update_section()
        self._refresh_infobar()

    def _on_app_update_error(self, message):
        self._app_update_busy = False
        self._set_app_update_status(message)
        self._render_app_update_section()

    # --- Bandeau ---

    def app_update_from_banner(self):
        if hasattr(self, 'tab_diagnostic'):
            self.notebook.select(self.tab_diagnostic)
        self.install_app_update()

    def dismiss_app_update(self):
        self._app_update_dismissed = True
        self._refresh_infobar()

    def open_app_release_page(self):
        info = self.app_update_info or {}
        url = info.get('html_url') or selfupdate.RELEASES_URL
        if not url.lower().startswith('https://'):
            url = selfupdate.RELEASES_URL
        webbrowser.open(url)

    # --- Installation ---

    def install_app_update(self):
        info = self.app_update_info
        if not info or not info.get('newer') or getattr(self, '_app_update_busy', False):
            return
        version = info['version']
        if not paths.is_frozen():
            if messagebox.askyesno("Mise à jour d’Android Mirror",
                                   f"Android Mirror {version} est disponible.\n\nLa mise à jour "
                                   "automatique n’est possible que depuis l’exe. Ouvrir la page "
                                   "de la release ?", parent=self.root):
                self.open_app_release_page()
            return
        if not info.get('asset_url') or not info.get('integrity'):
            if messagebox.askyesno("Mise à jour d’Android Mirror",
                                   f"Android Mirror {version} est disponible, mais aucune somme "
                                   "de contrôle SHA-256 n’est publiée pour son exe : "
                                   "l’installation automatique est refusée.\n\n"
                                   "Ouvrir la page de la release pour le télécharger ?",
                                   icon='warning', parent=self.root):
                self.open_app_release_page()
            return
        if self.is_recording():
            messagebox.showwarning("Enregistrement en cours",
                                   "Arrêtez l’enregistrement avant de mettre à jour Android "
                                   "Mirror (l’application doit redémarrer).", parent=self.root)
            return
        if getattr(self, '_adb_busy', False):
            messagebox.showwarning("Installation de scrcpy en cours",
                                   "Attendez la fin de l’installation (ou de la mise à jour) de "
                                   "scrcpy avant de mettre à jour Android Mirror (l’application "
                                   "doit redémarrer).", parent=self.root)
            return
        target = selfupdate.target_exe()
        try:
            selfupdate.check_target_writable(target)
        except selfupdate.NotWritableError as e:
            messagebox.showerror("Mise à jour d’Android Mirror", str(e), parent=self.root)
            return
        if not messagebox.askyesno(
                "Mise à jour d’Android Mirror",
                f"Télécharger et installer Android Mirror {version} ?\n\n"
                f"Exe remplacé : {target}\n\n"
                "Le miroir en cours sera arrêté, puis l’application se fermera et redémarrera "
                "automatiquement.", parent=self.root):
            return

        self._app_update_busy = True
        self._render_app_update_section()
        self._set_app_update_status("Préparation de la mise à jour…")

        def progress(msg):
            self.root.after(0, lambda m=msg: self._set_app_update_status(m))

        def worker():
            temp_dir = selfupdate.make_temp_dir()
            try:
                new_exe = selfupdate.download_and_verify(dict(info), temp_dir, progress,
                                                         http_get=self._http_get)
            except Exception as e:
                shutil.rmtree(temp_dir, ignore_errors=True)
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self._app_update_failed(err))
                return
            self.root.after(0, lambda: self._app_update_ready(new_exe, temp_dir, target, version))

        threading.Thread(target=worker, daemon=True).start()

    def _app_update_failed(self, error):
        self._app_update_busy = False
        self._set_app_update_status(f"Échec de la mise à jour : {error}")
        self._render_app_update_section()
        self.log(f"Échec de la mise à jour d’Android Mirror : {error}", 'error')
        messagebox.showerror("Mise à jour d’Android Mirror", error, parent=self.root)

    def _app_update_ready(self, new_exe, temp_dir, target, version):
        """Téléchargement vérifié : arrêt du miroir, lancement du script, fermeture."""
        if self.is_recording():   # démarré pendant le téléchargement
            shutil.rmtree(temp_dir, ignore_errors=True)
            self._app_update_failed("Un enregistrement est en cours : arrêtez-le puis "
                                    "relancez la mise à jour.")
            return
        if getattr(self, '_adb_busy', False):  # installation de scrcpy lancée entre-temps :
            shutil.rmtree(temp_dir, ignore_errors=True)  # la fermeture la couperait
            self._app_update_failed("L’installation de scrcpy est en cours : attendez sa fin "
                                    "puis relancez la mise à jour.")
            return
        self._set_app_update_status("Redémarrage d’Android Mirror…")
        self.stop_embedded_scrcpy(quiet=True)
        try:
            selfupdate.schedule_update(new_exe, temp_dir, target=target,
                                       log=os.path.join(self.logs_dir, 'mise_a_jour.log'))
        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            self._app_update_failed(str(e) or e.__class__.__name__)
            return
        self.log(f"Mise à jour vers Android Mirror {version} : redémarrage…", 'success')
        self.on_closing()
