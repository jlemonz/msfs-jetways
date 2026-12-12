# EHAM Double Jetways

Working double jetways at the 34 double-jetway stands of **FlyTampa Amsterdam (EHAM)** in
**Microsoft Flight Simulator 2024**. You choose which door each jetway docks to, it works with GSX,
and the A380 stands can dock the upper deck.

Not affiliated with FlyTampa or FSDreamTeam. **This download contains no FlyTampa files.** The
installer builds the jetways on your own PC, from the FlyTampa EHAM you own.

## What you get

- At every double stand (D, E, F and G piers) **both jetways move**. FlyTampa's second jetway is
  normally static scenery and doesn't move.
- **Door choice per jetway.** By default the jetway nearer the nose docks the front door (L1) and the
  other one docks the next door (L2). On an A380 or 747 you can send the rear jetway to the upper deck (U1).
  A narrow-body (737, A320, ...) uses only the front jetway, like at the real airport; pick a door for
  jetway 2 in the app if you want both.
  You can also pick any door yourself.
- **Docking like a real jetway:** it swings, turns the head, extends, then lowers the canopy.
  The canopy is fitted to the fuselage.
- **AI traffic:** with *Jetways for AI traffic* on in the app (on by default), AI aircraft parked at a
  double stand get their jetways too (front jetway on L1, and L2 for a wide-body). If a wide-body AI
  model reports only one door (some AI A330s and A340s leave out L1), the missing door is estimated at
  the type's real door spacing, so both jetways still dock.
- **Single stands (always on):** the jetways at all other EHAM stands (B and C piers, the rest of D, E4, G2) are driven
  by the add-on too, for AI traffic and for your own aircraft. The sim doesn't dock jetways for AI
  traffic (BeyondATC does), so without BeyondATC this gives AI aircraft a jetway at every EHAM stand.
- **GSX:** GSX's jetway button docks both jetways, and they stay docked during boarding.
  Boarding goes through the jetways, with no stairs or buses.
- **Automatic:** both jetways dock when you arrive (parked, parking brake set, engines off) and
  when you request GSX boarding or deboarding. They retract when the beacon comes on, when you request
  the GSX departure, or if the aircraft starts moving. You can switch this off in the app.
- **EFB app "Jetways":** (one app for all Jetways airports) shows both jetways, with Dock/Undock buttons for each jetway and for
  both, the door choice, the automatic mode, the upper-deck switch and a debug-log switch.

## Requirements

- Microsoft Flight Simulator 2024
- FlyTampa Amsterdam (EHAM), the version installed in the **Community** folder
- Windows 10 or 11. Nothing else needs to be installed.
- Optional: GSX Pro (version 4.0.22 or newer, for the "external jetways" setting)

## Install

1. Close MSFS.
2. Unzip this folder anywhere (not in Community).
3. Double-click **EHAM-Double-Jetways-Setup.exe**. Click **Install**. It takes
   a few seconds. It:
   - copies the package `eham-double-jetways` into your Community folder,
   - builds the 68 jetways from your FlyTampa jetway models (114 with the single stands),
   - points the 34 double stands' sim jetways to the new jetways (all 80 with the single stands). That's FlyTampa's airport file,
     plus any other EHAM add-on you have installed that carries FlyTampa's jetways (for example a
     taxiway mod that replaces the airport file). Only the model name of those jetways changes.
     **Every changed file is backed up first.**
   - sets those stands in your GSX EHAM profile, if you have one (also backed up).

### Single stands

The add-on also drives the jetway at each of the 46 single-jetway stands (always since 1.3.2; before
it was an installer option).

- **Why:** the sim doesn't dock jetways for AI traffic; BeyondATC does. Without BeyondATC, the add-on
  gives AI aircraft a jetway at every EHAM stand (*Jetways for AI traffic* in the app, on by default),
  with the same movement, door choice and canopy fit as at the double stands.
- **BeyondATC users:** BeyondATC can't move jetways the add-on drives; the add-on docks them for AI
  instead ("Jetways for AI traffic" in the app).
- **Your own aircraft:** at a single stand, GSX's jetway button and the app's Dock/Undock move that
  jetway, and automatic docking works as at the double stands. It docks to the front door.
- **GSX:** GSX then boards through these jetways without showing walking passengers, as at the double
  stands. The jetways have no windows, so you wouldn't see them anyway.
4. Start MSFS.

The installer finds the Community folder, FlyTampa EHAM and your GSX profiles by itself and shows
them in its window. If something is missing, see the next section.

## If the installer can't find something

**Windows shows "Windows protected your PC"**
The installer isn't code-signed, so SmartScreen may warn you. Click *More info*, then *Run anyway*.
The VirusTotal report is linked on the download page.

**"Community folder not found"**
The installer reads the folder from MSFS's own settings file, `UserCfg.opt`. If it can't find it,
choose the folder with **Browse...**. To look it up:
1. Open the settings file in Notepad:
   - Microsoft Store / Game Pass version:
     `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalCache\UserCfg.opt`
   - Steam version: `%APPDATA%\Microsoft Flight Simulator 2024\UserCfg.opt`

   (Paste the path into the Windows Explorer address bar and press Enter.)
