# -*- coding: utf-8 -*-
"""Diagnostic et solutions aux erreurs courantes (mixin de ScrcpyGUI)."""

import os
import subprocess
import sys
import tkinter as tk

from . import diagnostics


class DiagnosticMixin:
    # Messages reels de scrcpy/adb -> cle de error_solutions
    ERROR_ALIASES = diagnostics.ERROR_ALIASES
    # Lignes qui suivent une erreur deja signalee : ne pas ecraser le diagnostic precis
    ERROR_NOISE = diagnostics.ERROR_NOISE

    def analyze_for_errors(self, message):
        """Analyse un message pour détecter les erreurs et suggérer des solutions"""
        error_key = diagnostics.detect_error(message, self.error_solutions, self._detected_error,
                                             self.ERROR_ALIASES, self.ERROR_NOISE)
        if error_key is None:
            return
        if error_key == 'error':
            self._last_error_line = message  # generique : garder le texte exact
        # Pas de changement d'onglet force : bandeau "Erreur detectee" + solution prete
        self.show_specific_error(error_key)
        self._detected_error = error_key
        self._refresh_infobar()

    def show_specific_error(self, error_key):
        """Affiche la solution pour une erreur spécifique"""
        if error_key not in self.error_solutions:
            return
            
        error_info = self.error_solutions[error_key]
        
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        
        self.diag_text.insert(tk.END, "Erreur détectée\n\n", 'title')
        self.diag_text.insert(tk.END, f"Problème : {error_info['description']}\n\n", 'error')
        last = getattr(self, '_last_error_line', None)
        if error_key == 'error' and last:
            self.diag_text.insert(tk.END, f"Message : {last}\n\n", 'warning')
        
        self.diag_text.insert(tk.END, "Causes possibles :\n", 'header')
        for cause in error_info['causes']:
            self.diag_text.insert(tk.END, f"  - {cause}\n", 'warning')
        
        self.diag_text.insert(tk.END, "\nSolutions :\n", 'header')
        for solution in error_info['solutions']:
            self.diag_text.insert(tk.END, f"  {solution}\n", 'solution')
        
        self.diag_text.configure(state='disabled')
        
    def show_error_solution(self, event=None):
        """Affiche la solution pour l'erreur sélectionnée"""
        selection = self.error_combo.get()
        
        error_map = {
            "Aucun appareil détecté": "no devices",
            "Appareil non autorisé": "unauthorized",
            "Appareil hors ligne": "offline",
            "Connexion Wi-Fi refusée": "connection refused",
            "Échec de connexion Wi-Fi": "failed to connect",
            "Incompatibilité Android 16": "abstractmethoderror"
        }
        
        if selection in error_map:
            error_key = error_map[selection]
            error_info = self.error_solutions[error_key]
            
            self.solution_text.configure(state='normal')
            self.solution_text.delete('1.0', tk.END)
            
            self.solution_text.insert(tk.END, f"{error_info['description']}\n\n", 'title')
            
            self.solution_text.insert(tk.END, "Causes possibles :\n", 'cause')
            for cause in error_info['causes']:
                self.solution_text.insert(tk.END, f"  - {cause}\n")
            
            self.solution_text.insert(tk.END, "\nSolutions :\n", 'solution')
            for solution in error_info['solutions']:
                self.solution_text.insert(tk.END, f"  {solution}\n")
            
            self.solution_text.configure(state='disabled')

    def run_full_diagnostic(self):
        """Lance un diagnostic complet du systeme"""
        self.diag_text.configure(state='normal')
        self.diag_text.delete('1.0', tk.END)
        
        self.diag_text.insert(tk.END, "Diagnostic complet en cours…\n\n", 'title')
        self.root.update()
        
        issues = []
        
        # 1. Vérifier les fichiers scrcpy
        self.diag_text.insert(tk.END, "Vérification des fichiers de scrcpy\n", 'header')
        
        required_files = ['scrcpy.exe', 'adb.exe', 'scrcpy-server']
        for file in required_files:
            filepath = os.path.join(self.scrcpy_dir, file)
            if os.path.exists(filepath):
                self.diag_text.insert(tk.END, f"  [OK] {file} trouvé\n", 'ok')
            else:
                self.diag_text.insert(tk.END, f"  [X] {file} manquant\n", 'error')
                issues.append(f"Fichier manquant : {file}")
        
        # 2. Vérifier ADB
        self.diag_text.insert(tk.END, "\nVérification d’ADB\n", 'header')
        self.root.update()
        
        try:
            adb_path = os.path.join(self.scrcpy_dir, 'adb.exe')
            result = subprocess.run(
                [adb_path, 'version'],
                capture_output=True, text=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            if result.returncode == 0:
                version_line = result.stdout.split('\n')[0]
                self.diag_text.insert(tk.END, f"  [OK] {version_line}\n", 'ok')
            else:
                self.diag_text.insert(tk.END, "  [X] ADB ne fonctionne pas\n", 'error')
                issues.append("ADB ne fonctionne pas correctement")
        except Exception as e:
            self.diag_text.insert(tk.END, f"  [X] Erreur ADB : {e}\n", 'error')
            issues.append(f"Erreur ADB : {e}")
        
        # 3. Vérifier les appareils
        self.diag_text.insert(tk.END, "\nRecherche des appareils\n", 'header')
        self.root.update()
        
        try:
            adb_path = os.path.join(self.scrcpy_dir, 'adb.exe')
            result = subprocess.run(
                [adb_path, 'devices', '-l'],
                capture_output=True, text=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            
            devices_found = 0
            
            for line in result.stdout.split('\n')[1:]:
                if 'device' in line and 'devices' not in line:
                    if 'unauthorized' in line:
                        self.diag_text.insert(tk.END, f"  [!] Appareil non autorisé : {line.split()[0]}\n", 'warning')
                        issues.append("Appareil non autorisé : acceptez sur le téléphone")
                    elif 'offline' in line:
                        self.diag_text.insert(tk.END, f"  [!] Appareil hors ligne : {line.split()[0]}\n", 'warning')
                        issues.append("Appareil hors ligne")
                    else:
                        self.diag_text.insert(tk.END, f"  [OK] Appareil connecté : {line.strip()}\n", 'ok')
                        devices_found += 1
            
            if devices_found == 0 and not any('autorisé' in i or 'hors ligne' in i for i in issues):
                self.diag_text.insert(tk.END, "  [!] Aucun appareil détecté\n", 'warning')
                issues.append("Aucun appareil connecté")
                
        except Exception as e:
            self.diag_text.insert(tk.END, f"  [X] Erreur : {e}\n", 'error')
            issues.append(f"Erreur lors de la recherche : {e}")
        
        # 4. Vérifier le dossier recordings
        self.diag_text.insert(tk.END, "\nVérification du dossier d’enregistrement\n", 'header')
        
        record_path = self.config['record_path'].get()
        if os.path.exists(record_path):
            self.diag_text.insert(tk.END, f"  [OK] Dossier présent : {record_path}\n", 'ok')
        else:
            try:
                os.makedirs(record_path)
                self.diag_text.insert(tk.END, f"  [OK] Dossier créé : {record_path}\n", 'ok')
            except Exception as e:
                self.diag_text.insert(tk.END, f"  [X] Impossible de créer le dossier : {e}\n", 'error')
                issues.append("Impossible de créer le dossier d’enregistrement")
        
        # Résumé
        self.diag_text.insert(tk.END, "\n" + "─" * 40 + "\n", 'time')
        self.diag_text.insert(tk.END, "Résumé\n", 'title')
        
        if not issues:
            self.diag_text.insert(tk.END, "\n[OK] Tout est correctement configuré.\n", 'ok')
            self.diag_text.insert(tk.END, "Vous pouvez lancer le miroir.\n", 'ok')
            # Cacher le bouton d'installation
            self.install_scrcpy_btn.pack_forget()
        else:
            self.diag_text.insert(tk.END, f"\n[!] {len(issues)} problème(s) détecté(s) :\n\n", 'warning')
            for issue in issues:
                self.diag_text.insert(tk.END, f"  - {issue}\n", 'error')
            
            # Si scrcpy manquant, afficher le bouton d'installation
            if not self.is_scrcpy_installed():
                self.diag_text.insert(tk.END, "\n[INFO] Cliquez sur « Installer scrcpy » pour le télécharger automatiquement.\n", 'solution')
                self.install_scrcpy_btn.pack(side=tk.LEFT, padx=(self.px(8), 0))
            else:
                self.diag_text.insert(tk.END, "\nConsultez les solutions ci-dessous.\n", 'solution')
        
        self.diag_text.configure(state='disabled')
        self._sync_ui()
