# -*- coding: utf-8 -*-
"""Commandes adb et analyse de leurs sorties (fonctions pures)."""

import ipaddress
import os


def adb_command(scrcpy_dir, *args, serial=None):
    """Commande adb en liste d'arguments (chemin absolu si adb.exe est dans scrcpy_dir,
    pas de shell). `-s serial` seulement si serial est non vide."""
    adb = os.path.join(scrcpy_dir, 'adb.exe')
    if not os.path.exists(adb):
        adb = 'adb'
    return [adb] + (['-s', serial] if serial else []) + list(args)


def parse_adb_devices(output):
    """Analyse la sortie de `adb devices -l` -> liste de dicts
    {serial, state, model, transport}. Ignore l'en-tete et les lignes '* daemon ...'."""
    entries = []
    for raw in (output or '').splitlines():
        line = raw.strip()
        if not line or line.startswith('*') or line.lower().startswith('list of devices'):
            continue
        # Format: "<serial> <etat> product:x model:Pixel_7 device:y transport_id:1"
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state == 'no' and len(parts) > 2 and parts[2] == 'permissions':
            state = 'no permissions'
        props = {}
        for token in parts[2:]:
            key, sep, value = token.partition(':')
            if sep:
                props[key] = value
        model = props.get('model', '').replace('_', ' ')
        if serial.startswith('emulator-'):
            transport = 'emulateur'
        elif ':' in serial or '._adb-tls-connect' in serial or serial.startswith('adb-'):
            transport = 'wifi'
        else:
            transport = 'usb'
        entries.append({'serial': serial, 'state': state, 'model': model, 'transport': transport})
    return entries


def format_device(entry):
    """Libelle affiche, ex. 'Pixel 7 · R58N12ABCDE (USB)'."""
    states = {'unauthorized': 'non autorisé', 'offline': 'hors ligne',
              'authorizing': 'autorisation…', 'no permissions': 'sans permission'}
    transports = {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulateur': 'Émulateur'}
    label = f"{entry['model']} · {entry['serial']}" if entry['model'] else entry['serial']
    label += f" ({transports.get(entry['transport'], entry['transport'])})"
    if entry['state'] != 'device':
        label += f" [{states.get(entry['state'], entry['state'])}]"
    return label


def parse_ip_route(output):
    """IP du téléphone d'après `adb shell ip route` (interface wlan prioritaire), ou None.
    Ligne type: "192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.42"."""
    found = []
    for line in (output or '').splitlines():
        parts = line.split()
        if 'src' in parts and parts.index('src') + 1 < len(parts):
            candidate = parts[parts.index('src') + 1]
            try:
                ipaddress.ip_address(candidate)
            except ValueError:
                continue
            found.append((0 if 'wlan' in line else 1, candidate))
    if found:
        return sorted(found)[0][1]
    return None


def connect_succeeded(output):
    """True si la sortie de `adb connect` indique une connexion (« connected to »,
    « already connected to »), False pour « failed to connect », « cannot connect »…"""
    low = (output or '').lower()
    return 'connected' in low and 'cannot' not in low and 'failed' not in low
