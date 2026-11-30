# -*- coding: utf-8 -*-
import pytest

from android_mirror.scrcpy_cmd import build_scrcpy_command, is_option_supported, parse_scrcpy_help

EXE = r"C:\scrcpy\scrcpy.exe"
SERIAL = '0A1B2C3D4E5F6G'


def defaults(**overrides):
    """Réglages par défaut tous désactivés (valeurs Python de ScrcpyGUI.config)."""
    s = dict(turn_screen_off=False, stay_awake=False, fullscreen=False, show_touches=False,
             no_audio=False, new_display=False, no_control=False, always_on_top=False,
             record_no_window=False, max_size='', bitrate='8M', max_fps='',
             video_source='display', camera_facing='back', audio_source='auto',
             new_display_size='', start_app='', keyboard='auto', mouse='auto',
             shortcut_mod='auto', ip_address='', record_path='')
    s.update(overrides)
    return s


def build(settings, serial=SERIAL, supported=None, **kw):
    cmd, messages = build_scrcpy_command(EXE, settings, serial=serial,
                                         supported_options=supported, version='3.3.4', **kw)
    assert cmd[0] == EXE
    return cmd[1:], messages


@pytest.mark.parametrize('opt', ['new-display', 'start-app', 'video-source', 'camera-facing',
                                 'keyboard', 'mouse', 'no-control', 'always-on-top', 'shortcut-mod',
                                 'no-window', 'record', 'video-bit-rate', 'audio-source'])
def test_help_contains(help_options, opt):
    assert opt in help_options


def test_parse_help_short_and_long():
    text = "Options:\n\n    -b, --video-bit-rate=value\n        Encode...\n    --always-on-top\n"
    assert parse_scrcpy_help(text) == {'video-bit-rate', 'always-on-top'}
    assert parse_scrcpy_help(None) == set()


def test_is_option_supported():
    assert is_option_supported('--anything', None)
    assert is_option_supported('--new-display=1920x1080', {'new-display'})
    assert not is_option_supported('--new-display', {'record'})
    assert is_option_supported(EXE, set())
    assert is_option_supported('-f', set())


def test_default(help_options):
    args, messages = build(defaults(), supported=help_options)
    assert args == ['--serial=0A1B2C3D4E5F6G', '--video-bit-rate=8M']
    assert messages == []


def test_no_serial():
    args, _ = build(defaults(), serial=None)
    assert args == ['--video-bit-rate=8M']


def test_classic_options_and_bitrate_8_to_8M(help_options):
    args, _ = build(defaults(turn_screen_off=True, stay_awake=True, fullscreen=True,
                             show_touches=True, max_size='1280', max_fps='60', bitrate='8'),
                    supported=help_options)
    assert args == ['--serial=0A1B2C3D4E5F6G', '--turn-screen-off', '--stay-awake', '--fullscreen',
                    '--show-touches', '--max-size=1280', '--video-bit-rate=8M', '--max-fps=60']


def test_camera_drops_control_options(help_options):
    args, messages = build(defaults(video_source='camera', camera_facing='front',
                                    turn_screen_off=True, stay_awake=True),
                           supported=help_options)
    assert '--video-source=camera' in args and '--camera-facing=front' in args
    assert '--turn-screen-off' not in args and '--stay-awake' not in args
    assert '--no-control' not in args
    assert any('Source caméra' in text and level == 'info' for text, level in messages)


def test_camera_mic_virtual_display_ignored(help_options):
    args, messages = build(defaults(video_source='camera', audio_source='mic', new_display=True),
                           supported=help_options)
    assert '--audio-source=mic' in args
    assert not any(a.startswith('--new-display') for a in args)
    assert ("Écran virtuel ignoré : incompatible avec la source caméra", 'warning') in messages


def test_no_audio_has_priority():
    args, _ = build(defaults(no_audio=True, audio_source='output'))
    assert '--no-audio' in args
    assert not any(a.startswith('--audio-source') for a in args)


def test_virtual_display_app_inputs_mod_on_top(help_options):
    s = defaults(new_display=True, new_display_size='1920x1080/420', start_app='+org.mozilla.firefox',
                 keyboard='uhid', mouse='aoa', shortcut_mod='lctrl', always_on_top=True)
    args, messages = build(s, supported=help_options)
    # AOA : uniquement en mode OTG sous Windows -> UHID (avec message)
    assert any('AOA' in m and 'OTG' in m for m, _ in messages)
    assert args == ['--serial=0A1B2C3D4E5F6G', '--video-bit-rate=8M', '--new-display=1920x1080/420',
                    '--start-app=+org.mozilla.firefox', '--keyboard=uhid', '--mouse=uhid',
                    '--shortcut-mod=lctrl', '--always-on-top']
    args, _ = build(s, supported=help_options, embedded=True)
    assert '--always-on-top' not in args


def test_invalid_virtual_display_size():
    args, messages = build(defaults(new_display=True, new_display_size='abc'))
    assert '--new-display' in args
    assert messages and messages[0][1] == 'warning' and '« abc »' in messages[0][0]


def test_invalid_start_app():
    args, messages = build(defaults(start_app='=firefox'))
    assert not any(a.startswith('--start-app') for a in args)
    assert messages == [("Nom d’application invalide : « =firefox »", 'warning')]


def test_read_only_drops_control_options(help_options):
    s = defaults(no_control=True, turn_screen_off=True, stay_awake=True, show_touches=True,
                 start_app='?firefox', keyboard='sdk')
    args, messages = build(s, supported=help_options,
                           extra_args=['--fullscreen', '--turn-screen-off', '--stay-awake'])
    assert args == ['--serial=0A1B2C3D4E5F6G', '--no-control', '--video-bit-rate=8M', '--fullscreen']
    assert messages[-1][0].startswith("Lecture seule : options ignorées --turn-screen-off")


def test_no_window_removes_sdk_mouse(help_options):
    args, _ = build(defaults(mouse='sdk'), supported=help_options, extra_args=['--no-window'])
    assert '--no-window' in args and '--mouse=sdk' not in args
    args, _ = build(defaults(mouse='uhid'), supported=help_options, extra_args=['--no-window'])
    assert '--mouse=uhid' in args


def test_unsupported_options_filtered(help_options):
    supported = help_options - {'new-display', 'always-on-top'}
    args, messages = build(defaults(new_display=True, always_on_top=True), supported=supported)
    assert not any(a.startswith('--new-display') or a == '--always-on-top' for a in args)
    assert messages == [("Options non supportées par scrcpy 3.3.4, ignorées : --new-display "
                         "--always-on-top", 'warning')]


def test_extra_args_duplicates_removed():
    args, _ = build(defaults(fullscreen=True, turn_screen_off=True),
                    extra_args=['--fullscreen', '--turn-screen-off', '--stay-awake'])
    assert args.count('--fullscreen') == 1 and args.count('--turn-screen-off') == 1
    assert args[-1] == '--stay-awake'


def test_record_path_with_spaces_single_argument():
    path = r"C:\Users\Moi\Mes Documents\Vidéos\scrcpy_20250101_120000.mp4"
    args, _ = build(defaults(), extra_args=[f"--record={path}", '--no-window'])
    assert f"--record={path}" in args
    assert args[-2:] == [f"--record={path}", '--no-window']
