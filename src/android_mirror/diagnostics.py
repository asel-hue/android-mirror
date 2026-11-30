# -*- coding: utf-8 -*-
"""Erreurs connues de scrcpy/adb, solutions et détection dans les messages (sans Tk)."""

import re

# Dictionnaire des erreurs connues et solutions
ERROR_SOLUTIONS = {
    "no devices": {
        "description": "Aucun appareil détecté",
        "causes": [
            "Le téléphone n'est pas connecté",
            "Le débogage USB n'est pas activé",
            "Le câble USB est défectueux",
            "Les drivers USB ne sont pas installés"
        ],
        "solutions": [
            "1. Vérifiez que le câble USB est bien branché",
            "2. Activez le 'Mode développeur' sur le téléphone",
            "3. Activez 'Débogage USB' dans les options développeur",
            "4. Essayez un autre câble USB (certains ne font que charger)",
            "5. Installez les drivers USB du fabricant",
            "6. Redémarrez ADB: Cliquez sur 'Redémarrer ADB'"
        ]
    },
    "unauthorized": {
        "description": "Appareil non autorisé",
        "causes": [
            "Vous n'avez pas accepté l'autorisation sur le téléphone"
        ],
        "solutions": [
            "1. Regardez l'écran de votre téléphone",
            "2. Une popup demande 'Autoriser le débogage USB ?'",
            "3. Cochez 'Toujours autoriser depuis cet ordinateur'",
            "4. Appuyez sur 'Autoriser'",
            "5. Si pas de popup: Options développeur → Révoquer autorisations"
        ]
    },
    "offline": {
        "description": "Appareil hors ligne",
        "causes": [
            "Problème de communication avec l'appareil",
            "ADB ne peut pas établir la connexion"
        ],
        "solutions": [
            "1. Débranchez et rebranchez le câble USB",
            "2. Redémarrez ADB (bouton ci-dessous)",
            "3. Redémarrez le téléphone",
            "4. Désactivez puis réactivez le débogage USB"
        ]
    },
    "connection refused": {
        "description": "Connexion Wi-Fi refusée",
        "causes": [
            "Le téléphone n'est pas en mode TCP/IP",
            "Mauvaise adresse IP",
            "Pare-feu bloque la connexion"
        ],
        "solutions": [
            "1. Connectez d'abord le téléphone en USB",
            "2. Exécutez 'adb tcpip 5555'",
            "3. Vérifiez que l'IP est correcte",
            "4. Vérifiez que PC et téléphone sont sur le même réseau",
            "5. Désactivez temporairement le pare-feu Windows"
        ]
    },
    "failed to connect": {
        "description": "Échec de connexion Wi-Fi",
        "causes": [
            "L'appareil n'est pas joignable sur le réseau"
        ],
        "solutions": [
            "1. Vérifiez que le téléphone est connecté au Wi-Fi",
            "2. Vérifiez que le PC est sur le même réseau",
            "3. Vérifiez l'adresse IP du téléphone",
            "4. Certains routeurs isolent les appareils (désactivez cette option)"
        ]
    },
    "abstractmethoderror": {
        "description": "Incompatibilité Android 16",
        "causes": [
            "Votre appareil utilise Android 16 (version bêta/développeur)",
            "scrcpy n'est pas encore compatible avec cette version"
        ],
        "solutions": [
            "1. Mettez à jour scrcpy vers la dernière version (bouton ci-dessus)",
            "2. Essayez: scrcpy --no-audio",
            "3. Essayez: scrcpy --video-source=camera --no-audio",
            "4. Attendez une mise à jour de scrcpy compatible Android 16"
        ]
    },
    "aoa otg": {
        "description": "Clavier/souris AOA indisponibles (mode OTG uniquement)",
        "causes": [
            "Sous Windows, AOA ne fonctionne qu'en mode OTG (sans miroir) : le périphérique "
            "USB est déjà ouvert par adb pendant le miroir"
        ],
        "solutions": [
            "1. Configuration › Clavier, souris et fenêtre : choisissez UHID (recommandé, "
            "accents et AZERTY corrects) ou SDK",
            "2. Android Mirror remplace désormais AOA par UHID automatiquement",
            "3. Avec UHID : configurez une fois la disposition du clavier physique (MOD+K)"
        ]
    },
    # --- Partage de connexion (gnirehtet) ---
    "gnirehtet port": {
        "description": "Partage de connexion : port 31416 déjà utilisé",
        "causes": [
            "Un autre gnirehtet (lancé à la main ou par une autre application) tourne déjà",
            "Un autre programme utilise le port 31416 du PC"
        ],
        "solutions": [
            "1. Fermez les autres fenêtres gnirehtet (ou gnirehtet-run.cmd)",
            "2. Gestionnaire des tâches › Détails : terminez gnirehtet.exe s'il reste",
            "3. Réactivez le partage dans Configuration › Partage de connexion internet"
        ]
    },
    "gnirehtet apk": {
        "description": "Partage de connexion : application gnirehtet non installée sur le téléphone",
        "causes": [
            "L'installation de gnirehtet.apk a été refusée par le téléphone",
            "« Installer via USB » est désactivé (Xiaomi, Oppo…) ou une confirmation n'a pas "
            "été acceptée",
            "Espace de stockage insuffisant"
        ],
        "solutions": [
            "1. Déverrouillez le téléphone et acceptez l'installation si une demande s'affiche",
            "2. Options pour les développeurs : activez « Installer via USB » si l'option existe",
            "3. Réessayez ; ou installez l'APK à la main : Configuration › Installer un APK… "
            "(gnirehtet.apk du dossier gnirehtet)"
        ]
    },
    "gnirehtet vpn": {
        "description": "Partage de connexion : le téléphone ne se connecte pas (autorisation VPN)",
        "causes": [
            "La demande « Gnirehtet souhaite configurer une connexion VPN » a été refusée "
            "ou attend une réponse",
            "Un autre VPN est actif sur le téléphone (un seul VPN à la fois)",
            "« VPN permanent » d'une autre application bloque gnirehtet"
        ],
        "solutions": [
            "1. Déverrouillez le téléphone et touchez OK sur la demande de connexion VPN",
            "2. Désactivez l'autre VPN (Paramètres › Réseau › VPN)",
            "3. Désactivez puis réactivez le partage (la demande s'affiche de nouveau)",
            "4. Une icône de clé dans la barre d'état indique que le partage est actif"
        ]
    },
    "gnirehtet start": {
        "description": "Partage de connexion : le téléphone n'a pas pu être configuré",
        "causes": [
            "Le téléphone a été débranché ou verrouillé pendant le démarrage",
            "ADB a été redémarré ou n'a pas répondu"
        ],
        "solutions": [
            "1. Vérifiez le câble USB et déverrouillez le téléphone",
            "2. Désactivez puis réactivez le partage de connexion",
            "3. Si besoin : Configuration › Redémarrer ADB, puis réactivez le partage"
        ]
    },
    "gnirehtet android": {
        "description": "Partage de connexion : Android trop ancien",
        "causes": [
            "gnirehtet nécessite Android 5.0 (API 21) ou plus"
        ],
        "solutions": [
            "1. Utilisez un téléphone sous Android 5.0 ou plus récent"
        ]
    },
    "error": {
        "description": "Erreur générique",
        "causes": [
            "Problème non identifié"
        ],
        "solutions": [
            "1. Lancez le diagnostic complet",
            "2. Vérifiez les fichiers de scrcpy",
            "3. Redémarrez ADB",
            "4. Redémarrez le PC et le téléphone"
        ]
    }
}

