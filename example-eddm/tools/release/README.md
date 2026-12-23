# EDDM Jetways

Working jetways at every multi-jetway stand of **sim-wings Munich (EDDM)** in **Microsoft Flight Simulator
2024**: up to **three jetways per stand**, each one docking to its own door, including the **upper deck** of
the A380 at stand A113. It works with GSX, AI traffic and BeyondATC.

Not affiliated with sim-wings, Aerosoft or FSDreamTeam. **This download contains no sim-wings files.** The
installer builds the jetways on your own PC, from the sim-wings Munich you own.

## What you get

- At the **28 multi-jetway stands** (Terminal 1: 103–113, Terminal 2: 201–255, satellite: B317, B318)
  **every jetway moves**. In sim-wings' scenery the second (and third) jetway of these stands is a static
  model: it looks real but never moves.
- **Three jetways at 108, A113 and 250.** At A113 the third one is the A380 upper-deck bridge (U1), which
  passes over the main-deck jetways.
- **A380 on both sides at 224**, as at the real airport: with your own A380 at stand 224, the jetway of
  stand 223 docks the front right door (R1), from the app's "Right side R1" row or with Dock all. Your own
  aircraft only, not AI traffic.
- **Door choice per jetway.** By default the jetways take the doors front to back without crossing:
  L1, L2 and, with a third jetway, the upper deck (U1). A narrow-body (737, A320, ...) uses one jetway,
  the one that reaches L1 most directly. You can pick any door per jetway in the app.
- **Docking like a real jetway:** it swings, turns the head, extends, then lowers the canopy.
  The canopy is fitted to the fuselage with the values the aircraft gives for that door.
- **Every jetway keeps its own look.** Each one is a copy of exactly the sim-wings model that stood there
  (v01, v02, v03 in their lengths, the A380 bridge), parked in exactly the pose of the jetway it replaces.
- **AI traffic:** with *Jetways for AI traffic* on in the app (on by default), AI aircraft parked at
  one of the add-on's stands get their jetways too.
- **Single stands:** the jetways at all other EDDM stands are driven by the add-on too, for AI traffic and
  for your own aircraft (always on since 1.2.1).
- **GSX:** GSX's jetway button docks the jetways, and they stay docked during boarding.
  Boarding goes through the jetways, with no stairs or buses.
  With GSX 4.1 or newer you see the passengers walk through the jetways.
- **Automatic (on by default):** the jetways dock when you arrive (parked, parking brake set, engines
  off) and when you request GSX boarding or deboarding. They retract when the beacon comes on, when you
  request the GSX departure, or if the aircraft starts moving. You can switch this off in the app.
- **EFB app "Jetways":** (one app for all Jetways airports) shows the stand's jetways (up to three), with Dock/Undock buttons for
  each jetway and for all, the door choice per jetway, the automatic mode, the upper-deck switch, the
  AI-traffic switch and a debug-log switch. Your switches are kept after a sim restart.

## Requirements

- Microsoft Flight Simulator 2024
- sim-wings Munich (EDDM) 2.5.1, installed in the **Community** folder (Aerosoft One)
- Windows 10 or 11. Nothing else needs to be installed.
- Optional: GSX Pro (version 4.0.22 or newer, for the "external jetways" setting)

## Install

1. Close MSFS.
2. Unzip the whole download to a normal folder (not in Community).
3. Double-click **Install.bat**. It shows the folders it found. Type **1** and press Enter. It:
   - copies the package `eddm-jetways` into your Community folder, with its scenery part `zz-eddm-jetways-scenery` and
     the EFB app `jetways-efb`,
   - builds the jetways from your sim-wings jetway models (the multi-jetway and the single stands),
   - points those stands' sim jetways to the new jetways, in sim-wings' airport file (`EDDMAirport.bgl`)
     plus any other EDDM add-on that carries sim-wings' jetways. Only the model name of those jetways
     changes. **Every changed file is backed up first.**
   - sets those stands in your GSX EDDM profile (backed up first). If you have no EDDM profile (GSX then
     makes its own from the airport), it creates a small one, `EDDM-Jetways.ini`, with only these stands.
4. Start MSFS.

It takes about half a minute. Everything is built before any of your files is changed, and if installing fails your
original files are put back.

### Rather copy the files yourself?

Type **2** instead. Nothing in Community is changed. You get a folder `EDDM-Jetways-to-copy` on your Desktop:

- `1 - Community`: copy everything in it into your Community folder and choose *Replace the files in the destination*.
  It holds only the new files and the few changed files of sim-wings Munich, so the rest of the scenery stays as it is.
- `2 - GSX`: copy it into your GSX profile folder (if you use GSX).
- `3 - Originals (to undo)`: the files from before, to paste back if you want to undo it.

You don't need to copy sim-wings Munich to the Desktop first. `READ ME FIRST.txt` in that folder has the exact paths.

### Single stands

- The add-on drives the jetways at the single-jetway stands too (always since 1.2.1; before it was an
  installer option). AI aircraft get a jetway at every EDDM stand, with the same movement, door choice and
  canopy fit.
