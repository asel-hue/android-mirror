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
