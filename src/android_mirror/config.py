# -*- coding: utf-8 -*-
"""Lecture / écriture / migration de config.ini (fonctions sans Tk)."""

import configparser
import os

# Choix proposes (valeur scrcpy, libelle affiche). 'auto' = option non transmise.
VIDEO_SOURCES = [('display', "Écran"), ('camera', "Caméra")]
CAMERA_FACINGS = [('back', "Arrière"), ('front', "Avant")]
AUDIO_SOURCES = [('auto', "Par défaut"),
                 ('output', "Sortie audio (coupe le son du téléphone)"),
                 ('playback', "Lecture (le téléphone garde le son)"),
                 ('mic', "Microphone")]
# AOA n'est pas proposé : sous Windows il ne fonctionne qu'en mode OTG (sans miroir) ; une
# ancienne valeur 'aoa' est convertie en 'uhid' (normalize_value)
INPUT_MODES = [('auto', "Par défaut (SDK)"), ('sdk', "SDK (API Android)"),
               ('uhid', "UHID (clavier physique simulé, recommandé pour AZERTY)")]
SHORTCUT_MODS = [('auto', "Par défaut (Alt gauche / Win gauche)"),
                 ('lalt', "Alt gauche"), ('lctrl', "Ctrl gauche"),
                 ('ralt', "Alt droit"), ('rctrl', "Ctrl droit"),
                 ('lctrl,lsuper', "Ctrl gauche ou Win gauche")]

# --- Options avancées (cartes repliables de l'onglet Configuration) ---
# Valeurs exactes de `scrcpy --help` (5.0.1). --hwdec : seules les valeurs valables sous
# Windows (vaapi = Linux, videotoolbox = macOS ne sont pas proposées).
HWDEC_MODES = [('auto', "Automatique (GPU si disponible)"),
               ('d3d11va', "GPU Direct3D 11 (forcé)"),
               ('disabled', "Processeur (dépannage)")]
VIDEO_CODECS = [('auto', "H.264 (défaut, le plus compatible)"),
                ('h265', "H.265 / HEVC (meilleure image à débit égal)"),
                ('av1', "AV1 (appareils récents)"),
                ('vp9', "VP9"), ('vp8', "VP8")]
AUDIO_CODECS = [('auto', "Opus (défaut)"), ('aac', "AAC"),
                ('flac', "FLAC (sans perte, latence plus élevée)"),
                ('raw', "RAW (non compressé, débit élevé)")]
# AOA n'est pas proposé (comme le clavier) : sous Windows, uniquement en mode OTG
GAMEPAD_MODES = [('auto', "Désactivée (défaut)"),
                 ('uhid', "UHID (manette physique simulée)")]
# --capture-orientation : orientation de la vidéo capturée sur le téléphone
CAPTURE_ORIENTATIONS = [('auto', "Suivre le téléphone (défaut)"),
                        ('@', "Verrouiller l’orientation actuelle"),
                        ('@0', "Verrouiller en portrait"),
                        ('@90', "Verrouiller en paysage"),
                        ('@180', "Verrouiller en portrait inversé"),
                        ('@270', "Verrouiller en paysage inversé"),
                        ('90', "Pivoter de 90°"), ('180', "Pivoter de 180°"),
                        ('270', "Pivoter de 270°")]
# --display-orientation : affichage sur le PC seulement (la vidéo capturée ne change pas)
DISPLAY_ORIENTATIONS = [('auto', "Normale (défaut)"), ('90', "Pivoter de 90°"),
                        ('180', "Pivoter de 180°"), ('270', "Pivoter de 270°"),
                        ('flip0', "Miroir horizontal"), ('flip180', "Miroir vertical")]
# --record-orientation : métadonnée de rotation du fichier enregistré
RECORD_ORIENTATIONS = [('auto', "Normale (défaut)"), ('90', "Pivoter de 90°"),
                       ('180', "Pivoter de 180°"), ('270', "Pivoter de 270°")]
RENDER_FITS = [('auto', "Automatique (défaut)"),
               ('letterbox', "Adapter (bandes noires)"),
               ('stretched', "Étirer (déforme l’image)"),
               ('unscaled', "Taille réelle (sans mise à l’échelle)")]

