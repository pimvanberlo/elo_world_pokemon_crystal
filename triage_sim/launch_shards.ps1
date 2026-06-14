# Launch detached triage shards writing to scratch/shard_<k>.txt.
param([long]$Total = 2000000000, [int]$Shards = 12)
Set-Location $PSScriptRoot\..
Remove-Item scratch/shard_*.txt -ErrorAction SilentlyContinue
$exe = (Resolve-Path "triage_sim/triage.exe").Path
$per = [math]::Floor($Total / $Shards)
$off = 0
for ($k = 0; $k -lt $Shards; $k++) {
  $n = if ($k -eq $Shards - 1) { $Total - $per * ($Shards - 1) } else { $per }
  Start-Process -FilePath $exe -ArgumentList "$n","$off" `
    -WindowStyle Hidden -RedirectStandardOutput "scratch/shard_$k.txt"
  $off += $n
}
Write-Host "launched $Shards detached shards, ~$per battles each ($Total total)"