# Messages reels de scrcpy/adb -> cle de ERROR_SOLUTIONS
ERROR_ALIASES = (
    # gnirehtet (lignes du journal préfixées « gnirehtet: », voir reverse_tethering.py) :
    # avant les alias génériques (« device not found »…)
    ("os error 10048", "gnirehtet port"),
    ("address already in use", "gnirehtet port"),
    ("une seule utilisation de chaque adresse de socket", "gnirehtet port"),
    ("install_failed_older_sdk", "gnirehtet android"),
    ("gnirehtet: aucun client connecté", "gnirehtet vpn"),
    ('"install", "-r"', "gnirehtet apk"),     # Cannot start client: Command "adb" [... "install", "-r", ...]
    ("install_failed", "gnirehtet apk"),
    ("failed to install", "gnirehtet apk"),
    ("cannot start client", "gnirehtet start"),
    ("could not find any adb device", "no devices"),
    ("no devices/emulators found", "no devices"),
    ("device not found", "no devices"),
    ("device unauthorized", "unauthorized"),
    ("device offline", "offline"),
    # « --keyboard=aoa and --mouse=aoa may only work in OTG mode » (et variantes)
    ("may only work in otg mode", "aoa otg"),
    ("aoa may only work", "aoa otg"),
)
# Lignes qui suivent une erreur deja signalee : ne pas ecraser le diagnostic precis
ERROR_NOISE = ("server connection failed",)


def detect_error(message, solutions=ERROR_SOLUTIONS, already_detected=None,
                 aliases=ERROR_ALIASES, noise=ERROR_NOISE):
    """Clé d'erreur connue reconnue dans `message`, ou None.

    'error' (générique) seulement si le mot « error » apparaît isolé. Les lignes de
    `noise` sont ignorées quand une erreur est déjà détectée (already_detected)."""
    message_lower = message.lower()
    if any(n in message_lower for n in noise) and already_detected:
        return None

    keys = [alias for text, alias in aliases if text in message_lower]
    keys += [k for k in solutions if k in message_lower]
    for error_key in keys:
        if error_key == 'error':
            # Generique : seulement pour les vraies lignes d'erreur
            if not re.search(r'\berror\b', message_lower):
                continue
        return error_key
    return None
