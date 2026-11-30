# -*- coding: utf-8 -*-
"""Options avancées de scrcpy 5 : construction de la commande, combinaisons
incompatibles, gating par version de scrcpy / d'Android, persistance par profil."""
import os

import pytest

from android_mirror import capabilities, config, profiles, quickactions as qa
from android_mirror.scrcpy_cmd import (app_window_overrides, build_otg_command,
                                       build_scrcpy_command, is_package_name, parse_scrcpy_help)
from conftest import DATA
from test_scrcpy_cmd import EXE, SERIAL, defaults


@pytest.fixture(scope="module")
def help5():
    """Options de `scrcpy --help` (scrcpy 5.0.1, sortie réelle)."""
    with open(os.path.join(DATA, "scrcpy5_help.txt"), encoding="utf-8") as f:
        return parse_scrcpy_help(f.read())


def build(supported=None, extra=None, embedded=False, caps=None, version='5.0.1', **settings):
    cmd, messages = build_scrcpy_command(EXE, defaults(**settings), serial=SERIAL,
                                         extra_args=extra, embedded=embedded,
                                         supported_options=supported, version=version, caps=caps)
    return cmd[1:], messages


def caps(sdk, camera=True):
    return capabilities.DeviceCaps(sdk=sdk, release='', model='', tv=False, camera=camera,
                                   characteristics='')


# --- scrcpy 5.0.1 : toutes les options exposées existent ---

@pytest.mark.parametrize('opt', [
    'hwdec', 'flex-display', 'no-vd-system-decorations', 'keep-active', 'video-codec',
    'video-encoder', 'ignore-video-encoder-constraints', 'camera-torch', 'camera-zoom',
    'camera-size', 'camera-fps', 'camera-high-speed', 'display-id', 'crop',
    'capture-orientation', 'display-orientation', 'record-orientation', 'audio-codec',
    'audio-dup', 'audio-buffer', 'gamepad', 'otg', 'screen-off-timeout', 'power-off-on-close',
    'no-power-on', 'window-borderless', 'render-fit', 'no-window-aspect-ratio-lock',
    'background-color', 'list-apps', 'list-displays', 'list-cameras', 'list-camera-sizes',
    'list-encoders'])
def test_scrcpy5_help_contains(help5, opt):
    assert opt in help5


def test_defaults_add_nothing(help5):
    args, messages = build(help5)
    assert args == ['--serial=' + SERIAL, '--video-bit-rate=8M']
    assert messages == []


# --- Valeurs de chaque option ---

@pytest.mark.parametrize('settings, expected', [
    ({'hwdec': 'disabled'}, ['--hwdec=disabled']),
    ({'hwdec': 'd3d11va'}, ['--hwdec=d3d11va']),
    ({'hwdec': 'auto'}, []),
    ({'video_codec': 'h265'}, ['--video-codec=h265']),
    ({'video_codec': 'av1', 'video_encoder': 'c2.exynos.av1.encoder'},
     ['--video-codec=av1', '--video-encoder=c2.exynos.av1.encoder']),
    ({'ignore_video_encoder_constraints': True}, ['--ignore-video-encoder-constraints']),
    ({'display_id': '2'}, ['--display-id=2']),
    ({'crop': '1080:1200:0:600'}, ['--crop=1080:1200:0:600']),
    ({'capture_orientation': '@90'}, ['--capture-orientation=@90']),
    ({'capture_orientation': '@'}, ['--capture-orientation=@']),
    ({'display_orientation': 'flip0'}, ['--display-orientation=flip0']),
    ({'audio_codec': 'flac'}, ['--audio-codec=flac']),
    ({'audio_buffer': '100'}, ['--audio-buffer=100']),
    ({'gamepad': 'uhid'}, ['--gamepad=uhid']),
    ({'keep_active': True}, ['--keep-active']),
    ({'screen_off_timeout': '300'}, ['--screen-off-timeout=300']),
    ({'screen_off_timeout': '0'}, []),
    ({'power_off_on_close': True}, ['--power-off-on-close']),
    ({'no_power_on': True}, ['--no-power-on']),
    ({'window_borderless': True}, ['--window-borderless']),
    ({'no_window_aspect_ratio_lock': True}, ['--no-window-aspect-ratio-lock']),
    ({'render_fit': 'stretched'}, ['--render-fit=stretched']),
    ({'background_color': '#202020'}, ['--background-color=#202020']),
    ({'background_color': '#abc'}, ['--background-color=#abc']),
])
def test_option_values(help5, settings, expected):
    args, messages = build(help5, **settings)
    base = ['--serial=' + SERIAL, '--video-bit-rate=8M']
    assert [a for a in args if a not in base] == expected, args
    assert not [m for m in messages if m[1] == 'warning']


