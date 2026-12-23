# 8. GSX boarding through several jetways

With GSX Pro 4.1 or newer, passengers can walk through **every docked jetway of the stand at the same time**, each to
its own door. This page explains how that works and what your module has to do.

![An A380 at Munich stand 250 with three jetways docked and GSX passengers in the tunnels](gsx-three-jetways.jpg)

> **This is not an official GSX interface description.** It was worked out from what GSX writes in its own log at
> airports that support it. The same messages are used by airports of other developers. A GSX update can change it, so
> always keep the fallback at the end of this page.

## The short version

- The sim knows one jetway per stand. GSX can do more, if **something at the airport answers its questions**.
- Our WASM module answers. It tells GSX which jetways the stand has and which door each one can reach.
- GSX sends each jetway to its door. The module moves it and reports every step.
- Once a jetway is docked, the module gives GSX **a walking line**: from the terminal end, through the tunnel, to the door.
- GSX divides the passengers over the docked doors and lets them walk along those lines.

GSX does the boarding. The module only drives jetways and says where the floor is.

## Step by step

```mermaid
sequenceDiagram
    participant G as GSX
    participant M as Your module
    participant J as Jetway copies
    M->>G: L:INI_JETWAYS_ENABLED = 1 (a jetway module is here)
    G->>M: JetwayVersionNumberRequest
    M->>G: JetwayVersionNumber
    G->>M: AircraftDoorCountRequest
    M->>G: DoorDataResponse (the aircraft's doors)
    G->>M: JetwayDataRequest
    M->>G: JetwayDataResponse (the jetways, and the door each can reach)
    G->>M: JetwaySummonRequest: jetway 0 to door 0
    G->>M: JetwaySummonRequest: jetway 1 to door 1
    G->>M: JetwaySummonRequest: jetway 2 to door 10 (upper deck)
    M->>J: move
    M->>G: JetwayAnimUpdate, for each step of each jetway
    Note over G,M: jetway 0 reaches stage 6 = docked
    G->>M: JetwayDataRequest
    M->>G: JetwayDataResponse, now with jetway 0's walking line
    Note over G: the same for the other jetways, then boarding starts
```

The messages go over the sim's **CommBus** (`fsCommBusRegister` and `fsCommBusCall` in the SDK). They are JSON text,
except the version, which is just `1.0.5`.

## Telling GSX you are there

GSX only asks questions while these L:vars are set:

| L:var | Value |
|---|---|
| `INI_JETWAYS_ENABLED` | 1 while the aircraft is near your airport |
| `INI_JETWAYS_READY_STATE` | 3 when the stand's jetways are known, otherwise 0 |
| `INI_JETWAYS_READY` | 1 or 0, along with it |

- **Check them every second.** Something resets them now and then, so set them again.
- **Set them to 0 once when the aircraft leaves**, or you disturb the next airport's own jetways.

## What the module answers

### The doors: `DoorDataResponse`

One entry per interactive point of the aircraft, copied from the sim's `INTERACTIVE POINT ...` variables, in feet:

```json
{"door_data": [
  {"interactive_point": 0, "type": 2, "open_pct": 0.0,
   "pos_x": -10.3836, "pos_y": 16.269, "pos_z": 60.319, "p": 0.0, "b": 0.0, "h": -90.0}
]}
```

### The jetways: `JetwayDataResponse`

One entry for **each jetway at the user's stand**. This is where several jetways come in. Shortened, for an A380 at a
stand with three jetways, all still parked:

```json
{"jetway_data": [
  {"index": 0, "nearest_door_idx": 0,  "is_default_jetway": false, "anim_stage": 0,
   "connected_door_interactive_point": -1, "nearest_door_dist_ft": 65.370, "path": [], "reachable_door_idxs": [0]},
  {"index": 1, "nearest_door_idx": 1,  "...": "...", "reachable_door_idxs": [1]},
  {"index": 2, "nearest_door_idx": 10, "...": "...", "reachable_door_idxs": [10]}
]}
```

