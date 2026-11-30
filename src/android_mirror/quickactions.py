# -*- coding: utf-8 -*-
"""Commandes rapides de l'onglet Écran (fonctions pures, sans Tk ni Win32).

Table des actions (touches Android via `adb shell input keyevent`, volet de notifications
via `cmd statusbar`, raccourcis scrcpy envoyés à la fenêtre du miroir), échappement du
texte pour `adb shell input text` et messages clavier Win32 (WM_KEYDOWN / WM_SYSKEYDOWN)
d'un raccourci MOD+touche selon la touche MOD configurée (--shortcut-mod).
"""

from collections import namedtuple

from . import adb

# kind : 'key' (payload = code KEYCODE_*), 'shell' (payload = arguments de `adb shell`),
#        'scrcpy' (payload = (lettre, maj) : raccourci MOD+lettre envoyé à la fenêtre scrcpy),
#        'clipboard', 'screenshot' (traitements dédiés de l'application)
# scrcpy : raccourci équivalent dans la fenêtre scrcpy (affiché dans l'infobulle)
# app_key : raccourci dans Android Mirror (séquence Tk, libellé) ou None
QuickAction = namedtuple('QuickAction', 'id label icon kind payload scrcpy app_key row')

ACTIONS = [
    QuickAction('back', "Retour", 'back', 'key', 4, "MOD+B", ('<Control-b>', "Ctrl+B"), 0),
    QuickAction('home', "Accueil", 'home', 'key', 3, "MOD+H", ('<Control-h>', "Ctrl+H"), 0),
    QuickAction('recents', "Applications récentes", 'recents', 'key', 187, "MOD+S",
                ('<Control-s>', "Ctrl+S"), 0),
    QuickAction('volume_down', "Volume −", 'vol_down', 'key', 25, "MOD+Bas",
                ('<Control-Down>', "Ctrl+Bas"), 1),
    QuickAction('volume_up', "Volume +", 'vol_up', 'key', 24, "MOD+Haut",
                ('<Control-Up>', "Ctrl+Haut"), 1),
    QuickAction('mute', "Couper le son", 'mute', 'key', 164, None, None, 1),
    QuickAction('notifications', "Ouvrir les notifications", 'notif', 'shell',
                ('cmd', 'statusbar', 'expand-notifications'), "MOD+N", ('<Control-n>', "Ctrl+N"), 2),
    QuickAction('quick_settings', "Ouvrir les réglages rapides", 'quick_settings', 'shell',
                ('cmd', 'statusbar', 'expand-settings'), "MOD+N ×2", None, 2),
    QuickAction('collapse', "Refermer le volet", 'collapse', 'shell',
                ('cmd', 'statusbar', 'collapse'), "MOD+Maj+N", None, 2),
    QuickAction('power', "Marche/Arrêt (verrouiller l’écran)", 'power', 'key', 26, "MOD+P",
                ('<Control-p>', "Ctrl+P"), 3),
    QuickAction('screen_off', "Éteindre l’écran du téléphone (le miroir continue)", 'screen_off',
                'scrcpy', ('O', False), "MOD+O", None, 3),
    QuickAction('screen_on', "Rallumer l’écran du téléphone", 'screen_on', 'scrcpy', ('O', True),
                "MOD+Maj+O", None, 3),
    QuickAction('rotate', "Pivoter l’écran du téléphone", 'rotate', 'scrcpy', ('R', False),
                "MOD+R", ('<Control-r>', "Ctrl+R"), 4),
    QuickAction('clipboard', "Envoyer le presse-papiers du PC au téléphone", 'clipboard',
                'clipboard', None, "MOD+Maj+V", None, 4),
    QuickAction('screenshot', "Capture d’écran", 'capture', 'screenshot', None, None, None, 4),
]
BY_ID = {a.id: a for a in ACTIONS}

MIRROR_ONLY_HINT = "Disponible pendant le miroir"


def needs_mirror(action):
    """True si l'action n'existe que via la fenêtre scrcpy (raccourci MOD+…)."""
    return action.kind == 'scrcpy'


def adb_args(action):
    """Arguments adb (sans adb ni -s) d'une action 'key' ou 'shell', sinon None."""
    if action.kind == 'key':
        return ['shell', 'input', 'keyevent', str(action.payload)]
    if action.kind == 'shell':
        return ['shell'] + list(action.payload)
    return None


def action_command(action, scrcpy_dir, serial):
    """Commande adb complète (liste d'arguments, `-s serial`), ou None."""
    args = adb_args(action)
    if args is None:
        return None
    return adb.adb_command(scrcpy_dir, *args, serial=serial)


# --- Touche MOD (--shortcut-mod) --------------------------------------------------

# token scrcpy -> (code virtuel, scancode, touche étendue, libellé court)
VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
MOD_KEYS = {
    'lalt': (VK_MENU, 0x38, False, "Alt"),
    'ralt': (VK_MENU, 0x38, True, "Alt droit"),
    'lctrl': (VK_CONTROL, 0x1D, False, "Ctrl"),
    'rctrl': (VK_CONTROL, 0x1D, True, "Ctrl droit"),
    'lsuper': (VK_LWIN, 0x5B, True, "Win"),
    'rsuper': (VK_RWIN, 0x5C, True, "Win droit"),
}
SHIFT_KEY = (VK_SHIFT, 0x2A, False)
# Scancodes (jeu 1) des lettres utilisées par les raccourcis scrcpy
LETTER_SCANCODES = {'B': 0x30, 'H': 0x23, 'N': 0x31, 'O': 0x18, 'P': 0x19, 'R': 0x13, 'S': 0x1F,
                    'V': 0x2F}

WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105


def primary_mod(shortcut_mod):
    """Touche MOD à simuler : la première de --shortcut-mod ('lctrl,lsuper' -> 'lctrl').
    'auto' / vide / inconnue -> 'lalt' (défaut de scrcpy : lalt,lsuper)."""
    for token in str(shortcut_mod or '').replace('+', ',').split(','):
        token = token.strip().lower()
        if token in MOD_KEYS:
            return token
    return 'lalt'


def shortcut_text(shortcut, shortcut_mod):
    """'MOD+Maj+V' -> 'Alt+Maj+V' (ou 'Ctrl+Maj+V'…) selon la touche MOD configurée."""
    if not shortcut:
        return ''
    return shortcut.replace('MOD', MOD_KEYS[primary_mod(shortcut_mod)][3])


def _lparam(scan, extended, up, context):
    """lParam d'un message clavier : répétition 1, scancode, bit étendu, bit de contexte
    (Alt enfoncé), état précédent et transition (relâchement)."""
    value = 1 | (scan << 16)
    if extended:
        value |= 1 << 24
    if context:
        value |= 1 << 29
    if up:
        value |= (1 << 30) | (1 << 31)
    return value


def key_messages(shortcut_mod, letter, shift=False):
    """Messages Win32 [(message, wParam, lParam)] de MOD(+Maj)+lettre : appui MOD, (Maj),
    lettre puis relâchement dans l'ordre inverse. Avec Alt, les touches enfoncées pendant
    Alt sont des WM_SYSKEY* (bit de contexte 29), comme le clavier réel ; le relâchement
    d'Alt est un WM_KEYUP (pas d'activation du menu système)."""
    letter = letter.upper()
    vk, scan, ext, _label = MOD_KEYS[primary_mod(shortcut_mod)]
    alt = vk == VK_MENU
    down_msg, up_msg = (WM_SYSKEYDOWN, WM_SYSKEYUP) if alt else (WM_KEYDOWN, WM_KEYUP)
    keys = [(vk, scan, ext)]
    if shift:
        keys.append(SHIFT_KEY)
    keys.append((ord(letter), LETTER_SCANCODES[letter], False))
    messages = [(down_msg, k_vk, _lparam(k_scan, k_ext, False, alt)) for k_vk, k_scan, k_ext in keys]
    for k_vk, k_scan, k_ext in reversed(keys[1:]):
        messages.append((up_msg, k_vk, _lparam(k_scan, k_ext, True, alt)))
    messages.append((WM_KEYUP, vk, _lparam(scan, ext, True, False)))
    return messages


# --- Texte pour `adb shell input text` --------------------------------------------

INPUT_TEXT_MAX = 500
# Caractères interprétés par le shell du téléphone (sh) : précédés d'un antislash
SHELL_SPECIAL = set('\\\'"`$&|;<>()[]{}*?!~#^=')


class InputTextError(ValueError):
    """Texte impossible à envoyer par `adb shell input text` (message pour l'utilisateur)."""


def escape_input_text(text):
    """Texte -> argument de `adb shell input text` : espaces en %s, caractères spéciaux du
    shell échappés. Lève InputTextError (message clair) si le texte est vide, trop long
    (> INPUT_TEXT_MAX), non ASCII, contient un retour à la ligne / une tabulation, ou la
    séquence « %s » (qu'input text transforme toujours en espace)."""
    if text is None or text == '':
        raise InputTextError("Le presse-papiers du PC est vide (ou ne contient pas de texte).")
    if len(text) > INPUT_TEXT_MAX:
        raise InputTextError(f"Texte trop long ({len(text)} caractères, {INPUT_TEXT_MAX} au "
                             f"maximum sans miroir) : lancez le miroir pour l’envoyer.")
    if any(ord(c) > 0x7E for c in text):
        raise InputTextError("Texte non ASCII (accents, emoji…) : sans miroir, seul du texte "
                             "ASCII simple peut être envoyé. Lancez le miroir pour l’envoyer.")
    if any(ord(c) < 0x20 for c in text):
        raise InputTextError("Retours à la ligne et tabulations non pris en charge sans miroir : "
                             "lancez le miroir pour envoyer ce texte.")
    if '%s' in text:
        raise InputTextError("La séquence « %s » ne peut pas être tapée sans miroir "
                             "(elle devient une espace).")
    out = []
    for c in text:
        if c == ' ':
            out.append('%s')
        elif c in SHELL_SPECIAL:
            out.append('\\' + c)
        else:
            out.append(c)
    return ''.join(out)


def input_text_args(text):
    """Arguments adb (sans adb ni -s) pour taper le texte ; lève InputTextError."""
    return ['shell', 'input', 'text', escape_input_text(text)]


def command_failed(result):
    """True si une commande adb a échoué (code de retour non nul, ou message d'erreur
    d'adb / d'Android malgré un code 0)."""
    if result.returncode != 0:
        return True
    text = f"{result.stdout or ''}\n{result.stderr or ''}".lower()
    return any(marker in text for marker in ('error:', 'exception', 'unknown command',
                                              'security exception', 'not found'))


def error_text(result):
    """Première ligne utile de la sortie d'une commande en échec."""
    for stream in (result.stderr, result.stdout):
        for line in str(stream or '').splitlines():
            if line.strip():
                return line.strip()
    return f"code {result.returncode}"
