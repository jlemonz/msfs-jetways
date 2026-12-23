# EDDF Jetways

Working jetways at every multi-jetway stand of **Aerosoft Mega Airport Frankfurt (EDDF)** in
**Microsoft Flight Simulator 2024**: up to **three jetways per stand**, each one docking to its own door,
including the **upper deck** of the A380 and 747. It works with GSX, AI traffic and BeyondATC.

Not affiliated with Aerosoft or FSDreamTeam. **This download contains no Aerosoft files.** The
installer builds the jetways on your own PC, from the Aerosoft Frankfurt you own.

## What you get

- At the **60 multi-jetway stands** (A, B, C, D and E piers and Terminal 3) **every jetway moves**. In Aerosoft's
  scenery most of the extra jetways are static models, and at the MARS stands (D4, E2, E5, A54, A58, C16)
  each jetway belongs to its own sub-spot, so the sim only ever docks one of them. At 19 Terminal 3 stands
  (H1, H3–H6, J1–J13, J17) the second jetway is placed as scenery and never moves.
- **Three jetways at the A380 stands:** B46, C14, C15 and C16 get their upper-deck jetway too (U1),
  D4, E2 and E5 dock all three, and since 2.0.0 the high upper-deck walkways at **A54, A58, A62 and A66**
  move too (swing, extend, turn the cab, wheels on the ground), so those stands dock all three as well.
- **Door choice per jetway.** By default the jetways take the doors front to back without crossing:
  L1, L2 and, with a third jetway, the upper deck (U1). A narrow-body (737, A320, ...) uses one jetway,
  the one that reaches L1 most directly. You can pick any door per jetway in the app.
- **Docking like a real jetway:** it swings, turns the head, extends, then lowers the canopy.
  The canopy is fitted to the fuselage with the values the aircraft gives for that door.
- **Every jetway keeps its own look.** Each one is a copy of exactly the Aerosoft model that stood
  there (001, 002, 003, 004 in their lengths, the upper-deck version, the Terminal 3 models), with that
  model's own measurements.
- **AI traffic:** with *Jetways for AI traffic* on in the app (on by default), AI aircraft parked at
  one of the add-on's stands get their jetways too.
- **Single stands (always on):** the
  jetways at all other EDDF stands (incl. Terminal 3) are driven by the add-on too, for AI traffic and
  for your own aircraft.
- **GSX:** GSX's jetway button docks the jetways, and they stay docked during boarding.
  Boarding goes through the jetways, with no stairs or buses. With **GSX 4.1 or newer** you see the
  passengers **walk through the jetways** to the door (new in 2.0.0).
- **Automatic (on by default):** the jetways dock when you arrive (parked, parking brake set, engines
  off) and when you request GSX boarding or deboarding. They retract when the beacon comes on, when you
  request the GSX departure, or if the aircraft starts moving. You can switch this off in the app.
- **EFB app "Jetways":** (one app for all Jetways airports) shows the stand's jetways (up to three), with Dock/Undock buttons for
  each jetway and for all, the door choice per jetway, the automatic mode, the upper-deck switch, the
  AI-traffic switch and a debug-log switch. Your switches are kept after a sim restart.

## Requirements

- Microsoft Flight Simulator 2024
- Aerosoft Mega Airport Frankfurt (EDDF) 1.1.2, installed in the **Community** folder (Aerosoft One)
- Windows 10 or 11. Nothing else needs to be installed.
- Optional: GSX Pro (version 4.0.22 or newer, for the "external jetways" setting)

## Install

