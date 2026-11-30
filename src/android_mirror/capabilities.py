# -*- coding: utf-8 -*-
"""Caractéristiques d'un appareil Android et adaptation des options (fonctions pures).

Lecture en une commande adb (lecture seule) :
``adb shell "getprop; echo __FEATURES__; pm list features"`` ; on en tire la version
d'Android (SDK, release), le modèle, Android TV (``ro.build.characteristics`` contient
« tv », ou fonctionnalité ``android.software.leanback`` / ``android.hardware.type.television``)
et la présence d'une caméra. Le résultat est mémorisé dans le profil du téléphone.

Minimums (scrcpy 3.x/5.x) :
- scrcpy : API 21 (Android 5.0) — README : « The Android device requires at least API 21 ».
- Audio : API 30 (Android 11) — doc/audio.md : « Audio forwarding is supported for devices
  with Android 11 or higher » ; ``--audio-source=playback`` / ``--audio-dup`` : Android 13
  (API 33) — doc/audio.md.
- Caméra : API 31 (Android 12) — ``scrcpy --help`` : « Camera mirroring requires Android 12+ ».
- Écran virtuel (``--new-display``) : API 29 (Android 10). Non écrit dans doc/virtual-display.md ;
  le serveur scrcpy refuse la création d'un affichage virtuel avant Android 10.
- UHID (clavier / souris) : pas de minimum documenté (doc/keyboard.md : « may not work on old
  Android versions due to permission errors ») ; seuil prudent : API 28 (Android 9), sinon SDK.
- AOA : sous Windows, uniquement en mode OTG (doc/keyboard.md, doc/mouse.md : « On Windows, it
  may only work in OTG mode, not while mirroring ») : jamais proposé, remplacé par UHID
  (clavier, souris et manette ; doc/gamepad.md : même restriction).
- Son sur les deux appareils (``--audio-dup``) : implique ``--audio-source=playback``,
  donc Android 13 (API 33).
- Aucune restriction de version documentée pour ``--keep-active``, ``--display-id``,
  ``--crop``, les orientations, les codecs (ils dépendent des encodeurs de l'appareil :
  ``--list-encoders``) ni ``--camera-zoom`` / ``--camera-torch`` (caméra : Android 12).
"""

import re
from collections import namedtuple

SCRCPY_MIN_SDK = 21
AUDIO_MIN_SDK = 30
PLAYBACK_MIN_SDK = 33
CAMERA_MIN_SDK = 31
NEW_DISPLAY_MIN_SDK = 29
UHID_MIN_SDK = 28
# Android 16+ (KeyGestureController) : KEYCODE_APP_SWITCH (187) injecté par `input keyevent`
# est reconnu (KEY_GESTURE_TYPE_APP_SWITCH START puis COMPLETE, visible dans
# `dumpsys input`) mais n'ouvre pas l'aperçu ; KEYCODE_RECENT_APPS (312, API 34) l'ouvre
# directement (showRecentApps, pas de bascule).
RECENT_APPS_KEY_MIN_SDK = 36
KEYCODE_APP_SWITCH = 187
KEYCODE_RECENT_APPS = 312
# Commande `cmd media_session` (Android 8+) ; avant : `media`
MEDIA_SESSION_MIN_SDK = 26
STREAM_MUSIC = 3

ANDROID_VERSIONS = {14: '4.0', 15: '4.0.3', 16: '4.1', 17: '4.2', 18: '4.3', 19: '4.4',
                    20: '4.4W', 21: '5.0', 22: '5.1', 23: '6', 24: '7.0', 25: '7.1', 26: '8.0', 27: '8.1',
                    28: '9', 29: '10', 30: '11', 31: '12', 32: '12L', 33: '13', 34: '14',
                    35: '15', 36: '16', 37: '17'}

FEATURES_MARK = '__FEATURES__'
# Une seule commande shell (adb concatène les arguments ; `;` interprété par le shell du
# téléphone). Lecture seule.
PROBE_ARGS = ['shell', f'getprop; echo {FEATURES_MARK}; pm list features']

DeviceCaps = namedtuple('DeviceCaps', 'sdk release model tv camera characteristics')


def android_label(sdk):
    """'Android 11' pour 30 ; 'API 40' si inconnu."""
    if sdk in ANDROID_VERSIONS:
        return f"Android {ANDROID_VERSIONS[sdk]}"
    return f"API {sdk}"


def parse_getprop(text):
    """Sortie de `getprop` ('[cle]: [valeur]') -> dict."""
    props = {}
    for m in re.finditer(r'(?m)^\[([^\]]+)\]:\s*\[(.*)\]\s*$', text or ''):
        props[m.group(1)] = m.group(2)
    return props


def parse_features(text):
    """Sortie de `pm list features` -> ensemble des noms ('feature:xxx' ou 'feature:xxx=n')."""
    feats = set()
    for line in (text or '').splitlines():
        line = line.strip()
        if line.startswith('feature:'):
            feats.add(line[len('feature:'):].split('=', 1)[0])
    return feats


