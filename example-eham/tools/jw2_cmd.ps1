# Send live commands to the second-jetway module while the sim is running.
# usage: .\jw2_cmd.ps1 "ROT 25" "EXT2 45"      or      .\jw2_cmd.ps1 selftest
# The module's work folder: MSFS2024 when built from the SDK project, MSFS2020 for older builds.
$base = "$env:LOCALAPPDATA\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM"
$work = "$base\MSFS2024\ft-eham-jetway2-f4\work"
if (-not (Test-Path $work)) { $work = "$base\MSFS2020\ft-eham-jetway2-f4\work" }
$seq = [int64]((Get-Date) - [datetime]'2026-01-01').TotalSeconds
$lines = @("seq $seq") + $args
[System.IO.File]::WriteAllLines("$work\jw2_cmd.txt", $lines)
Write-Host "sent #$seq : $($args -join ' | ')"
