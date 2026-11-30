# -*- coding: utf-8 -*-
"""Analyse des listes de scrcpy --list-* (sorties réelles de scrcpy 5.0.1 sur un Pixel 7
Android 17, serial anonymisé, applications utilisateur réduites à quelques exemples)."""
import os

import pytest

from android_mirror import device_lists as dl
from conftest import DATA


def read(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return f.read()


def test_list_command():
    assert dl.list_command('scrcpy.exe', 'apps', 'ABC') == ['scrcpy.exe', '--serial=ABC',
                                                           '--list-apps']
    assert dl.list_command('scrcpy.exe', 'camera_sizes') == ['scrcpy.exe', '--list-camera-sizes']


def test_parse_apps_real_output():
    apps = dl.parse_list_apps(read('list_apps.txt'))
    assert len(apps) == 37
    by_pkg = {a.package: a for a in apps}
    assert by_pkg['com.android.chrome'] == dl.App("Chrome", 'com.android.chrome', True)
    assert by_pkg['com.google.android.dialer'].name == "Téléphone"
    assert by_pkg['com.google.android.play.games'].system is False
    # Nom trop long : package sur la ligne suivante
    scribe = by_pkg['com.google.audio.hearing.visualization.accessibility.scribe']
    assert scribe.name == "Transcription instantanée et Notifications de sons" and scribe.system
    # Même nom, deux packages
    assert len([a for a in apps if a.name == "Bloc-notes"]) == 2
    names = [a.name for a in apps]
    assert names == sorted(names, key=dl._fold)
    # Lignes d'en-tête (INFO, [server]…) ignorées
    assert not any('scrcpy' in a.package for a in apps)


def test_filter_apps_accents_case_nbsp():
    apps = dl.parse_list_apps(read('list_apps.txt'))
    assert [a.package for a in dl.filter_apps(apps, 'tele')] == ['com.google.android.dialer']
    assert [a.name for a in dl.filter_apps(apps, 'google tv')] == ["Google\xa0TV"]
    # Nom qui commence par la recherche d'abord, puis nom ou package qui la contient
    found = dl.filter_apps(apps, 'photo')
    assert found[0].name == "Appareil photo" or found[0].name.lower().startswith('photo')
    assert dl.filter_apps(apps, 'chrome')[0].package == 'com.android.chrome'
    assert len(dl.filter_apps(apps, '', limit=5)) == 5
    assert dl.filter_apps(apps, 'zzzz') == []


def test_package_from_label():
    apps = [dl.App("Firefox", 'org.mozilla.firefox', False)]
    assert dl.package_from_label("Firefox — org.mozilla.firefox", apps) == 'org.mozilla.firefox'
    assert dl.package_from_label("firefox", apps) == 'org.mozilla.firefox'
    assert dl.package_from_label("+?chrome", apps) == '+?chrome'
    assert dl.package_from_label("  ", apps) == ''


def test_parse_displays_real_output():
    assert dl.parse_list_displays(read('list_displays.txt')) == [dl.Display(0, '1080x2400')]
    text = "[server] INFO: List of displays:\n    --display-id=0    (1080x2400)\n" \
           "    --display-id=2    (1920x1080)\n"
    assert [d.id for d in dl.parse_list_displays(text)] == [0, 2]


def test_parse_cameras_real_output():
    """« fps={15, 30, 60}, zoom-range=[0,67, 8] » : décimale française du téléphone."""
    cams = dl.parse_list_cameras(read('list_cameras.txt'))
    assert cams == [dl.Camera('0', 'back', '4080x3072', [15, 30, 60], (0.67, 8.0)),
                    dl.Camera('1', 'front', '3440x2448', [15, 24, 30], (0.9, 10.0))]


@pytest.mark.parametrize('details, zoom', [
    ("back, 4080x3072, fps=[15, 30], zoom-range=[0.67, 8.0]", (0.67, 8.0)),
    ("front, 3264x2448, fps=[15, 30]", None),
    ("back, 4080x3072, fps={30}, zoom-range=[1, 1]", None)])
def test_parse_cameras_formats(details, zoom):
    cams = dl.parse_list_cameras(f"    --camera-id=0    ({details})\n")
    assert cams[0].zoom == zoom and cams[0].fps


def test_parse_camera_sizes_real_output():
    sizes = dl.parse_list_camera_sizes(read('list_camera_sizes.txt'))
    assert set(sizes) == {'0', '1'}
    back, front = sizes['0'], sizes['1']
    assert back['facing'] == 'back' and front['facing'] == 'front'
    assert len(back['sizes']) == 32 and '1920x1080' in back['sizes']
    assert back['high_speed'] == [('1280x720', [120, 240]), ('1920x1080', [120, 240])]
    assert len(front['sizes']) == 27 and front['high_speed'] == []


def test_parse_encoders_real_output():
    enc = dl.parse_list_encoders(read('list_encoders.txt'))
    assert len(enc['video']) == 12 and len(enc['audio']) == 6
    assert enc['video'][0] == dl.Encoder('h264', 'c2.exynos.h264.encoder', 'hw')
    assert dl.encoder_codecs(enc) == ['h264', 'h265', 'av1', 'vp8', 'vp9']
    assert dl.encoder_codecs(enc, 'audio') == ['opus', 'aac', 'flac']
    assert [e.name for e in dl.encoders_for(enc, 'h265')] == ['c2.exynos.hevc.encoder',
                                                               'c2.android.hevc.encoder']
    assert dl.encoders_for(enc, 'auto')[0].codec == 'h264'      # H.264 par défaut


def test_list_error():
    assert dl.list_error("scrcpy 5.0.1\nERROR: Could not find any ADB device\n") == \
        "Could not find any ADB device"
    assert dl.list_error(read('list_displays.txt')) is None
    assert dl.parse_list_apps("ERROR: Could not find any ADB device") == []
