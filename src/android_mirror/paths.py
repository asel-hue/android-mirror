# -*- coding: utf-8 -*-
"""Emplacements de l'application : dossier de l'app, données, ressources embarquées."""

import os
import sys

# Nom du dossier pour les fichiers generés par l'application
DATA_FOLDER_NAME = "AndroidMirror_data"


def is_frozen():
    """True dans l'exe PyInstaller."""
    return bool(getattr(sys, 'frozen', False))


def source_root():
    """Racine du dépôt (dossier "Android Mirror") : src/android_mirror/paths.py -> ../../"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def app_dir():
    """Dossier de l'application : à côté de l'exe (gelé) ou racine du dépôt (sources)."""
    if is_frozen():
        return os.path.dirname(sys.executable)
    return source_root()


def data_dir():
    """Dossier des données (config, scrcpy, enregistrements, journaux)."""
    return os.path.join(app_dir(), DATA_FOLDER_NAME)


def resource_path(name):
    """Fichier embarque dans l'exe (PyInstaller --add-data) ou a la racine du depot."""
    base = getattr(sys, '_MEIPASS', None) or source_root()
    return os.path.join(base, name)