1. Close MSFS.
2. Unzip the whole download to a normal folder (not in Community).
3. Double-click **Install.bat**. It shows the folders it found. Type **1** and press Enter. It:
   - copies the package `eddf-jetways` into your Community folder, and the EFB app `jetways-efb`,
   - builds the jetways from your Aerosoft jetway models (163: the multi-jetway and the single stands, and the
     column under each raised upper-deck jetway at A54, A58, A62 and A66). The download holds only our changes to
     Aerosoft's models; each model of yours is checked first, so with another Aerosoft version nothing is changed,
   - points those stands' sim jetways to the new jetways, in Aerosoft's airport file
     (`EDDF_Placements.bgl`: the jetway records and the 19 Terminal 3 jetway placements) plus any other EDDF add-on
     that carries Aerosoft's jetways. Only the model name of those jetways changes. **Every changed file is backed
     up first.**
   - sets those stands (with their sub-gates such as `d 4a`) in your GSX EDDF profile, if you have one
     (also backed up).
4. Start MSFS.

It takes a few minutes (the jetways are made one by one). Everything is built before any of your files is changed,
and if installing fails your original files are put back.

Until 2.0.18 the installer was a program (`EDDF-Jetways-Setup.exe`). Some antivirus programs take such home-made
programs for malware, so it is now a readable script. Updating from an older version works the same way: run
Install.bat; your backups and settings are kept.

### Rather copy the files yourself?

Type **2** instead. Nothing in Community is changed. You get a folder `EDDF-Jetways-to-copy` on your Desktop:

- `1 - Community`: copy everything in it into your Community folder and choose *Replace the files in the destination*.
  It holds only the new files and the changed airport file of Aerosoft Frankfurt.
- `2 - GSX`: copy it into your GSX profile folder (if you use GSX).
- `3 - Originals (to undo)`: the files from before, to paste back if you want to undo it.

`READ ME FIRST.txt` in that folder has the exact paths.

### Single stands

Always on since 1.0.6 (before, it was an installer option).

- **Why:** the sim doesn't dock jetways for AI traffic; BeyondATC does. Without BeyondATC, the add-on
  gives AI aircraft a jetway at every EDDF stand, with the same movement, door choice and canopy fit.
- **BeyondATC users:** BeyondATC can't move jetways the add-on drives; the add-on docks them for AI
  instead ("Jetways for AI traffic" in the app).

## If the installer can't find something

**Windows asks if you want to open Install.bat**
Windows asks this for scripts from the internet. The installer is plain text: right-click `Install.bat` or
`setup\install.ps1` and choose *Edit* to read exactly what it does. It uses no internet connection, needs no
administrator rights and starts no other program.

**"Community folder not found"**
The installer reads the folder from MSFS's own settings file, `UserCfg.opt`
(Store: `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt`,
Steam: `%APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt`). Near the end is a line like
`InstalledPackagesPath "D:\MSFS2024\Packages"`; your Community folder is that path plus `\Community`.
Type **3** and drag the folder onto the window.

**"Aerosoft Frankfurt (EDDF) was not found"**
The installer looks for a package with `SimObjects\Misc\EDDF_SimObjects_Jetways` and
`scenery\EDDF\scenery\EDDF_Placements.bgl`. Make sure Aerosoft Frankfurt is installed (or linked by
Aerosoft One / your add-on manager) in this Community folder. The Marketplace version can't be used:
its files are encrypted.

**"Aerosoft's jetway model ... is another version"**
The jetways are made from Aerosoft's jetway models of Aerosoft Frankfurt 1.1.2. If an Aerosoft update changes
them, nothing is installed: look for an update of EDDF Jetways.

**"... is in use or protected", "could not be encrypted" or "access denied"**
Sometimes Windows keeps a scenery folder locked, so the installer can't change it. Try these in order:

1. Close MSFS, Aerosoft One and your add-on manager, and run **Install.bat** again.
2. Type **2** instead (prepare it on the Desktop) and paste the result into Community yourself.
3. If pasting is refused too, replace the scenery folder by a copy of it: copy
   `aerosoft-airport-eddf-frankfurt` from Community to your Desktop (if Windows asks to copy it without
   encryption, choose *Yes*), move the old folder out of Community and keep it until everything works, put the
   copy in Community, and run **Install.bat** again.

