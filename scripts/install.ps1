# Prepara o assistente: ambiente Python, modelos e vozes locais e a saudacao.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\install.ps1
# The graphical installer passes -Nome (always Nyx), -Tratamento ("-" = none), -ComoSoa (ignored) and
param([string]$Nome, [string]$Tratamento, [string]$ComoSoa, [string]$Idioma = 'pt')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ProgressPreference = 'SilentlyContinue'      # the progress bar makes the download very slow
$base = Join-Path (Split-Path $PSScriptRoot -Parent) 'assistente'
$python = Join-Path $base 'venv\Scripts\python.exe'

function Conferir($passo) { if ($LASTEXITCODE) { throw "Falhou: $passo" } }

if (-not (Test-Path $python)) {
    py -3.12 -m venv (Join-Path $base 'venv'); Conferir 'criar o ambiente (instale o Python 3.12)'
}
# v1.2.0 left a startup hook that breaks pip on Windows; the assistant now enables
# truststore itself (assistente\system_certs.py).
Remove-Item (Join-Path $base 'venv\Lib\site-packages\nyx_system_certs.pth') -ErrorAction SilentlyContinue
& $python -m pip install --upgrade pip; Conferir 'pip'
& $python -m pip install -r (Join-Path $base 'requirements.txt'); Conferir 'dependencias'

# Portuguese Vosk model, used to hear the wake call without network.
$modelo = Join-Path $base 'model'
if (-not (Test-Path $modelo)) {
    $temp = Join-Path $env:TEMP ("vosk-" + [guid]::NewGuid())
    New-Item -ItemType Directory $temp | Out-Null
    Invoke-WebRequest 'https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip' -OutFile "$temp\m.zip" -UseBasicParsing
    Expand-Archive "$temp\m.zip" "$temp\x"
    Move-Item (Get-ChildItem "$temp\x" -Directory | Select-Object -First 1).FullName $modelo
}

# English Vosk model, used to hear "Hi Nyx".
$modeloIngles = Join-Path $base 'model-en'
if (-not (Test-Path $modeloIngles)) {
    $temp = Join-Path $env:TEMP ("vosk-" + [guid]::NewGuid())
    New-Item -ItemType Directory $temp | Out-Null
    Invoke-WebRequest 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip' -OutFile "$temp\m.zip" -UseBasicParsing
    Expand-Archive "$temp\m.zip" "$temp\x"
    Move-Item (Get-ChildItem "$temp\x" -Directory | Select-Object -First 1).FullName $modeloIngles
}

# Modelos Whisper (cerca de 2 GB no total).
$whisper = Join-Path $base 'whisper'
# Warning: PowerShell ignores case; "$nome" would overwrite the -Nome parameter.
foreach ($versao in 'large-v3-turbo', 'small') {
    & $python -c "import sys, truststore; truststore.inject_into_ssl(); from faster_whisper import download_model; download_model(sys.argv[1], cache_dir=sys.argv[2])" $versao $whisper
    Conferir "modelo Whisper $versao"
}

# Local voices: Kokoro for Portuguese and English (about 350 MB).
Write-Host 'Baixando as vozes locais (cerca de 350 MB)...'
Push-Location $base
& $python -c "import system_certs, voice; voice.baixar()"
$codigo = $LASTEXITCODE
Pop-Location
if ($codigo) { throw 'Falhou: baixar as vozes locais (veja a internet e rode de novo)' }

# Nome do assistente, como chamar o usuario e a saudacao falada.
Write-Host ''
$env:PYTHONIOENCODING = 'utf-8'
if ($Nome) {
    if ($Tratamento -eq '-') { $Tratamento = '' }
    & $python (Join-Path $base 'configure.py') "--nome=$Nome" "--tratamento=$Tratamento" "--variacoes=$ComoSoa" "--language=$Idioma"
} else {
    & $python (Join-Path $base 'configure.py')
}
Conferir 'configuracao'

Write-Host ''
Write-Host 'Pronto. Proximos passos:'
Write-Host '  1. Entre na sua conta do Claude Code (comando: claude)'
Write-Host '  2. Painel do Nyx > Criar senha'
Write-Host '  3. assistente\venv\Scripts\python.exe assistente\nyx.py --instalar'
