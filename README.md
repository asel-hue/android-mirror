<p align="center"><img src="docs/icon.png" width="96" alt="Icône Android Mirror"></p>

# Android Mirror

Interface Windows (Python/Tkinter) pour afficher et contrôler un téléphone Android sur le PC, basée sur [scrcpy](https://github.com/Genymobile/scrcpy).

![Onglet Écran](docs/ecran.png)

## Fonctionnalités

- **Miroir intégré** dans la fenêtre de l'application, ou dans une fenêtre séparée / plein écran (mode présentation).
- **USB ou Wi-Fi** : mode classique `adb tcpip` ou appairage sans câble Android 11+ (`adb pair`), mémoire des dernières IP.
- **Plusieurs appareils** : liste avec le modèle (« Pixel 7 · USB »), actualisation automatique.
- **Source** : écran ou caméra (avant/arrière), son du téléphone ou micro, écran virtuel, lancement direct d'une application.
- **Entrées** : clavier physique (UHID, bonne disposition AZERTY), souris, mode lecture seule.
- **Enregistrement** MP4/MKV avec bouton STOP (fichier finalisé proprement) et indicateur REC ; capture d'écran.
- **Fichiers** : installer un APK, envoyer des fichiers dans `/sdcard/Download/`.
- **Mise à jour de scrcpy intégrée** : téléchargement depuis GitHub, vérification SHA-256, restauration automatique en cas d'échec.
- **Diagnostic** : détection des erreurs courantes (appareil non autorisé, hors ligne, ADB…) avec solutions.
- Thème sombre style Windows 11, compatible écrans haute résolution, réglages sauvegardés automatiquement.

| Configuration | Diagnostic |
|---|---|
| ![Configuration](docs/configuration.png) | ![Diagnostic](docs/diagnostic.png) |

## Installation

1. Téléchargez `Android Mirror.exe` depuis la page [Releases](../../releases) et placez-le dans un dossier.
2. Lancez-le : au premier démarrage, cliquez sur **Installer scrcpy** (téléchargé dans `AndroidMirror_data\scrcpy\` à côté de l'exe).

### Préparer le téléphone

1. **Mode développeur** : Paramètres › À propos du téléphone › touchez 7 fois « Numéro de build ».
2. **Débogage USB** : Paramètres › Options pour les développeurs › activez « Débogage USB » (et « Débogage sans fil » pour le Wi-Fi).
3. Branchez le câble et acceptez « Autoriser le débogage USB » sur le téléphone (cochez « Toujours autoriser »).

## Raccourcis

| Dans l'application | |
|---|---|
| `F5` | Actualiser les appareils |
| `Ctrl+L` | Lancer en fenêtre séparée |
| `Ctrl+E` | Lancer dans l'application |

Dans la fenêtre scrcpy, la touche de raccourci (MOD) est **Alt gauche** par défaut (ex. `Alt+F` plein écran, `Alt+H` accueil, `Alt+B` retour). Voir l'onglet Aide.

## Lancer depuis les sources / construire l'exe

Prérequis : Python 3.10+ (Tkinter inclus), Windows 10/11. Aucune dépendance d'exécution.

```powershell
python src\AndroidMirror.pyw
```

Tests (pytest) :

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Construire l'exécutable portable (PyInstaller) :

```powershell
src\CREER_EXE_PORTABLE.bat
```

À chaque tag `v*` poussé sur GitHub, le workflow *Release* lance les tests, construit `Android Mirror.exe` et l'ajoute à la release du tag.

## Structure

```
src/AndroidMirror.pyw          point d'entrée (sources et exe)
src/android_mirror/            package de l'application
  main.py                      main() : DPI, icône, journal de plantage, boucle Tk
  app.py                       classe ScrcpyGUI (fenêtre, état, configuration)
  ui_tabs.py, ui_devices.py,   parties de l'interface (mixins de ScrcpyGUI) :
  ui_mirror.py, ui_updates.py,   onglets, appareils/Wi-Fi, lancement/enregistrement,
  ui_diagnostic.py, embed.py     mise à jour, diagnostic, intégration Win32
  theme.py                     thème Fluent sombre, DPI, icônes, infobulles
  paths.py                     dossier de l'app, données, ressources embarquées
  config.py                    lecture/écriture/migration de config.ini
  adb.py, scrcpy_cmd.py        commandes adb et scrcpy (fonctions pures)
  updater.py, process.py       mise à jour de scrcpy, lancement/arrêt propre
  diagnostics.py               erreurs connues et solutions
src/CREER_EXE_PORTABLE.bat     build de l'exe (PyInstaller)
tests/                         tests pytest
.github/workflows/             CI (tests) et release (exe sur les tags v*)
icon.ico, icon_512.png         icône (exe, fenêtre, barre des tâches)
AIDE.html                      aide détaillée
docs/                          captures du README
```

Les données (`AndroidMirror_data/` : configuration, scrcpy, enregistrements) sont créées à côté de l'exe (ou à la racine du dépôt depuis les sources) et ne sont pas versionnées.

## Crédits

Le miroir est assuré par [scrcpy](https://github.com/Genymobile/scrcpy) (Genymobile, licence Apache 2.0), téléchargé séparément par l'application.
