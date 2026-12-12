# YSSY Jetways: changelog

## 1.0.1

- **The single stands are always included now; the installer option is gone.** AI traffic gets a
  jetway at every stand; with BeyondATC the add-on docks them for AI instead. To update, just click **Install**.
- **One EFB app for all Jetways airports:** the app is now called "Jetways" (package `jetways-efb`) and is shared
  with the other Jetways add-ons (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY). It shows the airport
  you are parked at; at no stand it lists your Jetways airports. The old "YSSY Jetways" app is removed; if it was
  one of your EFB favourites, add "Jetways" instead. Your settings are kept.
- The installer installs the shared app, or updates it when its copy is newer; Uninstall leaves it while another
  Jetways airport is still installed.

## 1.0.0 (first release)

Working jetways for FlyTampa Sydney (2.6.0), every jetway at every multi-jetway stand:

- **8 multi-jetway stands, 21 jetways:** at the international gates 8, 9, 10, 24 and 61 (three jetways each),
  57 and 59 and the domestic gate D10 (two each), FlyTampa's 13 static jetways become moving copies of FlyTampa's
  jetway on their own spots, at the static's own height, tilt and length (FlyTampa's static versions are hidden); the
  stand's sim jetway becomes a code-driven copy too.
- **Single stands (on by default):** the installer also takes over the other 47 stands (every FlyTampa jetway model:
  international, domestic, low and short).
- **Door plan:** front to back without crossing (A380 / 747 upper deck included); a narrow-body gets one jetway, a
  wide-body at a single-jetway stand docks L2 (as at real single-bridge gates), a jetway never docks across one
  that stays parked; a door chosen in the app always wins.
- **The wheels turn first** to the direction the jetway is about to move, as on a real jetway.
- **The cab turns to each door's own angle**, and the door height takes the aircraft's pitch into account.
- **Canopy:** fitted with the aircraft's own values; FlyTampa's white canopy frame bends along with the rubber
  (no kink or gap), including the PMDG 777's front door.
- **AI traffic:** AI aircraft get their jetways too. For AI models that list only one door, the other doors are
  estimated (L2 at the type's real door spacing).
- **Layout mods:** a YSSY layout mod with its own copy of FlyTampa's jetways (e.g. a BeyondATC taxi mod) is set
  up too, matched by position.
- **GSX:** sets the stands in your YSSY profile, or creates a small one when you have none.
- The installer builds each jetway from your own FlyTampa model plus our changes, checks the model version,
  and clears MSFS's scenery cache of each package after changing its files.
- Docking in steps, wheels steering and rolling, GSX jetway button and boarding / deboarding, automatic docking
  on arrival (on by default), retract on beacon / departure / moving, parking at every flight load, saved app
  switches, debug log off by default.

---

Also by the same author: **EHAM Double Jetways** (FlyTampa Amsterdam), **EDDF Jetways** (Aerosoft Frankfurt),
**EDDM Jetways** (sim-wings Munich), **KBOS Jetways** (FlyTampa Boston), **KSFO Jetways** (Flightbeam San
Francisco), **ENGM Jetways** (Aerosoft Oslo), **KLAS Jetways** (FlyTampa Las Vegas) and **CYYZ Jetways** (FlyTampa
Toronto). Available on flightsim.to.
