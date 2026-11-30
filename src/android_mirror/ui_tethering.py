# -*- coding: utf-8 -*-
"""Partage de la connexion internet du PC vers le téléphone par USB (mixin de ScrcpyGUI) :
carte repliable de l'onglet Configuration, indicateur « Internet partagé » de la barre
d'état, cycle de vie de `gnirehtet run <serial>`.

Logique (release, commandes, analyse de la sortie) : reverse_tethering.py.

- gnirehtet est téléchargé à la demande dans <données>\\gnirehtet (bouton « Installer le
  partage de connexion ») ; il utilise l'adb de l'application (variable ADB) et l'APK
  téléchargé (GNIREHTET_APK).
- `gnirehtet run` tourne dans une console cachée (process.popen_scrcpy(own_console=True))
  pour être arrêté par Ctrl+C : gnirehtet retire alors lui-même le VPN du téléphone ; si
  l'arrêt n'est pas propre (ou si gnirehtet se ferme seul), `gnirehtet stop <serial>`
  est exécuté tant que le téléphone est branché.
- Arrêt automatique : fermeture de l'application, téléphone débranché, installation ou
  mise à jour de scrcpy (adb.exe remplacé), mode OTG (adb arrêté). Après « Redémarrer
  ADB », `gnirehtet tunnel <serial>` rétablit le tunnel.
"""

import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from . import process
from . import reverse_tethering as rt
from .theme import ICONS, Tooltip

CARD_TITLE = "Partage de connexion internet (USB)"
STATE_LABELS = {'idle': "Inactif", 'installing': "Installation…", 'starting': "Démarrage…",
                'waiting': "En attente du téléphone…", 'active': "Actif",
                'stopping': "Arrêt…"}
TOGGLE_GUARD = 0.8  # s : clic sur « Désactiver » ignoré juste après « Activer » (double clic)


