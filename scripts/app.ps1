# Start the GP scheduler app on Windows and open it in its own window.
#
#   app.cmd                (double-click it, or run it from a terminal)
#   scripts\app.ps1 -Port 9000
#   scripts\app.ps1 -NoOpen      start the server only, print its address
#
# The compiled module is a Linux build, so the server runs in WSL
# (scripts/app.sh, which reads ~/.config/ga-scheduler/app.env there).  This
# script starts it in a minimised window, waits until it answers, then opens
# http://127.0.0.1:<port>/app/ as an app window of Edge or Chrome (no tabs, no
# address bar).  Closing the app window leaves the server running; close the
# minimised "wsl" window (or press Ctrl-C in it) to stop the server and the
# jobs it started.
param([int]$Port = 8765, [string]$Distro = "", [switch]$NoOpen)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$url = "http://127.0.0.1:$Port/app/"

function Test-App {
    try { return (Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/ping" -TimeoutSec 1).app -eq "gp-scheduler" }
    catch { return $false }
}

if (-not (Test-App)) {
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
        Write-Host "WSL is not installed. The app needs Linux to load the compiled module: install WSL, or run scripts/app.sh on Linux."
        exit 1
    }
    $distroArgs = @()
    if ($Distro) { $distroArgs = @("-d", $Distro) }
    # wsl --cd takes the Windows path as it is; quoted for folders with spaces.
    $arguments = $distroArgs + @("--cd", "`"$repo`"", "--", "bash", "scripts/app.sh", "--no-open", "--port", "$Port")
    Start-Process -FilePath "wsl.exe" -ArgumentList $arguments -WindowStyle Minimized
    for ($i = 0; $i -lt 80 -and -not (Test-App); $i++) { Start-Sleep -Milliseconds 250 }
    if (-not (Test-App)) {
        Write-Host "The app did not answer on port $Port. Run 'bash scripts/app.sh' in WSL to see the error."
        exit 1
    }
}

if ($NoOpen) {
    Write-Host "The app is running at $url"
    exit 0
}

$browsers = @("msedge", "chrome")
foreach ($name in $browsers) {
    try {
        Start-Process -FilePath $name -ArgumentList "--app=$url"
        exit 0
    } catch { }
}
Start-Process $url
