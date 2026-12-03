@echo off
chcp 65001 >nul
set "PAINEL=%~dp0..\Nyx-Painel.exe"
if exist "%PAINEL%" (
    start "" "%PAINEL%" --tela conectores
) else (
    echo Nyx-Painel.exe nao encontrado. Rode o instalador do Nyx de novo.
    pause
)
