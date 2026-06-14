# Live stats for the fair hunt. -Node must match the start_fair.ps1 node.
param([int]$Node = 0)
Set-Location $PSScriptRoot
Write-Host "=== WIN CHECK ===" -ForegroundColor Yellow
$w = Get-ChildItem triage_sim\sb\fair_logs\*.log | Select-String "FAIR BLUE WIN"
if ($w) { $w | ForEach-Object { Write-Host $_.Line -ForegroundColor Green } } else { Write-Host "no win yet" }

Write-Host "`n=== WORKERS (latest stats line) ==="
$fleetRate = 0.0
Get-ChildItem triage_sim\sb\fair_logs\fair_*.log | ForEach-Object {
  $l = (Get-Content $_.FullName | Select-String "n=\d+").Line | Select-Object -Last 1
  if ($l) {
    $l = $l -replace '^.*?\[', '['
    if ($l -match "(\d+\.\d+)/s") { $script:fleetRate += [double]$Matches[1] }
  }
  Write-Host ("{0,-18} {1}" -f $_.BaseName, $l)
}

Write-Host "`n=== TOP 10 RUNS (all-time, by Red faints then turns) ==="
$runs = Get-ChildItem triage_sim\sb\fair_logs\deep_*.log | ForEach-Object {
  $tag = $_.BaseName -replace "^deep_", "fair_"
  Get-Content $_.FullName | ForEach-Object {
    if ($_ -match "nonce=(\d+) t(\d+) redF(\d+) blueF(\d+) \((\w+)\)( code=(.+?))?( @(.+))?$") {
      $when = if ($Matches[9]) { $Matches[9] } else { "-" }
      $code = if ($Matches[7]) { $Matches[7] } else { "-" }
      [pscustomobject]@{ Turns=[int]$Matches[2]; Nonce=[long]$Matches[1]; RedF=[int]$Matches[3]; BlueF=[int]$Matches[4]; End=$Matches[5]; Code=$code; When=$when; Worker=($tag -replace "^fair_","") }
    }
  }
}
# restarts re-scan up to 199 nonces, so the same run can be logged twice
$runs = $runs | Group-Object Nonce | ForEach-Object { $_.Group | Sort-Object When | Select-Object -First 1 }
$runs | Sort-Object RedF, Turns -Descending | Select-Object -First 10 | ForEach-Object {
  Write-Host ("  t{0,-3} code={1,-11} nonce={2,-9} redFaints={3} blueFaints={4} ({5})  [{6,-11}] {7}" -f $_.Turns, $_.Code, $_.Nonce, $_.RedF, $_.BlueF, $_.End, $_.Worker, $_.When)
}

# All-time totals from progress files (fleet tags only).
$nb = $Node * 20000000
$starts = @{ "redp_0"=$nb; "redp_1"=($nb+2000000); "redp_2"=($nb+4000000);
             "bluep_0"=$nb; "bluep_1"=($nb+2000000); "bluep_2"=($nb+4000000);
             "loose_redp"=($nb+8000000); "loose_bluep"=($nb+8000000) }
$total = 0
Get-ChildItem triage_sim/sb/fair_logs/progress_*.txt -ErrorAction SilentlyContinue | ForEach-Object {
  $tag = $_.BaseName -replace "^progress_", ""
  if ($starts.ContainsKey($tag)) { $total += ([long](Get-Content $_.FullName) - $starts[$tag]) }
}
$alive = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and $_.CommandLine -match "fair_hunt" }).Count

Write-Host "`n=== TOTALS ===" -ForegroundColor Yellow
$expWins = $total * 9.25e-7
Write-Host ("battles evaluated (all-time): {0:N0}   expected wins so far: {1:N2}" -f $total, $expWins)
if ($fleetRate -gt 0) {
  $perDay = $fleetRate * 86400
  $etaDays = (1.0 / 9.25e-7 - $total) / $perDay
  if ($etaDays -lt 0) { $etaDays = 0 }
  Write-Host ("fleet rate: {0:N2}/s  (~{1:N0}/day)   expected wait for a win: ~{2:N1} days (exponential: could be any time)" -f $fleetRate, $perDay, $etaDays)
}
$rt = 0.0
Get-ChildItem triage_sim/sb/fair_logs/runtime_*.txt -ErrorAction SilentlyContinue | ForEach-Object {
  $tag = $_.BaseName -replace "^runtime_", ""
  if ($starts.ContainsKey($tag)) { $rt += [double](Get-Content $_.FullName) }
}
if ($rt -gt 0) {
  Write-Host ("combined worker runtime: {0:N1} h  ({1:N1} machine-hours / 8 workers; excludes the untracked SameBoy era)" -f ($rt/3600), ($rt/3600/8))
}
Write-Host "workers alive: $alive / 8"