class TetheringMixin:
    # --- État ---

    def _init_tethering(self):
        self.tether_dir = rt.install_dir(self.data_dir)
        self.tether_process = None
        self.tether_serial = None
        self.tether_name = ''
        self._tether_state = 'idle'       # idle | installing | starting | waiting | active | stopping
        self._tether_client = False       # « Client #n connected » reçu
        self._tether_user_stop = False
        self._tether_hint_job = None
        self._tether_lock = threading.Lock()

    def tether_running(self):
        proc = getattr(self, 'tether_process', None)
        return proc is not None and proc.poll() is None

    def tether_installed(self):
        return rt.is_installed(self.tether_dir)

    def _tether_adb(self):
        return os.path.join(self.scrcpy_dir, 'adb.exe')

    def _tether_env(self):
        return rt.build_env(self._tether_adb(), rt.apk_path(self.tether_dir))

    def _tether_entry(self):
        return self._selected_ready_entry() if hasattr(self, '_selected_ready_entry') else None

    def _tether_block_reason(self):
        """Raison pour laquelle le partage ne peut pas démarrer (None si possible)."""
        if self._tether_state == 'installing':
            return "Installation de gnirehtet en cours"
        if getattr(self, '_adb_busy', False):
            return "Installation ou mise à jour de scrcpy en cours (ADB arrêté)"
        if self._otg_active():
            return "Mode OTG en cours (ADB en pause)"
        entry = self._tether_entry()
        caps = self.current_caps() if entry else None
        ok, reason = rt.can_tether(entry, caps)
        if not ok:
            return reason
        if not os.path.isfile(self._tether_adb()):
            return "adb.exe introuvable : installez scrcpy (onglet Diagnostic)"
        return None

    # --- Carte (onglet Configuration) ---

    def create_tethering_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, CARD_TITLE, "le téléphone utilise internet du PC par le câble")
        body.card.pack_configure(pady=(0, px(12)))
        self.tether_card = body
        self.tether_badge = ttk.Label(body.header, text="", style='Card.Success.TLabel')
        self._muted(body, "Le téléphone navigue avec la connexion du PC (Ethernet, Wi-Fi du PC, "
                          "VPN d’entreprise…) par le câble USB, sans Wi-Fi ni données mobiles. "
                          "Outil : gnirehtet (VPN local sur le téléphone, relais sur le PC).",
                    pady=(0, px(10)))

        row = ttk.Frame(body, style='CardBody.TFrame')
        row.pack(fill=tk.X)
        self.tether_btn = ttk.Button(row, text="Activer", style='Accent.TButton',
                                     command=self.tether_toggle)
        self.tether_btn.pack(side=tk.LEFT)
        self.tether_btn_tip = Tooltip(self.tether_btn, "")
        self.tether_icon = ttk.Label(row, text=ICONS['globe'], style='Card.Icon.TLabel')
        self.tether_icon.pack(side=tk.LEFT, padx=(px(14), px(6)))
        self.tether_state_label = ttk.Label(row, text="", style='Card.TLabel')
        self.tether_state_label.pack(side=tk.LEFT)
        self.tether_progress = ttk.Progressbar(body, mode='determinate', maximum=100)
        self.tether_reason = ttk.Label(body, text="", style='Card.Muted.TLabel',
                                       wraplength=px(620), justify='left')
        self.tether_reason.pack(anchor='w', pady=(px(6), 0))

        ttk.Label(body, text="Bon à savoir", style='Card.Strong.TLabel').pack(
            anchor='w', pady=(px(12), px(2)))
        for text in (
                "Premier lancement : l’application gnirehtet est installée sur le téléphone et "
                "Android demande d’autoriser une connexion VPN : touchez OK.",
                "Pendant le partage, une icône de clé est affichée dans la barre d’état du "
                "téléphone.",
                "USB uniquement (pas avec un téléphone connecté en Wi-Fi). Le partage s’arrête "
                "si le câble est débranché ou si l’application est fermée.",
                "Le relais écoute sur le PC (port 31416, accès local seulement). Si le pare-feu "
                "Windows demande une autorisation pour gnirehtet, acceptez-la.",
                "IPv4 uniquement (TCP et UDP)."):
            ttk.Label(body, text=f"•  {text}", style='Card.Muted.TLabel', wraplength=px(620),
                      justify='left').pack(anchor='w', pady=(0, px(2)))

        ttk.Label(body, text="Options", style='Card.Strong.TLabel').pack(
            anchor='w', pady=(px(12), px(4)))
        grid = self._form_grid(body)
        dns = ttk.Entry(grid, textvariable=self.config['tether_dns'], width=34)
        self._form_row(grid, 0, "Serveurs DNS", dns)
        Tooltip(dns, "Serveurs DNS utilisés par le téléphone (-d), séparés par des virgules, "
                     "ex. 1.1.1.1,9.9.9.9.\nVide : 8.8.8.8 (Google).")
        routes = ttk.Entry(grid, textvariable=self.config['tether_routes'], width=34)
        self._form_row(grid, 1, "Routes", routes, last=True)
        Tooltip(routes, "Ne faire passer par le PC que ces réseaux (-r), ex. 192.168.0.0/16 "
                        "pour le réseau de l’entreprise.\nVide : tout le trafic (0.0.0.0/0).")
        self._muted(body, "Appliquées au prochain démarrage du partage. Laissez vide en cas de "
                          "doute.", pady=(px(6), 0))

        foot = ttk.Frame(body, style='CardBody.TFrame')
        foot.pack(fill=tk.X, pady=(px(12), 0))
        self.tether_about = ttk.Label(foot, text="", style='Card.Muted.TLabel')
        self.tether_about.pack(side=tk.LEFT)
        self.tether_folder_btn = ttk.Button(foot, text="Ouvrir le dossier", style='Ghost.TButton',
                                            command=self._open_tether_dir)
        self.tether_folder_btn.pack(side=tk.RIGHT)
        self._sync_tethering_ui()
        return body

    def _open_tether_dir(self):
        if os.path.isdir(self.tether_dir):
            self.open_path(self.tether_dir)

    def show_tethering_card(self):
        """Indicateur de la barre d'état : onglet Configuration, carte ouverte."""
        self.notebook.select(self.tab_main)
        card = getattr(self, 'tether_card', None)
        if card is not None and not card.is_open():
            card.toggle()

    def create_tether_indicator(self):
        """« Internet partagé » dans la barre d'état (pendant le partage)."""
        self.tether_indicator = ttk.Label(self.status_bar, text="Internet partagé",
                                          style='Status.Success.TLabel', cursor='hand2')
        self.tether_indicator.bind('<Button-1>', lambda e: self.show_tethering_card())
        Tooltip(self.tether_indicator, "Connexion internet du PC partagée avec le téléphone "
                                       "(USB). Cliquer pour la carte de réglage.")

    def _sync_tethering_ui(self):
        """Bouton, état, badge et indicateur (appelé par _sync_ui et après chaque changement)."""
        if not hasattr(self, 'tether_btn'):
            return
        state = self._tether_state
        if state in ('starting', 'waiting', 'active') and not self.tether_running():
            state = 'idle'
        installed = self.tether_installed()
        reason = None
        if state == 'installing':
            text, style, enabled = "Installation…", 'Accent.TButton', False
        elif state == 'stopping':
            text, style, enabled = "Arrêt…", 'Danger.TButton', False
        elif state in ('starting', 'waiting', 'active'):
            text, style, enabled = "Désactiver", 'Danger.TButton', True
        elif not installed:
            text, style, enabled = "Installer le partage de connexion", 'Accent.TButton', True
            reason = ("Téléchargement unique de gnirehtet (moins de 1 Mo) depuis GitHub, "
                      "vérifié par SHA-256.")
            block = self._tether_block_reason() if state == 'idle' else None
            if block and ('scrcpy' in block or 'gnirehtet' in block):
                enabled, reason = False, block
        else:
            text, style = "Activer", 'Accent.TButton'
            reason = self._tether_block_reason()
            enabled = reason is None
        btn = self.tether_btn
        if btn.cget('text') != text:
            btn.configure(text=text)
        if str(btn.cget('style')) != style:
            btn.configure(style=style)
        btn.configure(state='normal' if enabled else 'disabled')
        self.tether_btn_tip.text = reason if (reason and not enabled) else (
            "Partager la connexion internet du PC avec le téléphone sélectionné"
            if text == "Activer" else "")

        label = STATE_LABELS.get(state, state)
        if state in ('starting', 'waiting', 'active') and self.tether_name:
            label += f" · {self.tether_name}"
        if self.tether_state_label.cget('text') != label:
            self.tether_state_label.configure(text=label)
        self.tether_icon.configure(
            foreground=self.colors['success'] if state == 'active' else '')
        self.tether_reason.configure(text=reason or "")
        if reason and not self.tether_reason.winfo_manager():
            self.tether_reason.pack(anchor='w', pady=(self.px(6), 0), after=btn.master)
        elif not reason and self.tether_reason.winfo_manager():
            self.tether_reason.pack_forget()

        badge = {'active': ("Actif", 'Card.Success.TLabel'),
                 'starting': ("Démarrage…", 'Card.Muted.TLabel'),
                 'waiting': ("En attente", 'Card.Warning.TLabel')}.get(state)
        if badge:
            self.tether_badge.configure(text=badge[0], style=badge[1])
            if not self.tether_badge.winfo_manager():
                self.tether_badge.pack(side=tk.RIGHT)
        elif self.tether_badge.winfo_manager():
            self.tether_badge.pack_forget()

        version = rt.installed_version(self.tether_dir) if installed else None
        about = (f"gnirehtet {version} · Genymobile, licence Apache 2.0" if version else
                 "gnirehtet · Genymobile, licence Apache 2.0")
        if self.tether_about.cget('text') != about:
            self.tether_about.configure(text=about)
        if installed and not self.tether_folder_btn.winfo_manager():
            self.tether_folder_btn.pack(side=tk.RIGHT)
        elif not installed and self.tether_folder_btn.winfo_manager():
            self.tether_folder_btn.pack_forget()

        ind = getattr(self, 'tether_indicator', None)
        if ind is not None:
            show = state in ('active', 'waiting', 'starting')
            text = "Internet partagé" if state == 'active' else "Partage : démarrage…"
            if ind.cget('text') != text:
                ind.configure(text=text, style='Status.Success.TLabel' if state == 'active'
                              else 'Status.Muted.TLabel')
            if show and not ind.winfo_manager():
                ind.pack(side=tk.RIGHT, padx=(self.px(12), 0), after=self.log_toggle_btn)
            elif not show and ind.winfo_manager():
                ind.pack_forget()

    # --- Actions ---

    def tether_toggle(self):
        if self.tether_running():
            # Double clic sur « Activer » : le 2e clic tombait sur « Désactiver » et arrêtait
            # aussitôt le partage qui venait de démarrer
            if time.monotonic() - getattr(self, '_tether_started_at', 0) < TOGGLE_GUARD:
                return
            self.stop_tethering()
        elif not self.tether_installed():
            self.install_tethering()
        else:
            self.start_tethering()

    def install_tethering(self):
        """Télécharge gnirehtet (thread) avec la progression dans la carte."""
        if self._tether_state == 'installing':
            return
        if getattr(self, '_adb_busy', False):
            self.log("Partage de connexion : installation de scrcpy en cours, réessayez "
                     "ensuite", 'warning')
            return
        self._tether_state = 'installing'
        bar = self.tether_progress if hasattr(self, 'tether_progress') else None
        if bar is not None:
            bar['value'] = 0
            bar.pack(fill=tk.X, pady=(self.px(10), 0), after=self.tether_btn.master)
        self._sync_tethering_ui()
        self.log("Installation du partage de connexion (gnirehtet)…")

        def progress(msg):
            try:
                self.root.after(0, lambda m=msg: self._tether_install_progress(m))
            except (RuntimeError, tk.TclError):
                pass

        def worker():
            try:
                version = rt.download_and_install(self.tether_dir, progress,
                                                  http_get=self._http_get)
                result = (True, version)
            except Exception as e:
                result = (False, str(e) or e.__class__.__name__)
            try:
                self.root.after(0, lambda: self._tether_install_done(*result))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _tether_install_progress(self, message):
        import re
        state = getattr(self, 'tether_state_label', None)
        if state is not None:
            state.configure(text=message)
        m = re.search(r'(\d+)\s*%', message or '')
        if m and hasattr(self, 'tether_progress'):
            self.tether_progress['value'] = min(100, int(m.group(1)))

    def _tether_install_done(self, ok, detail):
        self._tether_state = 'idle'
        if hasattr(self, 'tether_progress'):
            self.tether_progress.pack_forget()
        if ok:
            self.log(f"Partage de connexion installé (gnirehtet {detail}). Cliquez sur "
                     "« Activer ».", 'success')
        else:
            self.log(f"Installation du partage de connexion impossible : {detail}", 'error')
        self._sync_tethering_ui()

    def _tether_options(self):
        """(dns, routes) validés ; lève ValueError avec un message affichable."""
        dns = rt.normalize_dns(self.config['tether_dns'].get())
        routes = rt.normalize_routes(self.config['tether_routes'].get())
        return dns, routes

    def _tether_command(self, serial, dns, routes):
        return rt.run_command(rt.exe_path(self.tether_dir), serial, dns, routes)

    def start_tethering(self):
        """Lance `gnirehtet run <serial>` pour l'appareil sélectionné."""
        if self.tether_running():
            return
        if not self.tether_installed():
            self.log("Partage de connexion : installez d’abord gnirehtet", 'warning')
            return
        reason = self._tether_block_reason()
        if reason:
            self.log(f"Partage de connexion impossible : {reason}", 'warning')
            return
        try:
            dns, routes = self._tether_options()
        except ValueError as e:
            self.log(f"Partage de connexion : {e}", 'error')
            return
        entry = self._tether_entry()
        serial = entry['serial']
        cmd = self._tether_command(serial, dns, routes)
        try:
            proc = process.popen_scrcpy(cmd, self.tether_dir, own_console=True,
                                        env=self._tether_env(), errors='surrogateescape')
        except Exception as e:
            self.log(f"Partage de connexion : lancement de gnirehtet impossible : {e}", 'error')
            return
        self.tether_process = proc
        self._tether_started_at = time.monotonic()
        self.tether_serial = serial
        self.tether_name = self._device_name(entry)
        self._tether_state = 'starting'
        self._tether_client = False
        self._tether_user_stop = False
        self.log(f"Partage de connexion : démarrage pour {self.tether_name} "
                 f"({subprocess.list2cmdline(cmd[1:])})")
        threading.Thread(target=self._tether_reader, args=(proc,), daemon=True).start()
        self._tether_schedule_hint()
        self._sync_tethering_ui()

    def _tether_reader(self, proc):
        """Lit la sortie de gnirehtet (thread) ; la fin du processus est signalée à Tk."""
        try:
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    self._tether_to_tk(lambda l=line: self._tether_on_line(proc, l))
        except Exception:
            pass
        code = proc.wait()
        self._tether_to_tk(lambda: self._tether_finished(proc, code))

    def _tether_to_tk(self, func):
        try:
            self.root.after(0, func)
        except (RuntimeError, tk.TclError):
            pass

    def _tether_on_line(self, proc, line):
        level, text, event = rt.parse_line(line)
        self.log(f"gnirehtet: {text}", level)
        if proc is not self.tether_process:
            return
        if event == 'client_connected':
            self._tether_client = True
            if self._tether_state != 'stopping':
                self._tether_state = 'active'
                self.log(f"Internet du PC partagé avec {self.tether_name}", 'success')
        elif event == 'client_disconnected':
            self._tether_client = False
            if self._tether_state == 'active':
                self._tether_state = 'waiting'
        self._sync_tethering_ui()

    def _tether_schedule_hint(self):
        if self._tether_hint_job:
            try:
                self.root.after_cancel(self._tether_hint_job)
            except Exception:
                pass
        self._tether_hint_job = self.root.after(rt.CLIENT_TIMEOUT * 1000, self._tether_hint)

    def _tether_hint(self):
        """Aucun client après CLIENT_TIMEOUT : autorisation VPN probablement refusée."""
        self._tether_hint_job = None
        if self.tether_running() and not self._tether_client and \
                self._tether_state in ('starting', 'waiting'):
            self._tether_state = 'waiting'
            self.log(rt.VPN_HINT, 'warning')
            self._sync_tethering_ui()

    def _tether_finished(self, proc, code):
        if proc is not self.tether_process:
            return
        user = self._tether_user_stop
        serial, name = self.tether_serial, self.tether_name
        self.tether_process = None
        self._tether_state = 'idle'
        self._tether_client = False
        if self._tether_hint_job:
            try:
                self.root.after_cancel(self._tether_hint_job)
            except Exception:
                pass
            self._tether_hint_job = None
        message = rt.describe_exit(code, user)
        if message:
            self.log(message, 'warning')
            # Fermeture inattendue : retirer le VPN (sinon le téléphone n'a plus internet)
            if serial and self._tether_device_present(serial) and self.tether_installed():
                threading.Thread(target=rt.run_stop,
                                 args=(rt.exe_path(self.tether_dir), serial, self._tether_env()),
                                 kwargs={'cwd': self.tether_dir}, daemon=True).start()
        elif user:
            self.log(f"Partage de connexion arrêté ({name or serial})", 'info')
        self._sync_tethering_ui()

    def _tether_device_present(self, serial):
        return any(e['serial'] == serial and e['state'] == 'device'
                   for e in getattr(self, 'device_entries', []))

    def stop_tethering(self, reason=None, wait=False):
        """Arrête le partage (Ctrl+C, puis `gnirehtet stop` si l'arrêt n'est pas propre et
        que le téléphone est encore branché). wait=True : bloquant (fermeture, OTG)."""
        proc = self.tether_process
        if proc is None or proc.poll() is not None:
            return
        if reason:
            self.log(f"Partage de connexion : {reason}", 'warning')
        self._tether_user_stop = True
        self._tether_state = 'stopping'
        self._sync_tethering_ui()
        serial = self.tether_serial
        present = self._tether_device_present(serial)
        env = self._tether_env()
        exe = rt.exe_path(self.tether_dir)

        def work():
            with self._tether_lock:
                clean = rt.stop_process(proc, self._tether_send_ctrl_c)
                if not clean and present:
                    rt.run_stop(exe, serial, env, cwd=self.tether_dir)

        if wait:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()

    def _tether_send_ctrl_c(self, pid):
        return process.send_ctrl_c(pid)

    def stop_tethering_blocking(self, reason=None):
        """Depuis un thread (installation de scrcpy) : arrêt bloquant sans toucher à Tk."""
        proc = self.tether_process
        if proc is None or proc.poll() is not None:
            return
        self._tether_user_stop = True
        self._tether_state = 'stopping'
        if reason:
            self._tether_to_tk(lambda: self.log(f"Partage de connexion : {reason}", 'warning'))
        with self._tether_lock:
            clean = rt.stop_process(proc, self._tether_send_ctrl_c)
            if not clean and self.tether_serial:
                rt.run_stop(rt.exe_path(self.tether_dir), self.tether_serial,
                            self._tether_env(), cwd=self.tether_dir)

    # --- Événements de l'application ---

    def _tether_check_devices(self):
        """Liste des appareils modifiée : arrêt si le téléphone partagé a disparu."""
        if not self.tether_running() or self._tether_state == 'stopping':
            return
        if not self._tether_device_present(self.tether_serial):
            self.stop_tethering(reason=f"{self.tether_name or self.tether_serial} débranché, "
                                       "partage arrêté")

    def _tether_after_adb_restart(self):
        """Après « Redémarrer ADB » : `adb reverse` est perdu, `gnirehtet tunnel` le rétablit."""
        if not self.tether_running() or not self.tether_serial:
            return
        cmd = rt.tunnel_command(rt.exe_path(self.tether_dir), self.tether_serial)

        def worker():
            try:
                code = subprocess.run(
                    cmd, env=self._tether_env(), cwd=self.tether_dir, capture_output=True,
                    stdin=subprocess.DEVNULL, timeout=rt.STOP_COMMAND_TIMEOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
                ).returncode
            except Exception:
                code = None
            msg = ("Partage de connexion : tunnel rétabli après le redémarrage d’ADB"
                   if code == 0 else "Partage de connexion : tunnel non rétabli, "
                                     "désactivez puis réactivez le partage")
            self._tether_to_tk(lambda: self.log(msg, 'info' if code == 0 else 'warning'))

        threading.Thread(target=worker, daemon=True).start()
