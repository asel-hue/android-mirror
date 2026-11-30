# -*- coding: utf-8 -*-
"""Génère le fichier de version PyInstaller (--version-file) de « Android Mirror.exe ».

La version vient de src/android_mirror/__init__.py (__version__, source unique), lue sans
importer le paquet. Usage (depuis n'importe quel dossier) :

    python tools/make_version_file.py [fichier_sortie]

Sortie par défaut : build/version_info.txt à la racine du dépôt (ignoré par git).
Affiche le chemin du fichier écrit.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INIT_FILE = os.path.join(ROOT, 'src', 'android_mirror', '__init__.py')
DEFAULT_OUTPUT = os.path.join(ROOT, 'build', 'version_info.txt')

COMPANY = "asel-hue"
PRODUCT = "Android Mirror"
DESCRIPTION = "Android Mirror"
ORIGINAL_FILENAME = "Android Mirror.exe"
COPYRIGHT = "Copyright (c) asel-hue"


def read_version(init_file=INIT_FILE):
    """__version__ de android_mirror/__init__.py (ex. "1.1.0")."""
    with open(init_file, encoding='utf-8') as f:
        match = re.search(r'^__version__\s*=\s*[\'"]([^\'"]+)[\'"]', f.read(), re.M)
    if not match:
        raise ValueError(f"__version__ introuvable dans {init_file}")
    return match.group(1)


def version_tuple(version):
    """"1.1.0" -> (1, 1, 0, 0) ; suffixes ignorés ("1.2.0rc1" -> (1, 2, 0, 0))."""
    numbers = [int(re.match(r'\d+', part).group()) if re.match(r'\d+', part) else 0
               for part in version.split('.')[:4]]
    return tuple((numbers + [0, 0, 0, 0])[:4])


def render(version):
    """Contenu du fichier VSVersionInfo (syntaxe Python évaluée par PyInstaller)."""
    vt = version_tuple(version)
    strings = [
        ('CompanyName', COMPANY),
        ('FileDescription', DESCRIPTION),
        ('FileVersion', version),
        ('InternalName', PRODUCT),
        ('LegalCopyright', COPYRIGHT),
        ('OriginalFilename', ORIGINAL_FILENAME),
        ('ProductName', PRODUCT),
        ('ProductVersion', version),
    ]
    entries = ',\n'.join(f"          StringStruct({k!r}, {v!r})" for k, v in strings)
    return f"""# Fichier généré par tools/make_version_file.py : ne pas modifier.
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={vt},
    prodvers={vt},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040C04B0',
        [
{entries}
        ])
    ]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])
  ]
)
"""


def write(output=DEFAULT_OUTPUT, version=None):
    version = version or read_version()
    folder = os.path.dirname(os.path.abspath(output))
    os.makedirs(folder, exist_ok=True)
    with open(output, 'w', encoding='utf-8') as f:
        f.write(render(version))
    return os.path.abspath(output)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    path = write(argv[0] if argv else DEFAULT_OUTPUT)
    print(path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
