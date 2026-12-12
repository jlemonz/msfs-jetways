# YSSY Jetways

Working jetways at the multi-jetway stands of **FlyTampa Sydney (YSSY)** in **Microsoft Flight Simulator 2024**:
at the international gates **8, 9, 10, 24 and 61 all three jetways move**, at **57, 59** and the domestic gate
**D10 both jetways move**, each docking to its own door. Optionally the add-on drives the jetways of every other
YSSY stand too. It works with GSX, AI traffic and BeyondATC.

Not affiliated with FlyTampa or FSDreamTeam. **This download contains no FlyTampa files.** The installer
builds the jetways on your own PC, from the FlyTampa Sydney you own.

## What you get

- At the **8 multi-jetway stands** (21 jetways) **every jetway moves**. In FlyTampa's scenery only one jetway
  per stand is a real sim jetway; the second and third ones are part of the terminal's static scenery: they look
  real but never move. The add-on hides those 13 static jetways and puts a moving copy of FlyTampa's own jetway
  on the spot of each one's rotunda.
- **Door choice per jetway.** By default the jetways take the doors front to back without crossing
  (L1, L2, and the upper deck of an A380 or 747). A narrow-body (737, A320, ...) uses one jetway, the one that
  reaches L1 most directly. At a stand with one jetway a wide-body (787, A330, 777, ...) gets L2, as at real
  single-bridge gates. You can pick any door per jetway in the app.
- **Docking like a real jetway:** the wheels turn first, then it swings, turns the head, extends and lowers
  the canopy. The canopy is fitted to the fuselage with the values the aircraft gives for that door.
- **Every jetway keeps its own look.** Each one is a copy of FlyTampa's own jetway model of that stand (the
  international and the domestic jetway, the low and the short ones), with FlyTampa's textures and all of its
  levels of detail.
- **AI traffic:** with *Jetways for AI traffic* on in the app (on by default), AI aircraft parked at
  one of the add-on's stands get their jetways too.
- **Single stands (always on):** the jetways
  at every other YSSY stand are driven by the add-on too, for AI traffic and for your own aircraft.
- **GSX:** GSX's jetway button docks the jetways, and they stay docked during boarding.
  Boarding goes through the jetways, with no stairs or buses.
- **Automatic (on by default):** the jetways dock when you arrive (parked, parking brake set, engines
  off) and when you request GSX boarding or deboarding. They retract when the beacon comes on, when you
  request the GSX departure, or if the aircraft starts moving. You can switch this off in the app.
- **EFB app "Jetways":** (one app for all Jetways airports) shows the stand's jetways, with Dock/Undock buttons for each jetway and for
  all, the door choice per jetway, the automatic mode, the AI-traffic switch and a debug-log switch. Your
  switches are kept after a sim restart.

## Requirements

- Microsoft Flight Simulator 2024
- FlyTampa Sydney **2.6.0**, installed in the **Community** folder
- **Asobo's own Sydney (YSSY) switched off.** MSFS 2024 has its own Sydney airport. If it is active next to
  FlyTampa's, both airports' jetways and buildings show at the same time: jetways floating, doubled or out of
  line. Disable Asobo's YSSY in MSFS's Content Manager (My Library) before you fly at YSSY.
- Windows 10 or 11. Nothing else needs to be installed.
- Optional: GSX Pro (version 4.0.22 or newer, for the "external jetways" setting)

## Install

1. Close MSFS. Make sure Asobo's own Sydney is disabled in the Content Manager (see Requirements).
2. Unzip this folder anywhere (not in Community).
3. Double-click **YSSY-Jetways-Setup.exe**. Click **Install**. It:
   - copies the package `yssy-jetways` into your Community folder,
   - builds the jetways from your FlyTampa jetway models (21 for the multi-jetway stands, 68 with the
     single stands),
   - in FlyTampa's airport file (`scenery\world\scenery\Syd_build.bgl`) lets those stands' sim jetways make
     room for the new ones. **The file is backed up first.** The same is done in any other YSSY airport file
     in Community that has FlyTampa's jetways (for example a BeyondATC taxi / layout mod for FlyTampa's YSSY),
     so the jetways also work with such a mod.
   - hides FlyTampa's 13 static jetways at the multi-jetway stands. They are part of two large terminal models
     in FlyTampa's model library (`scenery\global\scenery\ft_yssy_modelLib.BGL`, 535 MB); only their triangles
     are emptied, in place. **The 273 KB it changes in that file are backed up first**; the rest of the file
     is not touched.
   - sets those stands in your GSX YSSY profile (backed up first). If you have no YSSY profile (GSX then
     makes its own from the airport), it creates a small one, `YSSY-Jetways.ini`, with only these stands.
