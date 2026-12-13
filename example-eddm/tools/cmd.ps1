# Send commands to the EDDM Jetways module while the sim is running (see tools/wasm/mujw.cpp, readCommands).
# usage: .\cmd.ps1 "prefix MUJW_B45S_" "ROT 60"   (move one jetway by hand)
#        .\cmd.ps1 dock | undock | park | status | doors | jetways | cfg
#        .\cmd.ps1 "prefix MUJW_XYZ_" "ROT 50"
# Log: the same work folder, mujw.log
param([Parameter(ValueFromRemainingArguments = $true)] [string[]] $Lines)
$pkg = "eddm-jetways-dev"
$base = "$env:LOCALAPPDATA\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM"
$work = "$base\MSFS2024\$pkg\work"
if (-not (Test-Path $work)) { $work = "$base\MSFS2020\$pkg\work" }
if (-not (Test-Path $work)) { Write-Host "work folder not found - is the sim running with $pkg in Community?"; exit 1 }
$seq = [int64]((Get-Date) - [datetime]'2026-01-01').TotalSeconds
[System.IO.File]::WriteAllLines("$work\cmd.txt", @("seq $seq") + $Lines)
Write-Host "sent #$seq : $($Lines -join ' | ')"
Start-Sleep -Milliseconds 1500
if (Test-Path "$work\mujw.log") { Get-Content "$work\mujw.log" -Tail ([Math]::Max(3, $Lines.Count + 1)) }
