# 1. How it works

## The problem

A **sim jetway** is a record in the airport's BGL file. The sim moves it with inverse kinematics (IK) to the
aircraft's main exit. There is one per stand, and you can't choose the door. Where a real stand has two or three
jetways, the scenery usually shows the others as fixed models.

## The idea

Every jetway at the stand becomes a **code-driven copy** of the scenery's own animated jetway:

```
 EFB app "Jetways"  <-- L:XXJW_APP_* -->  WASM module  -- L:XXJW_<id>_* -->  jetway copy (SimObject)
 choose doors, dock                       plans the doors,                   animations follow
                                          calculates the pose                the L:vars
```

1. **The jetway copy.** The same glTF model, with extra animations for the parts the sim normally moves by IK: turn,
   tilt, telescopes, cab, wheel leg, wheels, canopy. Each one follows an L:var from 0 to 100.
2. **The WASM module.** It reads the aircraft's doors, decides which jetway takes which door, calculates the pose, and
   moves the L:vars in steps: swing, turn the cab, extend, lower the canopy.
3. **The original jetways.** The sim jetway record is pointed at an **invisible object**. The sim and GSX still see a
   jetway at the stand, and the copy stands on the same spot. Fixed extra jetways are hidden or replaced.
4. **The EFB app.** One app for all airports. It talks to each module through that module's own L:vars.
5. **GSX.** The module tells GSX which jetway reaches which door, so passengers walk through all of them. See
   [GSX boarding](8-gsx-boarding.md).

## Names

Choose these first. They must be unique, because all add-ons run at the same time.

| What | Pattern | YSSY |
|---|---|---|
| L:var prefix | two letters + `JW_` | `SYJW_` |
| Jetway id | stand + `R` (sim record), `S` / `S2` (fixed jetway), `P` (separately placed jetway) | `61R`, `61S` |
| Jetway L:vars | prefix + id + `_` + name | `L:SYJW_61R_ROT` |
| SimObject title | lower-case prefix + id, padded to an even length | `syjw_61r` |
| Community package | ICAO + `-jetways` | `yssy-jetways` |

Prefixes already in use: `FTJW2_`, `ASJW_`, `MUJW_`, `OSJW_`, `BOJW_`, `SFJW_`, `LVJW_`, `TOJW_`, `SYJW_`.

## The jetway L:vars

All run from 0 to 100.

| Name | Moves | Notes |
|---|---|---|
| `ROT` | the whole jetway around the rotunda | 50 = rest, ±180° |
| `TILT`, `TILT_INV` | the tunnel up and down; `TILT_INV` keeps the cab and leg level | 50 = level, ±15° |
| `EXT2`, `EXT3` | the telescope sections | range measured from the model |
| `CAB` | the cab | 50 = rest, ±180° |
| `LEG` | the wheel leg's length | |
| `WHEEL_STEER`, `WHEEL_ROLL` | the wheels | 50 = rest |
| `HOOD_BEND_L/R`, `HOOD_DEP_L/R`, `HOOD_TOP_H/V` | the canopy | the model's own canopy animations |
| `SNAP` | 1 = jump to the value instead of moving there | used to park a jetway at once |
| `TILT_SPEED`, `LEG_SPEED` | speed of those two | so they finish together with the telescopes |
