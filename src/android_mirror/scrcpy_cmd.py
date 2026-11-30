# -*- coding: utf-8 -*-
"""Construction de la ligne de commande scrcpy (fonctions pures)."""

import re

from . import capabilities

# Options qui necessitent le controle de l'appareil (refusees en lecture seule / camera)
NEEDS_CONTROL = ('--turn-screen-off', '--stay-awake', '--show-touches', '--start-app',
                 '--keyboard', '--mouse')


def parse_scrcpy_help(text):
    """Extrait les options longues (--xxx) de `scrcpy --help`."""
    return set(re.findall(r'(?m)^\s+(?:-\w, )?--([a-z0-9][a-z0-9-]*)', text or ''))


def is_option_supported(arg, supported_options):
    """True si l'option (ex. '--new-display=1920x1080') est connue de scrcpy installe.
    supported_options=None : inconnu -> tout est autorise."""
    if supported_options is None:
        return True
    name = arg.split('=', 1)[0]
    if not name.startswith('--'):
        return True  # chemin de l'exe ou option courte
    return name[2:] in supported_options


def build_scrcpy_command(scrcpy_exe, settings, serial=None, extra_args=None, embedded=False,
                         supported_options=None, version='', caps=None):
    """Construit la commande scrcpy (liste d'arguments, jamais de split sur des chemins).

    `settings` : {cle: valeur} avec les cles de ScrcpyGUI.config (valeurs Python).
    N'ajoute une option que si la version installee la supporte. `caps` (DeviceCaps ou
    None) : options adaptees a la version d'Android de l'appareil (capabilities.adapt_settings).
    Retourne (cmd, messages) ; messages = [(texte, niveau)] a journaliser dans l'ordre."""
    args = []
    cfg, messages = capabilities.adapt_settings(settings, caps)

    if serial:
        args.append(f"--serial={serial}")

    camera = cfg['video_source'] == 'camera'
    no_control = cfg['no_control']
    # scrcpy desactive le controle en mode camera : filtrer les options qui en ont besoin
    # (sinon "Cannot request to turn screen off if control is disabled" et scrcpy quitte)
    drop_control_opts = no_control or camera

    if camera:
        args.append("--video-source=camera")
        facing = cfg['camera_facing']
        if facing in ('front', 'back'):
            args.append(f"--camera-facing={facing}")

    if no_control:
        args.append("--no-control")
    if cfg['turn_screen_off']:
        args.append("--turn-screen-off")
    if cfg['stay_awake']:
        args.append("--stay-awake")
    if cfg['fullscreen']:
        args.append("--fullscreen")
    if cfg['show_touches']:
        args.append("--show-touches")

    if cfg['no_audio']:
        args.append("--no-audio")
    else:
        audio = cfg['audio_source']
        if audio not in ('', 'auto'):
            args.append(f"--audio-source={audio}")

    size = cfg['max_size'].strip()
    if size:
        args.append(f"--max-size={size}")
    bitrate = cfg['bitrate'].strip()
    if bitrate:
        if bitrate.isdigit():  # ancienne config "8" -> 8M
            bitrate += 'M'
        args.append(f"--video-bit-rate={bitrate}")
    fps = cfg['max_fps'].strip()
    if fps:
        args.append(f"--max-fps={fps}")

    # Ecran virtuel (uniquement avec la source ecran)
    if cfg['new_display']:
        if camera:
            messages.append(("Écran virtuel ignoré : incompatible avec la source caméra", 'warning'))
        else:
            res = cfg['new_display_size'].strip().replace(' ', '')
            if not res:
                args.append("--new-display")
            elif re.fullmatch(r'(\d{2,5}x\d{2,5})?(/\d{2,4})?', res):
                args.append(f"--new-display={res}")
            else:
                messages.append((f"Résolution d’écran virtuel invalide « {res} » (ex. 1920x1080) : "
                                 "taille par défaut", 'warning'))
                args.append("--new-display")

    app = cfg['start_app'].strip()
    if app:
        if re.fullmatch(r'\+?\??[^\s=][^\r\n]*', app):
            args.append(f"--start-app={app}")
        else:
            messages.append((f"Nom d’application invalide : « {app} »", 'warning'))

    for key, opt in (('keyboard', '--keyboard'), ('mouse', '--mouse')):
        mode = cfg[key]
        if mode in ('sdk', 'uhid'):
            args.append(f"{opt}={mode}")

    mod = cfg['shortcut_mod']
    if mod not in ('', 'auto'):
        args.append(f"--shortcut-mod={mod}")

    if cfg['always_on_top'] and not embedded:
        args.append("--always-on-top")

    for arg in (extra_args or []):
        if arg not in args:  # evite les doublons (ex: --fullscreen en mode presentation)
            args.append(arg)

    # Lecture seule / camera : scrcpy refuse les options qui necessitent le controle
    if drop_control_opts:
        dropped = [a for a in args if a.split('=', 1)[0] in NEEDS_CONTROL]
        if dropped:
            args = [a for a in args if a not in dropped]
            reason = "Lecture seule" if no_control else "Source caméra (contrôle désactivé)"
            messages.append((f"{reason} : options ignorées "
                             + " ".join(a.split('=', 1)[0] for a in dropped), 'info'))

    # Sans fenetre, la souris SDK est impossible ("SDK mouse mode requires video playback")
    if '--no-window' in args and '--mouse=sdk' in args:
        args.remove('--mouse=sdk')

    # Options non supportees par la version installee
    unsupported = [a for a in args if not is_option_supported(a, supported_options)]
    if unsupported:
        names = " ".join(a.split('=', 1)[0] for a in unsupported)
        messages.append((f"Options non supportées par scrcpy {version}, ignorées : {names}", 'warning'))
        args = [a for a in args if a not in unsupported]

    return [scrcpy_exe] + args, messages
