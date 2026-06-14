# Build the triage sim. Prefers g++ on PATH; falls back to the WinLibs install
# (winget BrechtSanders.WinLibs.POSIX.UCRT) which isn't on PATH until a new shell.
$ErrorActionPreference = "Stop"
$gpp = (Get-Command g++ -ErrorAction SilentlyContinue).Source
if (-not $gpp) {
    $fallback = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin\g++.exe"
    if (Test-Path $fallback) { $gpp = $fallback } else { throw "g++ not found. Install: winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e" }
}
Set-Location $PSScriptRoot
& $gpp -O2 -std=c++17 -Wall main.cpp -o triage.exe
if ($?) { Write-Host "Built triage.exe with $gpp" }