# Réglages avancés : clé -> valeur par défaut (bool : case à cocher, str : texte / choix)
ADVANCED_DEFAULTS = {
    # Vidéo avancée / dépannage
    'hwdec': 'auto', 'video_codec': 'auto', 'video_encoder': '',
    'ignore_video_encoder_constraints': False,
    # Fenêtre d'application (écran virtuel)
    'flex_display': False, 'no_vd_system_decorations': False,
    # Caméra
    'camera_torch': False, 'camera_zoom': '', 'camera_size': '', 'camera_fps': '',
    'camera_high_speed': False,
    # Écran et orientation, fenêtre
    'display_id': '', 'crop': '', 'capture_orientation': 'auto',
    'display_orientation': 'auto', 'record_orientation': 'auto',
    'window_borderless': False, 'render_fit': 'auto', 'no_window_aspect_ratio_lock': False,
    'background_color': '',
    # Audio avancé
    'audio_codec': 'auto', 'audio_dup': False, 'audio_buffer': '',
    # Manette
    'gamepad': 'auto',
    # Alimentation
    'keep_active': False, 'screen_off_timeout': '', 'power_off_on_close': False,
    'no_power_on': False,
    # Partage de connexion (gnirehtet -d / -r) : réglages du PC
    'tether_dns': '', 'tether_routes': '',
}
ADVANCED_BOOL = [k for k, v in ADVANCED_DEFAULTS.items() if isinstance(v, bool)]
ADVANCED_STR = [k for k, v in ADVANCED_DEFAULTS.items() if not isinstance(v, bool)]
# Réglages avancés qui concernent le PC (globaux) ; les autres sont par appareil (profiles.py)
ADVANCED_GLOBAL = ['hwdec', 'window_borderless', 'render_fit', 'no_window_aspect_ratio_lock',
                   'background_color', 'tether_dns', 'tether_routes']

# Reglages persistes dans config.ini [settings] (cle config.ini -> cle self.config)
BOOL_SETTINGS = ['turn_screen_off', 'stay_awake', 'fullscreen', 'show_touches', 'no_audio',
                 'new_display', 'no_control', 'always_on_top',
                 'auto_check_app_update', 'quick_panel_open']
STR_SETTINGS = ['max_size', 'bitrate', 'max_fps', 'video_source', 'camera_facing',
                'audio_source', 'new_display_size', 'start_app', 'keyboard', 'mouse',
                'shortcut_mod']
BOOL_SETTINGS += ADVANCED_BOOL
STR_SETTINGS += ADVANCED_STR

_CHOICES = {'video_source': VIDEO_SOURCES, 'camera_facing': CAMERA_FACINGS,
            'audio_source': AUDIO_SOURCES, 'keyboard': INPUT_MODES,
            'mouse': INPUT_MODES, 'shortcut_mod': SHORTCUT_MODS,
            'hwdec': HWDEC_MODES, 'video_codec': VIDEO_CODECS, 'audio_codec': AUDIO_CODECS,
            'gamepad': GAMEPAD_MODES, 'capture_orientation': CAPTURE_ORIENTATIONS,
            'display_orientation': DISPLAY_ORIENTATIONS,
            'record_orientation': RECORD_ORIENTATIONS, 'render_fit': RENDER_FITS}


def normalize_value(key, value):
    """Valeurs obsolètes converties : clavier / souris / manette 'aoa' -> 'uhid'."""
    if key in ('keyboard', 'mouse', 'gamepad') and value == 'aoa':
        return 'uhid'
    return value


def allowed_values(key):
    """Valeurs acceptées pour un réglage à choix (None = texte libre)."""
    choices = _CHOICES.get(key)
    return [v for v, _ in choices] if choices else None


def migrate_old_config(config_file):
    """Migre l'ancien format de config (CLE=valeur) vers le format INI. Silencieux."""
    if not os.path.exists(config_file):
        return
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            content = f.read()
        # Si le fichier a deja des sections, pas besoin de migrer
        if content.strip().startswith('['):
            return
        # Migrer l'ancien format
        old_config = {}
        for line in content.split('\n'):
            if '=' in line:
                key, value = line.strip().split('=', 1)
                old_config[key.lower()] = value
        # L'ancien format stockait le debit en Mbit/s sans unite ("8")
        bitrate = old_config.get('bitrate', '8M').strip() or '8M'
        if bitrate.isdigit():
            bitrate += 'M'
        # Ecrire nouveau format
        config = configparser.ConfigParser()
        config['settings'] = {
            'turn_screen_off': old_config.get('turn_screen_off', 'true'),
            'stay_awake': old_config.get('stay_awake', 'true'),
            'max_size': old_config.get('max_size', ''),
            'bitrate': bitrate,
            'record_path': old_config.get('record_path', ''),
            'last_ip': old_config.get('last_ip', '')
        }
        config['window'] = {'geometry': '750x700'}
        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)
    except Exception:
        pass


def read_window_geometry(config_file):
    """Géométrie [window] enregistrée, ou None."""
    try:
        if os.path.exists(config_file):
            config = configparser.ConfigParser()
            config.read(config_file, encoding='utf-8')
            if config.has_option('window', 'geometry'):
                return config.get('window', 'geometry')
    except Exception:
        pass
    return None


