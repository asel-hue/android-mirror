# -*- coding: utf-8 -*-
"""Profils par téléphone et reconnexion Wi-Fi automatique (fonctions pures, sans Tk).

Stockage : sections ``[profile:<clé>]`` de config.ini (même fichier que les réglages
globaux : une seule sauvegarde automatique, une seule migration, rien de plus à copier
en mode portable ; configparser conserve les autres sections). La section ``[settings]``
reste le « profil par défaut » : réglages d'un appareil inconnu et modèle des nouveaux
profils.

Clé d'un appareil : le serial USB (égal à ``ro.serialno`` sur la plupart des
téléphones). En Wi-Fi, le serial « IP:port » change : la clé est lue par
``adb -s IP:port shell getprop ro.serialno`` (lecture seule) et la correspondance est
mémorisée (``aliases``). Si elle est indisponible, repli sur le modèle (``model:Pixel 7``).
"""

import configparser
import ipaddress
import os

from . import capabilities
from . import config as cfgfile

SECTION_PREFIX = 'profile:'

# Réglages « par appareil » (stockés dans le profil). Les autres réglages
# (dossiers, fenêtre toujours au premier plan, plein écran, touche MOD, enregistrement
# sans fenêtre, mises à jour, décodage vidéo, apparence de la fenêtre) restent globaux :
# ils concernent le PC, pas le téléphone.
PROFILE_BOOL_SETTINGS = ['turn_screen_off', 'stay_awake', 'show_touches', 'no_audio',
                         'new_display', 'no_control']
PROFILE_STR_SETTINGS = ['max_size', 'bitrate', 'max_fps', 'video_source', 'camera_facing',
                        'audio_source', 'new_display_size', 'start_app', 'keyboard', 'mouse']
# Options avancées : toutes par appareil, sauf celles du PC (décodage, fenêtre)
PROFILE_BOOL_SETTINGS += [k for k in cfgfile.ADVANCED_BOOL if k not in cfgfile.ADVANCED_GLOBAL]
PROFILE_STR_SETTINGS += [k for k in cfgfile.ADVANCED_STR if k not in cfgfile.ADVANCED_GLOBAL]
PROFILE_SETTINGS = PROFILE_BOOL_SETTINGS + PROFILE_STR_SETTINGS

MAX_ALIASES = 5

# Caractéristiques de l'appareil (capabilities.caps_to_dict), clés « caps_* » de la section
CAPS_KEYS = ('sdk', 'release', 'model', 'tv', 'camera', 'characteristics')

# Reconnexion : au plus une tentative toutes les 30 s par appareil, puis délai doublé
# à chaque échec (plafonné).
RECONNECT_MIN_INTERVAL = 30.0
RECONNECT_MAX_INTERVAL = 600.0
RECONNECT_TIMEOUT = 8


def model_key(model):
    """Clé de repli d'après le modèle ('model:Pixel 7'), ou None sans modèle."""
    model = (model or '').strip()
    return f"model:{model}" if model else None


def is_ip_port(serial):
    """True pour un serial Wi-Fi « IP:port » (connexion `adb connect`)."""
    host, sep, port = (serial or '').rpartition(':')
    if not sep or not port.isdigit() or not 0 < int(port) < 65536:
        return False
    try:
        ipaddress.ip_address(host.strip('[]'))
    except ValueError:
        return False
    return True


def parse_serialno(output):
    """Sortie de `getprop ro.serialno` -> serial (ou None si vide / message d'erreur)."""
    lines = [x.strip() for x in (output or '').splitlines() if x.strip()]
    if len(lines) != 1:
        return None
    value = lines[0]
    if ' ' in value or len(value) > 64 or value.lower() in ('unknown', '0'):
        return None
    return value


