# -*- coding: utf-8 -*-
"""Carte « Installation » de l'onglet Diagnostic (mixin de ScrcpyGUI).

La logique (chemins, raccourcis, script de désinstallation) est dans install.py."""

import tkinter as tk
from tkinter import ttk, messagebox

from . import install
from .theme import Tooltip

SHORTCUT_LABELS = (('desktop', "Raccourci sur le Bureau"),
                   ('start_menu', "Raccourci menu Démarrer"))


class InstallMixin:
    def create_install_card(self, parent):
        px = self.px
        body = self.create_card(parent, "Installation",
                                "Copie l’exe dans votre profil (hors OneDrive) et l’ajoute au menu "
                                "Démarrer. Facultatif : l’exe fonctionne aussi sans installation.")
        self.install_status_label = ttk.Label(body, text="", style='Card.Muted.TLabel',
                                              wraplength=px(640), justify='left')
        self.install_status_label.pack(anchor='w')

        row = ttk.Frame(body, style='CardBody.TFrame')
        row.pack(fill=tk.X, pady=(px(12), 0))
        self.install_btn = ttk.Button(row, text="Installer sur ce PC", style='Accent.TButton',
                                      command=self.install_clicked)
        self.install_btn.pack(side=tk.LEFT)
        Tooltip(self.install_btn, install.installed_exe())
        self.uninstall_btn = ttk.Button(row, text="Désinstaller", command=self.uninstall_clicked)
        self.uninstall_btn.pack(side=tk.LEFT, padx=(px(8), 0))

        shortcuts = ttk.Frame(body, style='CardBody.TFrame')
        shortcuts.pack(fill=tk.X, pady=(px(12), 0))
        self.shortcut_vars = {}
        self.shortcut_checks = {}
        for kind, label in SHORTCUT_LABELS:
            var = tk.BooleanVar(value=False)
            check = ttk.Checkbutton(shortcuts, text=label, variable=var,
                                    command=lambda k=kind: self.toggle_shortcut(k))
            check.pack(side=tk.LEFT, padx=(0, px(16)))
            self.shortcut_vars[kind] = var
            self.shortcut_checks[kind] = check

        self.purge_data_var = tk.BooleanVar(value=False)
        self.purge_data_check = ttk.Checkbutton(
            body, text="Désinstaller : supprimer aussi mes réglages (dossier des données)",
            variable=self.purge_data_var)
        self.purge_data_check.pack(anchor='w', pady=(px(8), 0))
        # Etat relu a chaque affichage (raccourci supprime a la main entre-temps...)
        body.card.bind('<Map>', lambda _e: self.refresh_install_card(), add='+')
        self.refresh_install_card()

    def refresh_install_card(self):
        """Reflète l'état réel (exe installé, raccourcis présents, mode sources)."""
        if not hasattr(self, 'install_btn'):
            return
        px = self.px
        frozen = install.can_install()
        installed = install.is_installed()
        running_installed = install.is_running_installed()

        if not frozen:
            status = ("Mode sources : l’installation et les raccourcis ne sont disponibles que "
                      "depuis l’exe « Android Mirror.exe ».")
        elif running_installed:
            status = f"Installé et lancé depuis {install.install_dir()}"
        elif installed:
            status = (f"Une copie est installée dans {install.install_dir()}. "
                      "Cette fenêtre a été lancée depuis un autre emplacement.")
        else:
            status = "Non installé : l’application est lancée depuis l’exe téléchargé."
        self.install_status_label.configure(text=status)

        # « Installer » : masqué si l'on tourne déjà depuis la copie installée ;
        # « Désinstaller » : seulement s'il y a une copie installée
        self.install_btn.pack_forget()
        self.uninstall_btn.pack_forget()
        if not running_installed:
            self.install_btn.configure(
                text="Mettre à jour la copie installée" if installed else "Installer sur ce PC",
                state='normal' if frozen else 'disabled')
            self.install_btn.pack(side=tk.LEFT)
        if installed:
            self.uninstall_btn.pack(side=tk.LEFT, padx=(0 if running_installed else px(8), 0))

        target = install.shortcut_target()
        for kind, var in self.shortcut_vars.items():
            var.set(install.has_shortcut(kind))
            self.shortcut_checks[kind].configure(
                state='normal' if (target or var.get()) else 'disabled')
        purgeable = installed and install.purgeable_data_dir() is not None
        if not purgeable:
            self.purge_data_var.set(False)
        self.purge_data_check.configure(state='normal' if purgeable else 'disabled')

    def toggle_shortcut(self, kind):
        enabled = self.shortcut_vars[kind].get()
        label = dict(SHORTCUT_LABELS)[kind]
        try:
            install.set_shortcut(kind, enabled)
            self.log(f"{label} {'créé' if enabled else 'supprimé'}", 'success')
        except OSError as e:
            messagebox.showerror("Raccourci", str(e), parent=self.root)
        self.refresh_install_card()

    def install_clicked(self):
        if not install.can_install():
            return
        try:
            target = install.install()
        except OSError as e:
            messagebox.showerror("Installation", str(e), parent=self.root)
            self.refresh_install_card()
            return
        self.log(f"Android Mirror installé : {target}", 'success')
        self.refresh_install_card()
        if messagebox.askyesno(
                "Installation terminée",
                f"Android Mirror est installé dans :\n{target}\n\n"
                "Il est disponible dans le menu Démarrer.\n\n"
                "Relancer depuis le nouvel emplacement et fermer cette fenêtre ?",
                parent=self.root):
            self.save_config(quiet=True)
            try:
                install.launch(target)
            except OSError as e:
                messagebox.showerror("Installation", f"Lancement impossible : {e}",
                                     parent=self.root)
                return
            self.on_closing()

    def uninstall_clicked(self):
        if not install.is_installed():
            return
        purge = bool(self.purge_data_var.get()) and install.purgeable_data_dir() is not None
        message = ("Supprimer les raccourcis et la copie installée ?\n"
                   f"{install.installed_exe()}\n\n"
                   "L’application va se fermer ; l’exe sera supprimé juste après.")
        if not purge:
            message += "\n\nVos réglages (dossier des données) sont conservés."
        if not messagebox.askyesno("Désinstaller Android Mirror", message, parent=self.root):
            return
        if purge and not messagebox.askyesno(
                "Supprimer mes réglages",
                "Supprimer aussi définitivement le dossier des données ?\n"
                f"{install.purgeable_data_dir()}\n\n"
                "Tout son contenu sera perdu : configuration, scrcpy téléchargé, journaux "
                "et enregistrements ou captures éventuellement rangés dans ce dossier.",
                icon='warning', parent=self.root):
            return
        try:
            install.schedule_uninstall(purge_data=purge)
        except OSError as e:
            messagebox.showerror("Désinstallation", str(e), parent=self.root)
            self.refresh_install_card()
            return
        self.on_closing()