@pytest.mark.parametrize('key, value', [
    ('display_id', 'abc'), ('crop', '10:10'), ('background_color', 'red'),
    ('screen_off_timeout', '5 min'), ('audio_buffer', '-1'), ('video_encoder', 'a b;c'),
    ('camera_size', '1920'), ('camera_fps', 'max'), ('camera_zoom', 'x2')])
def test_invalid_values_ignored_with_warning(help5, key, value):
    args, messages = build(help5, video_source='camera', **{key: value})
    assert not any(value.replace(' ', '') in a for a in args)
    assert any(level == 'warning' and 'invalide' in text for text, level in messages)


def test_camera_options(help5):
    args, messages = build(help5, video_source='camera', camera_size='1920x1080',
                           camera_fps='60', camera_high_speed=True, camera_zoom='2.5',
                           camera_torch=True, max_size='1280')
    assert args[1:7] == ['--video-source=camera', '--camera-facing=back',
                         '--camera-size=1920x1080', '--camera-fps=60', '--camera-high-speed',
                         '--camera-zoom=2.5']
    assert '--camera-torch' in args
    # « Cannot specify both --camera-size and -m/--max-size »
    assert not any(a.startswith('--max-size') for a in args)
    assert any('Résolution max. ignorée' in m for m, _ in messages)


def test_camera_options_ignored_with_display_source(help5):
    args, _ = build(help5, camera_size='1920x1080', camera_fps='60', camera_zoom='2',
                    camera_torch=True, camera_high_speed=True)
    assert not any(a.startswith('--camera') for a in args)


def test_camera_high_speed_requires_fps(help5):
    args, messages = build(help5, video_source='camera', camera_high_speed=True)
    assert '--camera-high-speed' not in args
    assert any('haute vitesse' in m and lv == 'warning' for m, lv in messages)


def test_camera_size_keeps_max_size_when_absent(help5):
    args, _ = build(help5, video_source='camera', max_size='1280')
    assert '--max-size=1280' in args


# --- Combinaisons incompatibles ---

def test_camera_and_flex_display(help5):
    """« --new-display is only available with --video-source=display » : ni écran virtuel
    ni --flex-display / --no-vd-system-decorations avec la caméra."""
    args, messages = build(help5, video_source='camera', new_display=True, flex_display=True,
                           no_vd_system_decorations=True)
    assert not any(a.startswith(('--new-display', '--flex-display', '--no-vd')) for a in args)
    assert any('Écran virtuel ignoré' in m for m, _ in messages)


def test_flex_display_only_with_new_display(help5):
    """« -x/--flex-display can only be applied to displays created with --new-display »"""
    args, _ = build(help5, flex_display=True, no_vd_system_decorations=True)
    assert '--flex-display' not in args and '--no-vd-system-decorations' not in args
    args, _ = build(help5, new_display=True, new_display_size='1280x720', flex_display=True,
                    no_vd_system_decorations=True)
    assert args[2:] == ['--new-display=1280x720', '--flex-display', '--no-vd-system-decorations']


