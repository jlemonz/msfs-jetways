# EDDF Jetways - installer / uninstaller, as a readable Windows PowerShell script.
# Started by Install.bat and Uninstall.bat. Needs nothing installed (Windows PowerShell 5.1 comes with Windows 10 / 11).
# Until 2.0.18 this was a compiled program (EDDF-Jetways-Setup.exe, Setup.cs); antivirus programs take such
# home-made programs for malware, so it is a script now, as at EDDM, ENGM and YSSY.
#
# Builds the add-on on this PC from YOUR OWN Aerosoft Mega Airport Frankfurt installation; nothing from Aerosoft is
# in the download: each jetway model is Aerosoft's jetway model you own plus our changes (setup\patches). Everything
# is first built in a work folder. Only when all of that worked are your files changed, with a backup first.
#
#   1. the package "eddf-jetways" (module, scenery placements) + the shared EFB app "jetways-efb",
#   2. the jetways: copies of Aerosoft's jetway models with animations the module can drive, and under the raised
#      jetways at A54-A66 the column of Aerosoft's upper-deck walkway (from Aerosoft's model library),
#   3. Aerosoft's airport file (and any other EDDF add-on with the same jetways): the model name of the jetways, and
#      the Terminal 3 second jetways that Aerosoft places as scenery,
#   4. the GSX profile(s) for EDDF: these stands have working jetways.
#
# It uses no internet connection, needs no administrator rights and starts no other program.
#
# Without the menu:  install.ps1 -Action install|desktop|uninstall [-Community <folder>] [-Gsx <folder>] [-Output <folder>]
# Log: %LOCALAPPDATA%\EDDF-Jetways\setup.log       Exit codes: 0 done, 1 stopped with an error, 2 MSFS is running
param(
    [ValidateSet('menu', 'install', 'desktop', 'uninstall', 'askuninstall')] [string]$Action = 'menu',
    [string]$Community = '',
    [string]$Gsx = '',
    [string]$Output = ''
)
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$Here     = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)   # the unzipped download
$PKG      = 'eddf-jetways'
$EFB      = 'jetways-efb'
$TESTED   = '1.1.2'                     # Aerosoft Mega Airport Frankfurt version this was made for
$StateDir  = Join-Path $env:LOCALAPPDATA 'EDDF-Jetways'
$BackupDir = Join-Path $StateDir 'backup'
$StateFile = Join-Path $StateDir 'installed.json'
$LogFile   = Join-Path $StateDir 'setup.log'
$Inv    = [Globalization.CultureInfo]::InvariantCulture
$Utf8   = New-Object Text.UTF8Encoding($false)
$Latin1 = [Text.Encoding]::GetEncoding(28591)     # keeps every byte of a file that is only partly edited
$Ord    = [StringComparison]::Ordinal
$OrdI   = [StringComparison]::OrdinalIgnoreCase
# the Community packages of all Jetways airports: the shared EFB app stays while one of them is installed
$AirportPkgs = 'eham-double-jetways', 'eddf-jetways', 'eddm-jetways', 'engm-jetways', 'kbos-jetways', 'ksfo-jetways', 'klas-jetways', 'cyyz-jetways', 'yssy-jetways', 'ebbr-jetways', 'lebl-jetways', 'lszh-jetways'

# ------------------------------------------------------------------------------------------------- messages --
function Write-Log([string]$s) {
    try {
        [void][IO.Directory]::CreateDirectory($StateDir)
        [IO.File]::AppendAllText($LogFile, $s.Replace("`r", '').Replace("`n", "`r`n") + "`r`n")
    } catch { }
}
function Say([string]$s, [string]$color = 'Gray') { Write-Host $s -ForegroundColor $color; Write-Log $s }
# an error with a tip: shown without PowerShell's own error text
function Stop-Setup([string]$what, [string]$tip = '') {
    $e = New-Object InvalidOperationException($what)
    $e.Data['setup'] = $true; $e.Data['tip'] = $tip
    throw $e
}
$TipDesktop = 'Or use option 2 (prepare it on the Desktop): that changes nothing in Community, you paste the result yourself.'
# Windows sometimes keeps a scenery folder locked or encrypted ("the specified file could not be encrypted")
$TipLocked = @'
Windows does not let the installer change this scenery folder: it is locked, protected or encrypted.
1. Close MSFS, Aerosoft One and add-on managers, and try again.
2. Still the same? Type 2 (prepare it on the Desktop) and paste the result into Community yourself.
3. Pasting is refused too? Then replace the scenery folder by a copy of it:
   - copy the folder aerosoft-airport-eddf-frankfurt from Community to your Desktop
     (if Windows asks to copy it without encryption: Yes),
   - move the old folder out of Community and keep it until everything works,
   - put the copy from the Desktop in Community, and run Install.bat again.
'@

# ----------------------------------------------------------------------------------------------------- JSON --
# Keeps the order of the keys and the exact text of every number. Objects: OrderedDictionary (case-sensitive),
# arrays: ArrayList, numbers from a file: Num (their text), numbers made here: int / long / double.
class Num { [string]$Raw; Num([string]$r) { $this.Raw = $r } }
function New-Obj { return , (New-Object Collections.Specialized.OrderedDictionary) }
function New-List { return , (New-Object Collections.ArrayList) }
function Get-Num($v) { if ($v -is [Num]) { return [double]::Parse($v.Raw, $Inv) } return [double]$v }
function Get-Int($o, [string]$k, [int]$def) { if ($o.Contains($k)) { return [int][Math]::Truncate((Get-Num $o[$k])) } return $def }

