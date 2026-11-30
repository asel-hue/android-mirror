# -*- coding: utf-8 -*-
"""Interface d'installation et de mise à jour de scrcpy (mixin de ScrcpyGUI)."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox

from . import updater
from .updater import CURRENT_VERSION, GITHUB_RELEASES_URL


class UpdatesMixin:
    def download_scrcpy(self, callback=None):
        """Telecharge et installe scrcpy dans AndroidMirror_data/scrcpy/"""
        def progress(msg):
            self.root.after(0, lambda m=msg: self.update_download_status(m))

        self._adb_busy = True  # pas d'auto-actualisation pendant l'installation

        def download_thread():
            temp_dir = tempfile.mkdtemp(prefix='androidmirror_install_')
            try:
                progress("Recherche de la dernière version…")
                info = self.get_latest_version()
                if not info.get('download_url'):
                    raise Exception("URL de téléchargement introuvable")
                version = info['version']
                progress(f"Téléchargement de scrcpy {version}…")

                extracted_dir = self._download_release(info, temp_dir, progress)

                progress("Installation…")
                self._stop_scrcpy_processes(self.scrcpy_install_dir)
                self._install_files(extracted_dir, self.scrcpy_install_dir,
                                    os.path.join(temp_dir, 'backup'), progress)

                self.scrcpy_dir = self.scrcpy_install_dir
                self.root.after(0, lambda: self.download_complete(version, callback))

            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.download_error(err, callback))
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
        
        threading.Thread(target=download_thread, daemon=True).start()
    
    def update_download_status(self, message):
        """Met a jour le status de telechargement dans le diagnostic"""
        self._show_progress(message)
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"{message}\n", 'info')
            self.diag_text.see(tk.END)
            self.diag_text.configure(state='disabled')
        self.root.update()
    
    def download_complete(self, version, callback=None):
        """Telechargement termine"""
        self._adb_busy = False
        self.current_version = version
        if hasattr(self, 'version_label'):
            self.version_label.config(text=f"scrcpy {version}")
        if hasattr(self, 'current_version_label'):
            self.current_version_label.config(text=f"{version}")
        if hasattr(self, 'scrcpy_path_label'):
            self.scrcpy_path_label.config(text=self._short_path(self.scrcpy_dir))
        
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"\n[OK] scrcpy {version} installé avec succès.\n", 'ok')
            self.diag_text.insert(tk.END, f"Emplacement : {self.scrcpy_dir}\n", 'info')
            self.diag_text.configure(state='disabled')
        
        self._hide_progress()
        self.log(f"scrcpy {version} installé.", 'success')
        self.refresh_devices()
        self.detect_scrcpy_options()
        
        if callback:
            callback(True)
    
    def download_error(self, error, callback=None):
        """Erreur de telechargement"""
        self._adb_busy = False
        if hasattr(self, 'diag_text'):
            self.diag_text.configure(state='normal')
            self.diag_text.insert(tk.END, f"\n[X] Erreur : {error}\n", 'error')
            self.diag_text.configure(state='disabled')
        
        self._hide_progress()
        self.log(f"Erreur d’installation : {error}", 'error')
        
        if callback:
            callback(False)
        
    def detect_current_version(self):
        """Détecte la version actuelle de scrcpy"""
        try:
            scrcpy_exe = os.path.join(self.scrcpy_dir, 'scrcpy.exe')
            result = subprocess.run(
                [scrcpy_exe, '--version'],
                capture_output=True, text=True, timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            # Parse "scrcpy 3.3.1 ..."
            match = re.search(r'scrcpy (\d+\.\d+\.?\d*)', result.stdout)
            if match:
                return match.group(1)
        except:
            pass
        return CURRENT_VERSION

    # === FONCTIONS DE MISE À JOUR ===
    
    def check_update_silent(self):
        """Vérifie les mises à jour silencieusement au démarrage"""
        try:
            latest = self.get_latest_version()
            if latest and self.compare_versions(latest['version'], self.current_version) > 0:
                # Mise à jour disponible - afficher l'indicateur
                self.root.after(0, lambda: self.update_indicator.pack(side=tk.LEFT))
        except:
            pass
    
    def check_update(self):
        """Vérifie si une mise à jour est disponible"""
        # Le resultat s'affiche dans l'onglet Diagnostic : y aller (sinon le bouton
        # du bandeau semble ne rien faire quand on est sur un autre onglet)
        if hasattr(self, 'tab_diagnostic'):
            self.notebook.select(self.tab_diagnostic)
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Vérification en cours…\n", 'info')
        self.update_result_text.configure(state='disabled')

        def check_thread():
            try:
                latest = self.get_latest_version()
                self.root.after(0, lambda: self.display_update_result(latest))
            except Exception as e:
                err = str(e) or e.__class__.__name__  # `e` n'existe plus quand la lambda s'execute
                self.root.after(0, lambda: self.display_update_error(err))
        
        threading.Thread(target=check_thread, daemon=True).start()
    
    def get_latest_version(self):
        """Récupère la dernière version depuis GitHub"""
        return updater.get_latest_version(http_get=self._http_get)
    
    def compare_versions(self, v1, v2):
        """Compare deux versions. Retourne >0 si v1 > v2, <0 si v1 < v2, 0 si égales"""
        return updater.compare_versions(v1, v2)
    
    def display_update_result(self, latest):
        """Affiche le résultat de la vérification"""
        self.latest_version_info = latest
        
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        
        comparison = self.compare_versions(latest['version'], self.current_version)
        
        if comparison > 0:
            self.update_result_text.insert(tk.END, "Mise à jour disponible\n\n", 'title')
            self.update_result_text.insert(tk.END, f"Version actuelle :  {self.current_version}\n", 'info')
            self.update_result_text.insert(tk.END, f"Nouvelle version :  {latest['version']}\n\n", 'version')
            self.update_result_text.insert(tk.END, f"{latest['name']}\n\n", 'info')
            
            if latest['body']:
                self.update_result_text.insert(tk.END, "Notes de version :\n", 'info')
                self.update_result_text.insert(tk.END, f"{latest['body'][:300]}...\n", 'info')
            
            # Afficher le bouton de mise à jour
            self.do_update_btn.pack(side=tk.LEFT, pady=(self.px(12), 0))
            self.update_indicator.pack(side=tk.LEFT)
            
        elif comparison == 0:
            self.update_result_text.insert(tk.END, "scrcpy est à jour\n\n", 'title')
            self.update_result_text.insert(tk.END, f"Version installée : {self.current_version}\n", 'version')
            self.update_result_text.insert(tk.END, f"Dernière version :  {latest['version']}\n", 'info')
            self.do_update_btn.pack_forget()
            self.update_indicator.pack_forget()
            
        else:
            self.update_result_text.insert(tk.END, "Version de développement\n\n", 'warning')
            self.update_result_text.insert(tk.END, f"Version installée : {self.current_version}\n", 'version')
            self.update_result_text.insert(tk.END, f"Version stable :    {latest['version']}\n", 'info')
            self.update_result_text.insert(tk.END, "\nVous utilisez une version plus récente que la version stable.\n", 'info')
            self.do_update_btn.pack_forget()
        
        self.update_result_text.configure(state='disabled')
    
    def display_update_error(self, error):
        """Affiche une erreur de vérification"""
        self.update_result_text.configure(state='normal')
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Échec de la vérification\n\n", 'error')
        self.update_result_text.insert(tk.END, f"Impossible de vérifier les mises à jour :\n{error}\n\n", 'info')
        self.update_result_text.insert(tk.END, "Vérifiez votre connexion Internet ou consultez :\n", 'info')
        self.update_result_text.insert(tk.END, GITHUB_RELEASES_URL, 'version')
        self.update_result_text.configure(state='disabled')
    
    # --- Helpers de telechargement (utilises par l'installation ET la mise a jour) ---

    def _http_get(self, url, timeout=30):
        return updater.http_get(url, timeout=timeout)

    def _download_release(self, info, temp_dir, progress):
        """Telecharge le zip, verifie le SHA-256 et l'extrait.
        Retourne le dossier qui contient scrcpy.exe. `progress(msg)` est appele depuis le thread."""
        return updater.download_release(info, temp_dir, progress, http_get=self._http_get)

    def _stop_scrcpy_processes(self, folder):
        """Arrete scrcpy/adb lances depuis `folder` (sinon Windows verrouille les fichiers).
        N'affecte pas les autres installations de scrcpy/adb du systeme. Appele depuis un thread.
        Le partage de connexion (gnirehtet, qui utilise cet adb) est arrete d'abord."""
        if hasattr(self, 'stop_tethering_blocking'):
            self.stop_tethering_blocking("arrêté pour la mise à jour de scrcpy (ADB remplacé)")
        if hasattr(self, 'scrcpy_process') and self.scrcpy_process:
            try:
                self.scrcpy_process.terminate()
            except Exception:
                pass
            self.scrcpy_process = None
            self.scrcpy_hwnd = None
        updater.stop_scrcpy_processes(folder)

    def _install_files(self, src_dir, dest_dir, backup_dir, progress):
        """Copie tous les fichiers de src_dir vers dest_dir avec sauvegarde et rollback."""
        updater.install_files(src_dir, dest_dir, backup_dir, progress)

    def _read_version(self, folder):
        """Lit la version de scrcpy.exe dans `folder` (sans toucher a Tk)."""
        return updater.read_version(folder)

    def download_and_install_update(self):
        """Télécharge, vérifie et installe la mise à jour de scrcpy"""
        if not getattr(self, 'latest_version_info', None) or not self.latest_version_info.get('download_url'):
            messagebox.showerror("Erreur", "Aucune mise à jour disponible ou URL de téléchargement manquante.")
            return

        if self.is_recording():
            messagebox.showwarning("Enregistrement en cours",
                                   "Arrêtez l’enregistrement avant de mettre à jour scrcpy "
                                   "(sinon le fichier vidéo serait perdu).")
            return

        info = dict(self.latest_version_info)
        version = info['version']
        dest_dir = self.scrcpy_dir

        if not messagebox.askyesno("Confirmation",
            f"Voulez-vous télécharger et installer scrcpy {version} ?\n\n"
            "Le miroir en cours sera arrêté et ADB redémarré pendant l’installation."):
            return

        self._adb_busy = True  # pas d'auto-actualisation pendant la mise a jour
        self.do_update_btn.config(state='disabled', text="Mise à jour en cours…")
        self._show_progress("")
        self.update_result_text.configure(state='normal', height=8)
        self.update_result_text.delete('1.0', tk.END)
        self.update_result_text.insert(tk.END, "Mise à jour en cours…\n\n", 'title')
        self.update_result_text.configure(state='disabled')

        def progress(msg):
            self.root.after(0, lambda m=msg: self.update_progress(m))

        def update_thread():
            temp_dir = tempfile.mkdtemp(prefix='androidmirror_update_')
            try:
                extracted_dir = self._download_release(info, temp_dir, progress)
                progress("Arrêt de scrcpy et d’ADB…")
                self._stop_scrcpy_processes(dest_dir)
                progress("Installation des fichiers…")
                self._install_files(extracted_dir, dest_dir, os.path.join(temp_dir, 'backup'), progress)
                new_version = self._read_version(dest_dir) or version
                self.root.after(0, lambda: self.update_complete(new_version))
            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.update_error(err))
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)

        threading.Thread(target=update_thread, daemon=True).start()

    def _show_progress(self, message):
        """Barre de progression de la carte Mise a jour (pourcentage lu dans le message)."""
        bar = getattr(self, 'update_progressbar', None)
        if bar is None:
            return
        if not bar.winfo_manager():
            bar['value'] = 0
            bar.pack(fill=tk.X, pady=(self.px(12), 0), before=self.update_result_text)
        m = re.search(r'(\d+)\s*%', message or '')
        if m:
            bar['value'] = min(100, int(m.group(1)))

    def _hide_progress(self):
        bar = getattr(self, 'update_progressbar', None)
        if bar is not None:
            bar.pack_forget()

    def update_progress(self, message):
        """Met à jour la progression"""
        self._show_progress(message)
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"{message}\n", 'info')
        self.update_result_text.see(tk.END)
        self.update_result_text.configure(state='disabled')

    def update_error(self, error):
        """Affiche une erreur de mise à jour"""
        self._adb_busy = False
        self.do_update_btn.config(state='normal', text="Télécharger et installer")
        self._hide_progress()
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"\nErreur : {error}\n", 'error')
        self.update_result_text.configure(state='disabled')
        self.log(f"Échec de la mise à jour : {error}", 'error')
        messagebox.showerror("Erreur", f"Erreur lors de la mise à jour :\n{error}")
        self.refresh_devices()  # relance le serveur ADB arrete pendant la tentative

    def update_complete(self, new_version):
        """Mise à jour terminée"""
        self._adb_busy = False
        self.do_update_btn.config(state='normal', text="Télécharger et installer")
        self._hide_progress()
        self.update_result_text.configure(state='normal')
        self.update_result_text.insert(tk.END, f"\nMise à jour terminée : scrcpy {new_version}\n", 'title')
        self.update_result_text.insert(tk.END, "Vous pouvez relancer le miroir.\n", 'info')
        self.update_result_text.see(tk.END)
        self.update_result_text.configure(state='disabled')
        self.log(f"scrcpy mis à jour vers {new_version}", 'success')
        self.refresh_devices()  # redemarre le serveur ADB
        self.detect_scrcpy_options()  # les options supportees ont pu changer

        # Mettre à jour la version affichée
        self.current_version = new_version
        self.version_label.config(text=f"scrcpy {new_version}")
        self.current_version_label.config(text=f"{new_version}")
        self.do_update_btn.pack_forget()
        self.update_indicator.pack_forget()
        
        messagebox.showinfo("Mise à jour terminée", f"Mise à jour vers scrcpy {new_version} terminée.")
        
    # === AUTRES FONCTIONS ===
        
    def install_scrcpy_clicked(self):
        """Bouton installer scrcpy clique"""
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        self.diag_text.insert(tk.END, "Installation de scrcpy…\n\n", 'title')
        self.diag_text.configure(state='disabled')
        
        self.install_scrcpy_btn.config(state='disabled', text="Installation…")
        self.notebook.select(self.tab_diagnostic)
        
        def on_complete(success):
            self.install_scrcpy_btn.config(state='normal', text="Installer scrcpy")
            if success:
                self.install_scrcpy_btn.pack_forget()
            self._sync_ui()
        
        self.download_scrcpy(callback=on_complete)
