# Build a self-contained zip of the hunt for another PC.
# Excludes: caches/logs/progress (the other PC starts its own node ranges),
# git history, movies, pycache. Includes: code, ROMs, BGB, DLLs, the
# gambatte template, and the install guide.
Set-Location $PSScriptRoot
$stage = Join-Path $env:TEMP "hunt_export_stage"
$zip = Join-Path $PSScriptRoot "hunt_export.zip"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory $stage | Out-Null

robocopy . $stage /E /NFL /NDL /NJH /NJS `
  /XD .git .idea __pycache__ scratch output working errors battles mosaic mosaic_red manim validation_movies trainer_cards fair_logs search_logs steered_out `
  /XF hunt_export.zip *.log *.err progress_*.txt runtime_*.txt deep_*.log *.mp4 *.avi | Out-Null

# the gambatte template lives in scratch/ (excluded above) but is required
New-Item -ItemType Directory (Join-Path $stage "scratch") -Force | Out-Null
Copy-Item scratch/gambatte_template.gqs (Join-Path $stage "scratch/")

if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "$stage/*" -DestinationPath $zip
Remove-Item -Recurse -Force $stage
$size = (Get-Item $zip).Length / 1MB
Write-Host ("created {0}  ({1:N0} MB)" -f $zip, $size)
Write-Host "On the other PC: unzip, then follow INSTALL_SECOND_PC.md (node 1!)"
