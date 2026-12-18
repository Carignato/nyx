# Builds dist\Nyx-Installer.exe with the C# compiler that already ships with Windows.
# The embedded files are the ones git would version: .gitignore applies here too.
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
# git still lists files that were deleted or renamed and not yet recorded.
$arquivos = $arquivos | Where-Object { Test-Path -LiteralPath (Join-Path $raiz $_) -PathType Leaf }
$pacote = [IO.Compression.ZipFile]::Open($zip, 'Create')
try {
    foreach ($nome in $arquivos | Where-Object { $_ -notlike 'installer/*' -and $_ -notlike '.claude/*' }) {
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($pacote, (Join-Path $raiz $nome), $nome)
    }
} finally { $pacote.Dispose() }

$icone = Join-Path $raiz 'assets\logo.ico'
$logo = Join-Path $raiz 'assets\logo.png'
$tema = Join-Path $PSScriptRoot 'Theme.cs'
$telas = Join-Path $PSScriptRoot 'Screens.cs'

# Control panel first: the installer carries it and copies it next to the project.
# Service logos (assets\icons, see CREDITS.md) go in as "icon-<name>.png" resources.
$icones = Get-ChildItem (Join-Path $raiz 'assets\icons\*.png') |
    ForEach-Object { "/resource:$($_.FullName),icon-$($_.Name)" }
$painel = Join-Path $dist 'Nyx-Panel.exe'
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 `
    "/out:$painel" "/win32icon:$icone" "/resource:$logo,logo.png" @icones `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    /reference:System.Management.dll /reference:System.Web.Extensions.dll `
    (Join-Path $PSScriptRoot 'Panel.cs') (Join-Path $PSScriptRoot 'Eye.cs') $tema $telas
if ($LASTEXITCODE) { throw 'A compilacao do painel falhou.' }

# The animated face: a separate small program, also carried by the installer.
$carinha = Join-Path $dist 'Nyx-Face.exe'
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 `
    "/out:$carinha" "/win32icon:$icone" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    (Join-Path $PSScriptRoot 'Face.cs') (Join-Path $PSScriptRoot 'Eye.cs') $tema
if ($LASTEXITCODE) { throw 'A compilacao da carinha falhou.' }

# Draws on the screen and locates controls (assistente/screen.py). Uses the WPF UI Automation.
$draw = Join-Path $dist 'Nyx-Draw.exe'
$wpf = Join-Path (Split-Path $csc) 'WPF'
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 `
    "/out:$draw" "/win32icon:$icone" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    /reference:System.Web.Extensions.dll "/reference:$wpf\UIAutomationClient.dll" `
    "/reference:$wpf\UIAutomationTypes.dll" "/reference:$wpf\WindowsBase.dll" `
    (Join-Path $PSScriptRoot 'Draw.cs')
if ($LASTEXITCODE) { throw 'A compilacao do desenho na tela falhou.' }

$saida = Join-Path $dist 'Nyx-Installer.exe'
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 `
    "/out:$saida" "/win32icon:$icone" `
    "/resource:$zip,projeto.zip" "/resource:$logo,logo.png" "/resource:$painel,Nyx-Panel.exe" "/resource:$carinha,Nyx-Face.exe" "/resource:$draw,Nyx-Draw.exe" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll `
    /reference:System.Management.dll /reference:System.Web.Extensions.dll `
    (Join-Path $PSScriptRoot 'Installer.cs') $tema $telas
if ($LASTEXITCODE) { throw 'A compilacao falhou.' }
Remove-Item $zip, $painel, $carinha, $draw
$hash = (Get-FileHash $saida -Algorithm SHA256).Hash.ToLower()
Write-Host "$saida"
Write-Host "SHA-256: $hash"