def write_window_geometry(config_file, geometry):
    """Enregistre la géométrie dans [window] en conservant le reste. Silencieux."""
    try:
        config = configparser.ConfigParser()
        if os.path.exists(config_file):
            config.read(config_file, encoding='utf-8')

        if not config.has_section('window'):
            config.add_section('window')

        config.set('window', 'geometry', geometry)

        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)
    except Exception:
        pass


def read_settings(config_file, base_dir, allowed=allowed_values):
    """Lit [settings] -> dict ordonné {cle: valeur} des réglages présents et valides.

    Clés : BOOL_SETTINGS (bool), STR_SETTINGS (str), 'last_ip', 'recent_ips' (liste),
    'record_path' / 'screenshot_path' (absolus : relatif -> base_dir). En cas d'erreur, renvoie ce qui a été lu."""
    values = {}
    if not os.path.exists(config_file):
        return values
    try:
        config = configparser.ConfigParser(interpolation=None)
        config.read(config_file, encoding='utf-8')
        if config.has_section('settings'):
            for key in BOOL_SETTINGS:
                if config.has_option('settings', key):
                    values[key] = config.get('settings', key).strip().lower() == 'true'
            for key in STR_SETTINGS:
                if config.has_option('settings', key):
                    value = normalize_value(key, config.get('settings', key).strip())
                    ok = allowed(key)
                    if ok and value not in ok:
                        continue  # valeur inconnue : garder le defaut
                    if key == 'bitrate' and value.isdigit():
                        value += 'M'  # corrige les configs migrees avec "8"
                    values[key] = value
            if config.has_option('settings', 'last_ip'):
                values['last_ip'] = config.get('settings', 'last_ip')
            if config.has_option('settings', 'recent_ips'):
                ips = [x.strip() for x in config.get('settings', 'recent_ips').split(',')]
                values['recent_ips'] = [x for x in ips if x][:5]
            for key in ('record_path', 'screenshot_path'):
                if config.has_option('settings', key):
                    value = config.get('settings', key)
                    if value and not os.path.isabs(value):
                        value = os.path.join(base_dir, value)
                    if value:
                        values[key] = value
    except Exception as e:
        print(f"Erreur chargement config: {e}")
    return values


def write_settings(config_file, settings, record_path, last_ip, recent_ips,
                   screenshot_path=None, profiles=None):
    """Écrit [settings] (en conservant [window]). `settings` : {cle: valeur} pour
    BOOL_SETTINGS et STR_SETTINGS. `profiles` : ProfileStore dont les sections
    [profile:*] sont écrites dans la même opération. Lève une exception en cas d'échec."""
    config = configparser.ConfigParser(interpolation=None)
    # Charger existant pour preserver window geometry
    if os.path.exists(config_file):
        try:
            config.read(config_file, encoding='utf-8')
        except Exception:
            pass
    if not config.has_section('settings'):
        config.add_section('settings')
    # Options avancées absentes (anciens appelants) : valeur par défaut
    for key in BOOL_SETTINGS:
        value = settings.get(key, ADVANCED_DEFAULTS.get(key, False))
        config.set('settings', key, 'true' if value else 'false')
    for key in STR_SETTINGS:
        value = settings.get(key, ADVANCED_DEFAULTS.get(key, ''))
        config.set('settings', key, str(value).replace('\n', ' '))
    config.set('settings', 'record_path', record_path)
    if screenshot_path is not None:
        config.set('settings', 'screenshot_path', screenshot_path)
    config.set('settings', 'last_ip', last_ip)
    config.set('settings', 'recent_ips', ','.join(recent_ips[:5]))
    if profiles is not None:
        profiles.write_to(config)
    with open(config_file, 'w', encoding='utf-8') as f:
        config.write(f)


def read_app_update_check(config_file):
    """Horodatage (epoch) de la dernière vérification de mise à jour de l'application
    ([app_update] last_check), ou None."""
    try:
        if os.path.exists(config_file):
            config = configparser.ConfigParser(interpolation=None)
            config.read(config_file, encoding='utf-8')
            if config.has_option('app_update', 'last_check'):
                return float(config.get('app_update', 'last_check'))
    except Exception:
        pass
    return None


def write_app_update_check(config_file, timestamp):
    """Enregistre [app_update] last_check en conservant le reste. Silencieux."""
    try:
        config = configparser.ConfigParser(interpolation=None)
        if os.path.exists(config_file):
            config.read(config_file, encoding='utf-8')
        if not config.has_section('app_update'):
            config.add_section('app_update')
        config.set('app_update', 'last_check', str(int(timestamp)))
        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)
    except Exception:
        pass
