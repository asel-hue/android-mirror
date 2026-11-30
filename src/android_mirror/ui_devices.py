# -*- coding: utf-8 -*-
"""Appareils ADB : liste, Wi-Fi, fichiers, capture (mixin de ScrcpyGUI)."""

import ipaddress
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from . import adb, transfers
from .theme import set_dark_titlebar


class DevicesMixin:
    def adb_cmd(self, *args, serial=None):
        """Commande adb en liste d'arguments (chemin absolu, pas de shell).
        serial=None -> appareil selectionne ; serial=False -> aucun -s."""
        if serial is None:
            serial = self.get_selected_serial()
        return adb.adb_command(self.scrcpy_dir, *args, serial=serial)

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

    # Analyse de `adb devices -l` et libelle d'un appareil (voir adb.py)
    parse_adb_devices = staticmethod(adb.parse_adb_devices)
    format_device = staticmethod(adb.format_device)

    def _populate_devices(self, entries, previous=None):
        """Remplit la liste (thread Tk) en conservant la selection si possible."""
        self.device_entries = list(entries)
        self._device_signature = [(e['serial'], e['state']) for e in entries]
        self.devices_listbox.delete(0, tk.END)
        for entry in entries:
            self.devices_listbox.insert(tk.END, self._device_label(entry))
        ready = [i for i, e in enumerate(entries) if e['state'] == 'device']
        keep = [i for i in ready if entries[i]['serial'] == previous]
        if keep or ready:
            self.devices_listbox.selection_set((keep or ready)[0])
        elif entries:
            self.devices_listbox.selection_set(0)
        self._after_devices_changed()
        self._resolve_wifi_serials(entries)
        return ready

    def run_command(self, cmd, callback=None, binary=False, timeout=60, on_error=None):
        """Exécute une commande (liste d'arguments) en arrière-plan.
        on_error(message) remplace le message d'erreur du journal si la commande ne peut
        pas s'executer (introuvable, delai depasse)."""
        def to_tk(func):
            try:
                self.root.after(0, func)
            except (RuntimeError, tk.TclError):
                pass  # fenetre fermee pendant la commande (transfert, adb connect...)

        def worker():
            try:
                result = subprocess.run(cmd, capture_output=True, text=not binary,
                                       stdin=subprocess.DEVNULL,
                                       cwd=self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None,
                                       timeout=timeout,
                                       creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
            except Exception as e:
                err = str(e)
                if on_error:
                    to_tk(lambda: on_error(err))
                else:
                    to_tk(lambda: self.log(f"Erreur : {err}", 'error'))
                return
            if callback:
                to_tk(lambda: callback(result))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

    def refresh_devices(self, event=None):
        """Actualise la liste des appareils"""
        if self._adb_busy:
            # Pendant une installation/mise a jour, relancer adb verrouillerait adb.exe
            self.log("Actualisation impossible pendant l’installation de scrcpy", 'warning')
            return
        if self._otg_active():
            # scrcpy --otg a arrete adb et utilise l'USB : ne pas relancer le serveur adb
            self.log("Mode OTG en cours : détection ADB en pause jusqu’à sa fermeture", 'warning')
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
            self._maybe_reconnect(entries)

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
        if self._auto_refresh_running or self._adb_busy or self._otg_active():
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
        self._maybe_reconnect(entries)
        signature = [(e['serial'], e['state']) for e in entries]
        if signature == self._device_signature:
            return
        old = dict(self._device_signature or [])
        new = dict(signature)
        for e in entries:
            if e['serial'] not in old:
                self.log(f"Appareil connecté : {self._device_label(e)}", 'success')
            elif old[e['serial']] != e['state']:
                self.log(f"État modifié : {self._device_label(e)}", 'info')
        for serial in old:
            if serial not in new:
                self.log(f"Appareil déconnecté : {serial}", 'warning')
        self._populate_devices(entries, self.get_selected_serial())

    # --- Transferts (boutons et glisser-deposer : meme file d'attente sequentielle) ---

    def install_apk(self):
        """Installe un APK sur l'appareil selectionne (adb install -r)"""
        if not self._transfer_serial("installer un APK"):
            return
        path = filedialog.askopenfilename(title="Installer un APK",
                                          filetypes=[("Applications Android", "*.apk"), ("Tous", "*.*")])
        if path:
            self.enqueue_transfers([path])

    def push_files(self):
        """Envoie un ou plusieurs fichiers vers /sdcard/Download/"""
        if not self._transfer_serial("envoyer un fichier"):
            return
        paths = filedialog.askopenfilenames(title=f"Envoyer vers {transfers.REMOTE_DIR}")
        if paths:
            self.enqueue_transfers(list(paths))

    def setup_file_drop(self):
        """Glisser-deposer depuis l'Explorateur sur la fenetre (Win32, voir dragdrop.py)."""
        self.file_drop = None
        if sys.platform != 'win32':
            return
        from .dragdrop import FileDropHandler
        handler = FileDropHandler(self.root, self.on_files_dropped)
        self.file_drop = handler

        def try_install(attempt=0):
            try:
                if handler.install() or attempt >= 20:
                    return
            except Exception as e:
                self.log(f"Glisser-déposer indisponible : {e}", 'warning')
                return
            # cadre Win32 pas encore cree (fenetre pas encore affichee) : reessayer
            self.root.after(250, lambda: try_install(attempt + 1))

        try_install()

    def teardown_file_drop(self):
        handler = getattr(self, 'file_drop', None)
        if handler is not None:
            try:
                handler.uninstall()
            except Exception:
                pass

    def on_files_dropped(self, paths, point=None):
        """Fichiers deposes sur la fenetre (thread Tk)."""
        names = ", ".join(transfers.display_name(p) for p in paths[:3])
        more = f" (+{len(paths) - 3})" if len(paths) > 3 else ''
        self.log(f"Glisser-déposer : {names}{more}", 'info')
        self.enqueue_transfers(paths)

    def _transfer_serial(self, action):
        serial = self.get_selected_serial()
        if not serial:
            self.log(f"Aucun appareil prêt : impossible d’{action}. Branchez le téléphone "
                     "(débogage USB autorisé) ou connectez-le en Wi-Fi.", 'warning')
        elif self._adb_busy:
            self.log("Transfert impossible pendant l’installation de scrcpy", 'warning')
            return None
        return serial

    def enqueue_transfers(self, paths):
        """Ajoute des fichiers/dossiers a la file (appareil selectionne) et la demarre."""
        serial = self._transfer_serial("envoyer des fichiers")
        if not serial:
            return False
        queue = self._transfer_queue_obj()
        for name, reason in queue.add(paths, serial):
            self.log(f"{name} ignoré : {reason}", 'warning')
        if queue.busy:
            self._transfer_next()
        else:
            self._transfer_summary()
        return True

    def _transfer_queue_obj(self):
        if getattr(self, 'transfer_queue', None) is None:
            self.transfer_queue = transfers.TransferQueue()
        return self.transfer_queue

    def _transfer_next(self):
        queue = self.transfer_queue
        if self._adb_busy and queue.current is None and queue.pending:
            # Installation / mise a jour de scrcpy en cours (adb arrete, adb.exe remplace) :
            # reprendre la file ensuite plutot que de relancer adb maintenant
            self.root.after(1000, self._transfer_next)
            return
        item = queue.next()
        if item is None:
            if not queue.busy:
                self._transfer_summary()
            return
        kind, path, serial = item
        dest = '' if kind == 'apk' else f" vers {transfers.REMOTE_DIR}"
        self.log(queue.progress_text(dest), 'info')
        cmd = transfers.build_command(self.scrcpy_dir, serial, kind, path)

        def on_result(result):
            out = ((result.stdout or '') + (result.stderr or '')).strip()
            ok = transfers.result_ok(kind, result.returncode, out)
            done(ok, '' if ok else transfers.last_line(out, result.returncode))

        def on_error(err):
            done(False, err)

        def done(ok, reason):
            name = queue.finish_current(ok, reason)
            if ok and kind == 'apk':
                self.log(f"APK installé : {name}", 'success')
            elif ok:
                self.log(f"Envoyé : {transfers.REMOTE_DIR}{name}", 'success')
            else:
                verb = "l’installation" if kind == 'apk' else "l’envoi"
                self.log(f"Échec de {verb} de {name} : {reason}", 'warning')
            self._transfer_next()

        self.run_command(cmd, on_result, timeout=1800 if kind == 'dir' else 600, on_error=on_error)

    def _transfer_summary(self):
        summary = self._transfer_queue_obj().summary()
        if summary:
            level, text = summary
            self.log(text, level)

    def restart_adb(self):
        """Redémarre le serveur ADB"""
        self.log("Redémarrage du serveur ADB…")

        def on_kill(result):
            self.log("Serveur ADB arrêté")

            def on_start(result):
                self.log("Serveur ADB démarré", 'success')
                self.refresh_devices()
                if hasattr(self, '_tether_after_adb_restart'):
                    self._tether_after_adb_restart()  # adb reverse perdu : gnirehtet tunnel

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

        def after_connect_factory(host, profile_key=None):
            def after_connect(result):
                output = (result.stdout or '').strip() or (result.stderr or '').strip()
                if adb.connect_succeeded(output):
                    self.log(f"Connecté à {host}", 'success')
                    self._remember_ip(host.split(':')[0])
                    # IP:port memorise dans le profil (reconnexion automatique)
                    address = host if ':' in host else f"{host}:5555"
                    self._remember_wifi_connection(address, profile_key)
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
            usb_key = self.active_profile_key  # telephone branche en USB (mode classique)

            def after_tcpip(result):
                if result.returncode != 0:
                    self.log("adb tcpip a échoué (téléphone branché en USB ?) : tentative de connexion directe", 'warning')
                # adbd redemarre en mode TCP : lui laisser le temps avant de se connecter
                self.root.after(2000, lambda: self.run_command(
                    self.adb_cmd('connect', f"{ip}:5555", serial=False),
                    after_connect_factory(ip, usb_key)))

            self.run_command(self.adb_cmd('tcpip', '5555'), after_tcpip)

        def detect_ip():
            def on_result(result):
                ip = adb.parse_ip_route(result.stdout)
                if ip:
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

        ttk.Checkbutton(outer, text="Reconnexion Wi-Fi automatique (mémorise l’adresse IP:port "
                                    "dans le profil du téléphone)",
                        variable=self.auto_reconnect_var, style='Page.TCheckbutton').pack(
            anchor='w', pady=(0, px(12)))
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

    def take_screenshot(self):
        """Prend une capture d'écran"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        folder = self.config['screenshot_path'].get() or self.screenshots_dir
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            self.log(f"Dossier des captures inaccessible : {e}", 'error')
            return
        filename = os.path.join(folder, f"screenshot_{timestamp}.png")

        def on_result(result):
            data = result.stdout or b''
            if result.returncode == 0 and data.startswith(b'\x89PNG'):
                with open(filename, 'wb') as f:
                    f.write(data)
                # Lien « Ouvrir » (journal + barre d'etat) plutot qu'une ouverture imposee
                self.log(f"Capture enregistrée : {filename}", 'success', open_path=filename)
            else:
                err = (result.stderr or b'').decode('utf-8', 'replace').strip()
                self.log(f"Erreur lors de la capture {err}".strip(), 'error')

        self.run_command(self.adb_cmd('exec-out', 'screencap', '-p'), on_result, binary=True)