class Profile:
    """Profil d'un téléphone."""

    def __init__(self, key, name='', model='', settings=None, last_wifi='',
                 auto_reconnect=False, aliases=None, caps=None):
        self.key = key
        self.name = name
        self.model = model
        self.settings = dict(settings or {})
        self.last_wifi = last_wifi          # 'IP:port' de la dernière connexion Wi-Fi
        self.auto_reconnect = auto_reconnect
        self.aliases = list(aliases or [])  # serials Wi-Fi déjà vus pour ce téléphone
        self.caps = caps                    # capabilities.DeviceCaps mémorisées, ou None

    def display_name(self):
        return self.name or self.model or self.key

    def add_alias(self, serial):
        if serial and serial != self.key:
            self.aliases = ([serial] + [a for a in self.aliases if a != serial])[:MAX_ALIASES]


class ProfileStore:
    """Profils connus, lecture/écriture dans config.ini."""

    def __init__(self):
        self.profiles = {}      # clé -> Profile
        self.serialnos = {}     # serial adb -> clé (résolu dans cette session)

    # --- Fichier ---

    def load(self, config_file, allowed=cfgfile.allowed_values):
        self.profiles = {}
        if not os.path.exists(config_file):
            return self
        config = configparser.ConfigParser(interpolation=None)
        try:
            config.read(config_file, encoding='utf-8')
        except Exception:
            return self
        for section in config.sections():
            if not section.startswith(SECTION_PREFIX):
                continue
            key = section[len(SECTION_PREFIX):]
            if not key:
                continue
            get = lambda opt, default='': config.get(section, opt, fallback=default)  # noqa: E731
            settings = {}
            for opt in PROFILE_BOOL_SETTINGS:
                if config.has_option(section, opt):
                    settings[opt] = get(opt).strip().lower() == 'true'
            for opt in PROFILE_STR_SETTINGS:
                if config.has_option(section, opt):
                    value = cfgfile.normalize_value(opt, get(opt).strip())
                    ok = allowed(opt)
                    if ok and value not in ok:
                        continue
                    settings[opt] = value
            aliases = [a.strip() for a in get('aliases').split(',') if a.strip()]
            caps = capabilities.caps_from_dict(
                {k: get('caps_' + k).strip() for k in CAPS_KEYS})
            self.profiles[key] = Profile(
                key, name=get('name').strip(), model=get('model').strip(), settings=settings,
                last_wifi=get('last_wifi').strip(),
                auto_reconnect=get('auto_reconnect').strip().lower() == 'true',
                aliases=aliases, caps=caps)
        return self

    def write_to(self, config):
        """Remplace les sections [profile:*] d'un ConfigParser."""
        for section in list(config.sections()):
            if section.startswith(SECTION_PREFIX):
                config.remove_section(section)
        for key, p in self.profiles.items():
            section = SECTION_PREFIX + key
            config.add_section(section)
            config.set(section, 'name', p.name.replace('\n', ' '))
            config.set(section, 'model', p.model)
            for opt in PROFILE_BOOL_SETTINGS:
                if opt in p.settings:
                    config.set(section, opt, 'true' if p.settings[opt] else 'false')
            for opt in PROFILE_STR_SETTINGS:
                if opt in p.settings:
                    config.set(section, opt, str(p.settings[opt]).replace('\n', ' '))
            config.set(section, 'last_wifi', p.last_wifi)
            config.set(section, 'auto_reconnect', 'true' if p.auto_reconnect else 'false')
            config.set(section, 'aliases', ','.join(p.aliases))
            for k, v in capabilities.caps_to_dict(p.caps).items():
                config.set(section, 'caps_' + k, v.replace('\n', ' '))

    def save(self, config_file):
        config = configparser.ConfigParser(interpolation=None)
        if os.path.exists(config_file):
            config.read(config_file, encoding='utf-8')
        self.write_to(config)
        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)

    # --- Profils ---

    def get(self, key):
        return self.profiles.get(key) if key else None

    def create(self, key, model='', defaults=None):
        """Nouveau profil, héritant des réglages par défaut (`defaults`)."""
        defaults = defaults or {}
        settings = {k: defaults[k] for k in PROFILE_SETTINGS if k in defaults}
        profile = Profile(key, name=model or '', model=model or '', settings=settings)
        self.profiles[key] = profile
        return profile

    def get_or_create(self, key, model='', defaults=None):
        return self.get(key) or self.create(key, model, defaults)

    def delete(self, key):
        """Supprime un profil (et ses correspondances Wi-Fi). True s'il existait."""
        existed = self.profiles.pop(key, None) is not None
        for serial in [s for s, k in self.serialnos.items() if k == key]:
            del self.serialnos[serial]
        return existed

    # --- Correspondance appareil -> profil ---

    def remember_serialno(self, serial, key):
        """getprop ro.serialno de `serial` a donné `key`."""
        self.serialnos[serial] = key
        profile = self.get(key)
        if profile is not None and is_ip_port(serial):
            profile.add_alias(serial)

    def needs_serialno(self, entry):
        """True s'il faut lire ro.serialno (Wi-Fi prêt, pas encore résolu cette session)."""
        return (entry.get('transport') == 'wifi' and entry.get('state') == 'device'
                and entry['serial'] not in self.serialnos)

    def key_for(self, entry):
        """Clé du profil d'un appareil (dict de parse_adb_devices), ou None si inconnue.

        USB/émulateur : le serial. Wi-Fi : ro.serialno résolu, sinon alias mémorisé ou
        dernière IP connue d'un profil, sinon (ro.serialno indisponible) le modèle."""
        if not entry:
            return None
        serial = entry['serial']
        if entry.get('transport') != 'wifi':
            return serial
        if serial in self.serialnos:
            return self.serialnos[serial]
        for key, p in self.profiles.items():
            if serial in p.aliases or serial == p.last_wifi:
                return key
        return None

    def display_name(self, entry):
        """Nom affiché : nom du profil, sinon modèle, sinon serial."""
        if not entry:
            return ''
        profile = self.get(self.key_for(entry))
        if profile is not None and profile.name:
            return profile.name
        return entry.get('model') or entry['serial']

    def present_keys(self, entries):
        return {k for k in (self.key_for(e) for e in entries) if k}


