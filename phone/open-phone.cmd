@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0phone.ps1" conectar
if errorlevel 1 pause
