# -*- coding: utf-8 -*-
"""Construction de la ligne de commande scrcpy (fonctions pures)."""

import re

from . import capabilities
from .config import ADVANCED_DEFAULTS

# Options qui necessitent le controle de l'appareil (refusees en lecture seule / camera).
# scrcpy 5 : « Cannot keep device active / request power off on close if control is
# disabled » ; la manette envoie des entrees (inutile sans controle).
NEEDS_CONTROL = ('--turn-screen-off', '--stay-awake', '--show-touches', '--start-app',
                 '--keyboard', '--mouse', '--keep-active', '--power-off-on-close',
                 '--gamepad')

# Formats acceptes (verifies avec scrcpy 5.0.1 : valeur invalide = scrcpy quitte)
_CAMERA_SIZE_RE = re.compile(r'\d{2,5}x\d{2,5}')
_INT_RE = re.compile(r'\d{1,6}')
_ZOOM_RE = re.compile(r'\d{1,3}(\.\d{1,3})?')
_CROP_RE = re.compile(r'\d{1,5}:\d{1,5}:\d{1,5}:\d{1,5}')
_COLOR_RE = re.compile(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})')
_ENCODER_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
_PACKAGE_RE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+')


def is_package_name(text):
    """True pour un nom de package Android (« org.mozilla.firefox »)."""
    return bool(_PACKAGE_RE.fullmatch((text or '').strip()))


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


def _setting(cfg, key):
    """Valeur d'un reglage (valeur par defaut pour les options avancees absentes)."""
    value = cfg.get(key, ADVANCED_DEFAULTS.get(key, ''))
    return value.strip() if isinstance(value, str) else value


