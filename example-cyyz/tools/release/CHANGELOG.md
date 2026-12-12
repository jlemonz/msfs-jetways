# CYYZ Jetways: changelog

## 1.0.2

- **The single stands are always included now; the installer option is gone.** AI traffic gets a
  jetway at every stand; with BeyondATC the add-on docks them for AI instead. To update, just click **Install**.
- **Fix: jetways far too bright at night.** FlyTampa's CYYZ jetway lights are about 20 times brighter than its other
  airports' jetways, so with every stand driven the apron glared. The add-on's jetways now use 1/20 of that night glow,
  the lamp lenses no brighter than that, and the three lamps in each jetway cab shine at 1/100, without lens flare. The daytime look is unchanged.
- **One EFB app for all Jetways airports:** the app is now called "Jetways" (package `jetways-efb`) and is shared
  with the other Jetways add-ons (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY). It shows the airport
  you are parked at; at no stand it lists your Jetways airports. The old "CYYZ Jetways" app is removed; if it was
  one of your EFB favourites, add "Jetways" instead. Your settings are kept.
- The installer installs the shared app, or updates it when its copy is newer; Uninstall leaves it while another
  Jetways airport is still installed.

## 1.0.1

- The single-stand option is now on by default (the installer remembers your last choice; from the
  command line use `--no-singles` to leave it off).
- The installer has full version information and its own icon (fewer false alarms from virus scanners).

## 1.0.0 (first release)

Working jetways for FlyTampa Toronto (1.5.0), both jetways at every two-jetway stand:

- **4 two-jetway stands, 8 jetways:** at the Terminal 1 gates 141, 173A, 175 and 177, FlyTampa's placed second
  jetway becomes a moving copy of FlyTampa's jetway on exactly its spot; the stand's sim jetway becomes a
  code-driven copy too.
- **Single-stand option:** the installer can also take over the other 96 stands (tall and low jetways).
- **Door plan:** front to back without crossing; a narrow-body gets one jetway, a wide-body at a single-jetway stand
  docks L2 (as at real single-bridge gates), a jetway never docks across one
  that stays parked; a door chosen in the app always wins.
- **The wheels turn first** to the direction the jetway is about to move, as on a real jetway.
- **The cab turns to each door's own angle**, and the door height takes the aircraft's pitch into account.
- **AI traffic:** AI aircraft get their jetways too. For AI models that list only one door, the other doors are
  estimated (L2 at the type's real door spacing). An AI front door listed far ahead of the next one is taken
  as bad data only on wide-bodies.
- **Layout mods:** a CYYZ layout mod with its own copy of FlyTampa's jetways (e.g. BeyondATC's taxi mod) is set up
  too, matched by position.
- **GSX:** sets the stands in your CYYZ profile, or creates a small one when you have none.
- The installer builds each jetway from your own FlyTampa model plus our changes, checks the model version,
  and clears MSFS's scenery cache of each package after changing its airport file.
- Docking in steps, canopy fit from the aircraft, wheels steering and rolling, GSX jetway button and
  boarding / deboarding, automatic docking on arrival (on by default), retract on beacon / departure / moving,
  parking at every flight load, saved app switches, debug log off by default.

---

Also by the same author: **EHAM Double Jetways** (FlyTampa Amsterdam), **EDDF Jetways** (Aerosoft Frankfurt),
**EDDM Jetways** (sim-wings Munich), **KBOS Jetways** (FlyTampa Boston), **KSFO Jetways** (Flightbeam San
Francisco), **ENGM Jetways** (Aerosoft Oslo) and **KLAS Jetways** (FlyTampa Las Vegas). Available on flightsim.to.
