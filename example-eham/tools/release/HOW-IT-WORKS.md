# EHAM Double Jetways: how it works

This document explains what the add-on changes and why. For installing and using it, see README.md.

## The starting point

FlyTampa Amsterdam (EHAM) has **one moving jetway per stand**. That's the "sim jetway", which MSFS and
GSX know about and can dock. At the 34 double-jetway stands on the D, E, F and G piers, the second
jetway is a **static model**: it looks real, but it can't move.

MSFS also picks the door itself. The sim jetway always docks the door the aircraft marks as its
"main exit". On some aircraft that isn't L1; on the A380, for example, it's L2.

## What the add-on does

At every double stand **both jetways become code-driven copies of FlyTampa's own jetway**:

| Jetway | Where it stands | Replaces |
|---|---|---|
| Jetway A | exactly on the spot of the stand's sim jetway | FlyTampa's moving jetway |
| Second jetway | exactly on the spot of FlyTampa's static jetway | FlyTampa's static jetway (hidden with an exclusion) |

The copies are built on your PC from your own FlyTampa jetway models. They look the same, including
the adverts, and they use FlyTampa's textures straight from FlyTampa's folder.

### The airport file

Each stand's jetway is defined in the airport file by a **jetway record**. It holds the stand, the
position and the name of the 3D model to show. At the 34 double stands the installer changes only that
**model name**, from FlyTampa's jetway to jetway A. Everything else in the record stays the same.

So MSFS and GSX still see **a normal jetway** at every double stand, and GSX shows no
"bad jetway data". What you see, though, is our copy, and our module moves it.

The installer does this in FlyTampa's airport file, and in any other installed EHAM add-on that carries
FlyTampa's jetways (for example a taxiway or layout patch), because otherwise that add-on's copy would
win. Every file is backed up before it's changed.

### The module

A small WASM module runs in the sim and drives all of the jetways. When a jetway has to dock, the module:

1. reads the aircraft's door positions and door heights from the sim,
2. chooses the doors. The jetway nearer the nose takes the front door (L1) and the other takes the
   next door (L2). With the upper-deck switch on, the rear jetway takes U1. On a narrow-body
   (fuselage under about 4.4 m wide: 737, A320, 757) the rear jetway stays parked unless you pick a
   door for it in the app. A door chosen in the app
   always wins.
3. computes the turn, extension, height and head angle that jetway needs to reach the door,
4. moves the jetway in steps like a real one: swing, turn the head, extend, lower the canopy,
5. fits the canopy to the fuselage.

Undocking runs the other way: canopy up, retract, head straight, swing back to the parked position.
The wheels steer and roll along with the movement.

### When the jetways move

| Docking | Retracting |
|---|---|
| GSX's jetway button | GSX's jetway button again, when both are docked and no boarding is running |
| GSX boarding or deboarding is requested | Beacon light on |
| Arrival: parked after taxiing in, parking brake set, engines off (not at flight start) | GSX departure requested |
| EFB app "Jetways": Dock / Dock both | The aircraft starts moving |
| | EFB app: Undock / Undock both |

You can switch off automatic docking in the app. GSX's button and the app keep working.

How the GSX button works: GSX sends the sim's own "jetway" command. The module catches that command
and docks both jetways. GSX always sees the sim jetway "at rest", because the model is ours, so it
sends the command again when boarding starts. The module therefore treats it as "connect" while
boarding or deboarding is running.

### The EFB app "Jetways"

It shows the stand and both jetways with their status and door ("Jetway 1 (front)" and
"Jetway 2 (rear)"). It has Dock/Undock buttons for each jetway and for both, the door choice for each
jetway, the automatic mode, the upper-deck switch, the AI-traffic switch and the debug-log switch.
The first three switches are remembered after a sim restart (saved in the module's own folder);
the debug log and the door choices start fresh.

### Single stands

Each single stand's sim jetway is pointed to a code-driven copy of its own FlyTampa jetway (same model and
advert, Type A or Type B; Type B has a 0.3 m longer wheel leg), exactly like jetway A at the double stands
(always since 1.3.2; before it was an installer option). The module only drives a single stand when that
jetway object is really in the sim. At a single stand the jetway docks to the front door; the EFB app then
shows one jetway. Every install sets the airport files and the GSX profile up again from the backed-up
originals.