def test_flex_display_not_with_no_control(help5):
    """Vérifié sur le téléphone : « -n/--no-control is not compatible with -x/--flex-display »"""
    args, messages = build(help5, no_control=True, new_display=True, flex_display=True)
    assert '--new-display' in args and '--flex-display' not in args
    assert any('taille fixe' in m for m, _ in messages)


def test_flex_display_old_scrcpy_falls_back_to_fixed_display(help_options):
    """scrcpy 3.3.4 n'a pas --flex-display : écran virtuel fixe (message info)."""
    args, messages = build(help_options, version='3.3.4', new_display=True, flex_display=True)
    assert '--new-display' in args and '--flex-display' not in args
    assert any('redimensionnable non pris en charge par scrcpy 3.3.4' in m and lv == 'info'
               for m, lv in messages)
    assert not any('non supportées' in m for m, _ in messages)


def test_display_id_incompatible(help5):
    # « Cannot specify both --display-id and --new-display »
    args, messages = build(help5, display_id='2', new_display=True)
    assert '--display-id=2' not in args and '--new-display' in args
    assert any('écran virtuel est créé' in m for m, _ in messages)
    # « --display-id is only available with --video-source=display »
    args, _ = build(help5, display_id='2', crop='10:10:0:0', video_source='camera')
    assert not any(a.startswith(('--display-id', '--crop')) for a in args)


def test_keep_active_replaces_stay_awake(help5):
    args, messages = build(help5, keep_active=True, stay_awake=True)
    assert '--keep-active' in args and '--stay-awake' not in args
    assert any('Garder l’écran allumé' in m for m, _ in messages)
    # Aussi quand --stay-awake vient du mode présentation
    args, _ = build(help5, keep_active=True,
                    extra=['--fullscreen', '--turn-screen-off', '--stay-awake'])
    assert '--stay-awake' not in args and '--turn-screen-off' in args


def test_no_control_drops_control_options(help5):
    """« Cannot keep device active / request power off on close if control is disabled »"""
    args, messages = build(help5, no_control=True, keep_active=True, power_off_on_close=True,
                           gamepad='uhid', start_app='org.example', screen_off_timeout='60',
                           no_power_on=True)
    assert '--no-control' in args
    for opt in ('--keep-active', '--power-off-on-close', '--gamepad=uhid', '--start-app'):
        assert not any(a.startswith(opt) for a in args), opt
    # Sans besoin du contrôle : conservées
    assert '--screen-off-timeout=60' in args and '--no-power-on' in args
    assert any('Lecture seule' in m for m, _ in messages)


def test_audio_dup_forces_playback(help5):
    args, messages = build(help5, audio_dup=True, audio_source='mic')
    assert '--audio-source=playback' in args and '--audio-dup' in args
    assert '--audio-source=mic' not in args
    assert any('Lecture' in m for m, _ in messages)


def test_audio_options_dropped_without_audio(help5):
    """« --audio-dup not supported if audio is disabled »"""
    args, _ = build(help5, no_audio=True, audio_dup=True, audio_codec='aac', audio_buffer='100')
    assert '--no-audio' in args
    assert not any(a.startswith(('--audio-dup', '--audio-codec', '--audio-buffer')) for a in args)


def test_raw_audio_not_recorded_in_mp4(help5):
    """« Recording to MP4 container does not support RAW audio »"""
    args, messages = build(help5, audio_codec='raw', extra=['--record=C:\\v\\a.mp4'])
    assert '--audio-codec=raw' not in args
    assert any('RAW' in m and lv == 'warning' for m, lv in messages)
    args, _ = build(help5, audio_codec='raw', extra=['--record=C:\\v\\a.mkv'])
    assert '--audio-codec=raw' in args


