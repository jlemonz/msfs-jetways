# EDDF Jetways: how it works

This document explains what the add-on changes and why. For installing and using it, see README.md.
It works like EHAM Double Jetways (same author), adapted to Aerosoft's Frankfurt.

## The starting point

Aerosoft's Frankfurt has 88 stands with jetways, 60 of them with two or three. The sim (and GSX) can only
move a **sim jetway**: one defined in the airport file. Of the extra jetways at the multi-jetway stands:

- most are **static models** (43 of them): they look real but can't move,
- at 19 **Terminal 3** stands (H1, H3–H6, J1–J13, J17) the second jetway is placed as a scenery object
  (an animated model, but no jetway record points to it, so nothing ever moves it),
- at the **MARS stands** (D4, E2, E5, A54, A58, C16) each jetway belongs to its own sub-spot (D4, D4A, D4B).
  The sim docks only the jetway of the spot you park on, never all of the stand's jetways.

The sim also picks the door itself: the aircraft's "main exit".

## What the add-on does

At every multi-jetway stand **every jetway becomes a code-driven copy of Aerosoft's own jetway**:

| Jetway | Where it stands | Replaces |
|---|---|---|
| "R" jetway (e.g. B45R, D4AR) | exactly on the spot of a sim jetway | Aerosoft's moving jetway |
| "S" jetway (e.g. B45S) | exactly on the spot of a static jetway | Aerosoft's static jetway (hidden with an exclusion) |
| "S" jetway at Terminal 3 (e.g. J6S) | Aerosoft's own scenery placement | the placement's model name is changed to the copy's |

Each copy is built on your PC from **the same Aerosoft model that stood there** (001_v01–v04, 002, 003, 004
or the Terminal 3 models), and uses Aerosoft's textures straight from Aerosoft's folder. Aerosoft's
upper-deck jetway ("Tall", at B46, C14, C15, C16) is its 001_v02 model raised 3 m; the copy is built that
way; the short 002 jetways at A50–A66 are its 002_v02 with a shorter tunnel. The high upper-deck walkways
at A54, A58, A62 and A66 are one solid static model in Aerosoft's scenery; since 2.0.14 the third jetway there is
Aerosoft's 002_v02 jetway raised 4.29 m (longer posts on the wheel leg, without the air-con pipe and hoses),
standing on the column of Aerosoft's walkway, so it moves exactly like the jetways next to it. Terminal 3's one-section
jetways get 1.5 times their telescope range, so the front jetway reaches L1 and the second L2. Parked,
every copy is in exactly the pose of the jetway it replaces.

### The airport file

Each sim jetway is a **jetway record** in Aerosoft's airport file (`EDDF_Placements.bgl`): the stand,
its sub-spot, the position and the name of the 3D model. The installer changes only that **model name**,
to the copy's (and, at Terminal 3, the model name of the 19 second-jetway placements; the new names have
exactly the same length, so nothing else in the file moves). MSFS keeps a cache of each package's scenery
objects (`LocalCache\SceneryIndexes`); the installer deletes Aerosoft's cache file so the sim reads the
changed file (as Aerosoft's own refresh script does). So the sim and GSX still see **a normal jetway** at every stand; what you see is our copy,
and our module moves it.

### The static jetways

Our scenery file places the copy on the static jetway's spot and hides Aerosoft's static model with a
tiny exclusion (library objects only, so our copy stays). Aerosoft places the static's support pillar on
exactly the same point, so the exclusion would hide it too; the add-on places the pillar again, 12 cm
away (you can't see the difference).

### The module

A small WASM module drives all the jetways. It knows each jetway's geometry (rotunda height, tunnel
lengths, telescope range, cab, wheel leg), measured from its Aerosoft model. When a stand's jetways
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
aircraft belongs to a stand when its nearest parking spot is that stand's (sub-spots included). After
about 20 seconds standing still, or at once when BeyondATC or the sim asks for the jetway, the stand's
jetways dock with the same door plan; they retract when its beacon comes on, when it moves, or when it
disappears. For AI models that list only one door, an L2 is estimated at that type's real door spacing.

### Single stands

The 28 single stands' sim jetways (incl. Terminal 3) are pointed to copies as well, and the module drives them
like the others (always since 1.0.6; before it was an installer option). The module only drives a single
stand when its copy is really in the sim.

## The GSX profile

GSX keeps a profile per airport in `%APPDATA%\Virtuali\GSX\MSFS\`; Aerosoft's is `EDDF-Aerosoft.ini`.
The installer doesn't make a new profile; it edits the one you use. Per stand, in the stand's section
**and its sub-gates** (`gate d 4`, `gate d 4a`, `gate d 4b`, `gate c 15_mars_c15s`, ...):

| Line | Value | What it does |
|---|---|---|
| `hasjetway` | `1` | GSX treats the stand as a jetway stand |
| `externaljetways` | `1` | GSX boards "through the airport's own jetway system" instead of waiting for the sim jetway (GSX 4.0.22+) |
| `nopassengerstairs` | `1` | No passenger stairs at these stands |

In `[jetway_rootfloor_heights]` (one line per jetway model, used by GSX for its passenger routes) each of
our jetway names gets the value of the Aerosoft model it was built from (+3 m for the upper-deck ones;
9.55 m for the A54–A66 walkways, which are not in Aerosoft's profile).

## GSX passengers (GSX 4.1 and newer)

GSX can show its passengers walking through jetways that answer it on the sim's message bus (CommBus), as
iniBuilds' and Gaya's airports do. The module does the same: it switches on the L:var by which GSX looks
for such jetways while you are near EDDF (and off again when you leave), answers which jetway can reach
which door (the doors it would choose itself; on an upper-deck door also a free main-deck door, for GSX
profiles without an upper-deck exit), docks the jetway GSX sends to the door GSX asks for, reports each step
of the movement, and gives GSX the walking line of every docked jetway: from the round end along the tunnel
to the cab and out to the door. GSX shifts that line to the exit height of the aircraft's own GSX profile.
If GSX does not send the jetways within 20 seconds of boarding, the module docks them itself.
Everything else stays exactly as the profile's author made it.

## How the installer makes the jetways

The download holds no Aerosoft files. For every model file of a jetway it holds a **patch**: our edits of
Aerosoft's glTF (the added animations and nodes, the changed values) and our own bytes of its .bin; everything
else is copied from Aerosoft's own .bin on your PC. The column under the raised jetways is made the same way from
Aerosoft's walkway in its model library (`EDDF_modelLibrary.BGL`, only read). The installer checks every Aerosoft
file it uses by its SHA-256 first: with another Aerosoft version it stops before changing anything. The result
is exactly the jetways the build tools make (checked when the release is made).

## What changes on your PC

| What | Where | Undo |
|---|---|---|
| New package `eddf-jetways` (module, scenery placements, the jetway copies) | Community folder | removed by Uninstall |
| Package `jetways-efb`: the EFB app "Jetways", shared by all Jetways airports (installed or updated when ours is newer) | Community folder | removed by Uninstall when no other Jetways airport is left |
| Jetway model names | Aerosoft's `EDDF_Placements.bgl` (and other EDDF add-ons carrying Aerosoft's jetways) | backup restored by Uninstall |
| A few lines per stand + floor heights | GSX profile `eddf*.ini` | backup restored by Uninstall |

All backups are kept in `%LOCALAPPDATA%\EDDF-Jetways\backup`. After an Aerosoft update, run the installer
again. Uninstall only restores files that still contain the add-on's change, so it never overwrites a
newer update.
