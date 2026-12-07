# Baixa o Obscura 0.2.7 do repositorio oficial, confere o SHA-256 e adiciona ao PATH.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$versao = 'v0.2.7'
$arquivo = 'obscura-x86_64-windows.zip'
$esperado = 'be983b663552e11faf8c1e07696578bad622dbeb48afb9f59036032ca8e97fb3'
$destino = Join-Path $env:LOCALAPPDATA 'Programs\obscura'

if (Test-Path (Join-Path $destino 'obscura.exe')) { Write-Host "Ja instalado em $destino"; exit 0 }

$temp = Join-Path $env:TEMP ("obscura-" + [guid]::NewGuid())
New-Item -ItemType Directory $temp | Out-Null
Invoke-WebRequest "https://github.com/h4ckf0r0day/obscura/releases/download/$versao/$arquivo" -OutFile "$temp\$arquivo" -UseBasicParsing
$obtido = (Get-FileHash "$temp\$arquivo" -Algorithm SHA256).Hash.ToLower()
if ($obtido -ne $esperado) { throw "SHA-256 diferente: $obtido" }
Expand-Archive "$temp\$arquivo" $destino -Force

$chave = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
$atual = [string]$chave.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
if (($atual -split ';') -notcontains $destino) {
    $chave.SetValue('Path', ($atual.TrimEnd(';') + ';' + $destino).TrimStart(';'), 'ExpandString')
}
$chave.Close()
Write-Host "Obscura instalado em $destino. Abra um novo terminal para usar o PATH."