### AI traffic

The sim and BeyondATC can't move these jetways for AI aircraft, because the models are driven by the
module, not by the sim. With **Jetways for AI traffic** switched on in the app, the module does it:

- Every 10 seconds it asks the sim for the aircraft around the terminal (position, speed, beacon and
  the doors the AI model reports).
- The module reads EHAM's parking spots from the sim once. An AI aircraft belongs to a double stand
  only when that stand's own spot is the parking spot nearest to it.
- An AI aircraft that has stood still at a double stand for about 20 seconds gets the front jetway on
  L1, and on a wide-body the rear jetway on L2. A narrow-body gets one jetway. Some AI wide-body models
  leave out L1; then the rear jetway takes the one usable door.
- When BeyondATC (or the sim) asks for the jetway of a double stand, the module docks right away.
- The jetways retract when the AI's beacon comes on, when it moves, or when it disappears.
- The switch is on by default and the app remembers it. With it off, nothing is scanned. Your own stand is never used
  for AI.

## The GSX profile

GSX keeps a profile per airport in `%APPDATA%\Virtuali\GSX\MSFS\`. For FlyTampa EHAM that is usually
`eham-flytampa.ini`, a custom profile with each gate's stop position, pushback and so on.
**The installer doesn't make a new profile; it edits the one you already use.**

Only the 34 double stands change, and per stand only these lines:

| Line | Value | What it does |
|---|---|---|
| `hasjetway` | `1` | GSX treats the stand as a jetway stand (most profiles already have this) |
| `externaljetways` | `1` (added) | Tells GSX the jetways are driven by the airport itself. GSX then boards "through the airport's own jetway system" instead of waiting for the sim jetway to report "attached" and falling back to stairs. Needs GSX 4.0.22 or newer. |
| `nopassengerstairs` | `1` | No passenger stairs at these stands |

Everything else stays exactly as the profile's author made it: all other gates, and at these 34
stands the stop positions, pushback, airlines and textures. Any extra files of the profile
(`.py` scripts) aren't touched.

Notes:
- With external jetways, GSX counts the passengers but doesn't show them walking inside the jetways.
- After the jetway button, GSX may wait about 30 seconds before it reports
  "Jetways operation completed". That's normal.
- If the profile is updated by its author, these lines are gone again. Run the installer again.
- No EHAM profile yet? Open *Customize parking* in GSX at EHAM once so GSX creates it, then run
  the installer again.

## What changes on your PC

| What | Where | Undo |
|---|---|---|
| New package `eham-double-jetways` (module, scenery placements, 68 jetway copies) | Community folder | removed by Uninstall |
| Package `jetways-efb`: the EFB app "Jetways", shared by all Jetways airports (installed or updated when ours is newer) | Community folder | removed by Uninstall when no other Jetways airport is left |
| Jetway model name at 34 stands | FlyTampa's airport file `ft_eham_airport.bgl` (and other EHAM add-ons carrying FlyTampa's jetways) | backup restored by Uninstall |
| 2 or 3 lines at 34 stands | GSX profile `eham*.ini` | backup restored by Uninstall |

All backups are kept in `%LOCALAPPDATA%\EHAM-Double-Jetways\backup`. After a FlyTampa update the
airport file is replaced by the new version. Run the installer again: it backs up the new file and sets
it up again. Uninstall only restores files that still contain the add-on's change, so it never
overwrites a newer update.

## Good to know

- **Single-jetway stands** are not changed. They keep FlyTampa's normal jetway.
- **Door choice** uses the doors the aircraft itself defines as passenger doors. Aircraft that only
  define their doors in the old way may show fewer doors.
- **Log:** off by default, so the module writes no file at all. Switch on **Debug log** in the app
  when troubleshooting. It then writes `...\LocalState\WASM\MSFS2020\eham-double-jetways\work\jw2.log`
  (a fresh file each sim session), which shows which jetway took which door and why.
- **Performance:** the module works once per second, not every frame, and only does real work at a
  double stand (and, with the AI-traffic switch on, one aircraft list from the sim every 10 seconds). The jetways are the same models (and LOD setting) as FlyTampa's own and replace FlyTampa's
  jetways one for one, so there's no extra geometry.
