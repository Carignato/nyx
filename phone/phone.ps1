# Connects to the Android phone over the network and opens scrcpy.
# Usage: phone.ps1            (looks for the phone on the network; if not found, asks for the address)
#        phone.ps1 parear     (first time only, with the code shown on the phone)
param([ValidateSet('conectar', 'parear')][string]$Acao = 'conectar')

$pacote = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Genymobile.scrcpy*\scrcpy-*" -Directory |
    Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $pacote) { Write-Host 'scrcpy nao encontrado. Rode: winget install Genymobile.scrcpy'; exit 1 }
$adb = Join-Path $pacote.FullName 'adb.exe'
$scrcpy = Join-Path $pacote.FullName 'scrcpy.exe'

if ($Acao -eq 'parear') {
    Write-Host 'No celular: Depuracao por Wi-Fi > Parear dispositivo com codigo de pareamento.'
    $achado = & $adb mdns services | Select-String '_adb-tls-pairing\S*\s+(\S+:\d+)' | Select-Object -First 1
    if ($achado) {
        $endereco = $achado.Matches[0].Groups[1].Value
        Write-Host "Celular encontrado em $endereco. Confira se e o mesmo da tela."
    } else {
        $endereco = (Read-Host 'IP:porta mostrado nessa tela').Trim()
    }
    $codigo = (Read-Host 'Codigo de pareamento').Trim()
    if (-not $endereco -or -not $codigo) { Write-Host 'Cancelado.'; exit 1 }
    & $adb pair $endereco $codigo
    exit $LASTEXITCODE
}

# A porta da depuracao por Wi-Fi muda; a descoberta na rede acha a atual.
$endereco = $null
foreach ($tentativa in 1..5) {
    $achado = & $adb mdns services | Select-String '_adb-tls-connect\S*\s+(\S+:\d+)' | Select-Object -First 1
    if ($achado) { $endereco = $achado.Matches[0].Groups[1].Value; break }
    Start-Sleep -Seconds 1
}
# Alguns celulares nao se anunciam na rede: tenta o ultimo endereco que funcionou.
if (-not $endereco) {
    $arquivo = "$env:LOCALAPPDATA\Nyx\phone.json"
    if (Test-Path $arquivo) {
        $salvo = (Get-Content $arquivo -Raw | ConvertFrom-Json).address
        if ($salvo -and ((& $adb connect $salvo) -match '^(already )?connected to')) { $endereco = $salvo }
    }
}
if (-not $endereco) {
    Write-Host 'Celular nao encontrado na rede.'
    $endereco = (Read-Host 'IP:porta da tela "Depuracao por Wi-Fi" (Enter cancela)').Trim()
    if (-not $endereco) { exit 1 }
}

$resposta = & $adb connect $endereco
Write-Host $resposta
if ($resposta -notmatch '^(already )?connected to') {
    Write-Host 'Nao conectou. Se for a primeira vez, use o Painel do Nyx > Parear celular.'
    exit 1
}
& $scrcpy --serial $endereco
exit $LASTEXITCODE