$JsonTokens = New-Object regex('"[^"\\]*(?:\\.[^"\\]*)*"|[{}\[\],:]|[^\s{}\[\],:"\uFEFF]+', 'Singleline')
function ConvertFrom-JsonString([string]$t) {
    $s = $t.Substring(1, $t.Length - 2)
    if ($s.IndexOf('\') -lt 0) { return $s }
    $b = New-Object Text.StringBuilder
    for ($i = 0; $i -lt $s.Length; $i++) {
        $c = $s[$i]
        if ($c -cne '\') { [void]$b.Append($c); continue }
        $i++
        switch -CaseSensitive ([string]$s[$i]) {
            'n' { [void]$b.Append("`n") }
            'r' { [void]$b.Append("`r") }
            't' { [void]$b.Append("`t") }
            'b' { [void]$b.Append("`b") }
            'f' { [void]$b.Append("`f") }
            'u' { [void]$b.Append([char][Convert]::ToInt32($s.Substring($i + 1, 4), 16)); $i += 4 }
            default { [void]$b.Append($s[$i]) }
        }
    }
    return $b.ToString()
}
function Read-Json([string]$path) { return , (Read-JsonText ([IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)) $path) }
function Read-JsonText([string]$text, [string]$path) {
    $root = New-List
    $stack = New-Object Collections.Stack
    $cur = $root; $isObj = $false; $key = $null
    foreach ($m in $JsonTokens.Matches($text)) {
        $t = $m.Value
        $c = [string]$t[0]
        if ($c -ceq ',' -or $c -ceq ':') { continue }
        if ($c -ceq '}' -or $c -ceq ']') {
            if ($stack.Count -eq 0) { Stop-Setup "$path is damaged (bad JSON)" }
            $f = $stack.Pop(); $cur = $f[0]; $isObj = $f[1]; $key = $null
            if ($stack.Count -eq 0) { break }      # the end of the text (a model in Aerosoft's library has a 0 byte after it)
            continue
        }
        if ($c -ceq '"') {
            $v = ConvertFrom-JsonString $t
            if ($isObj -and $null -eq $key) { $key = $v; continue }
        }
        elseif ($c -ceq '{') { $v = New-Obj }
        elseif ($c -ceq '[') { $v = New-List }
        elseif ($t -ceq 'true') { $v = $true }
        elseif ($t -ceq 'false') { $v = $false }
        elseif ($t -ceq 'null') { $v = $null }
        else { $v = [Num]::new($t) }
        if ($isObj) { $cur[$key] = $v; $key = $null } else { [void]$cur.Add($v) }
        if ($c -ceq '{' -or $c -ceq '[') { $stack.Push(@($cur, $isObj)); $cur = $v; $isObj = ($c -ceq '{'); $key = $null }
    }
    if ($stack.Count -ne 0 -or $root.Count -ne 1) { Stop-Setup "$path is damaged (bad JSON)" }
    return , $root[0]
}
function Format-Double([double]$v) {
    $s = $v.ToString('R', $Inv)
    if ([double]::Parse($s, $Inv) -ne $v) { $s = $v.ToString('G17', $Inv) }
    if ($s.IndexOfAny([char[]]'.Ee') -lt 0) { $s += '.0' }
    return $s
}
$JsonPlain = New-Object regex('^[\x20\x21\x23-\x5B\x5D-\x7E]*\z')
function Format-JsonString([string]$s) {
    if ($JsonPlain.IsMatch($s)) { return '"' + $s + '"' }
    $b = New-Object Text.StringBuilder
    [void]$b.Append('"')
    foreach ($c in $s.ToCharArray()) {
        $n = [int]$c
        if ($n -eq 34 -or $n -eq 92) { [void]$b.Append('\').Append($c) }
        elseif ($n -lt 32 -or $n -gt 126) { [void]$b.Append('\u').Append($n.ToString('x4')) }
        else { [void]$b.Append($c) }
    }
    return $b.Append('"').ToString()
}
function Add-Json($v, [Text.StringBuilder]$b, [bool]$indent, [int]$depth) {
    if ($null -eq $v) { [void]$b.Append('null') }
    elseif ($v -is [Num]) { [void]$b.Append($v.Raw) }
    elseif ($v -is [string]) { [void]$b.Append((Format-JsonString $v)) }
    elseif ($v -is [bool]) { if ($v) { [void]$b.Append('true') } else { [void]$b.Append('false') } }
    elseif ($v -is [double]) { [void]$b.Append((Format-Double $v)) }
    elseif ($v -is [int] -or $v -is [long]) { [void]$b.Append($v.ToString($Inv)) }
    else {
        $isObj = $v -is [Collections.Specialized.OrderedDictionary]
        if (-not $isObj -and $v -isnot [Collections.ArrayList]) { throw "unexpected value of type $($v.GetType())" }
        $sep = ', '; $nl = ''; $end = ''
        if ($indent) { $sep = ','; $nl = "`n" + (' ' * (($depth + 1) * 2)); $end = "`n" + (' ' * ($depth * 2)) }
        if ($isObj) { [void]$b.Append('{'); $items = $v.Keys } else { [void]$b.Append('['); $items = $v }
        $first = $true
        foreach ($x in $items) {
            if (-not $first) { [void]$b.Append($sep) }
            $first = $false
            [void]$b.Append($nl)
            if ($isObj) { [void]$b.Append((Format-JsonString $x)).Append(': '); Add-Json $v[$x] $b $indent ($depth + 1) }
            else { Add-Json $x $b $indent ($depth + 1) }
        }
        if (-not $first) { [void]$b.Append($end) }
        if ($isObj) { [void]$b.Append('}') } else { [void]$b.Append(']') }
    }
}
function Save-Json($v, [string]$path, [bool]$indent) {
    $b = New-Object Text.StringBuilder
    Add-Json $v $b $indent 0
    [IO.File]::WriteAllText($path, $b.ToString(), $Utf8)
}
function Save-Text([string]$path, [string]$s) { [IO.File]::WriteAllText($path, $s.Replace("`r", '').Replace("`n", "`r`n"), $Utf8) }

# ----------------------------------------------------------------------------------------------- the jetways --
# A jetway SimObject = our own files (setup\objects\ASJW_<id>: sim.cfg, model.xml, texture.cfg) + per model file
# Aerosoft's glTF of that jetway with our edits (setup\patches\<key>.json) and its .bin put together from pieces of
# Aerosoft's own .bin and our own bytes (<key>.bin). The column under the raised jetways at A54-A66 comes the same
# way from Aerosoft's upper-deck walkway in its model library. Every Aerosoft file is checked first (SHA-256): with
# another version nothing is changed. Same result as tools/build_jetways.py (make_release.py checks every patch).
$LIB = 'scenery\EDDF\scenery\EDDF_modelLibrary.BGL'
$TipRepair  = 'Repair Aerosoft Mega Airport Frankfurt in Aerosoft One, then try again.'
$TipVersion = "This EDDF Jetways release was made with Aerosoft Frankfurt $TESTED. Aerosoft changed its jetway models: look for an update of EDDF Jetways."
function Get-Sha([byte[]]$b) {
    $h = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($h.ComputeHash($b))).Replace('-', '').ToLowerInvariant() } finally { $h.Dispose() }
}
function Read-At([IO.FileStream]$f, [long]$at, [long]$n) {
    $b = [byte[]]::new($n); [void]$f.Seek($at, 'Begin'); $got = 0
    while ($got -lt $n) { $r = $f.Read($b, $got, $n - $got); if ($r -le 0) { break }; $got += $r }
    if ($got -ne $n) { Stop-Setup "Aerosoft's model library ended unexpectedly: $($f.Name)" $TipRepair }
    return , $b
}
# where an ASCII text is first found in a (large) file, from a place on; -1: not found
function Find-InFile([IO.FileStream]$f, [string]$text, [long]$from) {
    $pos = $from
    while ($pos -lt $f.Length) {
        $n = [long][Math]::Min(32MB, $f.Length - $pos)
        $i = $Latin1.GetString((Read-At $f $pos $n)).IndexOf($text, $Ord)
        if ($i -ge 0) { return $pos + $i }
        if ($pos + $n -ge $f.Length) { break }
        $pos += $n - $text.Length + 1
    }
    return -1
}
$Sources = @{}
# one Aerosoft source of a patch: @{ Json = <text>; Bin = <bytes>; Name = <file> }, checked against the patch
function Get-Source([string]$vendor, $d) {
    if ($d.Contains('lib')) { $k = 'lib:' + $d['lib'] } else { $k = 'file:' + $d['file'] }
    if (-not $Sources.ContainsKey($k)) {
        if ($d.Contains('lib')) {
            $path = Join-Path $vendor $LIB
            if (-not [IO.File]::Exists($path)) { Stop-Setup "Aerosoft's model library was not found: $path" $TipRepair }
            $f = [IO.File]::OpenRead($path)
            try {
                $i = Find-InFile $f $d['lib'].ToUpperInvariant() 0
                if ($i -lt 0) { Stop-Setup "Aerosoft's upper-deck walkway (A54-A66) is not in its model library. Nothing was changed." $TipVersion }
                $g = Find-InFile $f 'glTF' $i
                if ($g -lt 0) { Stop-Setup "Aerosoft's upper-deck walkway (A54-A66) is not in its model library. Nothing was changed." $TipVersion }
                $clen = [long][BitConverter]::ToUInt32((Read-At $f $g 20), 12)
                $js = Read-At $f ($g + 20) $clen
                $blen = [long][BitConverter]::ToUInt32((Read-At $f ($g + 20 + $clen) 8), 0)
                $bin = Read-At $f ($g + 28 + $clen) $blen
            } finally { $f.Dispose() }
        }
        else {
            $path = Join-Path $vendor $d['file'].Replace('/', '\')
            $bp = [IO.Path]::ChangeExtension($path, '.bin')
            if (-not [IO.File]::Exists($path) -or -not [IO.File]::Exists($bp)) { Stop-Setup "Aerosoft's jetway model was not found: $path" $TipRepair }
            $js = [IO.File]::ReadAllBytes($path); $bin = [IO.File]::ReadAllBytes($bp)
        }
        $Sources[$k] = @{ JsonSha = (Get-Sha $js); BinSha = (Get-Sha $bin); Json = [Text.Encoding]::UTF8.GetString($js); Bin = $bin; Name = [IO.Path]::GetFileName($path) }
    }
    $src = $Sources[$k]
    if ($src.JsonSha -cne $d['json_sha256'] -or $src.BinSha -cne $d['bin_sha256']) {
        Stop-Setup "Aerosoft's jetway model $($src.Name) is another version. Nothing was changed." $TipVersion
    }
    return $src
}
# one edit as make_patches.py writes it: p = path (keys / indices), o = set | del | add (append to the list at p) | cut
function Invoke-JsonEdit($doc, $op) {
    $p = $op['p']; $o = $op['o']; $cur = $doc
    $n = $p.Count; if ($o -ceq 'set' -or $o -ceq 'del') { $n-- }
    for ($i = 0; $i -lt $n; $i++) { $k = $p[$i]; if ($k -is [string]) { $cur = $cur[$k] } else { $cur = $cur[[int](Get-Num $k)] } }
    if ($o -ceq 'add') { [void]$cur.Add($op['v']); return }
    if ($o -ceq 'cut') { $c = [int](Get-Num $op['v']); $cur.RemoveRange($c, $cur.Count - $c); return }
    $last = $p[$p.Count - 1]
    if ($o -ceq 'set') { if ($last -is [string]) { $cur[$last] = $op['v'] } else { $cur[[int](Get-Num $last)] = $op['v'] } }
    else { $cur.Remove($last) }
}
# one model file of a jetway, made from its patch: @{ Name = <file name>; Gltf = <bytes>; Bin = <bytes> }
function Get-PatchedModel([string]$vendor, [string]$key) {
    $pf = Join-Path $Here "setup\patches\$key.json"; $of = Join-Path $Here "setup\patches\$key.bin"
    if (-not [IO.File]::Exists($pf) -or -not [IO.File]::Exists($of)) { Stop-Setup "A file of the download is missing: setup\patches\$key" 'Unzip the whole zip first (right-click it, Extract All), then start Install.bat from the unzipped folder.' }
    $patch = Read-Json $pf; $own = [IO.File]::ReadAllBytes($of)
    $srcs = @(foreach ($d in $patch['sources']) { Get-Source $vendor $d })
    $out = [byte[]]::new([long](Get-Num $patch['bin_length'])); $pos = 0
    foreach ($e in $patch['pieces']) {
        if ($e[0] -ceq 'v') { $sb = $srcs[[int](Get-Num $e[1])].Bin; $at = [long](Get-Num $e[2]); $n = [long](Get-Num $e[3]) }
        else { $sb = $own; $at = [long](Get-Num $e[1]); $n = [long](Get-Num $e[2]) }
        if ($pos + $n -gt $out.Length -or $at + $n -gt $sb.Length) { Stop-Setup "The model patch $key does not fit. Nothing was changed." 'Unzip the whole download again and try again.' }
        [Array]::Copy($sb, $at, $out, $pos, $n); $pos += $n
    }
    if ($pos -ne $out.Length) { Stop-Setup "The model patch $key does not fit. Nothing was changed." 'Unzip the whole download again and try again.' }
    $doc = Read-JsonText $srcs[0].Json $srcs[0].Name
    foreach ($op in $patch['ops']) { Invoke-JsonEdit $doc $op }
    $b = New-Object Text.StringBuilder
    Add-Json $doc $b $false 0
    return @{ Name = $patch['out']; Gltf = $Utf8.GetBytes($b.ToString()); Bin = $out }
}
function Get-Objects { return , (Read-Json (Join-Path $Here 'setup\objects.json'))['objects'] }
function Build-Jetways([string]$vendor, [string]$dstRoot, $objs) {
    [void][IO.Directory]::CreateDirectory($dstRoot)
    $made = @{}; $i = 0
    foreach ($o in $objs) {
        Write-Progress -Activity 'Building the jetways' -Status $o['name'] -PercentComplete (100 * $i++ / $objs.Count)
        $dir = Join-Path $dstRoot $o['name']
        Copy-Tree (Join-Path $Here "setup\objects\$($o['name'])") $dir
        foreach ($key in $o['patches']) {
            if (-not $made.ContainsKey($key)) { $made[$key] = Get-PatchedModel $vendor $key }     # (several jetways share one)
            $m = $made[$key]
            Save-Bytes (Join-Path $dir "model\$($m.Name)") $m.Gltf
            Save-Bytes (Join-Path $dir ("model\" + [IO.Path]::ChangeExtension($m.Name, '.bin'))) $m.Bin
        }
    }
    Write-Progress -Activity 'Building the jetways' -Completed
    Say "  $($objs.Count) jetways built ($($made.Count) different model files)"
}

# ------------------------------------------------------------------------------------ airport files (.bgl) --
function Get-U16([byte[]]$b, [long]$o) { return [int][BitConverter]::ToUInt16($b, $o) }
function Get-U32([byte[]]$b, [long]$o) { return [long][BitConverter]::ToUInt32($b, $o) }
function Set-U32([byte[]]$b, [long]$o, [long]$v) { [Array]::Copy([BitConverter]::GetBytes([uint32]$v), 0, $b, $o, 4) }
function Get-Lat([long]$v) { return 90 - $v * 180.0 / (2.0 * 0x10000000) }
function Get-Lon([long]$v) { return $v * 360.0 / (3.0 * 0x10000000) - 180 }
function ConvertTo-LatUnits([double]$v) { return [long][Math]::Round((90 - $v) * 2.0 * 0x10000000 / 180) }
function ConvertTo-LonUnits([double]$v) { return [long][Math]::Round(($v + 180) * 3.0 * 0x10000000 / 360) }
function Get-Distance([double]$lat1, [double]$lon1, [double]$lat2, [double]$lon2) {
    $dn = ($lat1 - $lat2) * 111320; $de = ($lon1 - $lon2) * 111320 * [Math]::Cos($lat1 * [Math]::PI / 180)
    return [Math]::Sqrt($dn * $dn + $de * $de)
}
# the titles of the jetway records (0xDE) in a file, found by their pattern; for a quick look at any scenery file
function Get-JetwayTitles([byte[]]$b) {
    $s = $Latin1.GetString($b); $mark = [string][char]0xDE + [char]0
    $r = New-Object 'Collections.Generic.List[string]'
    for ($i = $s.IndexOf($mark, $Ord); $i -ge 0 -and $i + 30 -lt $b.Length; $i = $s.IndexOf($mark, $i + 1, $Ord)) {
        $sz = Get-U32 $b ($i + 2); $osz = Get-U32 $b ($i + 14); $oid = Get-U16 $b ($i + 18)
        if (-not ($sz -gt 60 -and $sz -lt 300 -and $osz -gt 40 -and $osz -lt $sz)) { continue }
        if ($oid -eq 0x19) { $fix = 48; $gap = 0 } elseif ($oid -eq 0x1D) { $fix = 76; $gap = 2 } else { continue }
        $o = $i + 18
        if ($o + $fix + 4 -gt $b.Length) { continue }
        $start = $o + $fix + 4 + $gap
        if ($start -ge $b.Length) { continue }
        $r.Add($s.Substring($start, [int][Math]::Min((Get-U32 $b ($o + $fix)), $b.Length - $start)))
    }
    return , $r
}
function Test-Title($titles, [string]$prefix) { foreach ($t in $titles) { if ($t.StartsWith($prefix, $OrdI)) { return $true } } return $false }
# every subsection: type, position of its table entry, data offset, size
function Get-Subsections([byte[]]$b) {
    $r = New-Object Collections.ArrayList
    $n = Get-U32 $b 0x14
    for ($s = 0; $s -lt $n; $s++) {
        $h = 0x38 + $s * 20; $off = Get-U32 $b ($h + 12); $sub = Get-U32 $b ($h + 8)
        for ($k = 0; $k -lt $sub; $k++) {
            $e = $off + $k * 16
            [void]$r.Add(@{ Type = (Get-U32 $b $h); Entry = $e; Data = (Get-U32 $b ($e + 8)); Size = (Get-U32 $b ($e + 12)) })
        }
    }
    return , $r
}
# the airport record's parts: id, position, size. The header's length differs per version: the one that fits exactly.
function Get-AirportParts([byte[]]$b, $subs) {
    $ap = @($subs | Where-Object { $_.Type -eq 3 })
    if ($ap.Count -ne 1) { Stop-Setup 'Unexpected airport file (expected one airport).' }
    $start = $ap[0].Data; $id = Get-U16 $b $start; $end = $start + (Get-U32 $b ($start + 2))
    if ($id -ne 0x56 -and $id -ne 0x113) { Stop-Setup 'Unexpected airport file (no airport record).' }
    for ($h = 0x20; $h -lt 0x100; $h += 2) {
        $r = New-Object Collections.ArrayList; $jetway = $false; $p = $start + $h
        while ($p + 6 -le $end) {
            $rid = [int][BitConverter]::ToUInt16($b, $p); $s = [long][BitConverter]::ToUInt32($b, $p + 2)
            if ($s -lt 6 -or $p + $s -gt $end) { break }
            [void]$r.Add(@($rid, $p, $s)); if ($rid -eq 0xDE) { $jetway = $true }
            $p += $s
        }
        if ($p -eq $end -and $jetway) { return , $r }
    }
    Stop-Setup 'Unexpected airport file (unknown layout).'
}
# its jetway records: position, size, stand ("A113", "103"), place, heading, object layout, model title
function Get-JetwayRecords([byte[]]$b, $subs) {
    $r = New-Object Collections.ArrayList
    foreach ($x in (Get-AirportParts $b $subs)) {
        if ($x[0] -ne 0xDE) { continue }
        $p = $x[1]; $o = $p + 18; $oid = Get-U16 $b $o
        if ($oid -eq 0x19) { $fix = 48; $gap = 0; $after = 2 } elseif ($oid -eq 0x1D) { $fix = 76; $gap = 2; $after = 3 } else { Stop-Setup 'Unexpected jetway record in the airport file.' }
        $len = Get-U32 $b ($o + $fix); $head = $fix + 4 + $gap
        if ((Get-U32 $b ($p + 14)) -ne $head + $len + $after) { Stop-Setup 'Unexpected jetway record in the airport file.' }
        $gate = Get-U16 $b ($p + 8); $suf = Get-U32 $b ($p + 10)
        if ($gate -ge 12) { $name = [string][char](65 + $gate - 12) } else { $name = "$gate" }
        $name += "$(Get-U16 $b ($p + 6))"
        if ($suf -ge 12 -and $suf -lt 38) { $name += [char][int](65 + $suf - 12) }
        [void]$r.Add(@{ Pos = $p; Size = $x[2]; Name = $name; Lat = (Get-Lat (Get-U32 $b ($o + 8))); Lon = (Get-Lon (Get-U32 $b ($o + 4)))
            Heading = (Get-U16 $b ($o + 22)) * 360.0 / 65536; Fix = $fix; Head = $head; After = $after; Title = $Latin1.GetString($b, $o + $head, $len).TrimEnd([char]0) })
    }
    return , $r
}
# New titles for the records (position -> title). Only the model name in those records changes, plus the sizes and
# offsets that follow from its length.
function Set-JetwayTitles([byte[]]$b, $subs, $recs, $want) {
    if ($want.Count -eq 0) { Stop-Setup 'None of the jetways in the airport file is one of the expected ones.' "Is this another Aerosoft Frankfurt version ($TESTED was used here)?" }
    $out = New-Object IO.MemoryStream; $copied = 0; $first = -1
    foreach ($r in $recs) {
        if (-not $want.ContainsKey($r.Pos)) { continue }
        $title = $want[$r.Pos]; $p = $r.Pos
        $newObj = $r.Head + $title.Length + $r.After
        $n = New-Object 'byte[]' ([int][Math]::Floor((18 + $newObj + 3) / 4) * 4)
        [Array]::Copy($b, $p, $n, 0, 18 + $r.Head)
        Set-U32 $n (18 + $r.Fix) $title.Length
        [void][Text.Encoding]::ASCII.GetBytes($title, 0, $title.Length, $n, 18 + $r.Head)
        $n[20] = [byte]($newObj -band 255); $n[21] = [byte]($newObj -shr 8)
        Set-U32 $n 2 $n.Length; Set-U32 $n 14 $newObj
        $out.Write($b, $copied, $p - $copied); $out.Write($n, 0, $n.Length)
        $copied = $p + $r.Size
        if ($first -lt 0) { $first = $p }
    }
    $out.Write($b, $copied, $b.Length - $copied)
    $res = $out.ToArray(); $delta = $res.Length - $b.Length
    foreach ($s in $subs) {
        if ($s.Type -eq 3) { Set-U32 $res ($s.Data + 2) ((Get-U32 $b ($s.Data + 2)) + $delta); Set-U32 $res ($s.Entry + 12) ($s.Size + $delta) }
        elseif ($s.Data -gt $first) { Set-U32 $res ($s.Entry + 8) ($s.Data + $delta) }
    }
    return , $res
}
# Terminal 3: Aerosoft places a second jetway at 19 stands as a scenery SimObject (no jetway record points at it). Each such
# placement gets our copy's title; ours has exactly the same length, so only the title bytes change.
# want: @(lat, lon, Aerosoft's title, our title). Returns how many were changed (in $b itself).
function Set-PlacementTitles([byte[]]$b, $want) {
    $n = 0
    for ($s = 0; $s -lt (Get-U32 $b 0x14); $s++) {
        $h = 0x38 + $s * 20
        if ((Get-U32 $b $h) -ne 0x25) { continue }
        $off = Get-U32 $b ($h + 12)
        for ($k = 0; $k -lt (Get-U32 $b ($h + 8)); $k++) {
            $o = Get-U32 $b ($off + $k * 16 + 8); $size = Get-U32 $b ($off + $k * 16 + 12); $p = $o
            while ($p -lt $o + $size) {
                $id = Get-U16 $b $p; $rs = Get-U16 $b ($p + 2)
                if ($rs -lt 4) { break }
                if ($id -eq 0x19) {
                    $len = Get-U32 $b ($p + 48)
                    $title = $Latin1.GetString($b, $p + 52, [Math]::Min($len, $b.Length - $p - 52)).TrimEnd([char]0)
                    $lat = Get-Lat (Get-U32 $b ($p + 8)); $lon = Get-Lon (Get-U32 $b ($p + 4))
                    foreach ($w in $want) {
                        if ($w[2] -cne $title -or (Get-Distance $lat $lon $w[0] $w[1]) -gt 0.5) { continue }
                        if ($w[3].Length -ne $len) { Stop-Setup 'Unexpected title length at a Terminal 3 jetway.' "Is this another Aerosoft Frankfurt version ($TESTED was used here)?" }
                        [void][Text.Encoding]::ASCII.GetBytes($w[3], 0, $w[3].Length, $b, $p + 52)
                        $n++
                    }
                }
                $p += $rs
            }
        }
    }
    return $n
}

# ----------------------------------------------------------------------------------- finding folders, files --
function Get-CleanPath([string]$s) { return $s.Trim().Trim('"', "'", ' ').TrimEnd('\') }
function Find-Community {
    foreach ($f in (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt'),
                   (Join-Path $env:APPDATA 'Microsoft Flight Simulator 2024\UserCfg.opt')) {
        if (-not [IO.File]::Exists($f)) { continue }
        $m = [regex]::Match([IO.File]::ReadAllText($f), 'InstalledPackagesPath\s+"([^"]+)"')
        if ($m.Success) { $c = [IO.Path]::Combine($m.Groups[1].Value, 'Community'); if ([IO.Directory]::Exists($c)) { return $c } }
    }
    return ''
}
function Test-Vendor([string]$root) {
    return [IO.Directory]::Exists("$root\SimObjects\Misc\EDDF_SimObjects_Jetways") -and [IO.File]::Exists("$root\scenery\EDDF\scenery\EDDF_Placements.bgl")
}
function Get-SortedFolders([string]$d) { $r = [IO.Directory]::GetDirectories($d); [Array]::Sort($r, [StringComparer]::Ordinal); return , $r }
function Find-Vendor([string]$c) {
    if (-not $c -or -not [IO.Directory]::Exists($c)) { return $null }
    foreach ($r in (Get-SortedFolders $c)) { if (Test-Vendor $r) { return $r } }
    return $null
}
$NoScenery = 'SimObjects', 'html_ui', 'ContentInfo', 'CGL', 'CGL-highres', 'Panels', 'Effects', 'Sound', 'Textures', 'Texture', 'MaterialLibs'
# every file under a folder; links inside it are not followed, folders that can't be read are skipped
function Get-Files([string]$root, [bool]$sceneryOnly = $false) {
    $r = New-Object 'Collections.Generic.List[string]'; $todo = New-Object 'Collections.Generic.Stack[string]'
    $todo.Push($root)
    while ($todo.Count -gt 0) {
        $d = $todo.Pop()
        try { $fs = [IO.Directory]::GetFiles($d); $ds = [IO.Directory]::GetDirectories($d) } catch { continue }
        $r.AddRange([string[]]$fs)
        foreach ($s in $ds) {
            if ($sceneryOnly -and $NoScenery -contains [IO.Path]::GetFileName($s)) { continue }
            try { if (([IO.File]::GetAttributes($s) -band [IO.FileAttributes]::ReparsePoint) -eq 0) { $todo.Push($s) } } catch { }
        }
    }
    return , $r
}
# the installed files with Aerosoft's (or our) EDDF jetways: Aerosoft's airport file and any other EDDF add-on with them
function Find-AirportFiles([string]$c, [string]$vendor) {
    $r = New-Object Collections.ArrayList
    $roots = Get-SortedFolders $c; $i = 0
    foreach ($root in $roots) {
        $name = [IO.Path]::GetFileName($root)
        Write-Progress -Activity 'Looking for EDDF airport files' -Status $name -PercentComplete (100 * $i++ / $roots.Length)
        if ($name -eq $PKG) { continue }
        foreach ($p in (Get-Files $root $true)) {
            if (-not $p.EndsWith('.bgl', $OrdI)) { continue }
            try {
                if ([IO.FileInfo]::new($p).Length -gt 60000000) { continue }
                $b = [IO.File]::ReadAllBytes($p)
            } catch { continue }
            $s = $Latin1.GetString($b)
            if ($s.IndexOf('EDDF_Jetway', $OrdI) -lt 0 -and $s.IndexOf('asjw_', $OrdI) -lt 0) { continue }
            $t = Get-JetwayTitles $b
            $ours = Test-Title $t 'asjw_'
            if (-not $ours -and -not (Test-Title $t 'EDDF_Jetway')) { continue }
            [void]$r.Add(@{ Root = $root; Path = $p; Package = $name; Rel = $p.Substring($root.Length + 1); Bytes = $b; SetUp = $ours; Other = ($root -ne $vendor) })
        }
    }
    Write-Progress -Activity 'Looking for EDDF airport files' -Completed
    return , $r
}
function Test-SimRunning { return [bool](Get-Process -Name 'FlightSimulator2024' -ErrorAction SilentlyContinue) }
function Copy-Tree([string]$src, [string]$dst) {
    [void][IO.Directory]::CreateDirectory($dst)
    foreach ($f in [IO.Directory]::GetFiles($src)) { [IO.File]::Copy($f, (Join-Path $dst ([IO.Path]::GetFileName($f))), $true) }
    foreach ($d in [IO.Directory]::GetDirectories($src)) { Copy-Tree $d (Join-Path $dst ([IO.Path]::GetFileName($d))) }
}
function Remove-Tree([string]$d) { if ([IO.Directory]::Exists($d)) { [IO.Directory]::Delete($d, $true) } }
function Save-Bytes([string]$path, [byte[]]$b) {
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
    if ([IO.File]::Exists($path)) {
        $a = [IO.File]::GetAttributes($path)
        if ($a -band [IO.FileAttributes]::ReadOnly) { [IO.File]::SetAttributes($path, $a -bxor [IO.FileAttributes]::ReadOnly) }
    }
    [IO.File]::WriteAllBytes($path, $b)
}
function Test-SameBytes([byte[]]$x, [byte[]]$y) { return $x.Length -eq $y.Length -and $Latin1.GetString($x) -ceq $Latin1.GetString($y) }
# the text of a package's layout.json ('' when it has none), and that text with the new size of one file
function Get-Layout([string]$pkgRoot) {
    $f = Join-Path $pkgRoot 'layout.json'
    if ([IO.File]::Exists($f)) { return $Latin1.GetString([IO.File]::ReadAllBytes($f)) }
    return ''
}
function Set-LayoutSize([string]$s, [string]$rel, [long]$size) {
    $m = [regex]::Match($s, '("path":\s*"' + [regex]::Escape($rel.Replace('\', '/')) + '",\s*"size":\s*)(\d+)', 'IgnoreCase')
    if (-not $m.Success) { return $s }
    return $s.Substring(0, $m.Groups[2].Index) + $size + $s.Substring($m.Index + $m.Length)
}
function Write-Layout([string]$dir) {
    $rels = New-Object 'Collections.Generic.List[string]'
    foreach ($f in (Get-Files $dir)) { $rel = $f.Substring($dir.Length + 1).Replace('\', '/'); if ($rel -cne 'layout.json' -and $rel -cne 'manifest.json') { $rels.Add($rel) } }
    $rels.Sort([StringComparer]::Ordinal)
    $content = New-List; $total = 0L
    foreach ($rel in $rels) {
        $fi = [IO.FileInfo]::new((Join-Path $dir $rel))
        $o = New-Obj; $o['path'] = $rel; $o['size'] = $fi.Length; $o['date'] = $fi.LastWriteTimeUtc.ToFileTimeUtc()
        [void]$content.Add($o); $total += $fi.Length
    }
    $l = New-Obj; $l['content'] = $content
    Save-Json $l (Join-Path $dir 'layout.json') $true
    $mf = Join-Path $dir 'manifest.json'; $m = Read-Json $mf
    $m['total_package_size'] = $total.ToString('D20')
    Save-Json $m $mf $true
}
# MSFS keeps an index per scenery package and shows the old objects until it is deleted; it makes a new one itself
function Remove-SceneryIndex([string]$package) {
    foreach ($d in (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\SceneryIndexes'), (Join-Path $env:APPDATA 'Microsoft Flight Simulator 2024\SceneryIndexes')) {
        $f = Join-Path $d "$package.dat"
        if ([IO.File]::Exists($f)) {
            try { [IO.File]::Delete($f); Say "  scenery index of $package deleted (MSFS makes a new one)" }
            catch { Say "  WARNING: could not delete $f - delete it yourself before starting MSFS, or the old jetways stay visible." 'Yellow' }
        }
    }
}
function Get-Version([string]$dir) {
    try {
        $m = [regex]::Match([IO.File]::ReadAllText((Join-Path $dir 'manifest.json')), '"package_version"\s*:\s*"(\d+(?:\.\d+){1,3})"')
        if ($m.Success) { return [version]$m.Groups[1].Value }
    } catch { }
    return $null
}
function Get-State {
    $st = $null
    if ([IO.File]::Exists($StateFile)) {
        try { $st = Read-Json $StateFile } catch { Stop-Setup "The list of the previous install is damaged: $StateFile" "Rename that file and try again. The originals it lists are in $BackupDir" }
    }
    if ($null -eq $st) { $st = New-Obj }
    if (-not $st.Contains('files')) { $st['files'] = New-Obj }
    return , $st
}

# ------------------------------------------------------------------------------------------------- GSX text --
# Per stand (and its MARS sub-gates, e.g. "gate d 4a", "gate c 15_mars_c15s") hasjetway, externaljetways and
# nopassengerstairs = 1 (as at EHAM); and a floor height for each of our jetway titles in [jetway_rootfloor_heights]
# (the profile has one per Aerosoft jetway model; ours: that value + the raise). Returns the new text and what was done.
function Get-GateName([string]$st) {
    $m = [regex]::Match($st, '^([A-Z]?)(\d+)$')
    if ($m.Groups[1].Value) { return 'gate ' + $m.Groups[1].Value.ToLowerInvariant() + ' ' + $m.Groups[2].Value }
    return 'gate ' + $m.Groups[2].Value
}
$GsxKeys = 'hasjetway', 'externaljetways', 'nopassengerstairs'
function Edit-GsxText([string]$s, $stands, $jws) {
    $nl = "`n"; if ($s.Contains("`r`n")) { $nl = "`r`n" }
    $trim = [char[]]"`r`n"; $found = 0; $sections = 0; $heights = 0
    foreach ($st in $stands) {
        $head = New-Object regex('(?m)^\[' + (Get-GateName $st) + '([a-z]|_[^\]\r\n]*)?\][ \t]*\r?$')
        $hit = $false; $m = $head.Match($s)
        while ($m.Success) {
            $i = $m.Index; $j = $s.IndexOf($nl + '[', $i + 1, $Ord); $last = $j -lt 0
            if ($last) { $j = $s.Length }
            $sec = $s.Substring($i, $j - $i)
            foreach ($k in $GsxKeys) {
                if ([regex]::IsMatch($sec, "(?m)^$k = ")) { $sec = [regex]::Replace($sec, "(?m)^$k = [^\r\n]*", "$k = 1") }
                else { $sec = $sec.TrimEnd($trim) + $nl + "$k = 1"; if (-not $last) { $sec += $nl } }
            }
            $s = $s.Substring(0, $i) + $sec + $s.Substring($j)
            $hit = $true; $sections++; $m = $head.Match($s, $i + $sec.Length)
        }
        if ($hit) { $found++ }
    }
    $fh = [regex]::Match($s, '(?m)^\[jetway_rootfloor_heights\][ \t]*\r?$')
    if ($fh.Success) {
        $i = $fh.Index; $j = $s.IndexOf($nl + '[', $i + 1, $Ord); $last = $j -lt 0
        if ($last) { $j = $s.Length }
        $sec = $s.Substring($i, $j - $i)
        foreach ($jw in $jws) {
            $v = [regex]::Match($sec, '(?m)^' + [regex]::Escape($jw['model'].ToLowerInvariant()) + ' = ([0-9.]+)')
            $tall = $null; if ($jw.Contains('tall') -and $jw['tall'] -is [Collections.Specialized.OrderedDictionary]) { $tall = $jw['tall'] }
            if (-not $v.Success -and $null -eq $tall) { continue }      # (the Terminal 3 jetways are not in Aerosoft's profile)
            if ($v.Success) { $h = [double]::Parse($v.Groups[1].Value, $Inv); if ($jw.Contains('raise_m')) { $h += Get-Num $jw['raise_m'] } }
            else { $h = Get-Num $tall['floor'] }       # Aerosoft's upper-deck walkway was a static object: no height in the profile
            $line = $jw['title'] + ' = ' + $h.ToString('0.###', $Inv)
            $own = '(?m)^' + [regex]::Escape($jw['title']) + ' = '
            if ([regex]::IsMatch($sec, $own)) { $sec = [regex]::Replace($sec, $own + '[^\r\n]*', $line) }
            else { $sec = $sec.TrimEnd($trim) + $nl + $line; if (-not $last) { $sec += $nl } }
            $heights++
        }
        $s = $s.Substring(0, $i) + $sec + $s.Substring($j)
    }
    return @{ Text = $s; Found = $found; Sections = $sections; Heights = $heights }
}

# ---------------------------------------------------------------------------------- checks before anything --
function Test-Writable([string]$dir) {
    $t = Join-Path $dir ('eddf-jetways-test-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    try { [IO.File]::WriteAllText($t, 'test'); [IO.File]::Delete($t); return $true } catch { return $false }
}
function Test-Download {
    foreach ($f in "package\$PKG\manifest.json", "package\$PKG\modules\eddf_jetways.wasm", "package\$PKG\scenery\eddf_jetways.bgl", "package\$EFB\manifest.json", 'setup\jetways.json', 'setup\objects.json') {
        if (-not [IO.File]::Exists((Join-Path $Here $f))) {
            Stop-Setup "A file of the download is missing: $f" 'Unzip the whole zip first (right-click it, Extract All), then start Install.bat from the unzipped folder.'
        }
    }
}
function Test-Folders([string]$c, [bool]$desktop, $jws) {
    if (-not $c -or -not [IO.Directory]::Exists($c)) {
        Stop-Setup 'The MSFS 2024 Community folder was not found.' "Choose it with option 3. It is the folder after InstalledPackagesPath in UserCfg.opt, plus \Community`n(option 5 shows where that file is)."
    }
    $vendor = Find-Vendor $c
    if (-not $vendor) {
        Stop-Setup "Aerosoft Mega Airport Frankfurt (EDDF) was not found in $c" ("- Is Aerosoft Frankfurt installed (or linked by Aerosoft One / your add-on manager) in THIS Community folder?`n" +
            "- Is it switched on in your add-on manager?`n- The Marketplace version can't be used: its files are encrypted.`n" +
            "Looked for a package with SimObjects\Misc\EDDF_SimObjects_Jetways and scenery\EDDF\scenery\EDDF_Placements.bgl.")
    }
    foreach ($j in $jws) {
        $d = "$vendor\SimObjects\Misc\$($j['model_dir'])\model.$($j['model'])"
        if (-not [IO.Directory]::Exists($d)) { Stop-Setup "Aerosoft's jetway model $($j['model']) is missing." "Your Aerosoft Frankfurt installation is incomplete or another version ($TESTED was used here). Repair it in Aerosoft One." }
    }
    if ($desktop) { return $vendor }
    $long = 0       # the longest path written: Windows stops at 260 characters
    foreach ($j in $jws) { $long = [Math]::Max($long, "\$PKG\SimObjects\Misc\ASJW_$($j['id'])_COL\model\$($j['model'])_LOD0.gltf".Length) }
    if ($c.Length + $long -ge 259) { Stop-Setup "The path of your Community folder is too long for Windows ($($c.Length) characters)." 'The packages folder of MSFS has to be in a shorter path, for example D:\MSFS2024.' }
    if (-not (Test-Writable $c)) { Stop-Setup "Windows does not allow writing in $c" $TipLocked }
    return $vendor
}
function Test-Space([string]$dir, [int]$mb) {
    try { $drive = [IO.Path]::GetPathRoot($dir); $free = [IO.DriveInfo]::new($drive).AvailableFreeSpace } catch { return }   # (a network folder)
    if ($free -lt $mb * 1MB) { Stop-Setup "Not enough free space on $drive ($([int]($free / 1MB)) MB free, $mb MB needed)." 'Free some space and try again.' }
}

# ------------------------------------------------------------------------------------- building everything --
# Makes every new and changed file in $work; changes nothing else. Returns the plan: packages, changed files, GSX files.
function Build-All([string]$c, [string]$vendor, [string]$gsxDir, [string]$work, $jws, $state) {
    $plan = @{ Packages = @(); Files = @(); Layouts = @{}; Gsx = @(); GsxRemove = $null }
    Say "Community folder:  $c"; Say "Aerosoft EDDF:     $vendor"
    $airports = Find-AirportFiles $c $vendor
    foreach ($o in @($airports | Where-Object { $_.Other })) { Say "Other EDDF add-on: $($o.Package) - EDDF Jetways is set up in it too" }
    if (@($airports | Where-Object { -not $_.Other }).Count -eq 0) { Stop-Setup "Aerosoft's airport file has no jetways this installer knows." "Is this another Aerosoft Frankfurt version ($TESTED was used here)?" }

    Say '1/4 Preparing the package ...'
    $pkgDir = Join-Path $work $PKG
    Copy-Tree (Join-Path $Here "package\$PKG") $pkgDir
    $mine = Get-Version (Join-Path $Here "package\$EFB"); $have = Get-Version (Join-Path $c $EFB)
    if ($have -and $have -ge $mine -and [IO.File]::Exists("$c\$EFB\html_ui\efb_ui\efb_apps\JetwaysApp\JetwaysApp.js")) { Say "  EFB app `"Jetways`": version $have is already installed - kept" }
    else { Copy-Tree (Join-Path $Here "package\$EFB") (Join-Path $work $EFB); $plan.Packages += $EFB; Say "  EFB app `"Jetways`": version $mine" }

    $objs = Get-Objects
    Say "2/4 Building the jetways from your Aerosoft jetway models ($($objs.Count); this takes a few minutes) ..."
    $misc = Join-Path $pkgDir 'SimObjects\Misc'
    Remove-Tree $misc
    Build-Jetways $vendor $misc $objs
    Write-Layout $pkgDir
    $plan.Packages += $PKG

    Say '3/4 Preparing the airport files ...'
    $byName = @{}; foreach ($j in $jws) { if ($j['record'] -is [string]) { $byName[$j['record']] = $j['title'] } }
    $place = @(foreach ($j in $jws) { if ($j['simobject'] -is [string]) { , @((Get-Num $j['lat']), (Get-Num $j['lon']), $j['simobject'], $j['title']) } })
    foreach ($af in $airports) {
        $key = Join-Path $af.Package $af.Rel; $orig = Join-Path $BackupDir "$key.orig"
        $src = $af.Bytes
        if ($af.SetUp) {
            if (-not [IO.File]::Exists($orig)) { Say "  ${key}: set up already, but its original is not in the backup - left as it is" 'Yellow'; continue }
            $src = [IO.File]::ReadAllBytes($orig)       # set up from the original every time
        }
        $new = [byte[]]$src.Clone()
        $placed = 0; if ($place.Count -gt 0) { $placed = Set-PlacementTitles $new $place }
        $subs = Get-Subsections $new; $recs = Get-JetwayRecords $new $subs; $want = @{}
        foreach ($r in $recs) { if ($byName.ContainsKey($r.Name)) { $want[$r.Pos] = $byName[$r.Name] } }
        if ($want.Count -eq 0) { Say "  ${key}: none of its jetways is one of ours - left as it is"; continue }
        $new = Set-JetwayTitles $new $subs $recs $want
        if ($placed -gt 0) { Say "  ${key}: $placed Terminal 3 jetways (scenery placements) pointed to the new ones" }
        Say "  ${key}: $($want.Count) of $($recs.Count) jetways pointed to the new ones"
        Save-Bytes (Join-Path $work $key) $new
        if (-not $plan.Layouts.ContainsKey($af.Root)) { $l = Get-Layout $af.Root; $plan.Layouts[$af.Root] = @{ Original = $l; New = $l } }
        $lay = $plan.Layouts[$af.Root]
        $lay.Original = Set-LayoutSize $lay.Original $af.Rel $src.Length
        $lay.New = Set-LayoutSize $lay.New $af.Rel $new.Length
        $plan.Files += @{ Key = $key; Package = $af.Package; Root = $af.Root; Rel = $af.Rel; Path = $af.Path; Original = $src; New = $new }
    }
    if ($plan.Files.Count -eq 0) { Stop-Setup "No EDDF airport file could be set up." "Is this another Aerosoft Frankfurt version ($TESTED was used here)? Repair it in Aerosoft One and try again." }
    $found = @{}; foreach ($f in $plan.Files) { foreach ($r in (Get-JetwayRecords $f.New (Get-Subsections $f.New))) { $found[$r.Name] = $true } }
    $lost = @($byName.Keys | Where-Object { -not $found.ContainsKey($_) })
    if ($lost.Count -gt 0) { Say "  WARNING: $($lost.Count) jetways were not found in the airport file ($($lost -join ', ')) - another version? ($TESTED was used here)" 'Yellow' }
    foreach ($root in $plan.Layouts.Keys) {
        if ($plan.Layouts[$root].New) { Save-Bytes (Join-Path $work "$([IO.Path]::GetFileName($root))\layout.json") $Latin1.GetBytes($plan.Layouts[$root].New) }
    }

    Say '4/4 Preparing the GSX profile ...'
    if (-not $gsxDir -or -not [IO.Directory]::Exists($gsxDir)) { Say '  GSX profile folder not found - skipped (fine without GSX)'; return $plan }
    $stands = New-Object Collections.ArrayList
    foreach ($j in $jws) { if (-not $stands.Contains($j['stand'])) { [void]$stands.Add($j['stand']) } }
    $any = $false
    foreach ($p in [IO.Directory]::GetFiles($gsxDir, '*.ini')) {
        $f = [IO.Path]::GetFileName($p)
        if (-not $f.StartsWith('eddf', $OrdI)) { continue }
        $any = $true; $now = [IO.File]::ReadAllBytes($p); $original = $now
        $orig = Join-Path $BackupDir "GSX\$f.orig"
        # set up by an earlier install: from the profile from before it, so the result is the same every time
        if ($state['files'].Contains("GSX\$f") -and [IO.File]::Exists($orig)) { $original = [IO.File]::ReadAllBytes($orig) }
        $r = Edit-GsxText $Latin1.GetString($original) $stands $jws
        $plan.Gsx += @{ Name = $f; Path = $p; Original = $original; New = $Latin1.GetBytes($r.Text); Created = $false }
        Say "  ${f}: $($r.Found) of $($stands.Count) stands set ($($r.Sections) gates incl. sub-gates), $($r.Heights) jetway floor heights"
    }
    if (-not $any) { Say '  no GSX profile for EDDF found - see README ("GSX")' }
    return $plan
}

# the backups and the list of what is changed, written before anything is changed
function Save-Backups([string]$c, $plan, $state) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $items = @(foreach ($f in $plan.Files) { , @($f.Key, $f.Original) }) + @(foreach ($f in $plan.Gsx) { if (-not $f.Created) { , @("GSX\$($f.Name)", $f.Original) } })
    foreach ($i in $items) {
        $dst = Join-Path $BackupDir "$($i[0]).orig"
        if ([IO.File]::Exists($dst)) {
            if (Test-SameBytes ([IO.File]::ReadAllBytes($dst)) $i[1]) { continue }
            [IO.File]::Copy($dst, "$dst.$stamp", $true)       # an older original is never thrown away
        }
        Save-Bytes $dst $i[1]
    }
    $state['package'] = Join-Path $c $PKG; $state['singles'] = $true
    foreach ($f in $plan.Files) { $o = New-Obj; $o['path'] = $f.Path; $o['package'] = $f.Root; $o['rel'] = $f.Rel; $state['files'][$f.Key] = $o }
    foreach ($f in $plan.Gsx) { $o = New-Obj; $o['path'] = $f.Path; if ($f.Created) { $o['created'] = $true }; $state['files']["GSX\$($f.Name)"] = $o }
    Save-Json $state $StateFile $true
}
function Get-ScenerySet($plan) { return @($PKG) + @($plan.Files | ForEach-Object { $_.Package } | Select-Object -Unique) }
function Get-Jetways { return , (Read-Json (Join-Path $Here 'setup\jetways.json'))['jetways'] }

function Install-Addon([string]$c, [string]$gsxDir) {
    Test-Download
    $jws = Get-Jetways
    $vendor = Test-Folders $c $false $jws
    [void][IO.Directory]::CreateDirectory($StateDir)
    Test-Space $StateDir 600; Test-Space $c 600
    $work = Join-Path $StateDir 'work'; Remove-Tree $work
    try {
        $state = Get-State
        $plan = Build-All $c $vendor $gsxDir $work $jws $state
        if (Test-SimRunning) { Stop-Setup 'MSFS 2024 was started meanwhile. Nothing was changed.' 'Close it and try again.' }
        Say 'Everything is built. Backing up and installing ...'
        Save-Backups $c $plan $state
        try {
            foreach ($n in $plan.Packages) { Remove-Tree (Join-Path $c $n); Copy-Tree (Join-Path $work $n) (Join-Path $c $n) }
            foreach ($f in $plan.Files) {
                Save-Bytes $f.Path $f.New
                if (-not (Test-SameBytes ([IO.File]::ReadAllBytes($f.Path)) $f.New)) { Stop-Setup "$($f.Path) was not written correctly." }
            }
            foreach ($root in $plan.Layouts.Keys) { if ($plan.Layouts[$root].New) { Save-Bytes (Join-Path $root 'layout.json') $Latin1.GetBytes($plan.Layouts[$root].New) } }
            foreach ($f in $plan.Gsx) { Save-Bytes $f.Path $f.New }
            if ($plan.GsxRemove -and [IO.File]::Exists($plan.GsxRemove)) { [IO.File]::Delete($plan.GsxRemove) }
        } catch {
            $err = $_
            Say "`nInstalling failed: $($err.Exception.GetBaseException().Message)" 'Red'
            Say 'Putting your original files back ...' 'Yellow'
            try { Uninstall-Addon $c $true; Say 'Your original files are back; EDDF Jetways is not installed now.' 'Yellow' }
            catch { Say "Not everything could be put back: $($_.Exception.GetBaseException().Message)`nRestart the PC and run Uninstall.bat. The originals are in $BackupDir" 'Red' }
            throw $err
        }
        foreach ($n in (Get-ScenerySet $plan)) { Remove-SceneryIndex $n }
    } finally { try { Remove-Tree $work } catch { } }
    Say "`nDone. Start MSFS 2024. In the sim, open the EFB app `"Jetways`" to choose doors." 'Green'
    Say "Backups of every changed file: $BackupDir"
    Say 'After an update of Aerosoft Frankfurt: run Install.bat again.'
}

# Option 2: the result goes to a folder on the Desktop, to be copied by hand
function Export-Addon([string]$c, [string]$gsxDir, [string]$outDir) {
    Test-Download
    $jws = Get-Jetways
    $vendor = Test-Folders $c $true $jws
    if (-not $outDir) { $outDir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'EDDF-Jetways-to-copy' }
    if ($outDir.Length -gt 120) { Stop-Setup "The path $outDir is too long." }
    $readme = Join-Path $outDir 'READ ME FIRST.txt'
    if ([IO.Directory]::Exists($outDir) -and [IO.Directory]::GetFileSystemEntries($outDir).Length -gt 0) {
        if (-not [IO.File]::Exists($readme)) { Stop-Setup "$outDir exists already and was not made by this installer." 'Rename or move that folder, then try again.' }
        Remove-Tree $outDir
    }
    try { [void][IO.Directory]::CreateDirectory($outDir); [void][IO.Directory]::CreateDirectory($StateDir); Save-Text $readme 'Not finished yet.' }
    catch { Stop-Setup "Windows does not allow writing in $outDir" 'Is the Desktop protected against changes by Windows? Start it with another folder: Install.bat -Action desktop -Output D:\EDDF-Jetways-to-copy' }
    Test-Space $outDir 600
    $one = Join-Path $outDir '1 - Community'; $two = Join-Path $outDir '2 - GSX'; $three = Join-Path $outDir '3 - Originals (to undo)'
    $state = Get-State
    $plan = Build-All $c $vendor $gsxDir $one $jws $state
    foreach ($f in $plan.Files) { Save-Bytes (Join-Path "$three\Community" $f.Key) $f.Original }
    foreach ($root in $plan.Layouts.Keys) { if ($plan.Layouts[$root].Original) { Save-Bytes "$three\Community\$([IO.Path]::GetFileName($root))\layout.json" $Latin1.GetBytes($plan.Layouts[$root].Original) } }
    foreach ($f in $plan.Gsx) { Save-Bytes (Join-Path $two $f.Name) $f.New; if (-not $f.Created) { Save-Bytes (Join-Path "$three\GSX" $f.Name) $f.Original } }
    Save-Backups $c $plan $state
    $changed = @($plan.Files | ForEach-Object { '  - ' + $_.Key }) -join "`n"
    $indexes = @(Get-ScenerySet $plan | ForEach-Object { "  - $_.dat" }) -join "`n"
    $t = "EDDF Jetways $Version - prepared for you. Your Community folder has not been changed.`n`n" +
        "TO INSTALL (with MSFS closed)`n`n1. Open `"1 - Community`", select everything in it (Ctrl+A) and copy it (Ctrl+C).`n2. Open your Community folder and paste (Ctrl+V):`n     $c`n" +
        "   Choose `"Replace the files in the destination`". Only these files of your scenery are replaced:`n$changed`n  - the layout.json of the same package(s)`n"
    if ($plan.Gsx.Count -gt 0) { $t += "3. Copy everything inside `"2 - GSX`" into your GSX profile folder the same way:`n     $gsxDir`n" }
    $t += "Then start MSFS.`n`nIf you still see the old jetways: close MSFS and delete these files (MSFS makes them again)`n$indexes`nin`n" +
        "  Microsoft Store: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\SceneryIndexes`n  Steam:           %APPDATA%\Microsoft Flight Simulator 2024\SceneryIndexes`n`n" +
        "TO UNDO`n`nRun Uninstall.bat. Or by hand: delete the folder $PKG from Community`n(and $EFB, if you use no other Jetways airport), and paste what is in `"3 - Originals (to undo)`" back.`n`n" +
        "After an update of Aerosoft Frankfurt: do not paste this folder again, run Install.bat again.`n"
    Save-Text $readme $t
    foreach ($n in (Get-ScenerySet $plan)) { Remove-SceneryIndex $n }
    Say "`nDone. The files are ready in:  $outDir" 'Green'
    Say 'Your Community folder was not changed. Now, with MSFS closed:' 'White'
    Say "  1. Copy everything inside `"1 - Community`" into  $c"
    Say '     and choose "Replace the files in the destination".'
    if ($plan.Gsx.Count -gt 0) { Say "  2. Copy everything inside `"2 - GSX`" into  $gsxDir" }
    Say 'The steps, and how to undo it, are also in READ ME FIRST.txt.'
}

function Uninstall-Addon([string]$c, [bool]$force = $false) {
    $state = Get-State; $files = $state['files']; $failed = 0
    foreach ($key in @($files.Keys)) {
        $info = $files[$key]; $path = $info['path']; $orig = Join-Path $BackupDir "$key.orig"
        try {
            if ($info.Contains('created')) { if ([IO.File]::Exists($path)) { [IO.File]::Delete($path); Say "removed $key (made by the installer)" }; continue }
            if (-not [IO.File]::Exists($path)) { continue }
            if (-not [IO.File]::Exists($orig)) { Say "WARNING: no backup of $key - left as it is. Repair that add-on to get its original back." 'Yellow'; continue }
            $o = [IO.File]::ReadAllBytes($orig); $now = [IO.File]::ReadAllBytes($path)
            $same = Test-SameBytes $o $now
            if ($info.Contains('package')) {
                if (-not $same) {
                    if (-not $force -and -not (Test-Title (Get-JetwayTitles $now) 'asjw_')) { Say "$key was updated since - left as it is"; continue }
                    Save-Bytes $path $o
                    Say "restored $key"
                }
                $l = Get-Layout $info['package']; $l2 = Set-LayoutSize $l $info['rel'] $o.Length
                if ($l2 -cne $l) { Save-Bytes (Join-Path $info['package'] 'layout.json') $Latin1.GetBytes($l2) }
                Remove-SceneryIndex ([IO.Path]::GetFileName($info['package']))
            }
            elseif (-not $same) {
                Save-Bytes (Join-Path $BackupDir "$key.before-uninstall") $now      # (in case you edited the profile since)
                Save-Bytes $path $o
                Say "restored $key"
            }
        } catch { $failed++; Say "WARNING: could not restore ${key}: $($_.Exception.GetBaseException().Message)" 'Yellow' }
    }
    $dirs = @()
    if ($state.Contains('package')) { $dirs += $state['package'] } elseif ($c) { $dirs += Join-Path $c $PKG }
    foreach ($d in $dirs) { if ([IO.Directory]::Exists($d)) { Remove-Tree $d; Say "removed $d"; Remove-SceneryIndex ([IO.Path]::GetFileName($d)) } }
    if ($dirs.Count -gt 0) {       # the shared EFB app: only when no other Jetways airport uses it
        $cc = [IO.Path]::GetDirectoryName($dirs[0]); $app = Join-Path $cc $EFB
        if ([IO.Directory]::Exists($app)) {
            $user = $null
            foreach ($p in $AirportPkgs) { if ($p -ne $PKG -and [IO.Directory]::Exists((Join-Path $cc $p))) { $user = $p; break } }
            if ($user) { Say "EFB app `"Jetways`": kept (still used by $user)" } else { Remove-Tree $app; Say "removed $app" }
        }
    }
    if ($failed -gt 0) { Stop-Setup "$failed file(s) could not be put back." "Close MSFS and Aerosoft One, then run Uninstall.bat again. The originals are in $BackupDir" }
    if ([IO.File]::Exists($StateFile)) { [IO.File]::Delete($StateFile) }
    if (-not $force) { Say "`nDone. EDDF Jetways is removed. (Backups are kept in $BackupDir)" 'Green' }
}

# ----------------------------------------------------------------------------------------------- the window --
function Show-Error($err) {
    $e = $err.Exception.GetBaseException(); $tip = ''
    if ($e.Data.Contains('tip')) { $tip = $e.Data['tip'] }
    elseif ($e -is [UnauthorizedAccessException]) { $tip = $TipLocked }
    elseif ($e -is [IO.IOException] -and ($e.HResult -band 0xFFFF) -ge 6000 -and ($e.HResult -band 0xFFFF) -le 6010) { $tip = $TipLocked }     # Windows' file encryption errors
    elseif ($e -is [IO.PathTooLongException] -or $e -is [IO.DirectoryNotFoundException]) { $tip = 'A folder disappeared or its path is too long. Unzip the download to a short path such as C:\Jetways and try again.' }
    elseif ($e -is [IO.IOException]) { $tip = "A file is in use or the disk is full. Close MSFS, Aerosoft One and add-on managers, or restart the PC, then try again.`n$TipDesktop" }
    Say "`nSTOPPED: $($e.Message)" 'Red'
    if ($tip) { Say "`nWhat to do:`n$tip" 'Yellow' }
    if (-not $e.Data.Contains('setup')) { Write-Log "($($e.GetType().FullName))`n$($err.ScriptStackTrace)" }
    Say "`nLog (send this when you ask for help): $LogFile"
}
function Invoke-Setup([string]$what) {
    Write-Log "---- $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $what $Version (script, Windows PowerShell $($PSVersionTable.PSVersion))"
    if (Test-SimRunning) { Say "`nMSFS 2024 is running. Close it first, then try again." 'Yellow'; return 2 }
    try {
        switch ($what) {
            'install'   { [void](Install-Addon $script:Community $script:Gsx) }
            'desktop'   { [void](Export-Addon $script:Community $script:Gsx $Output) }
            'uninstall' { [void](Uninstall-Addon $script:Community) }
        }
        return 0
    } catch { Show-Error $_; return 1 }
}
function Read-Folder([string]$what, [string]$now) {
    Write-Host "`n  $what" -ForegroundColor White
    if ($now) { Write-Host "  now: $now" }
    Write-Host '  Drag the folder from Explorer onto this window (or paste its path) and press Enter. Only Enter: keep it.'
    $p = Get-CleanPath (Read-Host '  Folder')
    if (-not $p) { return $now }
    if (-not [IO.Directory]::Exists($p)) { Write-Host "  That folder does not exist: $p" -ForegroundColor Red; return $now }
    return $p
}
function Select-Folders {
    $p = Read-Folder 'The MSFS 2024 Community folder' $script:Community
    if ($p) {
        if (Test-Vendor $p) {       # the Aerosoft Frankfurt folder itself was given
            $up = [IO.Path]::GetDirectoryName($p)
            if ([IO.Path]::GetFileName($up) -eq 'Community') { $p = $up; Write-Host "  That is Aerosoft Frankfurt itself; its Community folder is used: $p" }
            else {
                Write-Host "  That is a copy of Aerosoft Frankfurt outside Community. You don't need a copy: give the Community folder" -ForegroundColor Yellow
                Write-Host '  and choose 2. That works on the Desktop and leaves Community alone.' -ForegroundColor Yellow
                $p = $script:Community
            }
        }
        elseif ([IO.Directory]::Exists("$p\Community") -and -not (Find-Vendor $p)) { $p = "$p\Community"; Write-Host "  Using $p" }
    }
    $script:Community = $p
    $p = Read-Folder 'The GSX profile folder (optional)' $script:Gsx
    if ($p -and $p -notmatch '\\GSX\\MSFS$' -and [IO.Directory]::Exists("$p\GSX\MSFS")) { $p = "$p\GSX\MSFS" }
    $script:Gsx = $p
}
function Show-Tips {
    Write-Host @'

  TIPS
  - Close MSFS first. If a file stays "in use", also close Aerosoft One and your add-on manager.
  - Unzip the whole download to a normal folder, not in Community.
  - Order: install or update Aerosoft Frankfurt (and other EDDF add-ons) first, then run this.
    Run it again after every update of them.
  - Community folder not found? It is the folder after InstalledPackagesPath in UserCfg.opt, plus \Community:
      Microsoft Store: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt
      Steam:           %APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt
  - GSX profiles are normally in %APPDATA%\Virtuali\GSX\MSFS. Without GSX the add-on works too.
  - Rather not have a script change your Community folder? Choose 2: you get a folder on your Desktop with
    only the new and changed files, and you paste it into Community yourself. You don't need to copy
    Aerosoft Frankfurt to the Desktop first.
  - "Could not be encrypted", "access denied" or a locked scenery folder? Choose 2 and paste the result yourself.
    If that is refused too: copy the folder aerosoft-airport-eddf-frankfurt to your Desktop, move the old one out
    of Community (keep it until everything works), put the copy in Community and run Install.bat again.
  - Something going wrong halfway? Everything is built before any file is changed, and if installing
    fails, your original files are put back.
'@
}
function Show-Status {
    Write-Host "`n  EDDF Jetways $Version - for Aerosoft Mega Airport Frankfurt, MSFS 2024`n" -ForegroundColor Cyan
    $c = $script:Community; $v = $null
    if ($c -and [IO.Directory]::Exists($c)) { Write-Host "  [ok] Community folder   $c" -ForegroundColor Green; $v = Find-Vendor $c }
    else { Write-Host '  [!!] Community folder   not found - choose it with 3' -ForegroundColor Red }
    if ($v) {
        $vv = Get-Version $v; $note = ''; if ($vv -and "$vv" -ne $TESTED) { $note = "  (version $vv; made with $TESTED)" }
        Write-Host "  [ok] Aerosoft Frankfurt $([IO.Path]::GetFileName($v))$note" -ForegroundColor Green
    }
    else { Write-Host '  [!!] Aerosoft Frankfurt not found in that Community folder - see the tips (5)' -ForegroundColor Red }
    if ($script:Gsx -and [IO.Directory]::Exists($script:Gsx)) { Write-Host "  [ok] GSX profiles       $($script:Gsx)" -ForegroundColor Green }
    else { Write-Host '  [--] GSX profiles       not found (optional; choose it with 3)' -ForegroundColor DarkGray }
    if (Test-SimRunning) { Write-Host '  [!!] MSFS 2024          is running - close it first' -ForegroundColor Red }
    else { Write-Host '  [ok] MSFS 2024          is closed' -ForegroundColor Green }
    if ($c -and [IO.Directory]::Exists((Join-Path $c $PKG))) { Write-Host "  [ok] EDDF Jetways       $(Get-Version (Join-Path $c $PKG)) is installed now" -ForegroundColor Green }
}

$Version = Get-Version (Join-Path $Here "package\$PKG")
$Community = Get-CleanPath $Community; $Gsx = Get-CleanPath $Gsx; $Output = Get-CleanPath $Output
if (-not $Community) { $Community = Find-Community }
if (-not $Gsx) { $Gsx = Join-Path $env:APPDATA 'Virtuali\GSX\MSFS' }

if ($Action -eq 'askuninstall') {
    Show-Status
    if ((Read-Host "`n  Remove EDDF Jetways and put the original files back? (y/n)") -notmatch '^\s*y') { Write-Host '  Nothing changed.'; exit 0 }
    exit (Invoke-Setup 'uninstall')
}
if ($Action -ne 'menu') { exit (Invoke-Setup $Action) }
while ($true) {
    Show-Status
    Write-Host "`n  1  Install (or install again after an update)"
    Write-Host '  2  Prepare it on the Desktop, I copy it into Community myself'
    Write-Host '  3  Choose other folders'
    Write-Host '  4  Uninstall'
    Write-Host '  5  Tips and help'
    Write-Host '  Q  Quit'
    $answer = Read-Host "`n  Your choice"
    if ($null -eq $answer) { exit 0 }
    switch ($answer.Trim()) {
        '1' { if ((Invoke-Setup 'install') -eq 0) { exit 0 } }
        '2' { if ((Invoke-Setup 'desktop') -eq 0) { exit 0 } }
        '3' { Select-Folders }
        '4' { if ((Read-Host '  Remove EDDF Jetways and put the original files back? (y/n)') -match '^\s*y') { [void](Invoke-Setup 'uninstall') } }
        '5' { Show-Tips }
        'q' { exit 0 }
        default { Write-Host '  Type 1, 2, 3, 4, 5 or Q and press Enter.' -ForegroundColor Yellow }
    }
}
