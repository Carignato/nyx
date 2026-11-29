# Gera dist\Nyx-Instalador.exe com o compilador C# que ja vem no Windows.
# Os arquivos embutidos sao os que o git versionaria: o .gitignore vale aqui tambem.
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot -Parent
$dist = Join-Path $raiz 'dist'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw 'Compilador C# do .NET Framework nao encontrado.' }
New-Item -ItemType Directory $dist -Force | Out-Null

Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = Join-Path $dist 'projeto.zip'
if (Test-Path $zip) { Remove-Item $zip }
$arquivos = & git -C $raiz -c core.quotepath=off ls-files --cached --others --exclude-standard
if ($LASTEXITCODE -or -not $arquivos) { throw 'git nao listou os arquivos do projeto.' }
# O git ainda lista arquivos apagados ou renomeados que nao foram registrados.
$arquivos = $arquivos | Where-Object { Test-Path -LiteralPath (Join-Path $raiz $_) -PathType Leaf }
$pacote = [IO.Compression.ZipFile]::Open($zip, 'Create')
try {
    foreach ($nome in $arquivos | Where-Object { $_ -notlike 'instalador/*' }) {
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($pacote, (Join-Path $raiz $nome), $nome)
    }
} finally { $pacote.Dispose() }

$saida = Join-Path $dist 'Nyx-Instalador.exe'
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 `
    "/out:$saida" "/win32icon:$(Join-Path $raiz 'assets\logo.ico')" `
    "/resource:$zip,projeto.zip" "/resource:$(Join-Path $raiz 'assets\logo.png'),logo.png" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll `
    (Join-Path $PSScriptRoot 'Instalador.cs')
if ($LASTEXITCODE) { throw 'A compilacao falhou.' }
Remove-Item $zip
$hash = (Get-FileHash $saida -Algorithm SHA256).Hash.ToLower()
Write-Host "$saida"
Write-Host "SHA-256: $hash"
