@echo off
setlocal

REM Script pour creer une version portable de Android Mirror
REM Genere un fichier .exe autonome sans dependance Python

echo.
echo  +-----------------------------------------------------------+
echo  ^|     CREATION DE L'APPLICATION PORTABLE ANDROID MIRROR     ^|
echo  +-----------------------------------------------------------+
echo.

cd /d "%~dp0"

REM Verifier Python
where python >nul 2>&1
if errorlevel 1 (
    echo  [ERREUR] Python n'est pas installe.
    echo  Installez Python depuis https://www.python.org/downloads/
    pause
    exit /b 1
)

echo  [1/4] Verification de Python...
python --version
echo.

REM Verifier/Installer PyInstaller
echo  [2/4] Verification de PyInstaller...
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo         PyInstaller n'est pas installe. Installation...
    python -m pip install pyinstaller
    if errorlevel 1 (
        echo  [ERREUR] Impossible d'installer PyInstaller.
        pause
        exit /b 1
    )
)
echo         PyInstaller OK
echo.

REM Creer l'executable
echo  [3/4] Creation de l'executable...
echo         Cela peut prendre quelques minutes...
echo.

REM Metadonnees de l'exe (version lue dans android_mirror\__init__.py)
python ..\tools\make_version_file.py "build\version_info.txt"
if errorlevel 1 (
    echo  [ERREUR] Impossible de generer le fichier de version.
    pause
    exit /b 1
)

REM --noupx : pas de compression UPX (source de faux positifs antivirus)
python -m PyInstaller --noconfirm --onefile --windowed --noupx --name "Android Mirror" --icon="..\icon.ico" --version-file "build\version_info.txt" --add-data "..\icon.ico;." --add-data "..\icon_512.png;." --add-data "..\AIDE.html;." --paths . AndroidMirror.pyw

if not exist "dist\Android Mirror.exe" (
    echo.
    echo  [ERREUR] La creation a echoue ^(voir les messages ci-dessus^).
    pause
    exit /b 1
)

REM Copier l'executable
echo.
echo  [4/4] Finalisation...

copy /Y "dist\Android Mirror.exe" "..\Android Mirror.exe" >nul

REM Nettoyage
rmdir /S /Q "build" 2>nul
rmdir /S /Q "dist" 2>nul
del /Q "Android Mirror.spec" 2>nul

echo.
echo  +-----------------------------------------------------------+
echo  ^|                    TERMINE !                              ^|
echo  +-----------------------------------------------------------+
echo.
echo  L'application portable a ete creee:
echo  ..\Android Mirror.exe
echo.
echo  Vous pouvez maintenant lancer "Android Mirror.exe" directement
echo  sans avoir besoin de Python installe.
echo.
echo  Pour distribuer l'application, copiez simplement l'exe : scrcpy est
echo  telecharge par l'application. Onglet Diagnostic ^> Installation :
echo  "Installer sur ce PC" (facultatif, ajoute le raccourci menu Demarrer).
echo.
pause
