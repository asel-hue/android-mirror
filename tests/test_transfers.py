# -*- coding: utf-8 -*-
"""Transferts (APK / fichiers / dossiers) : classement, commandes adb, file d'attente,
et file reelle de ScrcpyGUI avec adb mocke (aucune commande vers un telephone)."""
import os
import subprocess
import threading

import pytest

from android_mirror import transfers
from conftest import ADB_SAMPLE, pump


@pytest.fixture
def files(tmp_path):
    base = tmp_path / "Mes fichiers éàç"
    base.mkdir()
    made = {}
    for name in ("Appli été.apk", "APP.APK", "bundle.apks", "pack.XAPK", "photo 1.jpg", "notes"):
        p = base / name
        p.write_bytes(b"x")
        made[name] = str(p)
    d = base / "Dossier à envoyer"
    d.mkdir()
    (d / "a.txt").write_text("a")
    made['dir'] = str(d)
    made['missing'] = str(base / "absent.apk")
    return made


def test_classify(files):
    assert transfers.classify(files["Appli été.apk"]) == 'apk'
    assert transfers.classify(files["APP.APK"]) == 'apk'
    assert transfers.classify(files["bundle.apks"]) == 'split'
    assert transfers.classify(files["pack.XAPK"]) == 'split'
    assert transfers.classify(files["photo 1.jpg"]) == 'file'
    assert transfers.classify(files["notes"]) == 'file'
    assert transfers.classify(files['dir']) == 'dir'
    assert transfers.classify(files['missing']) == 'missing'


def test_build_command_spaces_and_accents(tmp_path, files):
    scrcpy = str(tmp_path / "scr cpy")
    os.makedirs(scrcpy)
    open(os.path.join(scrcpy, 'adb.exe'), 'w').close()
    adb_exe = os.path.join(scrcpy, 'adb.exe')
    apk = files["Appli été.apk"]
    assert transfers.build_command(scrcpy, 'R58N', 'apk', apk) == [
        adb_exe, '-s', 'R58N', 'install', '-r', apk]
    assert transfers.build_command(scrcpy, '192.168.1.5:5555', 'file', files["photo 1.jpg"]) == [
        adb_exe, '-s', '192.168.1.5:5555', 'push', files["photo 1.jpg"], '/sdcard/Download/']
    assert transfers.build_command(scrcpy, 'R58N', 'dir', files['dir'])[-2:] == [
        files['dir'], '/sdcard/Download/']
    # argument unique (liste, pas de shell) : la commande Windows cite le chemin a espaces
    line = subprocess.list2cmdline(transfers.build_command(scrcpy, 'R58N', 'apk', apk))
    assert f'"{apk}"' in line
    with pytest.raises(ValueError):
        transfers.build_command(scrcpy, 'R58N', 'split', files["bundle.apks"])


def test_result_ok():
    assert transfers.result_ok('apk', 0, "Performing Streamed Install\nSuccess")
    assert not transfers.result_ok('apk', 0, "Failure [INSTALL_FAILED_VERSION_DOWNGRADE]")
    assert not transfers.result_ok('apk', 1, "Success")
    assert transfers.result_ok('file', 0, "1 file pushed")
    assert not transfers.result_ok('dir', 1, "")
    assert transfers.last_line("a\nadb: error: no space\n", 1) == "adb: error: no space"
    assert transfers.last_line("", 3) == "code 3"


def test_queue_progress_and_summary(files):
    q = transfers.TransferQueue()
    skipped = q.add([files["Appli été.apk"], files["bundle.apks"], files["photo 1.jpg"],
                     files['missing'], files['dir']], 'S1')
    assert [n for n, _ in skipped] == ["bundle.apks", "absent.apk"]
    assert "format non supporté" in skipped[0][1]
    assert q.total == 3 and q.busy
    assert q.next() == ('apk', files["Appli été.apk"], 'S1')
    assert q.next() is None                     # un seul element a la fois
    assert q.progress_text() == "Installation 1/3 : Appli été.apk…"
    q.finish_current(True)
    q.next()
    assert q.progress_text(" vers /sdcard/Download/") == "Envoi 2/3 : photo 1.jpg vers /sdcard/Download/…"
    assert q.summary() is None                  # lot en cours
    q.add([files["notes"]], 'S1')               # ajout pendant le lot : total augmente
    q.finish_current(False, "no space")
    assert q.next()[0] == 'dir'
    assert q.progress_text() == "Envoi 3/4 : Dossier à envoyer…"
    q.finish_current(True)
    q.next()
    q.finish_current(True)
    assert q.next() is None and not q.busy
    level, text = q.summary()
    assert level == 'warning'
    assert text == ("Transferts terminés : 3 réussi(s) ; 1 échec(s) : photo 1.jpg ; "
                    "2 ignoré(s) : bundle.apks, absent.apk")
    assert q.total == 0 and q.ok == [] and q.skipped == []


def test_queue_single_item_no_summary(files):
    q = transfers.TransferQueue()
    q.add([files["photo 1.jpg"]], 'S1')
    q.next()
    assert q.progress_text() == "Envoi de photo 1.jpg…"
    q.finish_current(True)
    assert q.summary() is None
    q.add([files["photo 1.jpg"], files["notes"]], 'S1')
    for _ in range(2):
        q.next()
        q.finish_current(False, "x")
    assert q.summary() == ('error', "Transferts terminés : 0 réussi(s) ; 2 échec(s) : photo 1.jpg, notes")


