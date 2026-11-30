# -*- coding: utf-8 -*-
import os

from android_mirror import config


def all_settings(**overrides):
    s = {k: False for k in config.BOOL_SETTINGS}
    s.update(config.ADVANCED_DEFAULTS)
    s.update(max_size='', bitrate='8M', max_fps='', video_source='display', camera_facing='back',
             audio_source='auto', new_display_size='', start_app='', keyboard='auto', mouse='auto',
             shortcut_mod='auto')
    s.update(overrides)
    return s


def test_roundtrip(tmp_path):
    path = str(tmp_path / 'config.ini')
    rec = str(tmp_path / 'videos')
    s = all_settings(fullscreen=True, show_touches=True, no_audio=True, max_fps='30',
                     video_source='camera', keyboard='uhid', start_app='com.example.app',
                     new_display_size='1280x720')
    config.write_settings(path, s, record_path=rec, last_ip='192.168.1.10',
                          recent_ips=['192.168.1.10', '10.0.0.5'])
    values = config.read_settings(path, str(tmp_path))
    for key in config.BOOL_SETTINGS + config.STR_SETTINGS:
        assert values[key] == s[key], key
    assert values['last_ip'] == '192.168.1.10'
    assert values['recent_ips'] == ['192.168.1.10', '10.0.0.5']
    assert values['record_path'] == rec


def test_missing_file_returns_nothing(tmp_path):
    assert config.read_settings(str(tmp_path / 'absent.ini'), str(tmp_path)) == {}
    assert config.read_window_geometry(str(tmp_path / 'absent.ini')) is None


def test_invalid_choice_ignored_and_bitrate_fixed(tmp_path):
    path = tmp_path / 'config.ini'
    path.write_text("[settings]\nkeyboard = bogus\nbitrate = 16\nmouse = aoa\n"
                    "record_path = enregistrements\nrecent_ips = a, b,,c,d,e,f\n", encoding='utf-8')
    values = config.read_settings(str(path), str(tmp_path))
    assert 'keyboard' not in values
    assert values['mouse'] == 'uhid'  # AOA (OTG uniquement sous Windows) -> UHID
    assert values['bitrate'] == '16M'
    assert values['record_path'] == os.path.join(str(tmp_path), 'enregistrements')
    assert values['recent_ips'] == ['a', 'b', 'c', 'd', 'e']


def test_migration_old_format_bitrate(tmp_path):
    path = tmp_path / 'config.ini'
    path.write_text("TURN_SCREEN_OFF=true\nBITRATE=8\nLAST_IP=192.168.0.2\n", encoding='utf-8')
    config.migrate_old_config(str(path))
    text = path.read_text(encoding='utf-8')
    assert 'bitrate = 8M' in text
    assert 'last_ip = 192.168.0.2' in text
    assert config.read_window_geometry(str(path)) == '750x700'
    assert config.read_settings(str(path), str(tmp_path))['bitrate'] == '8M'


def test_migration_skips_ini(tmp_path):
    path = tmp_path / 'config.ini'
    original = "[settings]\nbitrate = 4M\n"
    path.write_text(original, encoding='utf-8')
    config.migrate_old_config(str(path))
    assert path.read_text(encoding='utf-8') == original


def test_window_geometry_keeps_settings(tmp_path):
    path = str(tmp_path / 'config.ini')
    config.write_settings(path, all_settings(stay_awake=True), record_path='', last_ip='',
                          recent_ips=[])
    config.write_window_geometry(path, '1000x800+10+20')
    assert config.read_window_geometry(path) == '1000x800+10+20'
    assert config.read_settings(path, str(tmp_path))['stay_awake'] is True
    # puis les reglages conservent la geometrie
    config.write_settings(path, all_settings(), record_path='', last_ip='', recent_ips=[])
    assert config.read_window_geometry(path) == '1000x800+10+20'


def test_allowed_values():
    assert config.allowed_values('keyboard') == ['auto', 'sdk', 'uhid']
    assert config.normalize_value('mouse', 'aoa') == 'uhid'
    assert config.normalize_value('max_size', 'aoa') == 'aoa'
    assert config.allowed_values('max_size') is None