4. Start MSFS.

The installer finds the Community folder, FlyTampa Sydney and your GSX profiles by itself and shows them in
its window. If something is missing, see the next section.

### Single stands

Always on since 1.0.1 (before, it was an installer option).

- **Why:** the sim doesn't dock jetways for AI traffic; BeyondATC does. Without BeyondATC, the add-on
  gives AI aircraft a jetway at every YSSY stand, with the same movement, door choice and canopy fit.
- **BeyondATC users:** BeyondATC can't move jetways the add-on drives; the add-on docks them for AI
  instead ("Jetways for AI traffic" in the app).

## If the installer can't find something

**Windows shows "Windows protected your PC"**
The installer isn't code-signed, so SmartScreen may warn you. Click *More info*, then *Run anyway*.

**"Community folder not found"**
The installer reads the folder from MSFS's own settings file, `UserCfg.opt`
(Store: `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt`,
Steam: `%APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt`). Near the end is a line like
`InstalledPackagesPath "D:\MSFS2024\Packages"`; your Community folder is that path plus `\Community`.
Choose it with **Browse...**.

**"FlyTampa Sydney was not found"**
The installer looks for a package with `SimObjects\Landmarks\ft_yssy_jetway_A` and
`scenery\world\scenery\Syd_build.bgl`. Make sure FlyTampa Sydney is installed (or linked by your add-on
manager) in this Community folder. The Marketplace version can't be used: its files are encrypted.

**"... is not the version this YSSY Jetways release was made for"**
The jetways are made from FlyTampa's jetway models of Sydney 2.6.0. After a FlyTampa update that changed
them, look for an update of YSSY Jetways. If only FlyTampa's model library changed, the installer still
installs the jetways but leaves FlyTampa's static jetways visible (it says so in its window).

**GSX profile folder**
The installer uses `%APPDATA%\Virtuali\GSX\MSFS\` (profiles whose file name starts with `YSSY`). Without GSX
the add-on still works (app or automatic mode).

## Use

- **GSX:** use the jetway button in the GSX menu as usual. The jetways dock; pressing it again (when no
  boarding is running) retracts them.
- **EFB app "Jetways":** see and move the stand's jetways, choose a door per jetway, switch the
  automatic mode or the AI traffic.

## GSX notes

- GSX boards "through the airport's own jetway system": passengers are counted, but not shown walking
  inside these jetways.
- After the jetway button GSX may wait about 30 seconds before it reports "Jetways operation completed".
- If you install a GSX profile for YSSY later, run the installer again: it then sets the stands in that
  profile and removes its own `YSSY-Jetways.ini`.
- With a layout mod that renames stands, GSX may not apply the profile's settings for those stands; the
  jetways themselves still work.
- BeyondATC tip: if BeyondATC keeps running while you restart MSFS, it may stop docking jetways at
  every airport. Restart BeyondATC after MSFS has started.

## After a FlyTampa update (or an update of a YSSY layout mod)

Run the installer and click **Install** again. It picks up the new files, backs them up, and sets them
up again.

## Uninstall

Close MSFS, start **YSSY-Jetways-Setup.exe** and click **Uninstall**. It removes the package and the GSX
profile it made, puts back every file it changed and brings FlyTampa's static jetways back (unless an update
has replaced that file since). The backups stay in `%LOCALAPPDATA%\YSSY-Jetways\backup`.
The shared EFB app "Jetways" (package `jetways-efb`) stays while another Jetways airport is installed.

## Troubleshooting

- **Jetways floating, doubled or out of line:** Asobo's own Sydney is probably still active next to
  FlyTampa's. Disable it in the Content Manager and restart MSFS.
- For a log, switch on **Debug log** in the YSSY Jetways app (off by default, resets at every sim start).
  The module then writes `syjw.log` in
  `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\` (folder `MSFS2020` or
  `MSFS2024`, then `yssy-jetways\work`).
- Installer log: `%LOCALAPPDATA%\YSSY-Jetways\setup.log`.

## Version history

See CHANGELOG.md.