def parse_probe(output):
    """Sortie de PROBE_ARGS -> DeviceCaps, ou None si le SDK est illisible."""
    text = output or ''
    props_text, _sep, feats_text = text.partition(FEATURES_MARK)
    props = parse_getprop(props_text)
    feats = parse_features(feats_text)
    try:
        sdk = int(props.get('ro.build.version.sdk', '').strip())
    except ValueError:
        return None
    chars = props.get('ro.build.characteristics', '').strip()
    tv = ('tv' in [c.strip() for c in chars.split(',')]
          or 'android.software.leanback' in feats
          or 'android.hardware.type.television' in feats)
    if feats_text.strip():
        camera = 'android.hardware.camera.any' in feats or 'android.hardware.camera' in feats
    else:
        camera = None  # inconnu (pm indisponible)
    return DeviceCaps(sdk=sdk, release=props.get('ro.build.version.release', '').strip(),
                      model=props.get('ro.product.model', '').strip(), tv=tv, camera=camera,
                      characteristics=chars)


# --- Mémorisation dans le profil (valeurs texte de config.ini) ---

def caps_to_dict(caps):
    if caps is None:
        return {}
    return {'sdk': str(caps.sdk), 'release': caps.release, 'model': caps.model,
            'tv': 'true' if caps.tv else 'false',
            'camera': '' if caps.camera is None else ('true' if caps.camera else 'false'),
            'characteristics': caps.characteristics}


def caps_from_dict(values):
    try:
        sdk = int(values.get('sdk', ''))
    except (TypeError, ValueError):
        return None
    camera = values.get('camera', '')
    return DeviceCaps(sdk=sdk, release=values.get('release', ''), model=values.get('model', ''),
                      tv=values.get('tv') == 'true',
                      camera=None if camera == '' else camera == 'true',
                      characteristics=values.get('characteristics', ''))


# --- Options disponibles ---

def unsupported_reason(caps):
    """Message si scrcpy ne peut pas fonctionner sur cet appareil, sinon None."""
    if caps is not None and caps.sdk < SCRCPY_MIN_SDK:
        return (f"Cet appareil est sous {android_label(caps.sdk)} : scrcpy exige Android 5.0 "
                f"ou plus récent (API {SCRCPY_MIN_SDK}).")
    return None


def requires(sdk_min):
    return f"Nécessite {android_label(sdk_min)}"


def feature_gates(caps):
    """{option: (disponible, raison)} pour l'interface : 'audio', 'playback', 'camera',
    'new_display', 'uhid'. Appareil inconnu (caps None) : tout est disponible."""
    if caps is None:
        return {k: (True, None) for k in ('audio', 'playback', 'camera', 'new_display', 'uhid')}
    sdk = caps.sdk
    gates = {
        'audio': (sdk >= AUDIO_MIN_SDK, requires(AUDIO_MIN_SDK)),
        'playback': (sdk >= PLAYBACK_MIN_SDK, requires(PLAYBACK_MIN_SDK)),
        'new_display': (sdk >= NEW_DISPLAY_MIN_SDK, requires(NEW_DISPLAY_MIN_SDK)),
        'uhid': (sdk >= UHID_MIN_SDK, requires(UHID_MIN_SDK)),
    }
    if sdk < CAMERA_MIN_SDK:
        gates['camera'] = (False, requires(CAMERA_MIN_SDK))
    elif caps.camera is False:
        gates['camera'] = (False, "Aucune caméra sur cet appareil")
    else:
        gates['camera'] = (True, None)
    return {k: (ok, None if ok else reason) for k, (ok, reason) in gates.items()}


def adapt_settings(settings, caps):
    """Réglages adaptés à l'appareil -> (nouveaux réglages, [(message, niveau)]).
    AOA (jamais utilisable pendant le miroir sous Windows) -> UHID (ou SDK)."""
    s = dict(settings)
    messages = []
    gates = feature_gates(caps)

    for key, label in (('keyboard', "Clavier"), ('mouse', "Souris"), ('gamepad', "Manette")):
        mode = s.get(key)
        if mode == 'aoa':
            s[key] = 'uhid' if gates['uhid'][0] else ('auto' if key == 'gamepad' else 'sdk')
            messages.append((f"{label} AOA indisponible sous Windows pendant le miroir "
                             f"(mode OTG uniquement) : {s[key].upper()} utilisé", 'warning'))
        elif mode == 'uhid' and not gates['uhid'][0]:
            # Manette : pas de mode SDK, elle est simplement désactivée
            s[key] = 'auto' if key == 'gamepad' else 'sdk'
            used = "manette désactivée" if key == 'gamepad' else "SDK utilisé"
            messages.append((f"{label} UHID : {gates['uhid'][1].lower()}, {used}", 'info'))

    if caps is None:
        return s, messages

    if s.get('video_source') == 'camera' and not gates['camera'][0]:
        s['video_source'] = 'display'
        messages.append((f"Caméra indisponible ({gates['camera'][1].lower()}) : écran affiché",
                         'warning'))
    if s.get('new_display') and not gates['new_display'][0]:
        s['new_display'] = False
        messages.append((f"Écran virtuel ignoré : {gates['new_display'][1].lower()}", 'warning'))
    if not s.get('no_audio') and not gates['audio'][0]:
        s['no_audio'] = True
        messages.append((f"Audio désactivé automatiquement : le transfert du son "
                         f"{gates['audio'][1].lower()} ({android_label(caps.sdk)} détecté)",
                         'info'))
    elif not s.get('no_audio') and s.get('audio_source') == 'playback' and not gates['playback'][0]:
        s['audio_source'] = 'output'
        messages.append((f"Source audio « Lecture » : {gates['playback'][1].lower()}, "
                         "sortie audio utilisée", 'info'))
    if s.get('audio_dup') and not s.get('no_audio') and not gates['playback'][0]:
        s['audio_dup'] = False
        messages.append((f"Son sur les deux appareils : {gates['playback'][1].lower()}, "
                         "ignoré", 'info'))
    return s, messages