- **BeyondATC users:** BeyondATC can't move jetways the add-on drives; the add-on docks them for AI instead
  ("Jetways for AI traffic" in the app).

## If the installer can't find something

**Windows asks if you want to open Install.bat**
Windows asks this for scripts from the internet. The installer is plain text: right-click `Install.bat` or
`setup\install.ps1` and choose *Edit* to read exactly what it does. If your antivirus program reports it, don't install
it and please let me know.

**"The MSFS 2024 Community folder was not found"**
The installer reads the folder from MSFS's own settings file, `UserCfg.opt`
(Store: `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt`,
Steam: `%APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt`). Near the end is a line like
`InstalledPackagesPath "D:\MSFS2024\Packages"`; your Community folder is that path plus `\Community`.
Type **3** and drag the folder onto the window.

**"... is in use or protected", "could not be encrypted" or "access denied"**
Sometimes Windows keeps a scenery folder locked, so the installer can't change it. Try these in order:

1. Close MSFS, Aerosoft One and your add-on manager, and run **Install.bat** again.
2. Type **2** instead (prepare it on the Desktop) and paste the result into Community yourself.
3. If pasting is refused too, replace the scenery folder by a copy of it: copy `simwings-airport-eddm-munich` from
   Community to your Desktop (if Windows asks to copy it without encryption, choose *Yes*), move the old folder out of
   Community and keep it until everything works, put the copy in Community, and run **Install.bat** again.

**"sim-wings Munich (EDDM) was not found"**
The installer looks for a package with `SimObjects\Landmarks\EDDM_Jetway` and
`scenery\simwings\EDDM\EDDMAirport.bgl`. Make sure sim-wings Munich is installed (or linked by
Aerosoft One / your add-on manager) in this Community folder. The Marketplace version can't be used:
its files are encrypted.

**GSX profile folder**
The installer uses `%APPDATA%\Virtuali\GSX\MSFS\` (another folder: type **3**). Without GSX the add-on still works (app or automatic
mode).

## Use

- **GSX:** use the jetway button in the GSX menu as usual. The jetways dock; pressing it again (when no
  boarding is running) retracts them.
- **EFB app "Jetways":** see and move the stand's jetways, choose a door per jetway, switch the
  automatic mode, the upper deck or the AI traffic.

## GSX notes

- With GSX 4.1 or newer the passengers walk through the jetways to the door (since 2.0.0). With an older GSX
  they are counted, but not shown walking.
- If you use zparking (or another EDDM add-on), run the installer again after you update it.
- **Large aircraft such as the A380 can stand too far forward.** Where the sim starts your flight, and where the
  docking guidance (VDGS) or GSX tells you to stop, comes from the airport's parking spots, not from this add-on.
  At stands made for smaller aircraft (108, for example) an A380 then stands with its nose past the jetways, and
  some jetways can't reach its doors. Use the A380 stands A113, 317 or 318.
- After the jetway button GSX may wait about 30 seconds before it reports "Jetways operation completed".
- If you install a GSX profile for EDDM later, run the installer again: it then sets the stands in that
  profile and removes its own `EDDM-Jetways.ini`.
- BeyondATC tip: if BeyondATC keeps running while you restart MSFS, it may stop docking jetways at
  every airport. Restart BeyondATC after MSFS has started.

## With the zparking EDDM parking mod

EDDM Jetways works together with **zparking-airport-eddm-parking** (and other add-ons that replace sim-wings'
airport file). The installer shows "Airport patch: ... – EDDM Jetways is set up in it too" and changes that
add-on's airport file as well (backup first, restored by Uninstall). Its GSX profile (`eddm-Sw2026.ini`)
gets our stands like any EDDM profile.

The parking mod's own 18 jetways (A202, A205, A210, A212, A213, A217,
A220, A223, A248, A252, B101, B111, B115, B117, A101, 099, 199, 301) are built from its own jetway models
and work like the others: automatic docking, the app's buttons, GSX.

**Order:** install or update the parking mod first, then run **Install.bat** (again).

## After a sim-wings update

Run **Install.bat** again (also after installing or updating an EDDM parking mod). It picks up the new files, backs them up, and sets them
up again.

## Uninstall

Close MSFS and double-click **Uninstall.bat** (it also removes an install made by the old Setup.exe). It removes the package and the GSX
profile it made, and puts back every file it changed (unless an update has replaced that file since).
The backups stay in `%LOCALAPPDATA%\EDDM-Jetways\backup`.
The shared EFB app "Jetways" (package `jetways-efb`) stays while another Jetways airport is installed.

## Troubleshooting

- For a log, switch on **Debug log** in the Jetways app (off by default, resets at every sim start).
  The module then writes
  `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2024\eddm-jetways\work\mujw.log`.
- Installer log: `%LOCALAPPDATA%\EDDM-Jetways\setup.log`.
- "Bad jetway data" in GSX means a jetway copy wasn't found when the airport loaded: install again and
  restart MSFS.

## Version history

See CHANGELOG.md.
