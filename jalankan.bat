@echo off
cd /d "%~dp0"
title MiawCare
set PY=python
where py >nul 2>nul
if not errorlevel 1 set PY=py

%PY% --version
if errorlevel 1 goto nopython

echo Menginstall kebutuhan aplikasi...
%PY% -m pip install -q -r requirements.txt
if errorlevel 1 goto gagal

if exist config.json goto mulai
%PY% setup_db.py
if errorlevel 1 goto gagal

:mulai
start "" http://localhost:5000
%PY% app.py
goto selesai

:nopython
echo Python belum terinstall. Download di https://www.python.org/downloads/
echo Saat install, centang "Add python.exe to PATH".
goto selesai

:gagal
echo.
echo Ada yang gagal. Baca pesan error di atas.

:selesai
pause
