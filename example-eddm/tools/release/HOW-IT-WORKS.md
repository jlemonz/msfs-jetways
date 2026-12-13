# EDDM Jetways: how it works

This document explains what the add-on changes and why. For installing and using it, see README.md.
It works like EDDF Jetways and EHAM Double Jetways (same author), adapted to sim-wings' Munich.

## The starting point

sim-wings' Munich has 72 stands with jetways, 28 of them with two or three. The sim (and GSX) can only
move a **sim jetway**: one defined in the airport file. Every stand has exactly one. The extra jetways at
the multi-jetway stands are **static models** (31 of them): they look real but can't move.

The sim also picks the door itself: the aircraft's "main exit".

## What the add-on does

At every multi-jetway stand **every jetway becomes a code-driven copy of sim-wings' own jetway**:

| Jetway | Where it stands | Replaces |
|---|---|---|
| "R" jetway (e.g. 245R, A204R) | exactly on the spot of a sim jetway | sim-wings' moving jetway |
| "S" jetway (e.g. 245S, A113S) | exactly on the spot of a static jetway | sim-wings' static jetway (hidden with an exclusion) |

Each copy is built on your PC from **the sim-wings model that stood there** (v01, v02 or v03 in their
lengths) and uses sim-wings' textures straight from sim-wings' folder. sim-wings' static jetways are
separate, non-moving models, several of them posed (tunnel tilted down a little, cab turned); the add-on
matched each one to its moving model and parks the copy in exactly that pose. The A380 bridge at A113 is
the v01_004 jetway with its rotunda 3.52 m higher; the copy is built that way, column included.

### The airport file

Each sim jetway is a **jetway record** in sim-wings' airport file (`EDDMAirport.bgl`): the stand, the
position and the name of the 3D model. The installer changes only that **model name**, to the copy's.
MSFS keeps a cache of each package's scenery objects (`LocalCache\SceneryIndexes`); the installer deletes
sim-wings' cache file so the sim reads the changed file. So the sim and GSX still see **a normal jetway** at
every stand; what you see is our copy, and our module moves it.

### With an airport patch (zparking EDDM parking mod)

An add-on like **zparking-airport-eddm-parking** brings its own EDDM airport file that replaces sim-wings' one,
with its own jetway records (it also makes many of the static jetways into sim jetways). Its file is the newer
MSFS 2024 kind, and a jetway the sim makes from such a record doesn't follow our animations. So there the
installer gives every record on the spot of one of our jetways an **invisible object** (`mujw_none`), and our
record jetways stand on those spots as **scenery placements** (`eddm_jetways_zparking.bgl`), like the static
ones already do. Its other jetways stay as they are.

### The static jetways

Our scenery file places the copy on the static jetway's spot and hides sim-wings' static model with a
tiny exclusion (library objects only, so our copy stays).

### The module

A small WASM module drives all the jetways. It knows each jetway's geometry (rotunda height, tunnel
lengths, telescope range, cab, wheel leg), measured from its sim-wings model. When a stand's jetways
have to dock, it:

1. reads the aircraft's door positions and heights from the sim,
2. plans the doors: the jetways take the doors **front to back without crossing** (L1, L2, and with a
   third jetway the upper deck U1); an upper-deck jetway may pass over a main-deck one; a jetway never
   docks across one that stays parked. A narrow-body gets one jetway: the one that reaches L1 best.
   A door chosen in the app always wins.
3. computes the turn, tilt, extension, cab angle and wheel-leg length that jetway needs for its door,
4. moves the jetway in steps like a real one: swing, turn the head, extend, lower the canopy,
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
still, or at once when BeyondATC or the sim asks for the jetway, the stand's jetways dock with the same door
plan; they retract when its beacon comes on, when it moves, or when it disappears. For AI models that list
only one door, an L2 is estimated at that type's real door spacing.

### Single stands

The single stands' sim jetways are pointed to copies as well, and the module drives
them like the others (always since 1.2.1; before it was an installer option). The module only drives a single
stand when its copy is really in the sim.

## The GSX profile

GSX keeps a profile per airport in `%APPDATA%\Virtuali\GSX\MSFS\`. If you have one for EDDM (a file starting
with `eddm`), the installer edits it; otherwise it creates `EDDM-Jetways.ini` with only the add-on's stands
(GSX takes everything else from the airport file, as without a profile). Per stand (`gate 245`, `gate a 204`):

| Line | Value | What it does |
|---|---|---|
| `hasjetway` | `1` | GSX treats the stand as a jetway stand |
| `externaljetways` | `1` | GSX boards "through the airport's own jetway system" instead of waiting for the sim jetway (GSX 4.0.22+) |
| `nopassengerstairs` | `1` | No passenger stairs at these stands |

If your profile has `[jetway_rootfloor_heights]` lines for sim-wings' jetway models, each of our jetway
names gets the value of the model it was built from (+3.52 m for the A380 bridge). Everything else stays
exactly as the profile's author made it.

## What changes on your PC

| What | Where | Undo |
|---|---|---|
| New package `eddm-jetways` (module, the jetway copies) | Community folder | removed by Uninstall |
| Package `jetways-efb`: the EFB app "Jetways", shared by all Jetways airports (installed or updated when ours is newer) | Community folder | removed by Uninstall when no other Jetways airport is left |
| New package `zz-eddm-jetways-scenery` (the placements; loads after the airport and its patches) | Community folder | removed by Uninstall |
| Jetway model names | sim-wings' `EDDMAirport.bgl` | backup restored by Uninstall |
| Jetway model names on our spots (invisible object) | the airport file of an EDDM airport patch, e.g. zparking's `EDDM.bgl` | backup restored by Uninstall |
| A few lines per stand + floor heights | your GSX profile `eddm*.ini` | backup restored by Uninstall |
| or: a new GSX profile `EDDM-Jetways.ini` | GSX profile folder | removed by Uninstall |

All backups are kept in `%LOCALAPPDATA%\EDDM-Jetways\backup`. After a sim-wings update, run the installer
again. Uninstall only restores files that still contain the add-on's change, so it never overwrites a
newer update.
