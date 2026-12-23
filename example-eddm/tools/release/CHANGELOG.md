# EDDM Jetways: changelog

## 2.0.1

- **Fixed: the installer stopped with "Unexpected jetway record in the airport file".** It took any add-on with
  sim-wings' jetway models for an EDDM airport patch, also when that add-on is another airport (reported with
  "t4-kuwait"). It now looks where the jetways stand, and leaves other airports alone.
- **Another add-on's file never stops the install any more.** A jetway in it that the installer doesn't know is left as
  it is; a file it can't read is skipped with a warning. The details are in the log.
- The jetways are the same as in 2.0.0. If 2.0.0 installed without an error, you don't need this update.

## 2.0.0 ("Version 2")

- **Fixed: one jetway too many at the double stands with newer zparking versions.** zparking 0.5.4 and 0.5.6 move
  several jetways a few metres, so the installer no longer recognised them and they stayed next to ours. It now
  takes them out when they stand within 8 m of one of ours; where zparking moved one of our jetways, ours moves
  with it. The jetways A103, A104, A106, A107 and B105 (third jetways, zparking's own design) are left alone.
- **Static jetways from other add-ons are hidden too:** any Community package that places sim-wings' jetway models
  (zparking 0.5.6 does at 201 and 250) gets them hidden where they stand on our jetways. Nothing in that package is
  changed. Install again after you update zparking or another EDDM add-on.
- **201:** zparking 0.5.6 moves the second jetway 4.6 m so that it meets its column; ours now goes there too.
- **New: GSX walking passengers (GSX 4.1 or newer).** GSX's passengers now walk through the jetways to the door, on
  boarding and deboarding. GSX picks the doors; the jetways wait for GSX when it is running, and dock by themselves
  when it isn't. Your GSX profile's own walks through the terminal (as in zparking's) are kept; where it has
  none, they start inside the terminal behind the jetway (at stands with more jetways: behind all of them,
  coming out through a waypoint, as zparking's walks do). The
  jetways watch the passengers walk and keep them on the floor, whatever aircraft you fly.
- **MD-11:** a cockpit window is no longer taken for a door.
- **AI 787-10:** the second jetway goes to the estimated second door, as at EDDF.

## 1.2.4

- **New installer without an exe: double-click `Install.bat`.** Antivirus programs took the old installer program for
  malware. It is now a readable script that uses only what comes with Windows. The jetways are the same as in 1.2.3.
- **New: prepare it on the Desktop** (choice 2). Your Community folder isn't changed; you get a folder with only the new
  and changed files and copy it into Community yourself. The originals are in it too, to undo it.
- **Safer:** everything is built before any of your files is changed. If installing fails, your original files are put
  back. Every error says what to do, also when Windows keeps the scenery folder locked ("could not be encrypted").
- Changes you made to your GSX EDDM profile after installing are kept when you install again.

## 1.2.3

- **Installer:** it now carries its own name, version, publisher and icon. Nothing else changed; the jetways are the
  same as in 1.2.2.

## 1.2.2

- **One EFB app for all Jetways airports:** the app is now called "Jetways" (package `jetways-efb`) and is shared
  with the other Jetways add-ons (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY). It shows the airport
  you are parked at; at no stand it lists your Jetways airports. The old "EDDM Jetways" app is removed; if it was
  one of your EFB favourites, add "Jetways" instead. Your settings are kept.
- The installer installs the shared app, or updates it when its copy is newer; Uninstall leaves it while another
  Jetways airport is still installed.

## 1.2.1

- **The single stands are always included now; the installer option is gone.** Without it, the single-jetway
  stands (the 300 gates among them), zparking's own jetways, R1 at 224 and the A380 at 317 / 318 had no working
  jetway. To update, just click **Install**.
- **Fix: jetways at a single stand right after moving the aircraft** (e.g. by slew or a new flight at another stand):
  the stand is now found at once instead of after up to a minute.
- **Fix: an A380 on the parking mod's large spots** (e.g. 318) was taken for the small spot next to it (A318); the
  add-on now takes the spot the aircraft stands most inside of.
- **Fix: jetways retracting right after docking** when the aircraft stood near the edge of its parking spot (seen at
  B318): the add-on now needs the aircraft clearly off the spot before it leaves the stand.
- **Removed: the swing-aside of 1.2.0.** At the parking mod's overlapping spots (A213 / B213, A220 / B220) the only
  clear direction turned its jetway round to point back along the terminal. Its jetway now stays at rest, as in the
  parking mod's own layout.
- **Installer: airport files set up by an earlier install without a backup** (e.g. after clearing
  %LOCALAPPDATA% or with a shared Community folder) were left as they were, so they kept the older setup. The
  installer now rebuilds the original from the file, backs it up and sets it up again.

## 1.2.0

- **New: A380 docked on both sides at 224**, as Lufthansa's A380s are at the real airport. With your own A380
  at stand 224, stand 223's jetway docks the front right door (R1) as well. The canopy gets the front left
  door's fit, mirrored. Your own aircraft only (not AI traffic).
  The app has its own row for it ("Right side R1"); Dock all and automatic docking dock it too.
- **With the zparking parking mod: three jetways for an A380 at 317 and 318.** The parking mod's A380 spots
  317 and 318 lie between the A and B stands of that number. There the A stand's jetway now docks L1 and the B
  stand's two jetways dock L2 and the upper deck (before, the A stand's jetway stood still in front of the
  nose). 
- **Wheels turn first:** before a jetway swings, extends or retracts, its wheels now turn to the direction it is
  about to drive, and only then does it move, like a real jetway (as in EDDF Jetways).
- **Fix: the wheels stay on the ground while the jetway pitches up or down.** The wheel leg got its end length at
  once and lifted the wheels off the ground for a moment; it now follows the tunnel's pitch and extension, and the
  tunnel pitches a little slower.
- **Fix with the zparking parking mod: the right jetway at its renamed stands.** The parking mod adds 18 jetways
  of its own (e.g. at B117, B115, A213, A223) and gives some of sim-wings' jetways another stand name (sim-wings'
  B117 jetway serves its A117). The add-on drove sim-wings' jetway for the parking mod's B117, so the wrong
  jetway docked. It now takes the stand from the sim's own list of which jetway serves which parking spot.
- **With the zparking parking mod: its own 18 jetways work too** (A202, A205, A210, A212, A213, A217, A220,
  A223, A248, A252, B101, B111, B115, B117, A101, 099, 199, 301). The installer builds them from the parking
  mod's own jetway models, like sim-wings' single stands. They dock automatically, have the app's
  buttons, and are in the GSX profile. 
- **Fix with the zparking parking mod: jetways no longer stand in each other.** The parking mod turned 29 of
  sim-wings' jetways to another resting direction, clear of its own new ones (e.g. at 117). At the single-jetway
  stands our jetways now rest in the parking mod's direction too (at the multi-jetway stands they keep
  sim-wings' layout, which keeps them clear of each other, e.g. under the A380 upper-deck bridge at A113).
- **Fix: a jetway no longer docks through one that stays parked.** At 250, when the front jetway could not dock,
  the other two docked through it. That plan is now ruled out, as always intended.
- **With the zparking parking mod: its jetway at A213 swings aside** when an aircraft docks at its overlapping spot
  B213 (and at any stand where a parked jetway of a neighbouring stand is in the way).
- **AI aircraft that pull in a bit too far** (e.g. at 206 and 250, about 1 m): the front jetway could not retract
  far enough and stayed parked. Up to 2 m inside its shortest reach, the cab now meets the door at an angle
  (up to 35 degrees), as real jetways do.
- **Fix: the A and B stands with the same number** (A301/B301, A302/B302, A317/B317, A318/B318) were
  mixed up: an aircraft at A318 got B318's jetways. The add-on now takes the stand with the parking spot's own
  letter.

## 1.1.1

- **AI A340:** like the A330 AI models, it lists only one door on the left, which is L2; the jetways docked it as
  L1 and an estimated door behind it. It now gets L1 estimated in front of that door (10 m on the A340-200, 12 m on
  the others), as the A330 does.
- **With the zparking parking mod: no 4th jetway at A113.** The parking mod places sim-wings' A380 static jetway
  again, slightly off sim-wings' spot, so it stood next to ours. The installer now also hides the parking mod's own
  objects on our jetways' spots.

## 1.1.0

**New: works with the zparking EDDM parking mod** ("zparking-airport-eddm-parking" by JustASimPilot)

- The installer detects the parking mod and shows it in the window and the log.
- EDDM Jetways is now set up in the parking mod's airport file too, so all jetways at the multi-jetway stands
  move again with the mod installed, with no doubled jetways where the mod made the static jetways into sim jetways.
- The parking mod's gate names at our stands are added to your GSX profile.
- The parking mod's airport file is backed up first and restored by Uninstall.
- Our scenery is now in a small second package, `zz-eddm-jetways-scenery`, that loads after the airport and the
  parking mod. Uninstall removes both packages.

**Updating:** close MSFS, run the new installer and click **Install** (no need to uninstall 1.0 first).
Install or update the parking mod first, then run this installer again.

## 1.0.0 (first release)

Working jetways for sim-wings Munich (EDDM), every jetway at every multi-jetway stand:

- **28 multi-jetway stands, up to three jetways each** (Terminal 1, Terminal 2 and the satellite). All 31
  static jetways at these stands become code-driven copies of sim-wings' moving jetways.
- **The A380 upper-deck bridge at A113** moves too (sim-wings' v01_004 jetway with the rotunda 3.52 m
  higher; the copy is built that way, column included) and passes over the main-deck jetways.
- **Three jetways at 108, A113 and 250.**
- **The cab turns to each door's own angle** (as the aircraft gives it), so it stands straight at curved nose doors.
- **A380:** canopy and cab distance tuned for its very wide fuselage (front, M2 and upper deck at A113).
- **Every copy parks in the static's own pose** (sim-wings' statics are posed: tunnel tilted, cab turned).
- **Door plan for up to three jetways:** front to back without crossing (L1, L2, U1); the upper-deck
  jetway may pass over a main-deck one; a jetway never docks across one that stays parked.
- **Every sim-wings jetway model** (v01_001–004, v02_001/002, v03_001) with its own measurements.
- **AI traffic:** AI aircraft get their jetways too. For AI models that list only one door, the other doors
  are estimated (L2 at the type's real door spacing; an A330 gets L1 ahead of the listed door).
- **Single-stand option:** the 44 single-jetway stands.
- **GSX:** sets the stands in your EDDM profile, or creates a small one when you have none.
- The installer clears MSFS's scenery cache of sim-wings Munich after changing its airport file.
- Docking in steps, canopy fit from the aircraft, wheels steering and rolling, GSX jetway
  button and boarding / deboarding, automatic docking on arrival (on by default), retract on beacon /
  departure / moving, parking at every flight load, saved app switches, debug log off by default.

---

Also by the same author: **EHAM Double Jetways** for FlyTampa Amsterdam Schiphol and **EDDF Jetways** for
Aerosoft Mega Airport Frankfurt. Available on flightsim.to.
