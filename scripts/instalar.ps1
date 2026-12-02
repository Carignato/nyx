# Prepara o assistente: ambiente Python, modelos de voz e a saudacao.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
# O instalador grafico passa -Nome, -Tratamento ("-" = nenhum) e -ComoSoa.
param([string]$Nome, [string]$Tratamento, [string]$ComoSoa)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ProgressPreference = 'SilentlyContinue'      # a barra deixa o download muito lento
$base = Join-Path (Split-Path $PSScriptRoot -Parent) 'assistente'
$python = Join-Path $base 'venv\Scripts\python.exe'

function Conferir($passo) { if ($LASTEXITCODE) { throw "Falhou: $passo" } }

if (-not (Test-Path $python)) {
    py -3.12 -m venv (Join-Path $base 'venv'); Conferir 'criar o ambiente (instale o Python 3.12)'
}
& $python -m pip install --upgrade pip; Conferir 'pip'
& $python -m pip install -r (Join-Path $base 'requirements.txt'); Conferir 'dependencias'

# Make every Python started from this venv trust the Windows certificate store, so HTTPS
# works behind corporate proxies that re-sign traffic. Certificates are still verified.
# A .pth line runs at interpreter startup, before edge_tts builds its SSL context.
$sitePackages = & $python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
Conferir 'localizar site-packages'
Set-Content -Path (Join-Path $sitePackages 'nyx_system_certs.pth') -Value 'import truststore; truststore.inject_into_ssl()' -Encoding ASCII

# Modelo Vosk em portugues, usado para ouvir o chamado sem rede.
$modelo = Join-Path $base 'model'
if (-not (Test-Path $modelo)) {
    $temp = Join-Path $env:TEMP ("vosk-" + [guid]::NewGuid())
    New-Item -ItemType Directory $temp | Out-Null
    Invoke-WebRequest 'https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip' -OutFile "$temp\m.zip" -UseBasicParsing
    Expand-Archive "$temp\m.zip" "$temp\x"
    Move-Item (Get-ChildItem "$temp\x" -Directory | Select-Object -First 1).FullName $modelo
}

# Modelos Whisper (cerca de 2 GB no total).
$whisper = Join-Path $base 'whisper'
# Atencao: o PowerShell ignora maiusculas; "$nome" apagaria o parametro -Nome.
foreach ($versao in 'large-v3-turbo', 'small') {
    & $python -c "import sys; from faster_whisper import download_model; download_model(sys.argv[1], cache_dir=sys.argv[2])" $versao $whisper
    Conferir "modelo Whisper $versao"
}

# Nome do assistente, como chamar o usuario e a saudacao falada.
Write-Host ''
$env:PYTHONIOENCODING = 'utf-8'
if ($Nome) {
    if ($Tratamento -eq '-') { $Tratamento = '' }
    & $python (Join-Path $base 'configurar.py') "--nome=$Nome" "--tratamento=$Tratamento" "--variacoes=$ComoSoa"
} else {
    & $python (Join-Path $base 'configurar.py')
}
Conferir 'configuracao'

Write-Host ''
Write-Host 'Pronto. Proximos passos:'
Write-Host '  1. Entre na sua conta do Claude Code (comando: claude)'
Write-Host '  2. assistente\definir-senha.cmd'
Write-Host '  3. assistente\venv\Scripts\python.exe assistente\nyx.py --instalar'