**"No GSX profile for EDDF found"**
The installer looks for files starting with `eddf` in `%APPDATA%\Virtuali\GSX\MSFS\` (Aerosoft's
profile is `EDDF-Aerosoft.ini`). Without GSX the add-on still works (app or automatic mode).

## Use

- **GSX:** use the jetway button in the GSX menu as usual. The jetways dock; pressing it again (when no
  boarding is running) retracts them.
- **EFB app "Jetways":** see and move the stand's jetways, choose a door per jetway, switch the
  automatic mode, the upper deck or the AI traffic.

## GSX notes

- **Walking passengers (GSX 4.1+):** the add-on answers GSX the way iniBuilds' and Gaya's airports do:
  it tells GSX which jetway reaches which door, docks the jetway GSX sends, and gives GSX the walking
  line through the jetway (from the round end through the tunnel to the door). GSX then shows the
  passengers walking. With older GSX versions boarding still works, without passengers shown.
- When GSX talks to the add-on, GSX moves the jetways itself; the automatic mode then waits 20 seconds
  for GSX before it docks them at boarding.
- **Passengers through the upper-deck walkway (A54, A58, A62, A66):** GSX only sends passengers to a door
  that the **aircraft's** GSX profile lists as an exit. Many A380 profiles (the iniBuilds A380's too) have
  no upper-deck exit, so GSX boards through the main deck only and leaves the third jetway empty. Add the
  exit once, and it works at every airport:
  1. Close MSFS. Open the aircraft's profile, for the iniBuilds A380:
     `%APPDATA%\Virtuali\Airplanes\inibuilds-a380\800\gsx.cfg` (make a copy of it first).
  2. Find a free exit slot: one that says `remove = 1`, or a number not used yet. Use a low number
     (`[exit3]` worked; `[exit5]` was ignored by GSX on the iniBuilds A380).
  3. Put this in that slot (the iniBuilds A380's front upper-deck door):
     ```
     [exit3]
     pos = -3.45 3.83 7.91 0.00
     code = 11
     name = UL1
     ceiling = 1.8
     width = 1.0
     embeddedStair = 0
     pigsEnabled = 0
     ```
     `pos` is the door's place on the aircraft in metres (left, forward, height). `code` is the sim's door
     number + 1 (the front upper-deck door of the iniBuilds A380 is door 10, so 11). Other aircraft need
     their own values.
  4. Start MSFS. GSX's log (`%APPDATA%\Virtuali\Couatl.log`) then shows
     `Boarding: opening docked jetway door(s): 1L, 2L, UL1`.

  Reinstalling the aircraft kept the change in our test, but a new GSX profile for the aircraft (from
  GSX or the aircraft maker) may replace the file: add the exit again then.
- After the jetway button GSX may wait about 30 seconds before it reports "Jetways operation completed".
- If Aerosoft (or you) replace the GSX profile, the add-on's lines are gone: run Install.bat again.
- BeyondATC tip: if BeyondATC keeps running while you restart MSFS, it may stop docking jetways at
  every airport. Restart BeyondATC after MSFS has started.

## After an Aerosoft update

Run **Install.bat** again and type **1**. It picks up the new files, backs them up, and sets them
up again.

## Uninstall

Close MSFS and double-click **Uninstall.bat** (or Install.bat and type **4**). It removes the package and puts
back every file it changed (unless an update has replaced that file since). The backups stay in
`%LOCALAPPDATA%\EDDF-Jetways\backup`.
The shared EFB app "Jetways" (package `jetways-efb`) stays while another Jetways airport is installed.

## Troubleshooting

- For a log, switch on **Debug log** in the Jetways app (off by default, resets at every sim start).
  The module then writes
  `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2020\eddf-jetways\work\asjw.log`
  (MSFS 2024 uses the MSFS2020 folder name here too).
- Installer log: `%LOCALAPPDATA%\EDDF-Jetways\setup.log`.
- "Bad jetway data" in GSX means a jetway copy wasn't found when the airport loaded: install again and
  restart MSFS.

## Version history

See CHANGELOG.md.
