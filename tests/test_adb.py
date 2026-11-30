# -*- coding: utf-8 -*-
import os

import pytest

from android_mirror.adb import adb_command, format_device, parse_adb_devices, parse_ip_route
from conftest import ADB_SAMPLE


@pytest.fixture(scope="module")
def entries():
    return parse_adb_devices(ADB_SAMPLE)


def test_parse_ignores_header_and_daemon_lines(entries):
    assert [e['serial'] for e in entries] == [
        '0A1B2C3D4E5F6G', '192.168.1.50:5555', 'adb-R5CT-abc._adb-tls-connect._tcp',
        'ZY22ABC', 'emulator-5554']


def test_parse_usb_model(entries):
    assert entries[0] == {'serial': '0A1B2C3D4E5F6G', 'state': 'device',
                          'model': 'Pixel 7', 'transport': 'usb'}


def test_parse_wifi_ip(entries):
    assert entries[1]['transport'] == 'wifi'
    assert entries[1]['model'] == 'Galaxy S21'


def test_parse_wifi_mdns(entries):
    assert entries[2]['transport'] == 'wifi'
    assert entries[2]['state'] == 'device'


def test_parse_unauthorized(entries):
    assert entries[3]['state'] == 'unauthorized'
    assert entries[3]['transport'] == 'usb'
    assert entries[3]['model'] == ''


def test_parse_emulator_offline(entries):
    assert entries[4]['transport'] == 'emulateur'
    assert entries[4]['state'] == 'offline'


def test_parse_empty_and_no_permissions():
    assert parse_adb_devices('') == []
    assert parse_adb_devices(None) == []
    assert parse_adb_devices("List of devices attached\n\n") == []
    [e] = parse_adb_devices("ABC123 no permissions (user in plugdev group); see ...\n")
    assert e['state'] == 'no permissions'


def test_format_device_usb(entries):
    assert format_device(entries[0]) == "Pixel 7 · 0A1B2C3D4E5F6G (USB)"


def test_format_device_states(entries):
    assert format_device(entries[3]) == "ZY22ABC (USB) [non autorisé]"
    assert format_device(entries[4]) == "emulator-5554 (Émulateur) [hors ligne]"
    assert format_device(entries[1]) == "Galaxy S21 · 192.168.1.50:5555 (Wi-Fi)"


def test_ip_route_prefers_wlan():
    out = ("10.0.0.0/8 dev rmnet0 proto kernel scope link src 10.20.30.40\n"
           "192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.42\n")
    assert parse_ip_route(out) == '192.168.1.42'


def test_ip_route_without_wlan_and_invalid():
    assert parse_ip_route("10.0.0.0/8 dev rmnet0 scope link src 10.20.30.40\n") == '10.20.30.40'
    assert parse_ip_route("x dev wlan0 src pasuneip\nfoo src\n") is None
    assert parse_ip_route('') is None
    assert parse_ip_route(None) is None


def test_adb_command(tmp_path):
    assert adb_command(str(tmp_path), 'devices', '-l', serial=False) == ['adb', 'devices', '-l']
    assert adb_command(str(tmp_path), 'tcpip', '5555', serial='SER') == ['adb', '-s', 'SER', 'tcpip', '5555']
    (tmp_path / 'adb.exe').write_bytes(b'')
    assert adb_command(str(tmp_path), 'usb', serial=None) == [os.path.join(str(tmp_path), 'adb.exe'), 'usb']
