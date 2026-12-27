@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY where python3 >nul 2>nul && python3 -c "import sys" >nul 2>nul && set "PY=python3"

if not defined PY (
  echo.
  echo [kk7trackmap] Keine funktionierende Python-Installation gefunden.
  echo.
  echo Zum Rendern wird Python 3.10+ benoetigt.
  echo.
  echo Installieren:
  echo   - https://www.python.org/downloads/  ^(Haken bei "Add python.exe to PATH"^)
  echo   - oder: winget install Python.Python.3.12
  echo.
  echo Danach diese Datei erneut per Doppelklick starten.
  echo.
  pause
  exit /b 1
)

echo.
echo [kk7trackmap] Python gefunden: %PY%
echo.

if not exist ".venv\Scripts\python.exe" (
  echo [kk7trackmap] Erstelle virtuelle Umgebung ^(.venv^)...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [kk7trackmap] Fehler beim Erstellen der venv.
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"

echo [kk7trackmap] Pruefe/Installiere Abhaengigkeiten...
python -m pip install --upgrade pip >nul 2>nul
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [kk7trackmap] Fehler bei der Installation der Abhaengigkeiten.
  pause
  exit /b 1
)

echo.
echo [kk7trackmap] Rendere Poster...
echo   ^(Standard: A4 quer, 150 dpi, Palette A Alpengl?hen, Alpen-Defaultausschnitt^)
echo   ^(Eigene Optionen moeglich, z.B.: render-poster.cmd --format A2 --palette B^)
echo   ^(Mit Web-Config:                  render-poster.cmd --config render-config.json^)
echo.

python -m src.build_poster %*
set "ERR=%ERRORLEVEL%"

echo.
if "%ERR%"=="0" (
  echo [kk7trackmap] Fertig. Ausgabe liegt in: %~dp0out\
) else (
  echo [kk7trackmap] Render fehlgeschlagen ^(Fehlercode %ERR%^).
)
echo.
pause
exit /b %ERR%

