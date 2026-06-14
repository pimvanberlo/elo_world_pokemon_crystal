# Launch the fair Blue-beats-Red hashid hunt (8 workers, resumes automatically).
# -Node N shifts all nonce ranges by N*20M so multiple PCs never overlap
# (this PC = node 0; a second PC runs ./start_fair.ps1 -Node 1, etc.).
param([int]$Node = 0)
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force "triage_sim/sb/fair_logs" | Out-Null
$base = $Node * 20000000
$i = 0
foreach ($orient in @("redp","bluep")) {
  foreach ($w in 0..2) {
    $start = $base + $w * 2000000
    $tag = "${orient}_$w"
    Start-Process -FilePath "py" -ArgumentList "-3.10","triage_sim/sb/fair_hunt.py",$orient,$tag,"$start","2000000" `
      -WorkingDirectory (Get-Location) -WindowStyle Hidden `
      -RedirectStandardOutput "triage_sim/sb/fair_logs/fair_$tag.log" `
      -RedirectStandardError "triage_sim/sb/fair_logs/fair_$tag.err"
    $i++
  }
}
foreach ($orient in @("redp","bluep")) {
  $tag = "loose_$orient"
  $start = $base + 8000000
  Start-Process -FilePath "py" -ArgumentList "-3.10","triage_sim/sb/fair_hunt.py",$orient,$tag,"$start","2000000" `
    -WorkingDirectory (Get-Location) -WindowStyle Hidden `
    -RedirectStandardOutput "triage_sim/sb/fair_logs/fair_$tag.log" `
    -RedirectStandardError "triage_sim/sb/fair_logs/fair_$tag.err"
  $i++
}
Write-Host "started $i fair hunters (node $Node, nonce base $base; all resume from saved progress)"