class ReconnectScheduler:
    """Planification des `adb connect` automatiques (délai minimal et backoff par profil)."""

    def __init__(self, min_interval=RECONNECT_MIN_INTERVAL, max_interval=RECONNECT_MAX_INTERVAL):
        self.min_interval = min_interval
        self.max_interval = max_interval
        self.next_try = {}      # clé -> instant (epoch) de la prochaine tentative possible
        self.failures = {}      # clé -> nombre d'échecs consécutifs
        self.in_flight = set()

    def interval(self, key):
        n = self.failures.get(key, 0)
        return min(self.min_interval * (2 ** n), self.max_interval)

    def due(self, key, now):
        return key not in self.in_flight and now >= self.next_try.get(key, 0)

    def started(self, key, now):
        self.in_flight.add(key)
        self.next_try[key] = now + self.interval(key)

    def finished(self, key, ok, now):
        """Fin d'une tentative ; renvoie le nombre d'échecs consécutifs."""
        self.in_flight.discard(key)
        if ok:
            self.failures.pop(key, None)
        else:
            self.failures[key] = self.failures.get(key, 0) + 1
        self.next_try[key] = now + self.interval(key)
        return self.failures.get(key, 0)

    def forget(self, key):
        self.next_try.pop(key, None)
        self.failures.pop(key, None)
        self.in_flight.discard(key)


def reconnect_targets(store, entries, scheduler, now):
    """[(clé, 'IP:port')] à reconnecter : profils avec reconnexion automatique et dernière
    adresse connue, dont l'appareil est absent (ni par sa clé, ni par son adresse), et
    dont la tentative est due. Ne renvoie jamais autre chose qu'une adresse à `connect`."""
    present_serials = {e['serial'] for e in entries}
    present = store.present_keys(entries)
    targets = []
    for key, p in store.profiles.items():
        if not (p.auto_reconnect and is_ip_port(p.last_wifi)):
            continue
        if key in present or p.last_wifi in present_serials:
            continue
        if scheduler.due(key, now):
            targets.append((key, p.last_wifi))
    return targets
