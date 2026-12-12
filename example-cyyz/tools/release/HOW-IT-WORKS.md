# CYYZ Jetways: how it works

This document explains what the add-on changes and why. For installing and using it, see README.md.
It works like KLAS, KSFO, EDDF Jetways and EHAM Double Jetways (same author), adapted to FlyTampa's Toronto.

## The starting point

FlyTampa's CYYZ has 100 stands with a sim jetway: FlyTampa's tall jetway at most gates, its low jetway at the
stands 247-253. The sim (and GSX) can only move a **sim jetway**: one defined in the airport file, one per
stand. At the Terminal 1 gates **141, 173A, 175 and 177** FlyTampa adds a second jetway as a separately placed
copy of its jetway. It looks real, but nothing moves it.

The sim also picks the door itself: the aircraft's "main exit".

## What the add-on does

At every two-jetway stand **both jetways become code-driven copies of FlyTampa's own jetway**:

| Jetway | Where it stands | Replaces |
|---|---|---|
| "R" jetway (e.g. 141R) | exactly on the spot of the sim jetway | FlyTampa's sim jetway |
| "P" jetway (e.g. 141P) | exactly on the spot of the placed second jetway | FlyTampa's placed jetway |

Each copy is built on your PC from **FlyTampa's jetway model** (tall or low, as the one that stood there) and
uses FlyTampa's textures straight from FlyTampa's folder. The download holds only our changes to each model (the
movements we add), and the installer applies them to your own FlyTampa model after checking that it is the
expected version.

### The airport file

- **Sim jetways:** CYYZ's airport record is the newer MSFS 2024 kind. A jetway the sim spawns from it doesn't
  take the add-on's movements. So the installer points those stands' sim jetways to an invisible object in
  FlyTampa's airport file, and our scenery file places the copy exactly on that spot. The sim and GSX still see
  a jetway stand there.
- **Placed second jetways:** the installer gives the 4 placed jetways in FlyTampa's airport file the name of the
  add-on's moving copy (same spot, same length of name), so the moving copy appears where FlyTampa's jetway stood.
- **Layout mods:** a CYYZ layout mod (for example BeyondATC's taxi mod for FlyTampa's CYYZ) may carry its own copy
  of the airport, with its own jetway records and placements. The installer finds the jetways in it by position
  and changes them the same way, so the jetways work with or without such a mod.

MSFS keeps a cache of each package's scenery objects (`LocalCache\SceneryIndexes`); the installer deletes
the cache file of every package it changed so the sim reads the changed file.

### The module

A small WASM module drives all the jetways. It knows each jetway's geometry (rotunda height and axis, tunnel
lengths, telescope range, cab, wheel leg), measured from FlyTampa's model. When a stand's jetways
have to dock, it:

1. reads the aircraft's door positions and heights from the sim,
2. plans the doors: the jetways take the doors **front to back without crossing**; a jetway never docks across
   one that stays parked. A narrow-body gets one jetway: the one that reaches L1 best. A wide-body served by one
   jetway (a single-jetway stand) gets L2, as at real single-bridge gates. A door chosen in the app
   always wins.
3. computes the turn, tilt, extension, cab angle and wheel-leg length that jetway needs for its door,
4. moves the jetway in steps like a real one: wheels turned to the direction of travel, swing, turn the head,
   extend, lower the canopy,
5. fits the canopy with the values the aircraft gives for that door.

Undocking runs the other way. The wheels steer and roll along with the movement.

### When the jetways move

| Docking | Retracting |
|---|---|
| GSX's jetway button | GSX's jetway button again, when docked and no boarding is running |
| GSX boarding or deboarding is requested | Beacon light on |
| Arrival: parked after taxiing in, parking brake set, engines off | GSX departure requested |
| EFB app "Jetways": Dock / Dock all | The aircraft starts moving |
| | EFB app: Undock / Undock all |

Automatic docking is on by default; you can switch it off in the app. GSX's button and the app keep working.

### AI traffic

The sim and BeyondATC can't move these jetways (the models are driven by the module). With **Jetways for
AI traffic** on (default), the module does it: every 10 seconds it looks at the aircraft around; an AI
aircraft belongs to a stand when its nearest parking spot is that stand's. After about 20 seconds standing
still, the stand's jetways dock with the same door plan; they retract when its beacon comes on, when it moves,
or when it disappears. For AI models that list only one door, an L2 is estimated at that type's real door
spacing.

### Single stands

The other 96 stands get copies as well, and the module drives them like the others (always since 1.0.2;
before it was an installer option). The module only drives a single stand when its copy is really in the sim.

## The GSX profile

GSX keeps a profile per airport in `%APPDATA%\Virtuali\GSX\MSFS\`. If you have one for CYYZ (a file starting
with `cyyz`), the installer edits it; otherwise it creates `CYYZ-Jetways.ini` with only the add-on's stands (GSX
takes everything else from the airport file, as without a profile). Per stand (`gate 141`):

| Line | Value | What it does |
|---|---|---|
| `hasjetway` | `1` | GSX treats the stand as a jetway stand |
| `externaljetways` | `1` | GSX boards "through the airport's own jetway system" instead of waiting for the sim jetway (GSX 4.0.22+) |
| `nopassengerstairs` | `1` | No passenger stairs at these stands |

It also adds the floor height of each copy where the profile lists FlyTampa's jetway model. Everything else
stays exactly as the profile's author made it.

## What changes on your PC

| What | Where | Undo |
|---|---|---|
| New package `cyyz-jetways` (module, scenery placements, the jetway copies) | Community folder | removed by Uninstall |
| Package `jetways-efb`: the EFB app "Jetways", shared by all Jetways airports (installed or updated when ours is newer) | Community folder | removed by Uninstall when no other Jetways airport is left |
| Jetway model names of the chosen stands' sim jetways and of the 4 placed jetways | FlyTampa's `scenery\cyyz_objects.bgl` | backup restored by Uninstall |
| The same, in another CYYZ airport file that has FlyTampa's jetways (e.g. a layout mod) | that file | backup restored by Uninstall |
| A few lines per stand | your GSX profile `cyyz*.ini` | backup restored by Uninstall |
| or: a new GSX profile `CYYZ-Jetways.ini` | GSX profile folder | removed by Uninstall |

All backups are kept in `%LOCALAPPDATA%\CYYZ-Jetways\backup`. After a FlyTampa update, run the installer
again. Uninstall only restores files that still contain the add-on's change, so it never overwrites a
newer update.
