@echo off
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY where python3 >nul 2>nul && python3 -c "import sys" >nul 2>nul && set "PY=python3"

if not defined PY (
  echo.
  echo [kk7trackmap] Keine funktionierende Python-Installation gefunden.
  echo.
  echo Das Web-Tool braucht einen lokalen Server, damit der PNG/PDF-Export funktioniert.
  echo.
  echo Optionen:
  echo   1^) Python installieren: https://www.python.org/downloads/
  echo      Wichtig: beim Setup "Add python.exe to PATH" aktivieren.
  echo   2^) Oder per winget:  winget install Python.Python.3.12
  echo   3^) Ohne Python: web\index.html per Doppelklick oeffnen
  echo      ^(Karte funktioniert, aber Export kann blockiert sein^)
  echo.
  pause
  exit /b 1
)

echo.
echo [kk7trackmap] Starte lokalen Web-Server (ohne Browser-Cache)...
echo URL: http://localhost:8000
echo.
echo Browser wird geoeffnet. Dieses Fenster offen lassen.
echo Zum Beenden: Strg+C druecken.
echo.
start "" "http://localhost:8000"
%PY% serve-nocache.py