def test_vp8_not_recorded_in_mp4(help5):
    """« Recording to MP4 container does not support VP8 video » (scrcpy 5.0.1)"""
    args, messages = build(help5, video_codec='vp8', extra=['--record=C:\\v\\a.MP4'])
    assert '--video-codec=vp8' not in args
    assert any('VP8' in m and lv == 'warning' for m, lv in messages)
    args, _ = build(help5, video_codec='vp8', extra=['--record=C:\\v\\a.mkv'])
    assert '--video-codec=vp8' in args
    args, _ = build(help5, video_codec='vp9', extra=['--record=C:\\v\\a.mp4'])
    assert '--video-codec=vp9' in args


def test_hwdec_dropped_without_video_playback(help5):
    """« Hardware decoding requires video playback » (enregistrement sans fenêtre)"""
    args, _ = build(help5, hwdec='d3d11va', extra=['--record=a.mkv', '--no-window'])
    assert '--hwdec=d3d11va' not in args
    args, _ = build(help5, hwdec='disabled', extra=['--record=a.mkv', '--no-window'])
    assert '--hwdec=disabled' in args
    args, _ = build(help5, hwdec='d3d11va', extra=['--record=a.mkv'])
    assert '--hwdec=d3d11va' in args


def test_crop_not_with_flex_display(help5):
    """« --crop is not compatible with -x/--flex-display »"""
    args, messages = build(help5, new_display=True, flex_display=True, crop='100:100:0:0')
    assert '--flex-display' in args
    assert not any(a.startswith('--crop') for a in args)
    assert any('Recadrage' in m for m, _ in messages)
    # Écran virtuel fixe (lecture seule) : le recadrage reste possible
    args, _ = build(help5, new_display=True, flex_display=True, no_control=True,
                    crop='100:100:0:0')
    assert '--crop=100:100:0:0' in args


def test_record_orientation_only_when_recording(help5):
    args, _ = build(help5, record_orientation='90')
    assert not any(a.startswith('--record-orientation') for a in args)
    args, _ = build(help5, record_orientation='90', extra=['--record=a.mp4'])
    assert '--record-orientation=90' in args


def test_embedded_window_options(help5):
    """Miroir intégré : bordures et proportions gérées par l'application."""
    args, _ = build(help5, embedded=True, window_borderless=True,
                    no_window_aspect_ratio_lock=True, render_fit='letterbox',
                    background_color='#111')
    assert '--window-borderless' not in args and '--no-window-aspect-ratio-lock' not in args
    assert '--render-fit=letterbox' in args and '--background-color=#111' in args


# --- Gating par version de scrcpy ---

def test_old_scrcpy_filters_new_options(help_options):
    """scrcpy 3.3.4 : options de scrcpy 5 retirées avec un avertissement unique."""
    args, messages = build(help_options, version='3.3.4', hwdec='disabled', keep_active=True,
                           render_fit='stretched', background_color='#000',
                           no_window_aspect_ratio_lock=True,
                           ignore_video_encoder_constraints=True, video_codec='h265')
    for opt in ('--hwdec', '--keep-active', '--render-fit', '--background-color',
                '--no-window-aspect-ratio-lock', '--ignore-video-encoder-constraints'):
        assert not any(a.startswith(opt) for a in args), opt
    assert '--video-codec=h265' in args  # existe déjà en 3.3.4
    warnings = [m for m, lv in messages if lv == 'warning']
    assert len(warnings) == 1 and 'scrcpy 3.3.4' in warnings[0] and '--hwdec' in warnings[0]


def test_unknown_options_set_allows_everything():
    args, messages = build(None, hwdec='disabled', keep_active=True)
    assert '--hwdec=disabled' in args and '--keep-active' in args
    assert messages == []


# --- Gating par version d'Android ---

def test_audio_dup_requires_android_13(help5):
    args, messages = build(help5, caps=caps(31), audio_dup=True)
    assert '--audio-dup' not in args and '--audio-source=playback' not in args
    assert any('android 13' in m.lower() for m, _ in messages)
    args, _ = build(help5, caps=caps(33), audio_dup=True)
    assert '--audio-dup' in args