def audio_forwarded(settings, caps):
    """True si scrcpy transfère le son du téléphone vers le PC avec ces réglages."""
    if settings.get('no_audio'):
        return False
    if caps is not None and caps.sdk < AUDIO_MIN_SDK:
        return False
    source = settings.get('audio_source', 'auto') or 'auto'
    if source == 'auto':  # défaut scrcpy : sortie audio (micro en mode caméra)
        return settings.get('video_source') != 'camera'
    return source in ('output', 'playback')


# --- Applications récentes et son ---

def recents_keycode(caps):
    # Teste sur un Pixel 7 Android 17 : ni 187 ni 312 (meme avec la source "keyboard")
    # n'ouvrent l'apercu quand ils sont injectes par adb. On garde 187 comme repli
    # (navigation 3 boutons / Android < 16 / Android TV).
    return KEYCODE_APP_SWITCH


# Navigation par gestes (settings secure navigation_mode = 2) : on reproduit le geste
# "balayer depuis le bas et maintenir", qui ouvre l'apercu sur toutes les versions recentes.
# `input motionevent` existe depuis Android 11 (API 30). La taille utilisee est celle de
# l'orientation courante ("cur=LxH" de dumpsys window displays), repli sur `wm size`.
# Script valide sur le telephone (Pixel 7, Android 17) : l'apercu s'ouvre.
MOTIONEVENT_MIN_SDK = 30
RECENTS_GESTURE_SCRIPT = (
    "m=$(settings get secure navigation_mode 2>/dev/null); "
    "if [ \"$m\" = 2 ]; then "
    "s=$(dumpsys window displays 2>/dev/null | grep -m1 -oE 'cur=[0-9]+x[0-9]+'); s=${s#cur=}; "
    "if [ -z \"$s\" ]; then s=$(wm size | tail -n 1); s=${s##* }; fi; "
    "w=${s%x*}; h=${s#*x}; x=$((w/2)); "
    "input motionevent DOWN $x $((h-8)); "
    "input motionevent MOVE $x $((h*92/100)); "
    "input motionevent MOVE $x $((h*80/100)); "
    "input motionevent MOVE $x $((h*68/100)); "
    "input motionevent MOVE $x $((h*62/100)); "
    "sleep 0.6; input motionevent UP $x $((h*62/100)); "
    "else input keyevent " + str(KEYCODE_APP_SWITCH) + "; fi"
)


def recents_args(caps):
    """Arguments adb (sans adb ni -s) pour ouvrir les applications recentes."""
    if caps is not None and (caps.tv or caps.sdk < MOTIONEVENT_MIN_SDK):
        return ['shell', 'input', 'keyevent', str(KEYCODE_APP_SWITCH)]
    # caps inconnu ou Android 11+ : le script choisit lui-meme geste ou touche
    return ['shell', RECENTS_GESTURE_SCRIPT]


def _volume_base(caps):
    if caps is not None and caps.sdk < MEDIA_SESSION_MIN_SDK:
        return ['shell', 'media', 'volume', '--stream', str(STREAM_MUSIC)]
    return ['shell', 'cmd', 'media_session', 'volume', '--stream', str(STREAM_MUSIC)]


def volume_get_args(caps):
    return _volume_base(caps) + ['--get']


def volume_set_args(caps, value):
    return _volume_base(caps) + ['--set', str(int(value))]


def parse_volume(text):
    """'volume is 9 in range [0..25]' -> (9, 25), sinon None."""
    m = re.search(r'volume is (\d+) in range \[(\d+)\.\.(\d+)\]', text or '')
    if not m:
        return None
    return int(m.group(1)), int(m.group(3))


def mute_toggle_plan(current, maximum, remembered):
    """Bascule muet/son du flux média -> (volume à appliquer, volume à mémoriser, muet après).
    Son actif : mémorise le volume et met 0. Muet : restaure le volume mémorisé (ou un tiers
    du maximum, au moins 1)."""
    if current > 0:
        return 0, current, True
    target = remembered if remembered and 0 < remembered <= maximum else max(1, maximum // 3)
    return target, None, False