| Field | Meaning |
|---|---|
| `index` | the jetway's number, front to back. GSX uses it in its requests |
| `reachable_door_idxs` | the doors (interactive points) this jetway may go to |
| `connected_door_interactive_point` | the door it is at or moving to, -1 = none |
| `anim_stage` | 0 parked, 1 to 5 moving, 6 docked |
| `path` | the walking line, empty until the jetway is docked |

**Give each jetway its own door.** GSX chooses from `reachable_door_idxs`. If two jetways list everything they could
physically reach, they can be sent to the same door, or cross. So the examples first make their own door plan (front to
back, no crossing, upper deck last) and list only the door from that plan. A jetway planned for the upper deck also
lists a free main-deck door as second choice, for aircraft profiles without an upper-deck exit.

## Moving the jetways

GSX sends one request per jetway:

```json
{"jetway_index": 2, "target_index": 10, "handle_doors": false}
```

| The jetway is | Do this |
|---|---|
| parked | dock it at `target_index` |
| moving | ignore the request |
| docked | **retract it.** The same message means "go back" |

After each step, send `JetwayAnimUpdate`: `{"jetway_index": 2, "anim_stage": 3}`. At stage 6 GSX asks for the jetway
data again and reads the walking line. If a jetway can't reach the door, send `JetwayNotification` with an error.

## The walking line

`path` is a list of points from the terminal to the aircraft. The examples use five:

1. the rotunda (the round end at the terminal),
2. the start of the tunnel,
3. the middle of the tunnel,
4. the end of the tunnel, at the cab,
5. the door itself: exactly the position of the interactive point.

**The points are in the aircraft's own frame, in feet:** `x` to the right, `y` up, `z` forward. That is the same frame
as the door positions. A jetway on the left has negative `x`.

A real one, from the front jetway of an A380 (the first is the rotunda, the last is door L1):

| | x | y | z |
|---|---|---|---|
| rotunda | -71.85 | 15.69 | 120.91 |
| tunnel, start | -70.34 | 15.70 | 119.18 |
| tunnel, middle | -46.20 | 15.94 | 91.54 |
| tunnel, end | -21.19 | 16.19 | 62.91 |
| door | -10.38 | 16.27 | 60.32 |

Turning a point on the ground into this frame, with `E` and `N` the metres east and north of the aircraft, and `hdg` its
true heading:

```
x = (E * cos(hdg) - N * sin(hdg)) / 0.3048
z = (E * sin(hdg) + N * cos(hdg)) / 0.3048
y = (floor height above the ground - the aircraft's height above the ground) / 0.3048
```

The examples also correct `y` for the aircraft's pitch. See `busPath()` in either module.

### Keeping their feet on the floor

- **Measure the floor in the model.** The tilt pivot isn't always at floor height: at some Frankfurt jetways it is
  15 cm above it (`floorBelowPivot()`).
- **GSX moves the whole line** so that its end meets the exit height in the aircraft's GSX profile. So passengers can
  walk too high or too low with one aircraft, and exactly right with another.
- **The EDDM module corrects itself.** It looks up GSX's passengers (SimObjects whose title starts with
  `FSDT_Passenger`), compares their height with the tunnel floor, and shifts the line (`busPaxHeight()`). In our tests
  GSX used the line it had when boarding started, so a correction may only show from the next boarding.

## Where the passengers come from

They appear at a point from the **airport's** GSX profile and then walk to the start of the line. Per stand, in
`%APPDATA%\Virtuali\GSX\MSFS\<icao>....ini`:

```ini
[gate a 113]
hasjetway = 1
externaljetways = 1
nopassengerstairs = 1
passengerentergatepos = (<latitude>, <longitude>, <height>)
passengerwaypoints = [(<latitude>, <longitude>, <height>)]
```

| Line | Why |
|---|---|
| `hasjetway`, `nopassengerstairs` | a jetway stand, so no stairs or buses |
| `externaljetways` | for GSX versions that don't talk to the module: board as if the jetway is there. When the module answers, GSX ignores it |
| `passengerentergatepos` | where they appear |
| `passengerwaypoints` | points they pass on their way to the jetways |