# --- File reelle de l'application (subprocess.run mocke) ---

class FakeRun:
    def __init__(self, fail_names=()):
        self.calls = []
        self.fail_names = fail_names
        self.lock = threading.Lock()

    def __call__(self, cmd, **kw):
        with self.lock:
            self.calls.append(list(cmd))
        fail = any(n in ' '.join(cmd) for n in self.fail_names)
        if 'install' in cmd:
            return subprocess.CompletedProcess(cmd, 0, "Failure [X]" if fail else "Success", "")
        if fail:
            return subprocess.CompletedProcess(cmd, 1, "", "adb: error: no space left")
        return subprocess.CompletedProcess(cmd, 0, "1 file pushed", "")


def _log_text(gui):
    return gui.status_text.get('1.0', 'end')


def test_gui_queue_sequential(gui, files, monkeypatch):
    from android_mirror import ui_devices
    fake = FakeRun(fail_names=("photo 1.jpg",))
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake)
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.devices_listbox.selection_clear(0, 'end')
    gui.devices_listbox.selection_set(1)        # appareil selectionne : le Wi-Fi
    assert gui.enqueue_transfers([files["Appli été.apk"], files["photo 1.jpg"],
                                  files["pack.XAPK"], files['dir']])
    assert pump(gui.root, lambda: "Transferts terminés" in _log_text(gui), 10)
    assert [c[1:5] for c in fake.calls] == [
        ['-s', '192.168.1.50:5555', 'install', '-r'],
        ['-s', '192.168.1.50:5555', 'push', files["photo 1.jpg"]],
        ['-s', '192.168.1.50:5555', 'push', files['dir']]]
    assert fake.calls[0][-1] == files["Appli été.apk"]
    log = _log_text(gui)
    assert "pack.XAPK ignoré : format non supporté" in log
    assert "Installation 1/3 : Appli été.apk…" in log
    assert "Envoi 2/3 : photo 1.jpg vers /sdcard/Download/…" in log
    assert "Envoi 3/3 : Dossier à envoyer vers /sdcard/Download/…" in log
    assert "APK installé : Appli été.apk" in log
    assert "Échec de l’envoi de photo 1.jpg" in log
    assert ("Transferts terminés : 2 réussi(s) ; 1 échec(s) : photo 1.jpg ; "
            "1 ignoré(s) : pack.XAPK") in log
    assert gui.status_msg.cget('text').startswith("Transferts terminés")
    assert not gui.transfer_queue.busy


def test_gui_no_device_nothing_started(gui, files, monkeypatch):
    from android_mirror import ui_devices
    fake = FakeRun()
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake)
    gui._populate_devices([])
    gui.on_files_dropped([files["photo 1.jpg"]], (10, 10))
    assert not gui.enqueue_transfers([files["Appli été.apk"]])
    pump(gui.root, lambda: False, 0.3)
    assert fake.calls == []
    assert "Aucun appareil prêt" in _log_text(gui)
    assert "Glisser-déposer : photo 1.jpg" in _log_text(gui)


def test_buttons_use_queue(gui, files, monkeypatch):
    from android_mirror import ui_devices
    fake = FakeRun()
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake)
    monkeypatch.setattr(ui_devices.filedialog, 'askopenfilename', lambda **k: files["APP.APK"])
    monkeypatch.setattr(ui_devices.filedialog, 'askopenfilenames',
                        lambda **k: (files["photo 1.jpg"], files["notes"]))
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    gui.install_apk()
    gui.push_files()                            # ajoute au lot en cours
    assert pump(gui.root, lambda: len(fake.calls) == 3 and not gui.transfer_queue.busy, 10)
    assert [c[3] for c in fake.calls] == ['install', 'push', 'push']
    assert all(c[2] == '0A1B2C3D4E5F6G' for c in fake.calls)
    assert "Transferts terminés : 3 réussi(s)" in _log_text(gui)


def test_drop_hint_in_placeholder(gui):
    gui.root.deiconify()
    gui.root.geometry("900x720")
    gui.root.update()
    gui._placeholder_key = None
    gui._sync_placeholder()
    texts = [w.cget('text') for w in gui.placeholder.winfo_children() if w.winfo_class() == 'TLabel']
    assert gui.DROP_HINT in texts


def test_gui_queue_paused_while_scrcpy_installing(gui, files, monkeypatch):
    """Mise a jour de scrcpy lancee pendant un lot : les elements suivants attendent la fin
    (adb arrete, adb.exe remplace) au lieu de relancer adb."""
    from android_mirror import ui_devices
    fake = FakeRun()
    monkeypatch.setattr(ui_devices.subprocess, 'run', fake)
    gui._populate_devices(gui.parse_adb_devices(ADB_SAMPLE))
    assert gui.enqueue_transfers([files["photo 1.jpg"], files["notes"], files["APP.APK"]])
    gui._adb_busy = True                         # le 1er transfert est deja lance
    pump(gui.root, lambda: False, 1.5)
    assert len(fake.calls) == 1
    assert gui.transfer_queue.busy
    gui._adb_busy = False
    assert pump(gui.root, lambda: not gui.transfer_queue.busy, 10)
    assert len(fake.calls) == 3
    assert "Transferts terminés : 3 réussi(s)" in _log_text(gui)
