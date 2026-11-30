# -*- coding: utf-8 -*-
"""Lancement de scrcpy, options supportées et enregistrement (mixin de ScrcpyGUI).

Enregistrement : pendant un miroir intégré, scrcpy est relancé dans la même zone avec
--record (courte reconnexion), puis STOP l'arrête proprement (Ctrl+C : MP4 finalisé) et
relance le miroir sans --record. Sans miroir intégré : enregistrement sans fenêtre
(--no-window), indicateur REC dans la barre d'état.
"""

import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime

from . import capabilities, process
from . import scrcpy_cmd
from .paths import resource_path
from .theme import ICONS


class MirrorMixin:
    # --- Detection des options supportees par scrcpy.exe ---

    @staticmethod
    def parse_scrcpy_help(text):
        """Extrait les options longues (--xxx) de `scrcpy --help`."""
        return scrcpy_cmd.parse_scrcpy_help(text)

    def detect_scrcpy_options(self):
        """Lance `scrcpy --help` dans un thread et memorise les options supportees."""
        exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
        cwd = self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None

        def worker():
            options = None
            try:
                result = subprocess.run(
                    [exe, '--help'], capture_output=True, text=True, encoding='utf-8', errors='replace',
                    timeout=15, cwd=cwd, stdin=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                parsed = self.parse_scrcpy_help((result.stdout or '') + (result.stderr or ''))
                if len(parsed) > 20:  # sortie plausible
                    options = parsed
            except Exception:
                pass

            def apply():
                self.supported_options = options
                if options is None:
                    self.log("Options scrcpy non détectées : aucune vérification de compatibilité", 'warning')
                # Options absentes de cette version de scrcpy : grisees (infobulle)
                if hasattr(self, '_update_source_widgets'):
                    self._update_source_widgets()
            try:
                self.root.after(0, apply)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def is_option_supported(self, arg):
        """True si l'option (ex. '--new-display=1920x1080') est connue de scrcpy installe."""
        return scrcpy_cmd.is_option_supported(arg, self.supported_options)

    def build_scrcpy_command(self, extra_args=None, embedded=False, overrides=None):
        """Construit la commande scrcpy (liste d'arguments, jamais de split sur des chemins).
        N'ajoute une option que si la version installee la supporte (warning sinon).
        `overrides` : reglages remplaces pour ce lancement seulement (non enregistres)."""
        settings = {key: var.get() for key, var in self.config.items()}
        settings.update(overrides or {})
        cmd, messages = scrcpy_cmd.build_scrcpy_command(
            os.path.join(self.scrcpy_dir, "scrcpy.exe"), settings,
            serial=self.get_selected_serial(), extra_args=extra_args, embedded=embedded,
            supported_options=self.supported_options, version=self.current_version,
            caps=self.current_caps() if hasattr(self, 'current_caps') else None)
        for text, level in messages:
            self.log(text, level)
        return cmd

    def spawn_scrcpy(self, cmd, own_console=False):
        """Lance scrcpy et relaie sa sortie dans le journal.
        La sortie DOIT etre lue : un pipe plein bloque scrcpy (miroir gele).
        own_console=True : console propre mais cachee (au lieu de CREATE_NO_WINDOW), necessaire
        pour pouvoir lui envoyer Ctrl+C et l'arreter proprement (enregistrement finalise)."""
        proc = process.popen_scrcpy(cmd, self.scrcpy_dir, own_console=own_console,
                                    icon_png=resource_path('icon_512.png'))

        def reader():
            try:
                for line in proc.stdout:
                    line = line.rstrip()
                    if not line:
                        continue
                    level = process.classify_line(line)
                    self.root.after(0, lambda l=line, lv=level: self.log(f"scrcpy: {l}", lv))
            except Exception:
                pass
            code = proc.wait()
            if code not in (0, None) and code > 0 and not getattr(proc, 'am_stopped_by_user', False):
                self.root.after(0, lambda: self.log(f"scrcpy s’est arrêté (code {code})", 'warning'))

        threading.Thread(target=reader, daemon=True).start()
        return proc

    def launch_scrcpy(self, embedded=False, extra_args=None, overrides=None):
        """Lance scrcpy (`overrides` : réglages remplacés pour ce lancement seulement)"""
        if not self.get_selected_serial():
            # Sans appareil pret, scrcpy echoue avec "Could not find any ADB device"
            self.log("Aucun téléphone prêt : branchez-le (débogage USB autorisé) puis réessayez.", 'warning')
            self._detected_error = 'no devices'
            self._refresh_infobar()
            self.refresh_devices()
            return
        caps = self.current_caps() if hasattr(self, 'current_caps') else None
        reason = capabilities.unsupported_reason(caps)
        if reason:
            self.log(reason, 'error')
            return
        embedded = embedded and hasattr(self, 'embed_frame')
        if embedded and self.is_recording() and getattr(self, '_record_embedded', False):
            self.log("Un enregistrement est en cours dans le miroir : arrêtez-le d’abord", 'warning')
            return
        cmd = self.build_scrcpy_command(extra_args, embedded=embedded, overrides=overrides)
        # Lampe de la caméra allumée au démarrage (--camera-torch) : état des boutons
        self._torch_lit = '--camera-torch' in cmd

        if embedded:
            # Mode integre: lancer scrcpy puis capturer sa fenetre
            self.launch_scrcpy_embedded(cmd)
        else:
            # Mode normal: fenetre separee, sans console
            self.log(f"Lancement : {subprocess.list2cmdline(cmd)}", 'info')
            try:
                # Memorise pour les commandes rapides (raccourcis envoyes a sa fenetre)
                self.separate_process = self.spawn_scrcpy(cmd)
                self.log("scrcpy lancé", 'success')
            except Exception as e:
                self.log(f"Erreur : {e}", 'error')

    def launch_presentation(self):
        """Lance en mode présentation (sans modifier les reglages enregistres)"""
        self.launch_scrcpy(extra_args=['--fullscreen', '--turn-screen-off', '--stay-awake'])

    def is_recording(self):
        proc = self.record_process
        return proc is not None and proc.poll() is None

    def _embedded_mirror_running(self):
        proc = getattr(self, 'scrcpy_process', None)
        return proc is not None and proc.poll() is None

    def start_recording(self, format='mp4'):
        """Demarre l'enregistrement (un seul a la fois, arret via STOP). Miroir integre actif :
        relance du miroir avec --record dans la meme zone ; sinon scrcpy sans fenetre."""
        if self.is_recording():
            self.log("Un enregistrement est déjà en cours (arrêtez-le d’abord)", 'warning')
            return
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        record_dir = self.config['record_path'].get() or self.recordings_dir
        try:
            os.makedirs(record_dir, exist_ok=True)
        except OSError as e:
            self.log(f"Dossier d’enregistrement inaccessible : {e}", 'error')
            return
        filename = os.path.join(record_dir, f"scrcpy_{timestamp}.{format}")

        # Argument separe : le chemin peut contenir des espaces (ex. "Mes Documents")
        extra = [f"--record={filename}"]
        embedded = self._embedded_mirror_running() and hasattr(self, 'embed_frame')
        if embedded:
            cmd = self.build_scrcpy_command(extra, embedded=True)
            self.log("Enregistrement : relance du miroir avec enregistrement "
                     "(courte reconnexion)…", 'info')
        else:
            extra.append("--no-window")
            cmd = self.build_scrcpy_command(extra)
            if "--no-window" not in cmd:
                self.log("Enregistrement sans fenêtre indisponible : la fenêtre sera affichée",
                         'warning')
        self.log(f"Enregistrement : {filename}", 'info')
        try:
            if embedded:
                # own_console : Ctrl+C possible pour finaliser le fichier a l'arret
                self.record_process = self.launch_scrcpy_embedded(cmd, own_console=True)
                if self.record_process is None:
                    return
            else:
                self.record_process = self.spawn_scrcpy(cmd, own_console=True)
        except Exception as e:
            self.log(f"Erreur : {e}", 'error')
            return
        self._record_embedded = embedded
        self._record_relaunch = False
        self.record_file = filename
        self.record_start_time = time.time()
        self._record_stopping = False
        self._set_recording_ui(True)
        self._update_record_timer()

    def _set_recording_ui(self, recording):
        if not hasattr(self, 'record_stop_btn'):
            return
        self.record_stop_btn.config(state='normal' if recording else 'disabled')
        self.record_mp4_btn.config(state='disabled' if recording else 'normal')
        if recording:
            self.record_stop_btn.pack(side=tk.LEFT, padx=(self.px(8), 0), after=self.record_mp4_btn)
        else:
            self.record_stop_btn.pack_forget()
        if hasattr(self, 'toolbar_rec_btn'):
            self.toolbar_rec_btn.config(text=ICONS['stop'] if recording else ICONS['rec'],
                                        style='Danger.Icon.TButton' if recording else 'Page.Icon.TButton')
            self.toolbar_rec_tip.text = "Arrêter l’enregistrement" if recording else "Enregistrer l’écran"
        if not recording:
            self.record_indicator.config(text="")
        self._sync_ui()

    def _update_record_timer(self):
        """Indicateur '● REC 00:12' rafraichi chaque seconde ; detecte la fin du process."""
        proc = self.record_process
        if proc is None:
            return
        if proc.poll() is not None:
            self._record_finished(proc.returncode)
            return
        elapsed = int(time.time() - (self.record_start_time or time.time()))
        h, rem = divmod(elapsed, 3600)
        m, s = divmod(rem, 60)
        stamp = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
        label = "● Arrêt…" if self._record_stopping else f"● REC {stamp}"
        self.record_indicator.config(text=label)
        self.root.after(1000, self._update_record_timer)

    def _record_finished(self, code):
        filename = self.record_file
        forced = getattr(self, '_record_forced', False)
        relaunch = getattr(self, '_record_relaunch', False) and getattr(self, '_record_embedded', False)
        self._record_embedded = False
        self._record_relaunch = False
        self.record_process = None
        self.record_start_time = None
        self._record_stopping = False
        self._record_forced = False
        self._set_recording_ui(False)
        if not (filename and os.path.exists(filename) and os.path.getsize(filename) > 0):
            self.log(f"Enregistrement terminé sans fichier (code {code})", 'warning')
        elif forced:
            self.log(f"scrcpy a dû être arrêté de force : le fichier peut être illisible ({filename})", 'warning')
        else:
            self.log(f"Enregistrement terminé : {filename}", 'success', open_path=filename)
        if relaunch:
            self.log("Reconnexion du miroir (sans enregistrement)…", 'info')
            self.scrcpy_process = None
            self.scrcpy_hwnd = None
            self.launch_scrcpy(embedded=True)

    def stop_recording(self, relaunch=True):
        """Arret propre de l'enregistrement (finalise le MP4), dans un thread.
        Enregistrement dans le miroir integre : relance ensuite le miroir sans --record
        (relaunch=False : bouton Arreter du miroir, rien n'est relance)."""
        proc = self.record_process
        if not self.is_recording() or self._record_stopping:
            return
        self._record_relaunch = relaunch
        self._record_stopping = True
        self.record_stop_btn.config(state='disabled')
        self.log("Arrêt de l’enregistrement (finalisation du fichier)…", 'info')
        threading.Thread(target=self._graceful_stop, args=(proc,), daemon=True).start()
        # _update_record_timer detecte la fin du process et met l'interface a jour

    def _graceful_stop(self, proc, timeout=10):
        """Arrete scrcpy proprement pour que le fichier soit finalise.
        Sous Windows, terminate() = TerminateProcess (arret brutal : MP4 illisible),
        on demande donc d'abord la fermeture comme Ctrl+C / fermeture de fenetre,
        puis terminate() + wait, puis kill en dernier recours. Sans acces Tk."""
        if proc is None or proc.poll() is not None:
            return
        if sys.platform == 'win32':
            if not self._send_ctrl_c(proc.pid):
                self._post_close(proc.pid)
            try:
                proc.wait(timeout=timeout)
                return
            except subprocess.TimeoutExpired:
                self._post_close(proc.pid)  # 2e chance : WM_CLOSE sur la fenetre
                try:
                    proc.wait(timeout=3)
                    return
                except subprocess.TimeoutExpired:
                    pass
        if proc is getattr(self, 'record_process', None):
            self._record_forced = True  # arret brutal : MP4 probablement non finalise
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _send_ctrl_c(self, pid):
        """Envoie Ctrl+C a la console (cachee) du process scrcpy -> scrcpy finalise et quitte."""
        return process.send_ctrl_c(pid)

    def _post_close(self, pid):
        """Envoie WM_CLOSE aux fenetres du process (fermeture normale de la fenetre scrcpy)."""
        process.post_close(pid)
