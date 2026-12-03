@echo off
set "PAINEL=%~dp0..\Nyx-Painel.exe"
if exist "%PAINEL%" (
    start "" "%PAINEL%" --tela celular
) else (
    echo Nyx-Painel.exe nao encontrado. Rode o instalador do Nyx de novo.
    pause
)
