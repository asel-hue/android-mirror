# -*- coding: utf-8 -*-
"""Listes lues sur l'appareil par scrcpy (fonctions pures, sans Tk).

``scrcpy --serial=X --list-apps / --list-displays / --list-cameras / --list-camera-sizes /
--list-encoders`` : lecture seule (le serveur scrcpy est poussé dans /data/local/tmp,
liste puis se termine ; rien n'est modifié sur le téléphone). Les sorties sont analysées
ligne par ligne (préfixes « [server] INFO: » tolérés) ; formats vérifiés sur de vraies
sorties de scrcpy 5.0.1 (tests/data/list_*.txt).
"""

import re
import unicodedata
from collections import namedtuple

LIST_OPTIONS = {'apps': '--list-apps', 'displays': '--list-displays',
                'cameras': '--list-cameras', 'camera_sizes': '--list-camera-sizes',
                'encoders': '--list-encoders'}

App = namedtuple('App', 'name package system')
Display = namedtuple('Display', 'id size')
Camera = namedtuple('Camera', 'id facing size fps zoom')
Encoder = namedtuple('Encoder', 'codec name kind')


def list_command(scrcpy_exe, kind, serial=None):
    """Commande scrcpy (liste d'arguments) d'une liste en lecture seule."""
    cmd = [scrcpy_exe]
    if serial:
        cmd.append(f"--serial={serial}")
    cmd.append(LIST_OPTIONS[kind])
    return cmd


def _lines(text):
    for line in (text or '').splitlines():
        # « [server] INFO: List of apps: » -> « List of apps: »
        yield re.sub(r'^\[server\]\s+\w+:\s*', '', line.rstrip())


_PACKAGE = r'[A-Za-z][\w]*(?:\.[\w]+)+'


def parse_list_apps(text):
    """Sortie de --list-apps -> [App] triée par nom (« * » = application système,
    « - » = application installée par l'utilisateur).

    Nom trop long pour la colonne : scrcpy écrit le package seul sur la ligne suivante
    (« * Transcription instantanée et Notifications de sons » puis « <espaces>com.… »).
    Les noms peuvent contenir des espaces insécables (« Google\xa0TV »)."""
    apps = {}
    pending = None
    for line in _lines(text):
        m = re.match(rf'^\s*([*-])\s+(.*?)\s+({_PACKAGE})\s*$', line)
        if m:
            system, name, package = m.group(1) == '*', m.group(2).strip(), m.group(3)
            apps[package] = App(name or package, package, system)
            pending = None
            continue
        m = re.match(r'^\s*([*-])\s+(\S.*?)\s*$', line)
        if m:
            pending = (m.group(1) == '*', m.group(2))
            continue
        m = re.match(rf'^\s+({_PACKAGE})\s*$', line)
        if m and pending:
            apps[m.group(1)] = App(pending[1], m.group(1), pending[0])
        pending = None
    return sorted(apps.values(), key=lambda a: (_fold(a.name), a.package))


def parse_list_displays(text):
    """Sortie de --list-displays -> [Display(id, 'LxH' ou '')]."""
    displays = []
    for line in _lines(text):
        m = re.search(r'--display-id=(\d+)(?:\s+\((\d+x\d+)\))?', line)
        if m:
            displays.append(Display(int(m.group(1)), m.group(2) or ''))
    return displays


def _numbers(text):
    """« 15, 30, 60 » -> [15.0, 30.0, 60.0] ; « 0,67, 8 » (décimale française du téléphone)
    -> [0.67, 8.0] : les valeurs sont séparées par « , » suivi d'une espace."""
    values = []
    for part in re.split(r',\s+', (text or '').strip()):
        part = part.strip().replace(',', '.')
        if re.fullmatch(r'\d+(?:\.\d+)?', part):
            values.append(float(part))
    return values


def parse_list_cameras(text):
    """Sortie de --list-cameras -> [Camera(id, facing, 'LxH', [fps], (zoom min, max) ou None)]."""
    cameras = []
    for line in _lines(text):
        m = re.search(r'--camera-id=(\S+)\s+\((.*)\)\s*$', line)
        if not m:
            continue
        details = m.group(2)
        facing = details.split(',', 1)[0].strip()
        size = re.search(r'(\d+x\d+)', details)
        # scrcpy 5 : « fps={15, 30, 60}, zoom-range=[0,67, 8] » (accolades ou crochets)
        fps = re.search(r'fps=[\[{]([^\]}]*)[\]}]', details)
        zoom = re.search(r'zoom(?:-range)?=[\[{]([^\]}]*)[\]}]', details)
        zoom_range = None
        if zoom:
            values = _numbers(zoom.group(1))
            if len(values) >= 2 and 0 < values[0] < values[-1]:
                zoom_range = (values[0], values[-1])
        cameras.append(Camera(m.group(1), facing, size.group(1) if size else '',
                              [int(v) for v in _numbers(fps.group(1))] if fps else [], zoom_range))
    return cameras