2. Near the end you'll find a line like `InstalledPackagesPath "D:\MSFS2024\Packages"`.
3. Your Community folder is that path plus `\Community`, for example `D:\MSFS2024\Packages\Community`.
4. Choose or paste that folder in the installer's window.

**"FlyTampa Amsterdam (EHAM) was not found"**
The installer looks in the Community folder for a package that contains
`SimObjects\Landmarks\FT_eham_jetways` and an `ft_eham_airport.bgl`. Check:
- **FlyTampa EHAM is in this Community folder.** If you use an add-on manager that keeps add-ons
  elsewhere and links them in, make sure EHAM is **activated/linked** before you run the installer.
- **It's the Community-folder version.** The MSFS Marketplace version can't be used: its files are
  encrypted and can't be read or changed.
- **It's the right Community folder.** If you have more than one MSFS installation, choose the one
  you fly with, using **Browse...**.

**"No GSX profile for EHAM found"**
The installer looks for files starting with `eham` in `%APPDATA%\Virtuali\GSX\MSFS\`.
- No EHAM profile yet: in GSX, open *Customize parking* at EHAM once so GSX creates one, then
  install again.
- GSX profiles in another folder: choose it with **Browse...** next to *GSX profiles*.
- Without GSX the add-on still works. Use the Jetways app or the automatic mode.

**"WARNING: no EHAM airport file with FlyTampa's jetways was found or changed"**
FlyTampa's airport file has a different layout than expected (for example after a big FlyTampa
update), or it's already set up. Restart MSFS and check a double stand. If GSX says "bad jetway
data", uninstall and ask for help, attaching `%LOCALAPPDATA%\EHAM-Double-Jetways\setup.log`.

## Use

- **GSX:** use the jetway button in the GSX menu as usual. Both jetways dock, and pressing it
  again (when no boarding is running) retracts them. Then board through GSX as usual.
- **EFB app "Jetways":** open it on the tablet to see both jetways and their doors, to dock or
  undock one or both, to choose a door per jetway, and to switch the automatic mode or the upper deck.

## How it works

(The full explanation, including exactly what changes in the GSX profile, is in **HOW-IT-WORKS.md**.)

FlyTampa's EHAM has one moving sim jetway per stand. At the double stands the second jetway is a
static model.

- **Jetway A** is a code-driven copy of FlyTampa's jetway, placed exactly where the stand's sim
  jetway is. The stand's jetway record in the airport file now points to this copy, so the sim and
  GSX still see a normal jetway there.
- **The second jetway** is a second copy that replaces FlyTampa's static jetway. The static one is
  hidden with an exclusion.
- **A small WASM module** drives both copies. It reads the aircraft's door positions from the sim, picks
  the doors, computes the angles and extensions, and moves the jetways in steps. It does this when GSX
  sends its jetway command, when GSX boarding starts, and when the app tells it to.
- **The GSX profile** marks these stands as having an "external" jetway. GSX then boards through
  them instead of bringing stairs.

## GSX notes

- GSX boards "through the airport's own jetway system": passengers are counted, but not shown
  walking inside these jetways.
- After the jetway button GSX may wait about 30 seconds before it reports "Jetways operation
  completed". That's normal.
- If the installer says no GSX EHAM profile was found: in GSX, open *Customize parking* at EHAM
  once so GSX creates its profile. Then install again.
- AI traffic at the add-on's stands (the 34 double stands, plus the 46 single stands): *Jetways for AI traffic* in the app (on by default). The sim and BeyondATC can't
  move these jetways themselves, so the add-on docks them: right away when BeyondATC (or the sim) asks
  for the jetway, otherwise about 20-30 seconds after an AI aircraft stops at the stand. They retract
  when its beacon comes on, when it moves, or when it disappears. This only works for AI models that
  tell the sim where their doors are. Stands the add-on doesn't drive work as before.
- BeyondATC tip: if BeyondATC keeps running while you restart MSFS, it may stop docking jetways at every
  airport. Restart BeyondATC after MSFS has started.

## Version history

See CHANGELOG.md.

## After a FlyTampa (or other EHAM add-on) update

Run the installer and click **Install** again. It picks up the new files, backs them up, and sets them up again.

## Uninstall

Close MSFS, start **EHAM-Double-Jetways-Setup.exe** and click **Uninstall**. It removes the package and puts back every file it
changed (unless an update has replaced that file since). The backups stay in
`%LOCALAPPDATA%\EHAM-Double-Jetways\backup`.
The shared EFB app "Jetways" (package `jetways-efb`) stays while another Jetways airport is installed.

## Troubleshooting

- For a log, switch on **Debug log** in the Jetways app (it's off by default and resets to off at
  every sim start). The module then writes
  `%LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2020\eham-double-jetways\work\jw2.log`
  (Steam: under `%APPDATA%\Microsoft Flight Simulator 2024\WASM\MSFS2020\eham-double-jetways\work\jw2.log`).
- "Bad jetway data" in GSX at a double stand means the jetway copy wasn't found when the airport
  loaded. Install again and restart MSFS.