def test_gamepad_uhid_old_android(help5):
    args, messages = build(help5, caps=caps(26), gamepad='uhid')
    assert not any(a.startswith('--gamepad') for a in args)
    assert any('Manette UHID' in m for m, _ in messages)


def test_gamepad_aoa_converted(help5):
    args, messages = build(help5, gamepad='aoa')
    assert '--gamepad=uhid' in args
    assert any('Manette AOA' in m and 'OTG' in m for m, _ in messages)


def test_flex_display_android_9_dropped(help5):
    args, _ = build(help5, caps=caps(28), new_display=True, flex_display=True)
    assert not any(a.startswith(('--new-display', '--flex-display')) for a in args)


def test_feature_gates_unchanged_keys():
    assert set(capabilities.feature_gates(caps(33))) == {'audio', 'playback', 'camera',
                                                         'new_display', 'uhid'}


# --- Application dans sa fenêtre ---

def test_app_window_overrides(help5):
    s = defaults(video_source='camera', display_id='2', crop='1:1:0:0')
    s.update(app_window_overrides('org.mozilla.firefox'))
    cmd, messages = build_scrcpy_command(EXE, s, serial=SERIAL, supported_options=help5,
                                         extra_args=['--window-title=Firefox'])
    assert cmd[1:] == ['--serial=' + SERIAL, '--video-bit-rate=8M', '--new-display',
                       '--flex-display', '--start-app=org.mozilla.firefox',
                       '--window-title=Firefox']
    assert messages == []


@pytest.mark.parametrize('typed, expected', [
    ('org.mozilla.firefox', 'org.mozilla.firefox'), ('Firefox', '?Firefox'),
    ('+Google Maps', '+?Google Maps'), ('?chrome', '?chrome'), ('+?chrome', '+?chrome')])
def test_start_app_name_uses_scrcpy_search(help5, typed, expected):
    args, _ = build(help5, start_app=typed)
    assert f'--start-app={expected}' in args


def test_is_package_name():
    assert is_package_name('org.mozilla.firefox')
    assert not is_package_name('?firefox') and not is_package_name('Firefox')


# --- Mode OTG ---

def test_otg_command_keeps_only_compatible_options(help5):
    s = defaults(video_codec='h265', hwdec='disabled', max_size='1024', no_audio=True,
                 audio_codec='flac', video_source='camera', keep_active=True, gamepad='uhid',
                 shortcut_mod='lctrl', always_on_top=True, keyboard='uhid', mouse='uhid')
    cmd, messages = build_otg_command(EXE, s, serial=SERIAL, supported_options=help5,
                                      version='5.0.1')
    # « In OTG mode, --gamepad only supports aoa or disabled »
    assert cmd == [EXE, '--otg', '--serial=' + SERIAL, '--gamepad=aoa', '--shortcut-mod=lctrl',
                   '--always-on-top']
    assert messages == []


def test_otg_wifi_serial_ignored_and_unsupported():
    cmd, messages = build_otg_command(EXE, defaults(), serial='192.168.1.5:5555')
    assert cmd == [EXE, '--otg']
    assert any('USB uniquement' in m for m, _ in messages)
    cmd, messages = build_otg_command(EXE, defaults(), supported_options={'record'},
                                      version='1.0')
    assert cmd is None and messages[0][1] == 'error'


# --- Persistance (config.ini et profils) ---

def test_advanced_settings_roundtrip(tmp_path):
    path = str(tmp_path / 'config.ini')
    s = {k: False for k in config.BOOL_SETTINGS}
    s.update({k: '' for k in config.STR_SETTINGS})
    s.update(config.ADVANCED_DEFAULTS)
    s.update(hwdec='disabled', video_codec='av1', camera_zoom='2.5', keep_active=True,
             gamepad='uhid', capture_orientation='@90', background_color='#123456',
             video_source='display', camera_facing='back', audio_source='auto',
             keyboard='auto', mouse='auto', shortcut_mod='auto', render_fit='unscaled')
    config.write_settings(path, s, record_path='', last_ip='', recent_ips=[])
    values = config.read_settings(path, str(tmp_path))
    for key in config.ADVANCED_DEFAULTS:
        assert values[key] == s[key], key