def _valid(cfg, key, regex, label, messages, example):
    """Valeur texte d'un reglage si elle est valide ; '' (et avertissement) sinon."""
    value = _setting(cfg, key).replace(' ', '')
    if value and not regex.fullmatch(value):
        messages.append((f"{label} invalide « {value} » (ex. {example}) : ignoré", 'warning'))
        return ''
    return value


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
    # Options de la camera (scrcpy : « Camera options are only available with
    # --video-source=camera ») : jamais transmises avec la source ecran
    camera_size = camera_fps = ''
    if camera:
        camera_size = _valid(cfg, 'camera_size', _CAMERA_SIZE_RE, "Taille de capture",
                             messages, "1920x1080")
        if camera_size:
            args.append(f"--camera-size={camera_size}")
        camera_fps = _valid(cfg, 'camera_fps', _INT_RE, "Images/s de la caméra", messages, "60")
        if camera_fps:
            args.append(f"--camera-fps={camera_fps}")
        if _setting(cfg, 'camera_high_speed'):
            if camera_fps:
                args.append("--camera-high-speed")
            else:  # « --camera-high-speed requires an explicit --camera-fps value »
                messages.append(("Mode haute vitesse ignoré : choisissez aussi un nombre "
                                 "d’images/s pour la caméra", 'warning'))
        zoom = _valid(cfg, 'camera_zoom', _ZOOM_RE, "Zoom de la caméra", messages, "2.5")
        if zoom and float(zoom) > 0:
            args.append(f"--camera-zoom={zoom}")
        if _setting(cfg, 'camera_torch'):
            args.append("--camera-torch")

    if no_control:
        args.append("--no-control")
    if cfg['turn_screen_off']:
        args.append("--turn-screen-off")
    keep_active = bool(_setting(cfg, 'keep_active'))
    if keep_active:
        args.append("--keep-active")
    if cfg['stay_awake']:
        args.append("--stay-awake")
    if cfg['fullscreen']:
        args.append("--fullscreen")
    if cfg['show_touches']:
        args.append("--show-touches")

    record_file = next((a.split('=', 1)[1] for a in (extra_args or [])
                        if a.startswith('--record=')), '')
    if cfg['no_audio']:
        args.append("--no-audio")
    else:
        audio = cfg['audio_source']
        audio_dup = bool(_setting(cfg, 'audio_dup'))
        if audio_dup and audio not in ('', 'auto', 'playback'):
            messages.append(("Son sur les deux appareils : source audio « Lecture » utilisée "
                             "à la place de la source choisie", 'info'))
        if audio_dup:
            audio = 'playback'  # --audio-dup n'existe qu'avec --audio-source=playback
        if audio not in ('', 'auto'):
            args.append(f"--audio-source={audio}")
        if audio_dup:
            args.append("--audio-dup")
        codec = _setting(cfg, 'audio_codec')
        if codec == 'raw' and record_file.lower().endswith('.mp4'):
            # « Recording to MP4 container does not support RAW audio »
            messages.append(("Audio RAW impossible dans un MP4 : codec audio par défaut "
                             "pour cet enregistrement", 'warning'))
        elif codec not in ('', 'auto'):
            args.append(f"--audio-codec={codec}")
        buffer = _valid(cfg, 'audio_buffer', _INT_RE, "Tampon audio", messages, "50")
        if buffer:
            args.append(f"--audio-buffer={buffer}")

    size = cfg['max_size'].strip()
    if size and camera_size:
        # « Cannot specify both --camera-size and -m/--max-size »
        messages.append(("Résolution max. ignorée : la taille de capture de la caméra est "
                         "imposée", 'info'))
    elif size:
        args.append(f"--max-size={size}")
    bitrate = cfg['bitrate'].strip()
    if bitrate:
        if bitrate.isdigit():  # ancienne config "8" -> 8M
            bitrate += 'M'
        args.append(f"--video-bit-rate={bitrate}")
    fps = cfg['max_fps'].strip()
    if fps:
        args.append(f"--max-fps={fps}")

    # Video avancee (decodage sur le PC, codec et encodeur sur le telephone)
    hwdec = _setting(cfg, 'hwdec')
    if hwdec in ('d3d11va', 'disabled'):
        args.append(f"--hwdec={hwdec}")
    codec = _setting(cfg, 'video_codec')
    if codec == 'vp8' and record_file.lower().endswith('.mp4'):
        # « Recording to MP4 container does not support VP8 video »
        messages.append(("VP8 impossible dans un MP4 : codec vidéo par défaut "
                         "pour cet enregistrement", 'warning'))
    elif codec not in ('', 'auto'):
        args.append(f"--video-codec={codec}")
    encoder = _valid(cfg, 'video_encoder', _ENCODER_RE, "Encodeur vidéo", messages,
                     "c2.exynos.h264.encoder")
    if encoder:
        args.append(f"--video-encoder={encoder}")
    if _setting(cfg, 'ignore_video_encoder_constraints'):
        args.append("--ignore-video-encoder-constraints")

    # Ecran virtuel (uniquement avec la source ecran)
    new_display = flex_display = False
    if cfg['new_display']:
        if camera:
            messages.append(("Écran virtuel ignoré : incompatible avec la source caméra", 'warning'))
        else:
            new_display = True
            res = cfg['new_display_size'].strip().replace(' ', '')
            if not res:
                args.append("--new-display")
            elif re.fullmatch(r'(\d{2,5}x\d{2,5})?(/\d{2,4})?', res):
                args.append(f"--new-display={res}")
            else:
                messages.append((f"Résolution d’écran virtuel invalide « {res} » (ex. 1920x1080) : "
                                 "taille par défaut", 'warning'))
                args.append("--new-display")
            # Redimensionnable : « -x/--flex-display can only be applied to displays
            # created with --new-display ». Ancienne version de scrcpy : ecran fixe.
            if _setting(cfg, 'flex_display'):
                if no_control:
                    # « -n/--no-control is not compatible with -x/--flex-display »
                    messages.append(("Lecture seule : écran virtuel de taille fixe "
                                     "(redimensionnable impossible sans contrôle)", 'info'))
                elif is_option_supported('--flex-display', supported_options):
                    args.append("--flex-display")
                    flex_display = True
                else:
                    messages.append((f"Écran virtuel redimensionnable non pris en charge par "
                                     f"scrcpy {version} : taille fixe", 'info'))
            if _setting(cfg, 'no_vd_system_decorations'):
                args.append("--no-vd-system-decorations")

    # Ecran a afficher, recadrage et orientations
    display_id = _valid(cfg, 'display_id', _INT_RE, "Écran à afficher", messages, "0")
    if display_id and camera:
        messages.append(("Écran à afficher ignoré : source caméra", 'info'))
    elif display_id and new_display:
        # « Cannot specify both --display-id and --new-display »
        messages.append(("Écran à afficher ignoré : un écran virtuel est créé", 'info'))
    elif display_id:
        args.append(f"--display-id={display_id}")
    crop = _valid(cfg, 'crop', _CROP_RE, "Recadrage", messages, "1080:1200:0:600")
    if crop and camera:
        messages.append(("Recadrage ignoré : source caméra", 'info'))
    elif crop and flex_display:
        # « --crop is not compatible with -x/--flex-display »
        messages.append(("Recadrage ignoré : écran virtuel redimensionnable", 'info'))
    elif crop:
        args.append(f"--crop={crop}")
    for key, opt in (('capture_orientation', '--capture-orientation'),
                     ('display_orientation', '--display-orientation')):
        value = _setting(cfg, key)
        if value not in ('', 'auto'):
            args.append(f"{opt}={value}")
    record_orientation = _setting(cfg, 'record_orientation')
    if record_file and record_orientation not in ('', 'auto'):
        args.append(f"--record-orientation={record_orientation}")

    app = cfg['start_app'].strip()
    if app:
        if re.fullmatch(r'\+?\??[^\s=][^\r\n]*', app):
            bare = app.lstrip('+')
            if not bare.startswith('?') and not is_package_name(bare):
                # Nom d'application (« Firefox ») : recherche par nom de scrcpy (« ?Firefox »)
                app = app[:len(app) - len(bare)] + '?' + bare
            args.append(f"--start-app={app}")
        else:
            messages.append((f"Nom d’application invalide : « {app} »", 'warning'))

    for key, opt in (('keyboard', '--keyboard'), ('mouse', '--mouse')):
        mode = cfg[key]
        if mode in ('sdk', 'uhid'):
            args.append(f"{opt}={mode}")
    if _setting(cfg, 'gamepad') == 'uhid':
        args.append("--gamepad=uhid")

    mod = cfg['shortcut_mod']
    if mod not in ('', 'auto'):
        args.append(f"--shortcut-mod={mod}")

    # Alimentation (restaure par scrcpy a la fermeture, sauf l'extinction de l'ecran)
    timeout = _valid(cfg, 'screen_off_timeout', _INT_RE, "Délai de mise en veille", messages, "300")
    if timeout and int(timeout) > 0:
        args.append(f"--screen-off-timeout={timeout}")
    if _setting(cfg, 'power_off_on_close'):
        args.append("--power-off-on-close")
    if _setting(cfg, 'no_power_on'):
        args.append("--no-power-on")

    # Fenetre (PC). Fenetre integree : bordures et proportions gerees par l'application
    if cfg['always_on_top'] and not embedded:
        args.append("--always-on-top")
    if _setting(cfg, 'window_borderless') and not embedded:
        args.append("--window-borderless")
    if _setting(cfg, 'no_window_aspect_ratio_lock') and not embedded:
        args.append("--no-window-aspect-ratio-lock")
    fit = _setting(cfg, 'render_fit')
    if fit not in ('', 'auto'):
        args.append(f"--render-fit={fit}")
    color = _valid(cfg, 'background_color', _COLOR_RE, "Couleur de fond", messages, "#202020")
    if color:
        args.append(f"--background-color={color}")

    for arg in (extra_args or []):
        if arg not in args:  # evite les doublons (ex: --fullscreen en mode presentation)
            args.append(arg)

    # --keep-active (simule une activite : ecran allume, sans modifier les reglages du
    # telephone) rend --stay-awake (reglage « rester allume en charge ») inutile
    if keep_active and '--stay-awake' in args:
        args.remove('--stay-awake')
        messages.append(("« Garder l’écran allumé » est actif : « Garder éveillé pendant la "
                         "charge » n’est pas transmis", 'info'))

    # Lecture seule / camera : scrcpy refuse les options qui necessitent le controle
    if drop_control_opts:
        dropped = [a for a in args if a.split('=', 1)[0] in NEEDS_CONTROL]
        if dropped:
            args = [a for a in args if a not in dropped]
            reason = "Lecture seule" if no_control else "Source caméra (contrôle désactivé)"
            messages.append((f"{reason} : options ignorées "
                             + " ".join(a.split('=', 1)[0] for a in dropped), 'info'))

    # Sans fenetre, la souris SDK est impossible ("SDK mouse mode requires video playback")
    no_playback = '--no-window' in args or '--no-video-playback' in args
    if no_playback and '--mouse=sdk' in args:
        args.remove('--mouse=sdk')
    # « Hardware decoding requires video playback » (enregistrement sans fenetre)
    if no_playback and '--hwdec=d3d11va' in args:
        args.remove('--hwdec=d3d11va')

    # Options non supportees par la version installee
    unsupported = [a for a in args if not is_option_supported(a, supported_options)]
    if unsupported:
        names = " ".join(a.split('=', 1)[0] for a in unsupported)
        messages.append((f"Options non supportées par scrcpy {version}, ignorées : {names}", 'warning'))
        args = [a for a in args if a not in unsupported]

    return [scrcpy_exe] + args, messages


