# EDDM Jetways - installer / uninstaller, as a readable Windows PowerShell script.
# Started by Install.bat and Uninstall.bat. Needs nothing installed (Windows PowerShell 5.1 comes with Windows 10 / 11).
#
# Builds the add-on on this PC from YOUR OWN sim-wings Munich installation; nothing from sim-wings is in the download.
# Everything is first built in a work folder. Only when all of that worked are your files changed, with a backup first.
#
#   1. the package "eddm-jetways" (module) + "zz-eddm-jetways-scenery" (placements) + the shared EFB app "jetways-efb",
#   2. the jetways: copies of sim-wings' jetway models with animations the module can drive,
#   3. sim-wings' airport file (and any EDDM airport patch, e.g. zparking): the model name of the jetways,
#   4. the GSX profile(s) for EDDM: these stands have working jetways.
#
# It uses no internet connection, needs no administrator rights and starts no other program.
#
# Without the menu:  install.ps1 -Action install|desktop|uninstall [-Community <folder>] [-Gsx <folder>] [-Output <folder>]
# Log: %LOCALAPPDATA%\EDDM-Jetways\setup.log       Exit codes: 0 done, 1 stopped with an error, 2 MSFS is running
param(
    [ValidateSet('menu', 'install', 'desktop', 'uninstall', 'askuninstall')] [string]$Action = 'menu',
    [string]$Community = '',
    [string]$Gsx = '',
    [string]$Output = ''
)
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$Here     = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)   # the unzipped download
$PKG      = 'eddm-jetways'
$SCN      = 'zz-eddm-jetways-scenery'   # a package of its own that loads after the airport and its patches
$EFB      = 'jetways-efb'
$NONE     = 'mujw_none'                 # invisible object for an airport patch's own jetway records on our spots
$CREATED  = 'EDDM-Jetways.ini'          # the GSX profile made here when there is none
$TESTED   = '2.5.1'                     # sim-wings Munich version this was made for
$StateDir  = Join-Path $env:LOCALAPPDATA 'EDDM-Jetways'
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
   - copy the folder simwings-airport-eddm-munich from Community to your Desktop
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
function Read-Json([string]$path) {
    $root = New-List
    $stack = New-Object Collections.Stack
    $cur = $root; $isObj = $false; $key = $null
    foreach ($m in $JsonTokens.Matches([IO.File]::ReadAllText($path, [Text.Encoding]::UTF8))) {
        $t = $m.Value
        $c = [string]$t[0]
        if ($c -ceq ',' -or $c -ceq ':') { continue }
        if ($c -ceq '}' -or $c -ceq ']') {
            if ($stack.Count -eq 0) { Stop-Setup "$path is damaged (bad JSON)" }
            $f = $stack.Pop(); $cur = $f[0]; $isObj = $f[1]; $key = $null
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

# ----------------------------------------------------------------------------------------------- one jetway --
# Copies a sim-wings jetway model (all LODs) and adds animations for the parts the sim normally moves by IK (turn,
# tilt, telescope, cab, wheel leg, wheels) plus retimed copies of the canopy animations, driven by L:<prefix><NAME>.
$T_END = 100 / 30.0            # L:var value 0..100 maps onto 0..T_END s of key range (frame = value)
$LEG_MIN = -6.0; $LEG_MAX = 14.0
# the names a part can have in the models
$BONES = @{ tilt = 'Bone01', 'Bone_bridge_A'; ext2 = 'Bone02', 'Bone_Bridge_B'; ext3 = 'Bone03', 'Bone_Bridge_C'
            pivot = 'Pivot', 'Rotation_Head'; legtop = 'Bone07', 'Bone_Leg_01'; leg = 'Bone08', 'Bone_Leg_02' }
$HOOD = @(@('Link_Bend_L', 'HOOD_BEND_L'), @('Link_Bend_R', 'HOOD_BEND_R'), @('Link_Deployment_L', 'HOOD_DEP_L'),
          @('Link_Deployment_R', 'HOOD_DEP_R'), @('Link_Horizontal_Top', 'HOOD_TOP_H'), @('Link_Vertical_Top', 'HOOD_TOP_V'))

# the model being built: its glTF, its .bin as it was, the .bin with our data added, part name -> number
$Gltf = $null; $BinIn = $null; $BinOut = $null; $Nodes = $null

function Add-Accessor([double[]]$values, [int]$parts, [string]$kind) {
    while ($script:BinOut.Length % 4 -ne 0) { $script:BinOut.WriteByte(0) }
    $off = [int]$script:BinOut.Length
    foreach ($x in $values) { $script:BinOut.Write([BitConverter]::GetBytes([single]$x), 0, 4) }
    $bv = New-Obj
    $bv['buffer'] = 0; $bv['byteOffset'] = $off; $bv['byteLength'] = 4 * $values.Length
    [void]$script:Gltf['bufferViews'].Add($bv)
    $a = New-Obj
    $a['bufferView'] = $script:Gltf['bufferViews'].Count - 1; $a['componentType'] = 5126
    $a['count'] = [int]($values.Length / $parts); $a['type'] = $kind
    if ($kind -ceq 'SCALAR') {
        $mn = [double]::MaxValue; $mx = [double]::MinValue
        foreach ($x in $values) { $f = [double][single]$x; $mn = [Math]::Min($mn, $f); $mx = [Math]::Max($mx, $f) }
        $l = New-List; [void]$l.Add($mn); $a['min'] = $l
        $l = New-List; [void]$l.Add($mx); $a['max'] = $l
    }
    [void]$script:Gltf['accessors'].Add($a)
    return $script:Gltf['accessors'].Count - 1
}
function Get-Quat([double]$x, [double]$y, [double]$z, [double]$deg) {
    $h = $deg * [Math]::PI / 180.0 / 2; $s = [Math]::Sin($h)
    return , [double[]]@(($x * $s), ($y * $s), ($z * $s), [Math]::Cos($h))
}
function Get-QuatProduct([double[]]$qa, [double[]]$qb) {
    $ax, $ay, $az, $aw = $qa; $bx, $by, $bz, $bw = $qb
    return , [double[]]@(($aw * $bx + $ax * $bw + $ay * $bz - $az * $by), ($aw * $by - $ax * $bz + $ay * $bw + $az * $bx),
                         ($aw * $bz + $ax * $by - $ay * $bx + $az * $bw), ($aw * $bw - $ax * $bx - $ay * $by - $az * $bz))
}
function Get-Rotated([double[]]$q, [double[]]$v) {
    $x, $y, $z, $w = $q
    $tx = 2 * ($y * $v[2] - $z * $v[1]); $ty = 2 * ($z * $v[0] - $x * $v[2]); $tz = 2 * ($x * $v[1] - $y * $v[0])
    return , [double[]]@(($v[0] + $w * $tx + ($y * $tz - $z * $ty)), ($v[1] + $w * $ty + ($z * $tx - $x * $tz)), ($v[2] + $w * $tz + ($x * $ty - $y * $tx)))
}
function Get-NodeId([string]$n) {
    if (-not $script:Nodes.ContainsKey($n)) { Stop-Setup "The sim-wings jetway model has no part called $n." 'Is this a newer sim-wings version? Please report it.' }
    return $script:Nodes[$n]
}
function Get-Node([string]$n) { return , $script:Gltf['nodes'][(Get-NodeId $n)] }
function Get-Bone([string]$part) { foreach ($n in $BONES[$part]) { if ($script:Nodes.ContainsKey($n)) { return $n } } return $null }
function Get-Vec([string]$node, [string]$what, [double[]]$def) {
    $n = Get-Node $node
    if (-not $n.Contains($what)) { return , $def }
    return , [double[]]@(foreach ($x in $n[$what]) { Get-Num $x })
}
function Get-RestR([string]$n) { return , (Get-Vec $n 'rotation' @(0, 0, 0, 1)) }
function Get-RestT([string]$n) { return , (Get-Vec $n 'translation' @(0, 0, 0)) }
function New-NumList([double[]]$v) { $l = New-List; foreach ($x in $v) { [void]$l.Add([double]$x) }; return , $l }
function New-Channel([int]$sampler, [string]$node, [string]$path) {
    $t = New-Obj; $t['node'] = [int](Get-NodeId $node); $t['path'] = $path
    $c = New-Obj; $c['sampler'] = $sampler; $c['target'] = $t
    return , $c
}
function New-Sampler($inp, $out, $interpolation) {
    $s = New-Obj; $s['input'] = $inp; $s['output'] = $out; $s['interpolation'] = $interpolation
    return , $s
}
# one animation: the key values 0..100 and, one after the other, the numbers of every key
function Add-Anim([string]$name, [string]$node, [string]$path, [int[]]$steps, [double[]]$values) {
    $times = [double[]]@(foreach ($v in $steps) { $v / 100.0 * $T_END })
    $inp = Add-Accessor $times 1 'SCALAR'
    if ($path -ceq 'rotation') { $o = Add-Accessor $values 4 'VEC4' } else { $o = Add-Accessor $values 3 'VEC3' }
    $sl = New-List; [void]$sl.Add((New-Sampler $inp $o 'LINEAR'))
    $cl = New-List; [void]$cl.Add((New-Channel 0 $node $path))
    $a = New-Obj; $a['name'] = $name; $a['samplers'] = $sl; $a['channels'] = $cl
    [void]$script:Gltf['animations'].Add($a)
}
# a translation track added to the animation made last
function Add-Track([string]$node, [double[]]$values) {
    $a = $script:Gltf['animations'][$script:Gltf['animations'].Count - 1]
    $inp = $a['samplers'][0]['input']
    [void]$a['samplers'].Add((New-Sampler $inp (Add-Accessor $values 3 'VEC3') 'LINEAR'))
    [void]$a['channels'].Add((New-Channel 1 $node 'translation'))
}
function Get-Steps([int]$step) { return , [int[]]@(for ($v = 0; $v -le 100; $v += $step) { $v }) }
# a turn around one axis (-deg .. +deg over 0..100) in front of a part's own rotation, as a list of numbers
function Get-Turns([int[]]$steps, [int[]]$axis, [double]$deg, [double[]]$rest) {
    $r = New-Object 'Collections.Generic.List[double]'
    foreach ($v in $steps) {
        $q = Get-Quat $axis[0] $axis[1] $axis[2] (($v - 50) / 50.0 * $deg)
        if ($rest) { $q = Get-QuatProduct $q $rest }
        $r.AddRange([double[]]$q)
    }
    return , $r.ToArray()
}

function Edit-Model([double[]]$extMax, [double]$raise) {
    $script:Nodes = New-Object 'Collections.Generic.Dictionary[string,int]'
    $ns = $script:Gltf['nodes']
    $parent = @{}
    for ($i = 0; $i -lt $ns.Count; $i++) {
        if ($null -ne $ns[$i]['name']) { $script:Nodes[$ns[$i]['name']] = $i }
        if ($ns[$i].Contains('children')) { foreach ($c in $ns[$i]['children']) { $parent[[int](Get-Num $c)] = $i } }
    }
    $pv = Get-Bone 'pivot'; $lt = Get-Bone 'legtop'; $lb = Get-Bone 'leg'; $b1 = Get-Bone 'tilt'
    if (-not $pv -or -not $lt -or -not $lb -or -not $b1) { Stop-Setup 'Unexpected sim-wings jetway model (cab, tunnel or wheel leg not found).' 'Is this a newer sim-wings version? Please report it.' }
    $raisedT = $null
    if ($raise -ne 0) {     # the A380 bridge (A113) is this model raised: Rotation_Base is lifted by an animation track
        $t = Get-RestT 'Rotation_Base'
        $rs = 1.0; $rig = Get-Node 'RIG'
        if ($rig.Contains('scale')) { $rs = Get-Num $rig['scale'][1] }
        $raisedT = [double[]]@($t[0], ($t[1] + $raise / $rs), $t[2])
    }
    # a new node between the cab pivot and its parent, that keeps the cab level while the tunnel tilts
    $ci = Get-NodeId $pv
    if (-not $parent.ContainsKey($ci)) { Stop-Setup "Unexpected jetway model ($pv has no parent)." }
    $nn = New-Obj; $nn['name'] = 'JW2_CabLevel'
    $l = New-List; [void]$l.Add([int]$ci); $nn['children'] = $l
    $u = New-Obj; $u['id'] = 'JW2_CabLevel'; $x = New-Obj; $x['ASOBO_unique_id'] = $u; $nn['extensions'] = $x
    [void]$ns.Add($nn)
    $kids = $ns[$parent[$ci]]['children']
    for ($i = 0; $i -lt $kids.Count; $i++) { if ((Get-Num $kids[$i]) -eq $ci) { $kids[$i] = [int]($ns.Count - 1) } }
    $script:Nodes['JW2_CabLevel'] = $ns.Count - 1

    $s5 = Get-Steps 5; $s10 = Get-Steps 10; $s1 = Get-Steps 1
    $yAxis = 0, 1, 0; $zAxis = 0, 0, 1
    Add-Anim 'JW2_ROT' 'Rotation_Base' 'rotation' $s5 (Get-Turns $s5 $yAxis 180 (Get-RestR 'Rotation_Base'))
    if ($raisedT) { Add-Track 'Rotation_Base' @(foreach ($v in $s5) { $raisedT }) }
    Add-Anim 'JW2_TILT' $b1 'rotation' $s10 (Get-Turns $s10 $zAxis 15 (Get-RestR $b1))
    Add-Anim 'JW2_CABLEVEL' 'JW2_CabLevel' 'rotation' $s10 (Get-Turns $s10 $zAxis 15 $null)
    $pp = Get-RestT $pv     # turns around the cab pivot
    Add-Track 'JW2_CabLevel' @(foreach ($v in $s10) {
        $r = Get-Rotated (Get-Quat 0 0 1 (($v - 50) / 50.0 * 15.0)) $pp
        $pp[0] - $r[0]; $pp[1] - $r[1]; $pp[2] - $r[2]
    })
    Add-Anim 'JW2_LEGLEVEL' $lt 'rotation' $s10 (Get-Turns $s10 $zAxis 15 (Get-RestR $lt))
    foreach ($k in 0, 1) {
        $part = Get-Bone ('ext2', 'ext3')[$k]
        if (-not $part -or $extMax[$k] -le 0) { continue }
        $t = Get-RestT $part
        Add-Anim ('JW2_EXT2', 'JW2_EXT3')[$k] $part 'translation' @(0, 100) @(0.0, $t[1], $t[2], $extMax[$k], $t[1], $t[2])
    }
    Add-Anim 'JW2_CAB' $pv 'rotation' $s5 (Get-Turns $s5 $yAxis 180 (Get-RestR $pv))
    $t = Get-RestT $lb
    Add-Anim 'JW2_LEG' $lb 'translation' @(0, 100) @($LEG_MIN, $t[1], $t[2], $LEG_MAX, $t[1], $t[2])
    Add-Anim 'JW2_WHEEL_STEER' 'Wheel_Ctrl_Orient' 'rotation' $s5 (Get-Turns $s5 (1, 0, 0) 90 (Get-RestR 'Wheel_Ctrl_Orient'))
    $rr = Get-RestR 'Wheel_Ctrl_Rotate'; $roll = New-Object 'Collections.Generic.List[double]'
    foreach ($v in $s1) { $roll.AddRange([double[]](Get-QuatProduct $rr (Get-Quat 0 0 1 (($v - 50) * 36.0)))) }
    Add-Anim 'JW2_WHEEL_ROLL' 'Wheel_Ctrl_Rotate' 'rotation' $s1 $roll.ToArray()

    foreach ($h in $HOOD) {      # the model's own canopy animations, retimed to 0..100
        $a = $null
        foreach ($x in $script:Gltf['animations']) { if ($x['name'] -ceq $h[0]) { $a = $x; break } }
        if ($null -eq $a) { continue }      # (a LOD without that canopy part)
        $tMax = [double]::MinValue
        foreach ($s in $a['samplers']) { $tMax = [Math]::Max($tMax, (Get-Num $script:Gltf['accessors'][(Get-Int $s 'input' 0)]['max'][0])) }
        $rot = @{}
        foreach ($c in $a['channels']) { if ($c['target']['path'] -ceq 'rotation') { $rot[(Get-Int $c 'sampler' 0)] = $true } }
        $samplers = New-List; $si = 0
        foreach ($s in $a['samplers']) {
            $acc = $script:Gltf['accessors'][(Get-Int $s 'input' 0)]
            $off = (Get-Int $script:Gltf['bufferViews'][(Get-Int $acc 'bufferView' 0)] 'byteOffset' 0) + (Get-Int $acc 'byteOffset' 0)
            $count = Get-Int $acc 'count' 0
            $times = [double[]]@(for ($i = 0; $i -lt $count; $i++) { [double][BitConverter]::ToSingle($script:BinIn, $off + $i * 4) / $tMax * $T_END })
            $out = $s['output']
            if ($rot.ContainsKey($si)) {    # two keys with opposite signs of the same rotation: made continuous
                $oa = $script:Gltf['accessors'][(Get-Int $s 'output' 0)]
                $obv = $script:Gltf['bufferViews'][(Get-Int $oa 'bufferView' 0)]
                $oo = (Get-Int $obv 'byteOffset' 0) + (Get-Int $oa 'byteOffset' 0); $st = Get-Int $obv 'byteStride' 16; $n = Get-Int $oa 'count' 0
                $q = New-Object 'double[]' (4 * $n)
                for ($k = 0; $k -lt $n; $k++) { for ($c = 0; $c -lt 4; $c++) { $q[4 * $k + $c] = [BitConverter]::ToSingle($script:BinIn, $oo + $k * $st + $c * 4) } }
                $flipped = $false
                for ($k = 1; $k -lt $n; $k++) {
                    $dot = 0.0
                    for ($c = 0; $c -lt 4; $c++) { $dot += $q[4 * $k - 4 + $c] * $q[4 * $k + $c] }
                    if ($dot -lt 0) { for ($c = 0; $c -lt 4; $c++) { $q[4 * $k + $c] = - $q[4 * $k + $c] }; $flipped = $true }
                }
                if ($flipped) { $out = Add-Accessor $q 4 'VEC4' }
            }
            $ip = 'LINEAR'; if ($s.Contains('interpolation')) { $ip = $s['interpolation'] }
            [void]$samplers.Add((New-Sampler (Add-Accessor $times 1 'SCALAR') $out $ip))
            $si++
        }
        $na = New-Obj; $na['name'] = 'JW2_' + $h[0].ToUpperInvariant(); $na['channels'] = $a['channels']; $na['samplers'] = $samplers
        [void]$script:Gltf['animations'].Add($na)
    }
    # the warning lights follow the sim's own jetway wheel speed, which these objects never have: hidden
    foreach ($n in 'FlashLight', 'FloodLight') { if ($script:Nodes.ContainsKey($n)) { (Get-Node $n)['scale'] = New-NumList @(0, 0, 0) } }
    if ($raise -ne 0 -and $script:Nodes.ContainsKey('STATIC')) {     # its column stretched up to the raised rotunda
        $top = 5.166 - 0.25
        (Get-Node 'STATIC')['scale'] = New-NumList @(1, (($top + $raise) / $top), 1)
    }
}

# the LODs and telescope limits of a model, from its XML
function Get-ModelInfo([string]$src) {
    $xmls = [IO.Directory]::GetFiles($src, '*.xml')
    if ($xmls.Length -eq 0) { Stop-Setup "No model XML in $src" 'Your sim-wings installation looks incomplete: repair or reinstall it in Aerosoft One.' }
    $xml = [IO.File]::ReadAllText($xmls[0])
    $lods = @(foreach ($m in [regex]::Matches($xml, '<LOD\s[^>]*?MinSize="([^"]+)"[^>]*?ModelFile="([^"]+)"', 'IgnoreCase')) { , @($m.Groups[1].Value, $m.Groups[2].Value) })
    $tele = $BONES['ext2'] + $BONES['ext3']
    $max = @(foreach ($blk in ($xml -csplit '<IKConstraint>')) {
        $n = [regex]::Match($blk, '<Node>([^<]+)</Node>'); $x = [regex]::Match($blk, '<X\s+min="([^"]+)"\s+max="([^"]+)"')
        if ($n.Success -and $x.Success -and $tele -ccontains $n.Groups[1].Value) { [double]::Parse($x.Groups[2].Value, $Inv) }
    })
    if ($max.Count -eq 0 -or $lods.Count -eq 0) { Stop-Setup "Unexpected model XML in $src" 'Is this a newer sim-wings version? Please report it.' }
    $e3 = 0.0; if ($max.Count -gt 1) { $e3 = $max[1] }
    return @{ Lods = $lods; Ext = [double[]]@($max[0], $e3) }
}

function Get-MoveXml([string]$lv, [string]$anim, [string]$var, [string]$speed) {
    return "`t`t<UseTemplate Name=`"ASOBO_SimObject_Smooth_VarEvolution`">`n" +
        "`t`t`t<ANIM_NAME>$anim</ANIM_NAME>`n" +
        "`t`t`t<VAR_TARGET>L:$lv$var, number</VAR_TARGET>`n" +
        "`t`t`t<VAR_CURRENT>O:XMLVAR_${anim}_CUR</VAR_CURRENT>`n" +
        "`t`t`t<MIN_POSITION>0</MIN_POSITION>`n`t`t`t<MAX_POSITION>100</MAX_POSITION>`n" +
        "`t`t`t<SPEED>$speed</SPEED>`n" +
        "`t`t`t<ANIMATION_BASE_CODE>(L:${lv}SNAP, number) 1 == if{ (L:$lv$var, number) (&gt;O:XMLVAR_${anim}_CUR) }</ANIMATION_BASE_CODE>`n" +
        "`t`t</UseTemplate>"
}

# All jetways. Every jetway is one of sim-wings' few models, so each model is made once and then copied.
function Build-Jetways([string]$vendor, [string]$dstRoot, $jws) {
    $cache = @{}; $done = 0
    foreach ($j in $jws) {
        $id = $j['id']; $lv = $j['lvar_prefix']; $model = $j['model']; $raise = Get-Num $j['raise_m']
        Write-Progress -Activity 'Building the jetways' -Status "$done of $($jws.Count) (jetway $id)" -PercentComplete (100 * $done / $jws.Count)
        $key = "$model $raise"
        if (-not $cache.ContainsKey($key)) {
            $src = Join-Path $vendor "SimObjects\Landmarks\$($j['model_dir'])\model.$model"
            $info = Get-ModelInfo $src
            $files = @()
            foreach ($lod in $info.Lods) {
                $bin = [IO.Path]::GetFileNameWithoutExtension($lod[1]) + '.bin'
                $script:Gltf = Read-Json (Join-Path $src $lod[1])
                $script:BinIn = [IO.File]::ReadAllBytes((Join-Path $src $bin))
                $script:BinOut = New-Object IO.MemoryStream
                $script:BinOut.Write($script:BinIn, 0, $script:BinIn.Length)
                Edit-Model $info.Ext $raise
                $script:Gltf['buffers'][0]['byteLength'] = [int]$script:BinOut.Length
                $script:Gltf['buffers'][0]['uri'] = $bin
                $b = New-Object Text.StringBuilder
                Add-Json $script:Gltf $b $false 0
                $files += , @($lod[1], $Utf8.GetBytes($b.ToString()))
                $files += , @($bin, $script:BinOut.ToArray())
            }
            $cache[$key] = @{ Files = $files; Info = $info }
        }
        $info = $cache[$key].Info; $ext = $info.Ext
        $obj = Join-Path $dstRoot "MUJW_$id"; $md = Join-Path $obj 'model'; $tx = Join-Path $obj 'texture'
        [void][IO.Directory]::CreateDirectory($md); [void][IO.Directory]::CreateDirectory($tx)
        # sim-wings' own textures are used from its package (nothing copied)
        Save-Text (Join-Path $tx 'texture.cfg') "[fltsim]`nfallback.1=..\..\..\Landmarks\$($j['model_dir'])\texture`n"
        foreach ($f in $cache[$key].Files) { [IO.File]::WriteAllBytes((Join-Path $md $f[0]), $f[1]) }
        # animation, L:var, speed in value units per second (the module mirrors these speeds)
        $s2 = [Math]::Round(50 / $ext[0], 3).ToString('0.###', $Inv)
        $s3 = '1.0'; if ($ext[1] -gt 0) { $s3 = [Math]::Round(50 / $ext[1], 3).ToString('0.###', $Inv) }
        $driven = @(@('JW2_ROT', 'ROT', '1.2'), @('JW2_TILT', 'TILT', '2.0'), @('JW2_CABLEVEL', 'TILT_INV', '2.0'), @('JW2_LEGLEVEL', 'TILT_INV', '2.0'),
            @('JW2_EXT2', 'EXT2', $s2), @('JW2_EXT3', 'EXT3', $s3), @('JW2_CAB', 'CAB', '3.0'),
            @('JW2_LEG', 'LEG', '5.0'), @('JW2_WHEEL_STEER', 'WHEEL_STEER', '60.0'), @('JW2_WHEEL_ROLL', 'WHEEL_ROLL', '4.0'))
        foreach ($h in $HOOD) { $driven += , @(('JW2_' + $h[0].ToUpperInvariant()), $h[1], '25.0') }
        $decl = @(foreach ($d in $driven) { "`t<Animation name=`"$($d[0])`" guid=`"$([Guid]::NewGuid())`" type=`"Standard`"/>" }) -join "`n"
        $move = @(foreach ($d in $driven) { Get-MoveXml $lv $d[0] $d[1] $d[2] }) -join "`n"
        $lodx = @(foreach ($l in $info.Lods) { "`t`t<LOD MinSize=`"$($l[0])`" ModelFile=`"$($l[1])`"/>" }) -join "`n"
        Save-Text (Join-Path $md 'model.xml') ("<?xml version=`"1.0`" encoding=`"utf-8`" ?>`n<!-- Code-driven copy of sim-wings $model ($id), built from the user's own install. Personal use only.`n" +
            "     Moved by the EDDM Jetways module through L:$lv* -->`n" +
            "<ModelInfo version=`"1.1`" guid=`"{$([Guid]::NewGuid())}`">`n`t<LODS>`n$lodx`n`t</LODS>`n$decl`n</ModelInfo>`n`n" +
            "<ModelBehaviors>`n`t<Include Path=`"Asobo\Misc\SimObjects.xml`"/>`n`t<Component ID=`"JW2_MOVE`">`n$move`n`t</Component>`n</ModelBehaviors>`n")
        Save-Text (Join-Path $md 'model.CFG') "[models]`nnormal=model.xml`n"
        Save-Text (Join-Path $obj 'sim.cfg') "[fltsim.0]`ntitle=$($j['title'])`nmodel=`ntexture=`n`n[General]`ncategory=StaticObject`nDistanceToNotAnimate=2000`n`n[Surface]`nIgnoreObjectsCollision=1`n"
        $done++
    }
    Write-Progress -Activity 'Building the jetways' -Completed
    Say "  jetways built: $done"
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
$EddmBox = @(48.33, 48.38, 11.74, 11.83)       # lat min/max, lon min/max: only placements at EDDM count
# the titles of the jetway records (0xDE) in a file, found by their pattern; for a quick look at any scenery file
# ($atEddm: only the jetways that stand at EDDM)
function Get-JetwayTitles([byte[]]$b, [bool]$atEddm = $false) {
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
        if ($atEddm) {
            $lat = Get-Lat (Get-U32 $b ($o + 8)); $lon = Get-Lon (Get-U32 $b ($o + 4))
            if ($lat -lt $EddmBox[0] -or $lat -gt $EddmBox[1] -or $lon -lt $EddmBox[2] -or $lon -gt $EddmBox[3]) { continue }
        }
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
# A record of an unknown kind stops the install in sim-wings' own file. In the file of another add-on ($odd: a list) it
# is left as it is, and described in that list.
function Get-JetwayRecords([byte[]]$b, $subs, $odd = $null) {
    $r = New-Object Collections.ArrayList
    foreach ($x in (Get-AirportParts $b $subs)) {
        if ($x[0] -ne 0xDE) { continue }
        $p = $x[1]; $o = $p + 18; $oid = Get-U16 $b $o
        if ($oid -eq 0x19) { $fix = 48; $gap = 0; $after = 2 } elseif ($oid -eq 0x1D) { $fix = 76; $gap = 2; $after = 3 } else { $fix = 0 }
        $what = "object 0x$($oid.ToString('X2')), record size $($x[2]), object size $(Get-U32 $b ($p + 14)), at byte $p"
        if ($fix -gt 0) { $len = Get-U32 $b ($o + $fix); $head = $fix + 4 + $gap }
        if ($fix -eq 0 -or (Get-U32 $b ($p + 14)) -ne $head + $len + $after) {
            if ($null -eq $odd) { Stop-Setup "Unexpected jetway record in the airport file ($what)." }
            [void]$odd.Add($what); continue
        }
        $gate = Get-U16 $b ($p + 8); $suf = Get-U32 $b ($p + 10)
        if ($gate -ge 12) { $name = [string][char](65 + $gate - 12) } elseif ($gate -eq 10) { $name = '' } else { $name = "$gate" }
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
    if ($want.Count -eq 0) { Stop-Setup 'None of the jetways in the airport file is one of the expected ones.' "Is this another sim-wings version ($TESTED was used here)?" }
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
# the gate parking spots: name as our stands ("A113" / "108"), lat, lon
function Get-Gates([byte[]]$b, $subs) {
    $r = New-Object Collections.ArrayList
    foreach ($x in (Get-AirportParts $b $subs)) {
        if ($x[0] -ne 0xE7) { continue }
        $n = Get-U16 $b ($x[1] + 6); $q = $x[1] + 8
        for ($i = 0; $i -lt $n -and $q + 56 -le $x[1] + $x[2]; $i++) {
            $f = Get-U32 $b $q; $code = [int]($f -band 0x3f); $num = [int](($f -shr 12) -band 0xfff); $name = $null
            if ($code -eq 10) { $name = "$num" } elseif ($code -ge 12 -and $code -lt 38) { $name = [string][char](65 + $code - 12) + $num }
            if ($name) { [void]$r.Add(@($name, (Get-Lat (Get-U32 $b ($q + 32))), (Get-Lon (Get-U32 $b ($q + 28))))) }
            $q += 56 + 4 * [int]($f -shr 24)
        }
    }
    return , $r
}
# Static jetways placed by OTHER packages (an airport patch such as zparking, or any other add-on) are hidden where we
# have a jetway: sim-wings' static jetway models and the parking mod's own A380 jetway (known by model id) and sim-wings
# jetway objects, up to 8 m from one of ours (zparking 0.5.6 re-places sim-wings' statics at 250 on ours, at 201 4.6 m
# off). Not by name: zparking's "JetwayBridge" (raised walkway to its own third jetways at 103-107) and
# "JetwayBridgeSmall" (fills the gap where it moved a jetway out) are walkways, not jetways, and stay.
$StaticJetways = '99771a13-d654-467e-a74d-cd12cbb3a065', 'b8218ce8-09fd-43d8-8795-e2952d97d4ec', '33acc857-936e-4f38-a4f2-4c0fc7244eee',
    'cc5940a1-28cc-4617-bf2e-a7058c1a3969', '488e74ad-2914-41e2-b880-43129006ff97', 'a6080660-e6ef-477b-a893-4bb9e5a986f6',
    '0e4f3e1e-8ece-45f4-a1c4-7ab0d51ce885'
# a file's subsections, or $null when it is no scenery file (a quick check, for files of any add-on)
function Get-SubsectionsSafe([byte[]]$b) {
    if ($b.Length -lt 0x38 -or (Get-U32 $b 0) -ne 0x19920201) { return $null }
    $n = Get-U32 $b 0x14
    if ($n -gt 500 -or 0x38 + $n * 20 -gt $b.Length) { return $null }
    try {
        $subs = Get-Subsections $b
        foreach ($s in $subs) { if ($s.Data + $s.Size -gt $b.Length) { return $null } }
        return , $subs
    } catch { return $null }
}
# its placements at EDDM of static jetways: library objects (by model id) and sim-wings jetway SimObjects (by title).
# Returns @(lat, lon, what). The model id is at 44 in the 60-byte records, at 72 in the newer 92-byte ones.
function Get-StaticJetways([byte[]]$b, $subs) {
    $r = New-Object Collections.ArrayList
    foreach ($s in $subs) {
        if ($s.Type -ne 0x25) { continue }
        $p = $s.Data
        while ($p + 12 -le $s.Data + $s.Size) {
            $id = [int][BitConverter]::ToUInt16($b, $p); $rs = [int][BitConverter]::ToUInt16($b, $p + 2)
            if ($rs -lt 4 -or $p + $rs -gt $b.Length) { break }
            $lat = Get-Lat (Get-U32 $b ($p + 8)); $lon = Get-Lon (Get-U32 $b ($p + 4))
            if ($lat -ge $EddmBox[0] -and $lat -le $EddmBox[1] -and $lon -ge $EddmBox[2] -and $lon -le $EddmBox[3]) {
                if ($id -eq 0x0B) {
                    if ($rs -ge 92) { $g = 72 } else { $g = 44 }
                    if ($p + $g + 16 -le $p + $rs) {
                        $guid = [Guid]::new([byte[]]$b[($p + $g)..($p + $g + 15)]).ToString()
                        # its heading (+22) + 90: the jetway's own heading, as sim-wings' statics and ours have it
                        $hd = ([BitConverter]::ToUInt16($b, $p + 22) * 360.0 / 65536 + 90) % 360
                        if ($StaticJetways -ccontains $guid) { [void]$r.Add(@($lat, $lon, 'static jetway', $hd)) }
                    }
                }
                elseif ($id -eq 0x19) {
                    $t = $Latin1.GetString($b, $p, $rs)
                    if ($t.IndexOf('EDDM_Jetway', $OrdI) -ge 0) { [void]$r.Add(@($lat, $lon, 'sim-wings jetway object', $null)) }
                }
            }
            $p += $rs
        }
    }
    return , $r
}
# Moves the SimObject placement (0x19) titled $title in a scenery file; heading in degrees. $true when found.
function Set-ObjectPlace([byte[]]$b, [string]$title, [double]$lat, [double]$lon, [double]$hdg) {
    foreach ($s in (Get-Subsections $b)) {
        if ($s.Type -ne 0x25) { continue }
        $p = $s.Data
        while ($p + 52 -le $s.Data + $s.Size) {
            $id = [int][BitConverter]::ToUInt16($b, $p); $rs = [int][BitConverter]::ToUInt16($b, $p + 2)
            if ($rs -lt 4) { break }
            if ($id -eq 0x19) {
                $n = [int](Get-U32 $b ($p + 48))
                if ($n -eq $title.Length -and $p + 52 + $n -le $p + $rs -and $Latin1.GetString($b, $p + 52, $n) -ceq $title) {
                    Set-U32 $b ($p + 4) (ConvertTo-LonUnits $lon); Set-U32 $b ($p + 8) (ConvertTo-LatUnits $lat)
                    [Array]::Copy([BitConverter]::GetBytes([uint16]([int][Math]::Round((($hdg % 360 + 360) % 360) * 65536 / 360) -band 0xffff)), 0, $b, $p + 22, 2)
                    return $true
                }
            }
            $p += $rs
        }
    }
    return $false
}
# A scenery file with only object placements (title, lat, lon, heading) and 10 cm exclusions around objects to hide
# (lat, lon); header and map cell from our own scenery file
function New-PlacementFile([byte[]]$tpl, $objs, $excl) {
    $q = -1L; $eq = -1L; $ef = 6L
    for ($s = 0; $s -lt (Get-U32 $tpl 0x14); $s++) {
        $h = 0x38 + $s * 20; $t = Get-U32 $tpl $h
        if ($t -eq 0x25 -and $q -lt 0) { $q = Get-U32 $tpl (Get-U32 $tpl ($h + 12)) }
        if ($t -eq 0x2E -and $eq -lt 0) { $eq = Get-U32 $tpl (Get-U32 $tpl ($h + 12)); $ef = Get-U32 $tpl ($h + 4) }
    }
    if ($q -lt 0 -or ($excl.Count -gt 0 -and $eq -lt 0)) { Stop-Setup 'No placements in our scenery file.' 'Unzip the whole download again.' }
    $data = [IO.MemoryStream]::new(); $w = [IO.BinaryWriter]::new($data)
    $zero20 = [byte[]]::new(20)
    foreach ($o in $objs) {
        $name = [Text.Encoding]::ASCII.GetBytes($o[0])
        $w.Write([uint16]0x19); $w.Write([uint16](54 + $name.Length))
        $w.Write([uint32](ConvertTo-LonUnits $o[2])); $w.Write([uint32](ConvertTo-LatUnits $o[1])); $w.Write([uint32]0); $w.Write([uint32]1); $w.Write([uint16]0)
        $w.Write([uint16]([int][Math]::Round((($o[3] % 360 + 360) % 360) * 65536 / 360) -band 0xffff))
        $w.Write($zero20); $w.Write([single]1); $w.Write([uint32]$name.Length); $w.Write($name); $w.Write([uint16]0)
    }
    # its sections: the placements (when there are any) and the exclusions (when there are any)
    $secs = @(); if ($objs.Count -gt 0) { $secs += , @(0x25, 1, $q, $objs.Count, $data.Length) }
    if ($excl.Count -gt 0) { $secs += , @(0x2E, $ef, $eq, $excl.Count, (20 * $excl.Count)) }
    if ($secs.Count -eq 0) { Stop-Setup 'Nothing to place.' }
    $ns = $secs.Count; $sub = 0x38 + 20 * $ns; $d = $sub + 16 * $ns
    $file = [IO.MemoryStream]::new(); $w = [IO.BinaryWriter]::new($file)
    $head = [byte[]]::new(0x38); [Array]::Copy($tpl, $head, 0x38); Set-U32 $head 0x14 $ns
    $w.Write($head)
    $table = @(); $k = 0; foreach ($x in $secs) { $table += $x[0], $x[1], 1, ($sub + 16 * $k), 16; $k++ }
    $at = $d; foreach ($x in $secs) { $table += $x[2], $x[3], $at, $x[4]; $at += $x[4] }
    foreach ($x in $table) { $w.Write([uint32]$x) }
    $w.Write($data.ToArray())
    foreach ($x in $excl) {
        $dLat = 0.05 / 111320; $dLon = 0.05 / (111320 * [Math]::Cos($x[0] * [Math]::PI / 180))
        $box = @(0x80, (ConvertTo-LonUnits ($x[1] - $dLon)), (ConvertTo-LatUnits ($x[0] + $dLat)), (ConvertTo-LonUnits ($x[1] + $dLon)), (ConvertTo-LatUnits ($x[0] - $dLat)))
        foreach ($v in $box) { $w.Write([uint32]$v) }
    }
    return , $file.ToArray()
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
    return [IO.Directory]::Exists("$root\SimObjects\Landmarks\EDDM_Jetway") -and [IO.File]::Exists("$root\scenery\simwings\EDDM\EDDMAirport.bgl")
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
# the installed files with sim-wings' (or our) EDDM jetways: sim-wings' airport file and airport patches
# Also: static jetways that other packages place at EDDM (.Statics: lat, lon, what, package), see Get-StaticJetways.
function Find-AirportFiles([string]$c, [string]$vendor) {
    $r = New-Object Collections.ArrayList; $statics = New-Object Collections.ArrayList
    $StaticKeys = @($StaticJetways | ForEach-Object { $Latin1.GetString([Guid]::new($_).ToByteArray()) })
    $roots = Get-SortedFolders $c; $i = 0
    foreach ($root in $roots) {
        $name = [IO.Path]::GetFileName($root)
        Write-Progress -Activity 'Looking for EDDM airport files' -Status $name -PercentComplete (100 * $i++ / $roots.Length)
        if ($name -eq $PKG -or $name -eq $SCN) { continue }
        foreach ($p in (Get-Files $root $true)) {
            if (-not $p.EndsWith('.bgl', $OrdI)) { continue }
            try {
                if ([IO.FileInfo]::new($p).Length -gt 60000000) { continue }
                $b = [IO.File]::ReadAllBytes($p)
            } catch { continue }
            if ($root -ne $vendor) {        # (sim-wings' own static jetways are hidden by our scenery file)
                $subs = Get-SubsectionsSafe $b
                if ($subs -and @($subs | Where-Object { $_.Type -eq 0x25 }).Count -gt 0) {
                    $s = $Latin1.GetString($b); $hit = $s.IndexOf('EDDM_Jetway', $OrdI) -ge 0
                    foreach ($k in $StaticKeys) { if ($hit) { break }; if ($s.IndexOf($k, $Ord) -ge 0) { $hit = $true } }
                    if ($hit) { foreach ($e in (Get-StaticJetways $b $subs)) { [void]$statics.Add(@($e[0], $e[1], $e[2], $name, $e[3])) } }
                }
            }
            $s = $Latin1.GetString($b)
            if ($s.IndexOf('EDDM_Jetway', $OrdI) -lt 0 -and $s.IndexOf('mujw_', $OrdI) -lt 0) { continue }
            $t = Get-JetwayTitles $b
            $ours = Test-Title $t 'mujw_'
            if (-not $ours -and -not (Test-Title $t 'EDDM_Jetway')) { continue }
            # another airport can use sim-wings' jetway models too: only jetways at EDDM count
            if ($root -ne $vendor -and (Get-JetwayTitles $b $true).Count -eq 0) {
                Say "Not at EDDM:       $name uses sim-wings' jetway models at another airport - left alone"; continue
            }
            [void]$r.Add(@{ Root = $root; Path = $p; Package = $name; Rel = $p.Substring($root.Length + 1); Bytes = $b; SetUp = $ours; Other = ($root -ne $vendor) })
        }
    }
    Write-Progress -Activity 'Looking for EDDM airport files' -Completed
    return @{ Files = $r; Statics = $statics }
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
# Per stand hasjetway, externaljetways and nopassengerstairs = 1, a floor height for our jetways where the profile has
# one for the sim-wings model. GSX's walking passengers (GSX 4.1+) need no start of ours: without one they start on the
# path the module gives for each docked jetway; a start the profile has (zparking's terminal walks) stays. The start
# 2.0.0 test builds wrote (1 m behind the stand's FIRST rotunda) made them walk through the air to the other jetways,
# so that exact line is taken out again. Returns the new text and what was done.
function Get-GateName([string]$st) {
    $m = [regex]::Match($st, '^([A-Z]?)(\d+)$')
    if ($m.Groups[1].Value) { return 'gate ' + $m.Groups[1].Value.ToLowerInvariant() + ' ' + $m.Groups[2].Value }
    return 'gate ' + $m.Groups[2].Value
}
$GsxKeys = 'hasjetway', 'externaljetways', 'nopassengerstairs'
# Where GSX's walking passengers (GSX 4.1+) start, per stand. A single stand: 1 m behind its rotunda. A multi stand
# (as zparking's own walks do): they appear 10 m behind the jetways, inside the terminal, and come out through one
# waypoint 3 m behind the rotunda farthest from the aircraft, in the middle of them, then go to each jetway. "Behind":
# from the stand's parking spot to the jetways (at 108 the jetways rest along the aircraft, so their own "back" runs
# along the terminal); without a spot, away from the parked tunnels. On the lowest rotunda floor.
# Old: starts earlier 2.0.0 builds wrote (replaced: at multi stands passengers walked through the air between the
# jetways). New / Wp: ours now (Wp '' = no waypoints). $moved: jetways an airport patch moved
function Get-WalkStarts($jws, $moved, $park) {
    $by = [ordered]@{}
    foreach ($j in $jws) { if (-not $by.Contains($j['stand'])) { $by[$j['stand']] = New-Object Collections.ArrayList }; [void]$by[$j['stand']].Add($j) }
    $fmt = { param($la, $lo, $h) '(' + $la.ToString('0.0000000', $Inv) + ', ' + $lo.ToString('0.0000000', $Inv) + ', ' + $h.ToString('0.000', $Inv) + ')' }
    $r = @{}
    foreach ($st in $by.Keys) {
        $pts = @(); $be = 0.0; $bn = 0.0; $fl = 99.0
        foreach ($j in $by[$st]) {
            $lat = Get-Num $j['lat']; $lon = Get-Num $j['lon']
            if ($moved -and $moved.ContainsKey($j['id'])) { $lat = $moved[$j['id']][0]; $lon = $moved[$j['id']][1] }
            $b = ((Get-Num $j['heading']) + 90) * [Math]::PI / 180   # behind the rotunda: away from the parked tunnel
            $pts += , @($lat, $lon, [Math]::Sin($b), [Math]::Cos($b))
            $be += [Math]::Sin($b); $bn += [Math]::Cos($b)
            $f = 5.17; if ($j.Contains('floor_m')) { $f = Get-Num $j['floor_m'] }; if ($f -lt $fl) { $fl = $f }
        }
        $f0 = 5.17; if ($by[$st][0].Contains('floor_m')) { $f0 = Get-Num $by[$st][0]['floor_m'] }
        $la0 = $pts[0][0]; $lo0 = $pts[0][1]; $mE = 111320 * [Math]::Cos($la0 * [Math]::PI / 180)
        $old = & $fmt ($la0 + $pts[0][3] / 111320) ($lo0 + $pts[0][2] / $mE) $f0
        $olds = @($old); $wp = ''
        if ($pts.Count -eq 1) { $new = $old }
        else {
            $ce = 0.0; $cn = 0.0
            foreach ($q in $pts) { $ce += ($q[1] - $lo0) * $mE / $pts.Count; $cn += ($q[0] - $la0) * 111320 / $pts.Count }
            if ($park -and $park.ContainsKey($st)) {
                $be = $ce - ($park[$st][1] - $lo0) * $mE; $bn = $cn - ($park[$st][0] - $la0) * 111320
            }
            $l = [Math]::Sqrt($be * $be + $bn * $bn); if ($l -lt 0.1) { $be = $pts[0][2]; $bn = $pts[0][3]; $l = 1 }
            $be /= $l; $bn /= $l
            $far = -1e9
            foreach ($q in $pts) { $d = ($q[1] - $lo0) * $mE * $be + ($q[0] - $la0) * 111320 * $bn; if ($d -gt $far) { $far = $d } }
            $back = $far - ($ce * $be + $cn * $bn)
            $at = { param($d) & $fmt ($la0 + ($cn + $bn * ($back + $d)) / 111320) ($lo0 + ($ce + $be * ($back + $d)) / $mE) $fl }
            $mid = & $at 3
            $olds += $mid; $new = & $at 10; $wp = '[' + $mid + ']'
        }
        $r[$st] = @{ Old = $olds; New = $new; Wp = $wp }
    }
    return $r
}
function Edit-GsxText([string]$s, $stands, $jws, $starts = @{}) {
    $nl = "`n"; if ($s.Contains("`r`n")) { $nl = "`r`n" }
    $trim = [char[]]"`r`n"; $found = 0; $missing = @(); $heights = 0; $walk = 0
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
            if ($starts.ContainsKey($st)) {   # no start yet, or one of ours: ours now; the profile's own one (zparking's walks) stays
                $m2 = [regex]::Match($sec, '(?m)^passengerentergatepos = ([^\r\n]*?)[ \t]*\r?$')
                $v = $starts[$st]['New']
                # ours: written with 7 decimals (GSX's own editor writes more), so a start of ours whose jetway moved since is found too
                $ours = -not $m2.Success -or $m2.Groups[1].Value -cmatch '^\(-?\d+\.\d{7}, -?\d+\.\d{7}, -?\d+\.\d{3}\)$'
                if ($ours) {
                    $sec = [regex]::Replace($sec, '(?m)^(passengerentergatepos|passengerwaypoints) = [^\r\n]*\r?\n?', '').TrimEnd($trim)
                    $sec += $nl + "passengerentergatepos = $v"
                    if ($starts[$st]['Wp']) { $sec += $nl + 'passengerwaypoints = ' + $starts[$st]['Wp'] }
                    if (-not $last) { $sec += $nl }
                    $walk++
                }
            }
            $s = $s.Substring(0, $i) + $sec + $s.Substring($j)
            $hit = $true; $m = $head.Match($s, $i + $sec.Length)
        }
        if ($hit) { $found++ } else { $missing += $st }
    }
    foreach ($st in $missing) {
        $s = $s.TrimEnd($trim) + $nl + $nl + '[' + (Get-GateName $st) + ']' + $nl
        foreach ($k in $GsxKeys) { $s += "$k = 1" + $nl }
        if ($starts.ContainsKey($st)) {
            $s += 'passengerentergatepos = ' + $starts[$st]['New'] + $nl; $walk++
            if ($starts[$st]['Wp']) { $s += 'passengerwaypoints = ' + $starts[$st]['Wp'] + $nl }
        }
    }
    $fh = [regex]::Match($s, '(?m)^\[jetway_rootfloor_heights\][ \t]*\r?$')
    if ($fh.Success) {
        $i = $fh.Index; $j = $s.IndexOf($nl + '[', $i + 1, $Ord); $last = $j -lt 0
        if ($last) { $j = $s.Length }
        $sec = $s.Substring($i, $j - $i)
        foreach ($jw in $jws) {
            $v = [regex]::Match($sec, '(?m)^' + [regex]::Escape($jw['model'].ToLowerInvariant()) + ' = ([0-9.]+)')
            if (-not $v.Success) { continue }
            $line = $jw['title'] + ' = ' + ([double]::Parse($v.Groups[1].Value, $Inv) + (Get-Num $jw['raise_m'])).ToString('0.###', $Inv)
            $own = '(?m)^' + [regex]::Escape($jw['title']) + ' = '
            if ([regex]::IsMatch($sec, $own)) { $sec = [regex]::Replace($sec, $own + '[^\r\n]*', $line) }
            else { $sec = $sec.TrimEnd($trim) + $nl + $line; if (-not $last) { $sec += $nl } }
            $heights++
        }
        $s = $s.Substring(0, $i) + $sec + $s.Substring($j)
    }
    return @{ Text = $s; Found = $found; Added = $missing.Count; Heights = $heights; Walk = $walk }
}

# ---------------------------------------------------------------------------------- checks before anything --
function Test-Writable([string]$dir) {
    $t = Join-Path $dir ('eddm-jetways-test-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    try { [IO.File]::WriteAllText($t, 'test'); [IO.File]::Delete($t); return $true } catch { return $false }
}
function Test-Download {
    foreach ($f in "package\$PKG\manifest.json", "package\$PKG\modules\eddm_jetways.wasm", "package\$PKG\scenery\eddm_jetways.bgl", "package\$EFB\manifest.json", 'setup\jetways.json') {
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
        Stop-Setup "sim-wings Munich (EDDM) was not found in $c" ("- Is sim-wings Munich installed (or linked by Aerosoft One / your add-on manager) in THIS Community folder?`n" +
            "- Is it switched on in your add-on manager?`n- The Marketplace version can't be used: its files are encrypted.`n" +
            "Looked for a package with SimObjects\Landmarks\EDDM_Jetway and scenery\simwings\EDDM\EDDMAirport.bgl.")
    }
    foreach ($model in @($jws | ForEach-Object { $_['model'] } | Select-Object -Unique)) {
        $d = "$vendor\SimObjects\Landmarks\EDDM_Jetway\model.$model"
        if (-not [IO.Directory]::Exists($d)) { Stop-Setup "sim-wings' jetway model $model is missing." "Your sim-wings installation is incomplete or another version ($TESTED was used here). Repair it in Aerosoft One." }
    }
    if ($desktop) { return $vendor }
    $long = 0       # the longest path written: Windows stops at 260 characters
    foreach ($j in $jws) { $long = [Math]::Max($long, "\$PKG\SimObjects\Misc\MUJW_$($j['id'])\model\$($j['model'])_LOD01.gltf".Length) }
    if ($c.Length + $long -ge 259) { Stop-Setup "The path of your Community folder is too long for Windows ($($c.Length) characters)." 'The packages folder of MSFS has to be in a shorter path, for example D:\MSFS2024.' }
    if (-not (Test-Writable $c)) { Stop-Setup "Windows does not allow writing in $c" $TipLocked }
    $f = [IO.FileInfo]::new("$vendor\scenery\simwings\EDDM\EDDMAirport.bgl")
    $access = 'ReadWrite'; if ($f.IsReadOnly) { $access = 'Read' }      # (a read-only file is made writable when it is changed)
    try { $h = [IO.File]::Open($f.FullName, 'Open', $access, 'None'); $h.Close() }
    catch { Stop-Setup "sim-wings' airport file is in use or protected: $($f.FullName)" $TipLocked }
    return $vendor
}
function Test-Space([string]$dir, [int]$mb) {
    try { $drive = [IO.Path]::GetPathRoot($dir); $free = [IO.DriveInfo]::new($drive).AvailableFreeSpace } catch { return }   # (a network folder)
    if ($free -lt $mb * 1MB) { Stop-Setup "Not enough free space on $drive ($([int]($free / 1MB)) MB free, $mb MB needed)." 'Free some space and try again.' }
}

# ------------------------------------------------------------------------------------- building everything --
# Can the airport file of another add-on be set up? '' = yes, else why not. Such a file never stops the install: one we
# can't read, or without jetways on our spots, is left as it is.
function Test-AirportPatch($af, $all) {
    $odd = New-Object Collections.ArrayList
    try {
        $subs = Get-Subsections $af.Bytes; $recs = Get-JetwayRecords $af.Bytes $subs $odd; [void](Get-Gates $af.Bytes $subs)
    } catch { return "its airport file can't be read ($($_.Exception.GetBaseException().Message))" }
    finally {
        if ($odd.Count -gt 0) {
            Say "  $($af.Package): $($odd.Count) jetways of an unknown kind - left as they are" 'Yellow'
            foreach ($x in $odd) { Write-Log "    $($af.Rel): $x" }
        }
    }
    foreach ($r in $recs) { foreach ($j in $all) { if ((Get-Distance $r.Lat $r.Lon (Get-Num $j['lat']) (Get-Num $j['lon'])) -lt 8.0) { return '' } } }
    return 'none of its jetways that can be read stands where ours are'
}
# Makes every new and changed file in $work; changes nothing else. Returns the plan: packages, changed files, GSX files.
function Build-All([string]$c, [string]$vendor, [string]$gsxDir, [string]$work, $all, $state) {
    $plan = @{ Packages = @(); Files = @(); Layouts = @{}; Gsx = @(); GsxRemove = $null }
    Say "Community folder:  $c"; Say "sim-wings EDDM:    $vendor"
    $found = Find-AirportFiles $c $vendor; $airports = $found.Files
    $skip = @{}
    foreach ($o in @($airports | Where-Object { $_.Other })) {
        $why = Test-AirportPatch $o $all
        if (-not $why) { continue }
        $skip[$o.Path] = $true
        Say "WARNING: $($o.Package) is left as it is: $why." 'Yellow'
        Say "  File: $($o.Rel)`n  If you see double or missing jetways at EDDM, take $($o.Package) out of Community." 'Yellow'
    }
    $airports = @($airports | Where-Object { -not $skip.ContainsKey($_.Path) })
    $others = @($airports | Where-Object { $_.Other }); $zp = $others.Count -gt 0
    foreach ($o in $others) { Say "Airport patch:     $($o.Package) - EDDM Jetways is set up in it too" }
    if (@($airports | Where-Object { -not $_.Other }).Count -eq 0) { Stop-Setup "sim-wings' airport file has no jetways this installer knows." "Is this another sim-wings version ($TESTED was used here)?" }
    $jws = @($all | Where-Object { $zp -or $_['kind'] -cne 'zparking' })

    Say '1/4 Preparing the package ...'
    $pkgDir = Join-Path $work $PKG; $scnDir = Join-Path $work $SCN
    Copy-Tree (Join-Path $Here "package\$PKG") $pkgDir
    $mine = Get-Version (Join-Path $Here "package\$EFB"); $have = Get-Version (Join-Path $c $EFB)
    if ($have -and $have -ge $mine -and [IO.File]::Exists("$c\$EFB\html_ui\efb_ui\efb_apps\JetwaysApp\JetwaysApp.js")) { Say "  EFB app `"Jetways`": version $have is already installed - kept" }
    else { Copy-Tree (Join-Path $Here "package\$EFB") (Join-Path $work $EFB); $plan.Packages += $EFB; Say "  EFB app `"Jetways`": version $mine" }

    Say "2/4 Building $($jws.Count) jetways from your sim-wings jetway models ..."
    $misc = Join-Path $pkgDir 'SimObjects\Misc'
    Build-Jetways $vendor $misc $jws

    Say '3/4 Preparing the airport files ...'
    $gates = New-Object Collections.ArrayList; $ownGates = @{}; $patchRecs = New-Object Collections.ArrayList; $excl = New-Object Collections.ArrayList
    $park = @{}       # gate name -> its parking spot (lat, lon), for where GSX's passengers start
    $moved = @{}      # jetway id -> its record in an airport patch that moved it a little (lat, lon, heading)
    $spots = @(foreach ($j in $jws) { , @((Get-Num $j['lat']), (Get-Num $j['lon']), [regex]::Match($j['stand'], '\d+$').Value) })
    foreach ($af in $airports) {
        $key = Join-Path $af.Package $af.Rel; $orig = Join-Path $BackupDir "$key.orig"
        $src = $af.Bytes; $odd = $null; if ($af.Other) { $odd = New-Object Collections.ArrayList }   # (told by Test-AirportPatch)
        if ($af.SetUp) {
            if ([IO.File]::Exists($orig)) { $src = [IO.File]::ReadAllBytes($orig) }
            else {
                # set up by an earlier install whose backup is gone: the original is rebuilt from it
                $subs = Get-Subsections $src; $recs = Get-JetwayRecords $src $subs $odd; $back = @{}
                foreach ($r in $recs) {
                    if (-not $r.Title.StartsWith('mujw_', $OrdI)) { continue }
                    $bd = 8.0       # (in an airport patch: the nearest of our jetways, up to 8 m, see below)
                    foreach ($j in $all) {
                        if ($af.Other) {
                            $dd = Get-Distance $r.Lat $r.Lon (Get-Num $j['lat']) (Get-Num $j['lon'])
                            if ($dd -lt $bd) { $bd = $dd; $back[$r.Pos] = $j['model'] }
                        }
                        elseif ($j['record'] -ceq $r.Name) { $back[$r.Pos] = $j['model']; break }
                    }
                    if (-not $back.ContainsKey($r.Pos)) { Stop-Setup "$key was set up by an earlier install, but its backup is gone and the original can't be rebuilt." "Reinstall or repair $($af.Package), then run this again." }
                }
                $src = Set-JetwayTitles $src $subs $recs $back
                Say "  ${key}: backup of an earlier install is gone - original rebuilt ($($back.Count) jetways)"
            }
        }
        $subs = Get-Subsections $src; $recs = Get-JetwayRecords $src $subs $odd; $want = @{}
        foreach ($gt in (Get-Gates $src $subs)) { $park[$gt[0]] = @($gt[1], $gt[2]) }   # parking spots (the patch's win)
        if ($af.Other) {
            # an airport patch replaces sim-wings' airport. Its records on our spots get an invisible object and our
            # jetways stand there as scenery placements (a jetway the sim spawns from such a file ignores our animations).
            # A record up to 8 m from one of our jetways is that jetway, moved by the patch (zparking 0.5.4 moved some
            # 2.5 - 6 m): invisible too, and ours stands where the patch put it. Two jetways in one place are never wanted.
            $ours = @{}; $own = @{}; $claimed = @{}; $later = New-Object Collections.ArrayList
            foreach ($r in $recs) {
                [void]$patchRecs.Add($r); $hit = $false
                for ($k = 0; $k -lt $spots.Count; $k++) { if ((Get-Distance $r.Lat $r.Lon $spots[$k][0] $spots[$k][1]) -lt 2.0) { $hit = $true; $claimed[$k] = $true; break } }
                if ($hit) { $want[$r.Pos] = $NONE; $ours[$r.Name] = $true } else { [void]$later.Add($r) }
            }
            foreach ($r in $later) {
                $best = -1; $bd = 8.0
                for ($k = 0; $k -lt $spots.Count; $k++) { $dd = Get-Distance $r.Lat $r.Lon $spots[$k][0] $spots[$k][1]; if ($dd -lt $bd) { $bd = $dd; $best = $k } }
                if ($best -lt 0) { $own[$r.Name] = $true; continue }
                $want[$r.Pos] = $NONE; $ours[$r.Name] = $true; $j = $jws[$best]
                if (-not $claimed.ContainsKey($best) -and ($j['kind'] -ceq 'record' -or $j['kind'] -ceq 'zparking')) {
                    $claimed[$best] = $true; $moved[$j['id']] = @($r.Lat, $r.Lon, $r.Heading)
                    Say ([string]::Format($Inv, "  {0}: jetway {1} moved {2:0.0} m by the airport patch - ours follows", $af.Package, $r.Name, $bd))
                }
                else { Say ([string]::Format($Inv, "  {0}: jetway {1} stands {2:0.0} m from our {3} - made invisible", $af.Package, $r.Name, $bd, $j['id'])) }
            }
            foreach ($x in $own.Keys) { if (-not $ours.ContainsKey($x)) { $ownGates[$x] = $true } }
            foreach ($gt in (Get-Gates $src $subs)) {       # its gate names at our stands, for GSX
                if ($ours.ContainsKey($gt[0])) { if (-not $gates.Contains($gt[0])) { [void]$gates.Add($gt[0]) }; continue }
                if ($own.ContainsKey($gt[0])) { continue }
                $num = [regex]::Match($gt[0], '\d+$').Value
                foreach ($x in $spots) {
                    if ($x[2] -ceq $num -and (Get-Distance $gt[1] $gt[2] $x[0] $x[1]) -lt 80) { if (-not $gates.Contains($gt[0])) { [void]$gates.Add($gt[0]) }; break }
                }
            }
        }
        else {
            $byName = @{}; foreach ($j in $jws) { if ($j['record'] -is [string]) { $byName[$j['record']] = $j['title'] } }
            foreach ($r in $recs) { if ($byName.ContainsKey($r.Name)) { $want[$r.Pos] = $byName[$r.Name] } }
            if ($want.Count -lt $byName.Count) { Say "  WARNING: $($byName.Count - $want.Count) jetways were not found in sim-wings' airport file - another version? ($TESTED was used here)" 'Yellow' }
        }
        $new = Set-JetwayTitles $src $subs $recs $want
        if ($af.Other) { Say "  ${key}: $($want.Count) of $($recs.Count) jetways on our spots made invisible (airport patch)" }
        else { Say "  ${key}: $($want.Count) of $($recs.Count) jetways pointed to the new ones" }
        Save-Bytes (Join-Path $work $key) $new
        if (-not $plan.Layouts.ContainsKey($af.Root)) { $l = Get-Layout $af.Root; $plan.Layouts[$af.Root] = @{ Original = $l; New = $l } }
        $lay = $plan.Layouts[$af.Root]
        $lay.Original = Set-LayoutSize $lay.Original $af.Rel $src.Length
        $lay.New = Set-LayoutSize $lay.New $af.Rel $new.Length
        $plan.Files += @{ Key = $key; Package = $af.Package; Root = $af.Root; Rel = $af.Rel; Path = $af.Path; Original = $src; New = $new }
    }
    foreach ($root in $plan.Layouts.Keys) {
        if ($plan.Layouts[$root].New) { Save-Bytes (Join-Path $work "$([IO.Path]::GetFileName($root))\layout.json") $Latin1.GetBytes($plan.Layouts[$root].New) }
    }
    if ($ownGates.Count -gt 0) { Say "  airport patch: its own jetways (left to the sim and GSX) at $(@($ownGates.Keys | Sort-Object) -join ', ')" }
    # static jetways of other packages next to ours: hidden by small exclusions in our scenery package
    # Where such a static stands 0.5 - 8 m from one of our own static (second) jetways, the package moved that jetway
    # (zparking 0.5.6 at 201: 4.6 m and 12 deg, so that it meets its column): ours goes there too.
    $seen = @{}; $movedStatic = @{}
    foreach ($e in $found.Statics) {
        $near = $false; $bd = 8.0; $bj = $null
        foreach ($x in $spots) { if ((Get-Distance $e[0] $e[1] $x[0] $x[1]) -lt 8.0) { $near = $true; break } }
        if (-not $near) { continue }
        [void]$excl.Add(@($e[0], $e[1]))
        $k = "$($e[3]): $($e[2])"; if ($seen.ContainsKey($k)) { $seen[$k]++ } else { $seen[$k] = 1 }
        foreach ($j in $jws) {
            $dd = Get-Distance $e[0] $e[1] (Get-Num $j['lat']) (Get-Num $j['lon'])
            if ($dd -lt $bd) { $bd = $dd; $bj = $j }
        }
        if (-not $bj -or $bj['kind'] -cne 'static' -or $null -eq $e[4] -or $moved.ContainsKey($bj['id'])) { continue }
        $turn = (($e[4] - (Get-Num $bj['heading'])) % 360 + 540) % 360 - 180
        if ($bd -lt 2.0 -or [Math]::Abs($turn) -gt 30) { continue }   # (smaller: the same spot; more turned: another model)
        $moved[$bj['id']] = @($e[0], $e[1], $e[4]); $movedStatic[$bj['id']] = $bj
        Say ([string]::Format($Inv, "  {0}: jetway {1} moved {2:0.0} m and turned {3:0} deg by it - ours follows", $e[3], $bj['id'], $bd, $turn))
    }
    foreach ($k in ($seen.Keys | Sort-Object)) { Say "  $k - $($seen[$k]) next to our jetways, hidden" }
    if ($movedStatic.Count -gt 0) {   # our scenery file places these: moved there
        $sp = Join-Path $pkgDir 'scenery\eddm_jetways.bgl'; $sb = [IO.File]::ReadAllBytes($sp); $n = 0
        foreach ($id in $movedStatic.Keys) { if (Set-ObjectPlace $sb $movedStatic[$id]['title'] $moved[$id][0] $moved[$id][1] $moved[$id][2]) { $n++ } else { Say "  (jetway $id not found in our scenery file - left where it was)" } }
        if ($n) { Save-Bytes $sp $sb }
    }
    if (-not $zp -and $excl.Count -gt 0) {
        Save-Bytes (Join-Path $pkgDir 'scenery\eddm_jetways_hide.bgl') (New-PlacementFile ([IO.File]::ReadAllBytes((Join-Path $pkgDir 'scenery\eddm_jetways.bgl'))) @() $excl)
    }
    if ($zp) {
        $d = Join-Path $misc 'MUJW_NONE'; $m = Join-Path $d 'model'; [void][IO.Directory]::CreateDirectory($m)
        Save-Text (Join-Path $d 'sim.cfg') "[fltsim.0]`ntitle=$NONE`nmodel=`ntexture=`n`n[General]`ncategory=StaticObject`n"
        Save-Text (Join-Path $m 'model.CFG') "[models]`nnormal=model.xml`n"
        Save-Text (Join-Path $m 'model.xml') ("<?xml version=`"1.0`" encoding=`"utf-8`" ?>`n<ModelInfo version=`"1.1`" guid=`"{3d6c1e0a-5b7f-4c2e-9a14-0e8f6d2b7c31}`">`n" +
            "`t<LODS>`n`t`t<LOD MinSize=`"0`" ModelFile=`"none.gltf`"/>`n`t</LODS>`n</ModelInfo>`n")
        Save-Text (Join-Path $m 'none.gltf') "{`"asset`": {`"version`": `"2.0`", `"generator`": `"EDDM Jetways`"}, `"scene`": 0, `"scenes`": [{`"nodes`": [0]}], `"nodes`": [{`"name`": `"MUJW_None`"}]}`n"
        $objs = New-Object Collections.ArrayList; $turned = 0
        foreach ($j in $jws) {
            if ($j['kind'] -cne 'record' -and $j['kind'] -cne 'zparking') { continue }
            $lat = Get-Num $j['lat']; $lon = Get-Num $j['lon']; $h = Get-Num $j['heading']
            if ($moved.ContainsKey($j['id'])) { $lat = $moved[$j['id']][0]; $lon = $moved[$j['id']][1] }
            if ($j['single'] -eq $true) {       # at single stands: in the patch's own resting direction
                foreach ($r in $patchRecs) {
                    if ((Get-Distance $r.Lat $r.Lon $lat $lon) -lt 2.0) {
                        if ([Math]::Abs((($r.Heading - $h) % 360 + 540) % 360 - 180) -gt 1) { $turned++ }
                        $h = $r.Heading; break
                    }
                }
            }
            [void]$objs.Add(@($j['title'], $lat, $lon, $h))
        }
        Save-Bytes (Join-Path $pkgDir 'scenery\eddm_jetways_zparking.bgl') (New-PlacementFile ([IO.File]::ReadAllBytes((Join-Path $pkgDir 'scenery\eddm_jetways.bgl'))) $objs $excl)
        Say "  airport patch: $($objs.Count) jetways placed as scenery ($turned in its resting direction), $($excl.Count) static jetways of other add-ons hidden"
    }
    # the placements go in their own package that loads after the airport and its patches
    [void][IO.Directory]::CreateDirectory($scnDir)
    [IO.Directory]::Move((Join-Path $pkgDir 'scenery'), (Join-Path $scnDir 'scenery'))
    $m = Read-Json (Join-Path $pkgDir 'manifest.json')
    $m['title'] = 'EDDM Jetways - scenery (part of EDDM Jetways)'; $m['package_order_hint'] = 'CUSTOM_AIRPORT_PATCH'
    Save-Json $m (Join-Path $scnDir 'manifest.json') $true
    Write-Layout $scnDir; Write-Layout $pkgDir
    $plan.Packages += $PKG, $SCN

    Say '4/4 Preparing the GSX profile ...'
    if (-not $gsxDir -or -not [IO.Directory]::Exists($gsxDir)) { Say '  GSX profile folder not found - skipped (fine without GSX)'; return $plan }
    $stands = New-Object Collections.ArrayList
    foreach ($j in $jws) { if (-not $stands.Contains($j['stand'])) { [void]$stands.Add($j['stand']) } }
    foreach ($x in $gates) { if (-not $stands.Contains($x)) { [void]$stands.Add($x) } }
    $stands = @($stands | Where-Object { -not $ownGates.ContainsKey($_) })
    $starts = Get-WalkStarts $jws $moved $park
    $ck = "GSX\$CREATED"; $made = $state['files'].Contains($ck) -and $state['files'][$ck].Contains('created'); $any = $false
    foreach ($p in [IO.Directory]::GetFiles($gsxDir, '*.ini')) {
        $f = [IO.Path]::GetFileName($p)
        if (-not $f.StartsWith('eddm', $OrdI) -or ($made -and $f -eq $CREATED)) { continue }
        $any = $true; $now = [IO.File]::ReadAllBytes($p); $text = $Latin1.GetString($now)
        $r = Edit-GsxText $text $stands $jws $starts; $original = $now
        $orig = Join-Path $BackupDir "GSX\$f.orig"
        # set up by an earlier install: your later changes stay, and the backup stays the profile from before it
        if ($r.Text -ceq $text -and $state['files'].Contains("GSX\$f") -and [IO.File]::Exists($orig)) { $original = [IO.File]::ReadAllBytes($orig) }
        $plan.Gsx += @{ Name = $f; Path = $p; Original = $original; New = $Latin1.GetBytes($r.Text); Created = $false }
        $w = ", $($r.Walk) passenger starts"
        Say "  ${f}: $($r.Found) of $($stands.Count) stands set, $($r.Added) added, $($r.Heights) jetway floor heights$w"
    }
    if ($any) { if ($made) { $plan.GsxRemove = Join-Path $gsxDir $CREATED }; return $plan }
    $s = "; Made by the EDDM Jetways installer for the stands with more than one jetway (removed by Uninstall).`r`n; GSX takes everything not listed here from the airport file, as without a profile.`r`n" +
        "[general]`r`ncreator = EDDM Jetways`r`ntag = EDDM Jetways`r`nversion = 2.0`r`n"
    foreach ($st in $stands) {
        $s += "`r`n[" + (Get-GateName $st) + "]`r`nhasjetway = 1`r`nexternaljetways = 1`r`nnopassengerstairs = 1`r`n"
        if ($starts.ContainsKey($st)) {
            $s += 'passengerentergatepos = ' + $starts[$st]['New'] + "`r`n"
            if ($starts[$st]['Wp']) { $s += 'passengerwaypoints = ' + $starts[$st]['Wp'] + "`r`n" }
        }
    }
    $plan.Gsx += @{ Name = $CREATED; Path = (Join-Path $gsxDir $CREATED); Original = $null; New = $Utf8.GetBytes($s); Created = $true }
    Say "  no GSX profile for EDDM found - $CREATED made with the $($stands.Count) stands"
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
    $state['package'] = Join-Path $c $PKG; $state['scenery_package'] = Join-Path $c $SCN; $state['singles'] = $true
    foreach ($f in $plan.Files) { $o = New-Obj; $o['path'] = $f.Path; $o['package'] = $f.Root; $o['rel'] = $f.Rel; $state['files'][$f.Key] = $o }
    if ($plan.GsxRemove) { $state['files'].Remove("GSX\$CREATED") }
    foreach ($f in $plan.Gsx) { $o = New-Obj; $o['path'] = $f.Path; if ($f.Created) { $o['created'] = $true }; $state['files']["GSX\$($f.Name)"] = $o }
    Save-Json $state $StateFile $true
}
function Get-ScenerySet($plan) { return @($PKG, $SCN) + @($plan.Files | ForEach-Object { $_.Package } | Select-Object -Unique) }

function Install-Addon([string]$c, [string]$gsxDir) {
    Test-Download
    $all = (Read-Json (Join-Path $Here 'setup\jetways.json'))['jetways']
    $vendor = Test-Folders $c $false $all
    [void][IO.Directory]::CreateDirectory($StateDir)
    Test-Space $StateDir 300; Test-Space $c 300
    $work = Join-Path $StateDir 'work'; Remove-Tree $work
    try {
        $state = Get-State
        $plan = Build-All $c $vendor $gsxDir $work $all $state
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
            try { Uninstall-Addon $c $true; Say 'Your original files are back; EDDM Jetways is not installed now.' 'Yellow' }
            catch { Say "Not everything could be put back: $($_.Exception.GetBaseException().Message)`nRestart the PC and run Uninstall.bat. The originals are in $BackupDir" 'Red' }
            throw $err
        }
        foreach ($n in (Get-ScenerySet $plan)) { Remove-SceneryIndex $n }
    } finally { try { Remove-Tree $work } catch { } }
    Say "`nDone. Start MSFS 2024. In the sim, open the EFB app `"Jetways`" to choose doors." 'Green'
    Say "Backups of every changed file: $BackupDir"
    Say 'After an update of sim-wings Munich or an EDDM parking mod: run Install.bat again.'
}

# Option 2: the result goes to a folder on the Desktop, to be copied by hand
function Export-Addon([string]$c, [string]$gsxDir, [string]$outDir) {
    Test-Download
    $all = (Read-Json (Join-Path $Here 'setup\jetways.json'))['jetways']
    $vendor = Test-Folders $c $true $all
    if (-not $outDir) { $outDir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'EDDM-Jetways-to-copy' }
    if ($outDir.Length -gt 130) { Stop-Setup "The path $outDir is too long." }
    $readme = Join-Path $outDir 'READ ME FIRST.txt'
    if ([IO.Directory]::Exists($outDir) -and [IO.Directory]::GetFileSystemEntries($outDir).Length -gt 0) {
        if (-not [IO.File]::Exists($readme)) { Stop-Setup "$outDir exists already and was not made by this installer." 'Rename or move that folder, then try again.' }
        Remove-Tree $outDir
    }
    try { [void][IO.Directory]::CreateDirectory($outDir); [void][IO.Directory]::CreateDirectory($StateDir); Save-Text $readme 'Not finished yet.' }
    catch { Stop-Setup "Windows does not allow writing in $outDir" 'Is the Desktop protected against changes by Windows? Start it with another folder: Install.bat -Action desktop -Output D:\EDDM-Jetways-to-copy' }
    Test-Space $outDir 300
    $one = Join-Path $outDir '1 - Community'; $two = Join-Path $outDir '2 - GSX'; $three = Join-Path $outDir '3 - Originals (to undo)'
    $state = Get-State
    $plan = Build-All $c $vendor $gsxDir $one $all $state
    foreach ($f in $plan.Files) { Save-Bytes (Join-Path "$three\Community" $f.Key) $f.Original }
    foreach ($root in $plan.Layouts.Keys) { if ($plan.Layouts[$root].Original) { Save-Bytes "$three\Community\$([IO.Path]::GetFileName($root))\layout.json" $Latin1.GetBytes($plan.Layouts[$root].Original) } }
    foreach ($f in $plan.Gsx) { Save-Bytes (Join-Path $two $f.Name) $f.New; if (-not $f.Created) { Save-Bytes (Join-Path "$three\GSX" $f.Name) $f.Original } }
    Save-Backups $c $plan $state
    $changed = @($plan.Files | ForEach-Object { '  - ' + $_.Key }) -join "`n"
    $indexes = @(Get-ScenerySet $plan | ForEach-Object { "  - $_.dat" }) -join "`n"
    $t = "EDDM Jetways $Version - prepared for you. Your Community folder has not been changed.`n`n" +
        "TO INSTALL (with MSFS closed)`n`n1. Open `"1 - Community`", select everything in it (Ctrl+A) and copy it (Ctrl+C).`n2. Open your Community folder and paste (Ctrl+V):`n     $c`n" +
        "   Choose `"Replace the files in the destination`". Only these files of your scenery are replaced:`n$changed`n  - the layout.json of the same package(s)`n"
    if ($plan.Gsx.Count -gt 0) { $t += "3. Copy everything inside `"2 - GSX`" into your GSX profile folder the same way:`n     $gsxDir`n" }
    if ($plan.GsxRemove) { $t += "   and delete $CREATED there.`n" }
    $t += "Then start MSFS.`n`nIf you still see the old jetways: close MSFS and delete these files (MSFS makes them again)`n$indexes`nin`n" +
        "  Microsoft Store: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\SceneryIndexes`n  Steam:           %APPDATA%\Microsoft Flight Simulator 2024\SceneryIndexes`n`n" +
        "TO UNDO`n`nRun Uninstall.bat. Or by hand: delete the folders $PKG and $SCN from Community`n(and $EFB, if you use no other Jetways airport), and paste what is in `"3 - Originals (to undo)`" back.`n`n" +
        "After an update of sim-wings Munich: do not paste this folder again, run Install.bat again.`n"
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
                    if (-not $force -and -not (Test-Title (Get-JetwayTitles $now) 'mujw_')) { Say "$key was updated since - left as it is"; continue }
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
    if ($state.Contains('scenery_package')) { $dirs += $state['scenery_package'] } elseif ($c) { $dirs += Join-Path $c $SCN }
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
    if (-not $force) { Say "`nDone. EDDM Jetways is removed. (Backups are kept in $BackupDir)" 'Green' }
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
        if (Test-Vendor $p) {       # the sim-wings folder itself was given
            $up = [IO.Path]::GetDirectoryName($p)
            if ([IO.Path]::GetFileName($up) -eq 'Community') { $p = $up; Write-Host "  That is sim-wings Munich itself; its Community folder is used: $p" }
            else {
                Write-Host "  That is a copy of sim-wings Munich outside Community. You don't need a copy: give the Community folder" -ForegroundColor Yellow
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
  - Order: install or update sim-wings Munich and (if you use it) the parking mod first, then run this.
    Run it again after every update of them.
  - Community folder not found? It is the folder after InstalledPackagesPath in UserCfg.opt, plus \Community:
      Microsoft Store: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt
      Steam:           %APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt
  - GSX profiles are normally in %APPDATA%\Virtuali\GSX\MSFS. Without GSX the add-on works too.
  - Rather not have a script change your Community folder? Choose 2: you get a folder on your Desktop with
    only the new and changed files, and you paste it into Community yourself. You don't need to copy
    sim-wings Munich to the Desktop first.
  - "Could not be encrypted", "access denied" or a locked scenery folder? Choose 2 and paste the result yourself.
    If that is refused too: copy the folder simwings-airport-eddm-munich to your Desktop, move the old one out
    of Community (keep it until everything works), put the copy in Community and run Install.bat again.
  - Something going wrong halfway? Everything is built before any file is changed, and if installing
    fails, your original files are put back.
'@
}
function Show-Status {
    Write-Host "`n  EDDM Jetways $Version - for sim-wings Munich, MSFS 2024`n" -ForegroundColor Cyan
    $c = $script:Community; $v = $null
    if ($c -and [IO.Directory]::Exists($c)) { Write-Host "  [ok] Community folder   $c" -ForegroundColor Green; $v = Find-Vendor $c }
    else { Write-Host '  [!!] Community folder   not found - choose it with 3' -ForegroundColor Red }
    if ($v) {
        $vv = Get-Version $v; $note = ''; if ($vv -and "$vv" -ne $TESTED) { $note = "  (version $vv; made with $TESTED)" }
        Write-Host "  [ok] sim-wings Munich   $([IO.Path]::GetFileName($v))$note" -ForegroundColor Green
    }
    else { Write-Host '  [!!] sim-wings Munich   not found in that Community folder - see the tips (5)' -ForegroundColor Red }
    if ($script:Gsx -and [IO.Directory]::Exists($script:Gsx)) { Write-Host "  [ok] GSX profiles       $($script:Gsx)" -ForegroundColor Green }
    else { Write-Host '  [--] GSX profiles       not found (optional; choose it with 3)' -ForegroundColor DarkGray }
    if (Test-SimRunning) { Write-Host '  [!!] MSFS 2024          is running - close it first' -ForegroundColor Red }
    else { Write-Host '  [ok] MSFS 2024          is closed' -ForegroundColor Green }
    if ($c -and [IO.Directory]::Exists((Join-Path $c $PKG))) { Write-Host "  [ok] EDDM Jetways       $(Get-Version (Join-Path $c $PKG)) is installed now" -ForegroundColor Green }
}

$Version = Get-Version (Join-Path $Here "package\$PKG")
$Community = Get-CleanPath $Community; $Gsx = Get-CleanPath $Gsx; $Output = Get-CleanPath $Output
if (-not $Community) { $Community = Find-Community }
if (-not $Gsx) { $Gsx = Join-Path $env:APPDATA 'Virtuali\GSX\MSFS' }

if ($Action -eq 'askuninstall') {
    Show-Status
    if ((Read-Host "`n  Remove EDDM Jetways and put the original files back? (y/n)") -notmatch '^\s*y') { Write-Host '  Nothing changed.'; exit 0 }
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
        '4' { if ((Read-Host '  Remove EDDM Jetways and put the original files back? (y/n)') -match '^\s*y') { [void](Invoke-Setup 'uninstall') } }
        '5' { Show-Tips }
        'q' { exit 0 }
        default { Write-Host '  Type 1, 2, 3, 4, 5 or Q and press Enter.' -ForegroundColor Yellow }
    }
}
