# Stop all fair hunters (progress is saved every 200 nonces; restart with start_fair.ps1).
$k = Get-CimInstance Win32_Process | Where-Object { $_.Name -match "^py" -and $_.CommandLine -match "fair_hunt" }
foreach ($t in $k) { Stop-Process -Id $t.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Host "stopped $(@($k).Count) processes"
