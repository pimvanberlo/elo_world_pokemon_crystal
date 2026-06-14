# Stop the hunt and run the move-usage measurement on the full fleet:
# 4 redp + 4 bluep workers, 2500 battles each = 20k complete battles.
Set-Location $PSScriptRoot
& ./stop_fair.ps1
Start-Sleep -Seconds 3
New-Item -ItemType Directory -Force "triage_sim/sb/fair_logs" | Out-Null
$i = 0
foreach ($spec in @(
    @("redp", 15000000), @("redp", 15002500), @("redp", 15005000), @("redp", 15007500),
    @("bluep", 16000000), @("bluep", 16002500), @("bluep", 16005000), @("bluep", 16007500))) {
  $orient = $spec[0]; $start = $spec[1]; $tag = "m_${orient}_$i"
  Start-Process -FilePath "py" -ArgumentList "-3.10","triage_sim/sb/measure_moves.py",$orient,$tag,"$start","2500" `
    -WorkingDirectory (Get-Location) -WindowStyle Hidden `
    -RedirectStandardOutput "triage_sim/sb/fair_logs/measure_$tag.log" `
    -RedirectStandardError "triage_sim/sb/fair_logs/measure_$tag.err"
  $i++
}
Write-Host "started $i measurement workers (10k redp + 10k bluep = 20k complete battles)"
Write-Host "hunt is PAUSED. progress: cat triage_sim/sb/fair_logs/measure_*.log"
