# -*- coding: utf-8 -*-
"""Transferts vers le téléphone (fonctions pures) : classement des chemins, commandes
adb install/push et file d'attente séquentielle avec récapitulatif."""

import os

from . import adb

REMOTE_DIR = '/sdcard/Download/'

# Paquets fractionnes : non installables par `adb install` (il faudrait install-multiple)
SPLIT_PACKAGE_EXTS = ('.apks', '.xapk', '.apkm')


def classify(path):
    """'apk' | 'split' (.apks/.xapk : non supporte) | 'dir' | 'file' | 'missing'."""
    if os.path.isdir(path):
        return 'dir'
    if not os.path.isfile(path):
        return 'missing'
    ext = os.path.splitext(path)[1].lower()
    if ext == '.apk':
        return 'apk'
    if ext in SPLIT_PACKAGE_EXTS:
        return 'split'
    return 'file'


def build_command(scrcpy_dir, serial, kind, path):
    """Commande adb (liste d'arguments, pas de shell : espaces et accents passent tels quels)."""
    if kind == 'apk':
        return adb.adb_command(scrcpy_dir, 'install', '-r', path, serial=serial)
    if kind in ('file', 'dir'):
        return adb.adb_command(scrcpy_dir, 'push', path, REMOTE_DIR, serial=serial)
    raise ValueError(f"type non transférable : {kind}")


def display_name(path):
    return os.path.basename(os.path.normpath(path)) or path


def result_ok(kind, returncode, output):
    """Succes d'une commande adb (install : 'Success' dans la sortie)."""
    if returncode != 0:
        return False
    return 'Success' in (output or '') if kind == 'apk' else True


def last_line(output, returncode):
    out = (output or '').strip()
    return out.splitlines()[-1] if out else f"code {returncode}"


class TransferQueue:
    """File d'attente sequentielle. Un lot commence au premier ajout et se termine quand
    la file est vide (le recapitulatif porte sur tout le lot, ajouts en cours compris)."""

    def __init__(self):
        self.pending = []       # [(kind, path, serial)]
        self.current = None
        self.done = 0           # elements traites dans le lot (index du courant = done + 1)
        self.total = 0
        self.ok = []
        self.failed = []        # [(nom, raison)]
        self.skipped = []       # [(nom, raison)]

    @property
    def busy(self):
        return self.current is not None or bool(self.pending)

    def add(self, paths, serial):
        """Ajoute des chemins pour `serial`. Retourne [(nom, raison)] des chemins ignores."""
        skipped = []
        for path in paths:
            kind = classify(path)
            name = display_name(path)
            if kind == 'split':
                skipped.append((name, "format non supporté (.apks/.xapk : seuls les .apk "
                                      "s’installent avec adb install)"))
            elif kind == 'missing':
                skipped.append((name, "introuvable"))
            else:
                self.pending.append((kind, path, serial))
                self.total += 1
        self.skipped.extend(skipped)
        return skipped

    def next(self):
        """Element suivant (kind, path, serial) ou None si la file est vide."""
        if self.current is not None or not self.pending:
            return None
        self.current = self.pending.pop(0)
        return self.current

    def progress_text(self, suffix=''):
        kind, path, _serial = self.current
        verb = "Installation" if kind == 'apk' else "Envoi"
        name = display_name(path)
        if self.total > 1:
            return f"{verb} {self.done + 1}/{self.total} : {name}{suffix}…"
        return f"{verb} de {name}{suffix}…"

    def finish_current(self, success, reason=''):
        kind, path, _serial = self.current
        name = display_name(path)
        if success:
            self.ok.append(name)
        else:
            self.failed.append((name, reason))
        self.current = None
        self.done += 1
        return name

    def summary(self):
        """(niveau, texte) du recapitulatif du lot, puis remise a zero ; None si rien a dire
        (un seul element sans ignore : son propre message suffit)."""
        if self.busy:
            return None
        ok, failed, skipped, total = self.ok, self.failed, self.skipped, self.total
        self.done = self.total = 0
        self.ok, self.failed, self.skipped = [], [], []
        if total <= 1 and not (skipped and total):
            return None
        parts = [f"{len(ok)} réussi(s)"]
        if failed:
            parts.append(f"{len(failed)} échec(s) : " + ", ".join(n for n, _ in failed))
        if skipped:
            parts.append(f"{len(skipped)} ignoré(s) : " + ", ".join(n for n, _ in skipped))
        level = 'success' if not failed else ('warning' if ok else 'error')
        return level, "Transferts terminés : " + " ; ".join(parts)