def parse_list_camera_sizes(text):
    """Sortie de --list-camera-sizes -> {id caméra: {'facing', 'sizes': ['LxH'],
    'high_speed': [('LxH', [fps])]}}."""
    result = {}
    current = None
    section = None
    for line in _lines(text):
        m = re.search(r'--camera-id=(\S+)\s+\(([^,)]*)', line)
        if m:
            current = result.setdefault(m.group(1), {'facing': m.group(2).strip(), 'sizes': [],
                                                     'high_speed': []})
            section = 'sizes'
            continue
        if current is None:
            continue
        if re.search(r'high.?speed', line, re.I):
            section = 'high_speed'
            continue
        if re.search(r'supported sizes', line, re.I):
            section = 'sizes'
            continue
        m = re.match(r'^\s*-\s*(\d+x\d+)(?:\s*\(fps=[\[{]([^\]}]*)[\]}]\))?', line)
        if m:
            if section == 'high_speed':
                current['high_speed'].append((m.group(1), [int(v) for v in _numbers(m.group(2))]))
            else:
                current['sizes'].append(m.group(1))
    return result


def parse_list_encoders(text):
    """Sortie de --list-encoders -> {'video': [Encoder], 'audio': [Encoder]}
    (kind : 'hw', 'sw' ou 'hybrid')."""
    result = {'video': [], 'audio': []}
    for line in _lines(text):
        m = re.search(r'--(video|audio)-codec=(\S+)\s+--\1-encoder=(\S+)(?:\s+\((\w+)\))?', line)
        if m:
            result[m.group(1)].append(Encoder(m.group(2), m.group(3), m.group(4) or ''))
    return result


def encoder_codecs(encoders, kind='video'):
    """Codecs pour lesquels l'appareil a au moins un encodeur (ordre de la liste)."""
    seen = []
    for enc in (encoders or {}).get(kind, []):
        if enc.codec not in seen:
            seen.append(enc.codec)
    return seen


def encoders_for(encoders, codec, kind='video'):
    """Encodeurs d'un codec ('h264' pour 'auto', codec par défaut de scrcpy)."""
    codec = codec if codec not in ('', 'auto') else ('h264' if kind == 'video' else 'opus')
    return [e for e in (encoders or {}).get(kind, []) if e.codec == codec]


def list_error(text):
    """Première ligne « ERROR: » de la sortie (message pour l'utilisateur), sinon None."""
    for line in (text or '').splitlines():
        m = re.search(r'ERROR:\s*(.+)', line)
        if m:
            return m.group(1).strip()
    return None


# --- Recherche d'application par nom ---

def _fold(text):
    """Minuscules sans accents (recherche « Telephone » == « Téléphone »)."""
    text = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in text if not unicodedata.combining(c)).casefold()


def app_label(app):
    """Libellé d'une application dans la liste déroulante."""
    return f"{app.name} — {app.package}"


def filter_apps(apps, query, limit=None):
    """Applications dont le nom ou le package contient `query` (sans tenir compte des
    accents ni de la casse) ; celles dont le nom commence par la recherche en premier."""
    q = _fold(query).strip()
    if not q:
        result = list(apps)
    else:
        starts = [a for a in apps if _fold(a.name).startswith(q)]
        contains = [a for a in apps if a not in starts
                    and (q in _fold(a.name) or q in a.package.casefold())]
        result = starts + contains
    return result[:limit] if limit else result


def package_from_label(text, apps=()):
    """Texte saisi ou choisi -> valeur de --start-app : libellé « Nom — package » ->
    package ; nom exact d'une application connue -> son package ; sinon le texte tel quel
    (package, ou « ?nom » / « +package » de scrcpy)."""
    text = (text or '').strip()
    if ' — ' in text:
        return text.rsplit(' — ', 1)[1].strip()
    for app in apps:
        if _fold(app.name) == _fold(text):
            return app.package
    return text
