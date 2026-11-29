# Starts or stops the local Firecrawl + Obscura stack (Docker inside WSL).
# Usage: firecrawl.ps1 start | stop | status
param([ValidateSet('start', 'stop', 'status')][string]$Action = 'status')

$distro = if ($env:OLA_WSL_DISTRO) { $env:OLA_WSL_DISTRO } else { 'Ubuntu-22.04' }
function Invoke-Compose([string]$composeArgs) {
    wsl.exe -d $distro --exec bash -c "cd ~/firecrawl && docker compose $composeArgs 2> >(grep -v 'level=warning' >&2)"
}

switch ($Action) {
    'start' {
        # WSL shuts a distro down when no process is attached, so keep one open.
        $keep = Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" |
            Where-Object CommandLine -like '*sleep infinity*'
        if (-not $keep) {
            Start-Process wsl.exe -ArgumentList '-d', $distro, '--exec', 'sleep', 'infinity' -WindowStyle Hidden
        }
        Start-Sleep -Seconds 5
        Invoke-Compose 'up -d'
        Write-Host 'Waiting for the API...'
        foreach ($i in 1..90) {
            try {
                Invoke-WebRequest http://127.0.0.1:3002/ -UseBasicParsing -TimeoutSec 2 | Out-Null
                Write-Host 'Firecrawl ready at http://127.0.0.1:3002'
                exit 0
            } catch { Start-Sleep -Seconds 2 }
        }
        Write-Error 'The API did not answer. Run: firecrawl.ps1 status'
        exit 1
    }
    'stop' {
        Invoke-Compose 'stop'
        # Ends the whole distro, including any other container running in it.
        wsl.exe --terminate $distro
    }
    'status' {
        $running = (wsl.exe -l --running -q) -replace "`0", ''
        if ($running -notcontains $distro) { Write-Host 'Stopped.'; exit 0 }
        Invoke-Compose 'ps -a'
    }
}
