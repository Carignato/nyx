@echo off
set "PAINEL=%~dp0..\Nyx-Panel.exe"
if exist "%PAINEL%" (
    start "" "%PAINEL%" --tela celular
) else (
    echo Nyx-Panel.exe nao encontrado. Rode o instalador do Nyx de novo.
    pause
)
