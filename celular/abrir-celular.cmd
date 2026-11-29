@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0celular.ps1" conectar
if errorlevel 1 pause
