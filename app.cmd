@echo off
rem Start the GP scheduler app in its own window (see scripts\app.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\app.ps1" %*