def app_window_overrides(package, size=''):
    """Reglages d'une « application dans sa fenetre » : ecran virtuel redimensionnable
    (scrcpy --new-display --flex-display) ou l'application `package` est lancee. Les
    options incompatibles (camera, ecran a afficher, recadrage) sont neutralisees."""
    return {'video_source': 'display', 'new_display': True, 'flex_display': True,
            'new_display_size': size or '', 'start_app': package, 'display_id': '',
            'crop': ''}


def build_otg_command(scrcpy_exe, settings, serial=None, supported_options=None, version=''):
    """Commande du mode OTG (« controle sans debogage USB ») -> (cmd ou None, messages).

    scrcpy --otg simule un clavier et une souris USB (AOA) : pas d'adb, pas de video ni
    d'audio, USB uniquement (une adresse Wi-Fi est ignoree). scrcpy arrete le serveur adb
    au demarrage. Seules les options compatibles sont transmises : manette (AOA en OTG :
    « In OTG mode, --gamepad only supports aoa or disabled »), touche MOD, fenetre."""
    messages = []
    if not is_option_supported('--otg', supported_options):
        return None, [(f"Mode OTG non pris en charge par scrcpy {version}", 'error')]
    args = ['--otg']
    if serial and ':' not in serial and not serial.startswith('adb-'):
        args.append(f"--serial={serial}")
    elif serial:
        messages.append(("Mode OTG : USB uniquement, l’appareil Wi-Fi sélectionné est ignoré "
                         "(premier appareil USB utilisé)", 'info'))
    if settings.get('gamepad') in ('uhid', 'aoa'):
        args.append("--gamepad=aoa")
    mod = settings.get('shortcut_mod', 'auto')
    if mod not in ('', 'auto'):
        args.append(f"--shortcut-mod={mod}")
    if settings.get('always_on_top'):
        args.append("--always-on-top")
    if settings.get('window_borderless'):
        args.append("--window-borderless")
    unsupported = [a for a in args if not is_option_supported(a, supported_options)]
    if unsupported:
        messages.append((f"Options non supportées par scrcpy {version}, ignorées : "
                         + " ".join(a.split('=', 1)[0] for a in unsupported), 'warning'))
        args = [a for a in args if a not in unsupported]
    return [scrcpy_exe] + args, messages