def test_invalid_advanced_choice_ignored(tmp_path):
    path = tmp_path / 'config.ini'
    path.write_text("[settings]\nhwdec = vaapi\nvideo_codec = mpeg2\ngamepad = aoa\n"
                    "render_fit = letterbox\n", encoding='utf-8')
    values = config.read_settings(str(path), str(tmp_path))
    assert 'hwdec' not in values and 'video_codec' not in values   # Linux / inconnu
    assert values['gamepad'] == 'uhid' and values['render_fit'] == 'letterbox'


def test_profile_settings_split():
    """Options du téléphone par appareil ; décodage et fenêtre (PC) globaux."""
    for key in ('flex_display', 'keep_active', 'video_codec', 'camera_zoom', 'display_id',
                'audio_dup', 'gamepad', 'screen_off_timeout', 'capture_orientation'):
        assert key in profiles.PROFILE_SETTINGS, key
    for key in config.ADVANCED_GLOBAL:
        assert key not in profiles.PROFILE_SETTINGS, key
    assert set(config.ADVANCED_DEFAULTS) <= set(config.BOOL_SETTINGS + config.STR_SETTINGS)


def test_profile_persistence(tmp_path):
    path = str(tmp_path / 'config.ini')
    store = profiles.ProfileStore()
    store.create('SERIAL1', model='Pixel 7')
    store.get('SERIAL1').settings.update(keep_active=True, video_codec='h265',
                                         camera_zoom='3', display_id='2', gamepad='uhid',
                                         capture_orientation='@0', flex_display=True)
    store.create('SERIAL2', model='Tab')
    store.get('SERIAL2').settings.update(video_codec='bogus')
    store.save(path)
    loaded = profiles.ProfileStore().load(path)
    s1 = loaded.get('SERIAL1').settings
    assert s1['keep_active'] is True and s1['flex_display'] is True
    assert (s1['video_codec'], s1['camera_zoom'], s1['display_id'], s1['gamepad'],
            s1['capture_orientation']) == ('h265', '3', '2', 'uhid', '@0')
    assert 'video_codec' not in loaded.get('SERIAL2').settings  # valeur inconnue ignorée


# --- Commandes de la caméra (panneau de commandes) ---

def test_camera_quick_actions():
    ids = [a.id for a in qa.actions_for(None, camera=True)]
    assert ids[-3:] == ['torch', 'zoom_out', 'zoom_in']
    assert 'torch' not in [a.id for a in qa.actions_for(None)]
    tv = capabilities.DeviceCaps(sdk=30, release='', model='', tv=True, camera=False,
                                 characteristics='')
    assert 'torch' not in [a.id for a in qa.actions_for(tv, camera=True)]
    for action in qa.CAMERA_ACTIONS:
        assert qa.needs_mirror(action) and qa.needs_control(action)
        assert action.icon in __import__('android_mirror.theme', fromlist=['ICONS']).ICONS
    assert qa.torch_shortcut(False) == ('T', False)
    assert qa.torch_shortcut(True) == ('T', True)


def test_zoom_key_messages_arrow_extended():
    msgs = qa.key_messages('lctrl', 'UP')
    assert [m[1] for m in msgs] == [qa.VK_CONTROL, 0x26, 0x26, qa.VK_CONTROL]
    down = msgs[1][2]
    assert (down >> 16) & 0xFF == 0x48 and down & (1 << 24)   # scancode, touche étendue
    t = qa.key_messages('lalt', 'T', shift=True)
    assert [m[1] for m in t] == [qa.VK_MENU, qa.VK_SHIFT, ord('T'), ord('T'), qa.VK_SHIFT,
                                 qa.VK_MENU]
    assert (t[2][2] >> 16) & 0xFF == 0x14
