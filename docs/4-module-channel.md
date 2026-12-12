# 4. The module channel

The app and your module share L:vars named `L:<prefix>APP_<name>`, for example `L:SYJW_APP_STAND`. All are numbers.
The app reads them every half second while it is open. `starter-module/starter.cpp` is a small working version of this
page.

## Module to app

| Name | Value |
|---|---|
| `ALIVE` | 1 while the module runs. This is how the app knows the airport is installed |
| `STAND` | the stand you are parked at, as a number (below); 0 = not at one of yours |
| `NJW` | jetways at that stand, 0 to 3. Number them front to back |
| `STATE_1` .. `STATE_3` | 0 none, 1 parked, 2 moving, 3 docked |
| `DOOR_NOW_1` .. `DOOR_NOW_3` | the door that jetway is at or moving to, 1 = the front one; 0 = none |
| `NDOORS` | number of passenger doors on the left |
| `DOOR_UPPER` | which of those are upper deck, as bits: door 1 = 1, door 2 = 2, door 3 = 4 ... |
| `AUTO_ON`, `AUTODOCK` | automatic docking, 0 or 1. Write both: some aircraft overwrite `AUTODOCK` |
| `MSG` | 0 nothing, 1 the aircraft has no left passenger doors, 2 door used by another jetway, 3 out of reach |

## App to module

| Name | Value |
|---|---|
| `CMD` | a command (below). Read it every second, then **set it back to 0** |
| `DOOR_SEL_1` .. `DOOR_SEL_3` | the door chosen for that jetway: 0 = automatic, 1 = the front one ... |
| `UPPER` | 1 = send a jetway to the upper deck |
| `AI` | 1 = jetways for AI traffic |
| `LOG` | 1 = write the debug log |

| `CMD` | Meaning |
|---|---|
| 4 / 5 | dock all / undock all |
| 11 / 12 | dock / undock jetway 1 |
| 21 / 22 | dock / undock jetway 2 |
| 31 / 32 | dock / undock jetway 3 |
| 91 / 92 | automatic docking on / off |

## The stand number

`suffix * 100000 + letter * 1000 + number`, with letters as their ASCII code (A = 65):

| Stand | `STAND` |
|---|---|
| 61 | 61 |
| D10 | 68010 |
| 173A | 6500173 |

## Good to know

- **Loading a flight clears all L:vars.** When `ALIVE` reads 0, write it again and restore your settings.
- **The app stores nothing.** Your module owns the settings and saves them in `\work\settings.txt`.
- **Your module runs at every airport**, not only yours. Keep the work small when the aircraft is far away.
- Two airports have one extra each: EDDM a right-hand jetway (`R1`, `STATE_R1`, `CMD` 61 / 62) and KBOS a switch
  (`WIDE2`). EHAM uses an older channel; don't copy that one.