**With several jetways, the start must suit all of them.** Our first version put it just behind the first jetway.
Passengers for the second jetway then walked through the air to reach it. What works: start about 10 m behind the
jetways, inside the terminal, with one waypoint 3 m behind them and in the middle. From there they split up. See
`Get-WalkStarts` in `example-eddm/tools/release/script/install.ps1`. If the profile already has its own route, leave it
alone.

## The third jetway stays empty?

The jetway docks at the A380's upper deck, but nobody uses it. GSX only sends passengers to doors that the
**aircraft's** GSX profile lists as an exit, and many A380 profiles have no upper-deck exit.

Add it once and it works at every airport. This is for the iniBuilds A380, in
`%APPDATA%\Virtuali\Airplanes\inibuilds-a380\800\gsx.cfg` (make a copy first):

```ini
[exit3]
pos = -3.45 3.83 7.91 0.00
code = 11
name = UL1
ceiling = 1.8
width = 1.0
embeddedStair = 0
pigsEnabled = 0
```

`pos` is the door's place in metres (left, forward, height). `code` is the interactive point + 1. Use a free slot with a
low number: `[exit3]` worked, `[exit5]` was ignored. Other aircraft need their own values.

## Always keep a fallback

GSX may be missing, older, or not answer. The examples do this:

- **GSX talks to the module:** wait for its requests. If boarding has started and no jetway was sent within
  **20 seconds**, the module docks them itself.
- **GSX doesn't talk to the module:** dock when `L:FSDT_GSX_BOARDING_STATE` or `L:FSDT_GSX_DEBOARDING_STATE` becomes 4
  (requested) or 5 (busy). Passengers are then counted, but you don't see them walk.
- **GSX just sent the jetways itself:** ignore the sim's own jetway request for 15 seconds, or they go straight back.

## Check that it works

**Without the sim.** `tools/wasm/test/gsx_sim.mjs` in both examples runs the module in Node with a pretend GSX and a
pretend aircraft. It checks that every line starts at a rotunda and ends at the door. Build the jetways and the module
first, then:

```
cd example-eddf
UPPER=1 AT=50.0475820,8.5638701,339.6 node tools/wasm/test/gsx_sim.mjs tools/wasm/asjw.wasm A54 A380U gsx
```

(In Git Bash.) This puts an A380 at Frankfurt A54. All three jetways dock, and you get three walking lines: to L1, L2 and
the upper deck.

**In the sim.** Look in GSX's log, `%APPDATA%\Virtuali\Couatl.log`, for `[extjetways]`:

| Line | Means |
|---|---|
| `module build 1.0.5 (supported)` | GSX found a module |
| `3 jetway(s): #0 stage 0 ... reaches [0], #1 ... reaches [1], #2 ... reaches [10]` | it knows the three jetways and their doors |
| `jetway #1 -> stage 6` | docked |
| `jetway #0 path, 5 point(s)` | it has the walking line |
| `Boarding: opening docked jetway door(s): 1L, 2L, UL1` | it boards through all three |
| `external jetways: 2 bridge walker source(s)` | passengers walk through two jetways |

| Seen | Look at |
|---|---|
| No `[extjetways]` lines | the L:vars, and whether the module runs |
| `0 jetway(s)` only | the module doesn't know the stand. With several add-ons installed you also see this line from the modules of the *other* airports: that is normal |
| Docked, but nobody walks | `path` is empty, or `anim_stage` never reached 6 |
| They walk beside the jetway | the frame: feet, `x` right, `z` forward, true heading |
| Only two of three doors are used | the aircraft's `gsx.cfg` |

## In the code

| Part | EDDM `mujw.cpp` / EDDF `asjw.cpp` |
|---|---|
| L:vars, once per second | `busTick()` |
| Answer about doors, jetways | `busDoors()`, `busJetways()` |
| Walking line | `busPath()` |
| Dock or retract on request | `onBusSummon()` |
| Report steps | `busStages()` |
| Height correction | `busPaxHeight()` (EDDM only) |

GSX Pro is a product of FSDreamTeam. This project isn't affiliated with FSDreamTeam or iniBuilds.
