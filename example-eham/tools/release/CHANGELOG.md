# EHAM Double Jetways: changelog

## 1.3.2

- **The single stands are always included now; the installer option is gone.** AI traffic gets a
  jetway at every stand; with BeyondATC the add-on docks them for AI instead. To update, just click **Install**.
- **One EFB app for all Jetways airports:** the app is now called "Jetways" (package `jetways-efb`) and is shared
  with the other Jetways add-ons (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY). It shows the airport
  you are parked at; at no stand it lists your Jetways airports. The old "EHAM Jetways" app is removed; if it was
  one of your EFB favourites, add "Jetways" instead. Your settings are kept.
- The installer installs the shared app, or updates it when its copy is newer; Uninstall leaves it while another
  Jetways airport is still installed.

## 1.3.1

Fixed
- **Canopy kink:** on FlyTampa's jetway the white side frame of the canopy did not bend together with the rubber
  next to it (around the second joint it still followed the first), so a bent canopy showed a kink and a gap of up
  to about 10 cm between the white frame and the rubber. The installer now builds the moving jetways with the frame
  bending exactly like the rubber.
- **PMDG 777 front door:** the 777 gives its front door no bend on the right side of the canopy, so that side
  stayed up off the fuselage. At a 777's front door the right side now bends at least 50%.

## 1.3

Changed
- **The wheels turn first:** before a jetway swings, extends or retracts, its wheels now turn to the direction it
  is about to drive, and only then does it move, like a real jetway.
- **A door slightly too close:** a door up to 1 m closer than the jetway's shortest length is now met at an
  angle (the cab turns up to 15 degrees off square to the fuselage), as a real jetway does, instead of the
  jetway skipping it.
- **Door height with the aircraft's pitch:** the door heights now take the aircraft's nose-up or nose-down
  attitude into account (a front door far ahead of the aircraft's centre sat a little lower than the jetway
  expected on a nose-down aircraft).
- **AI A330 and A340 with only one door listed:** that door is really L2. Until now only the rear jetway
  docked it; now L1 is estimated in front of it (8 m on the A330-200 and A340-200, 12 m on the others) and
  both jetways dock.
- **AI A380 (FSLTL):** the model lists only its second main-deck door (M2). The front door (M1) is now
  estimated 11.5 m ahead of it instead of 13 m, so the front jetway no longer docks 1-2 m too far forward.

Fixed
- **Wheels lifted off the ground while the jetway extended or retracted:** the wheel leg moved much faster
  than the tunnel tilted, so it reached its end long before the tunnel and the wheels hung in the air. The
  tilt now takes as long as the telescopes, and the wheel leg follows the tunnel second by second, so the
  wheels stay on the ground.
- **Canopy fit:** the jetway model copied one overall canopy value onto all six canopy parts many times a
  second, overwriting the per-side fit the add-on sends. In practice every part sat at its full motion, so
  the sides didn't follow the fuselage (e.g. the left side hardly met it). Each part (left and right bend,
  left and right side, top) now gets its own value from the aircraft's fit for that door.
- **Asobo 747-8i:** it lists a main exit 50 m in front of its nose, and its doors about 1 m above the sill.
  That door is now ignored and the doors are taken 1 m lower, so the jetways dock the real L1 and L2 at the
  right height.
- **AI 747-8 (FSLTL):** its L1 is listed about 25 m too far forward, in front of the nose. A wide-body whose
  front door is that far ahead of its next door now gets L1 at the type's real door spacing.

## 1.2

New
- **Installer option: take over the 46 single-jetway stands** (B and C piers, the rest of D, E4, G2).
  The sim doesn't dock jetways for AI traffic (BeyondATC does); with the option the add-on drives these
  too, so AI aircraft get a jetway at every EHAM stand, also without BeyondATC. Same movement, door choice
  and canopy fit as at the double stands, for AI traffic and for your own aircraft (GSX's jetway button
  or the app; front door). GSX then boards there without showing walking passengers (the jetways have no
  windows anyway). Off by default; with BeyondATC you can leave it off. Switch it on or off by running
  the installer again.
- **Jetways for AI traffic is now on by default.**

Changed
- The add-on finds your stand from the sim's own parking spots (more exact where stands are close
  together).
- The EFB app shows a single jetway at a single stand.
- When only one jetway is needed (narrow-body, or an AI wide-body model without L1), the add-on now
  picks the jetway that reaches the door most directly, instead of always the one nearest the nose
  (at some stands, such as D49 and D57, that one ran along the other jetway).
- AI wide-bodies whose model lists no second door near L1 (seen: some A380, 787-10 and A340-600 AI
  models) get an estimated L2 at the real spacing for that type: 787-8 9.0 m, 787-9 12.1 m, 787-10
  15.1 m behind L1 (Boeing's airport planning data), 777 10.3 m, A330-300 12.0 m, A350 12.1 m (AI models
  that do list L2); 12.1 m for other types. Where that door is in reach, both jetways dock.
- AI A380 (FSLTL): its model places its only door point on M2, so the front jetway docked M2 and the
  rear one M3. The missing M1 is now added in front of it; the A380 gets M1 and M2.
- A door just beyond a jetway's full reach (up to 0.5 m) is now docked at full extension instead of
  being skipped (e.g. a 787-10's L2 at F6 was 3 cm too far).
- AI wide-bodies: when one of the two doors is out of reach (e.g. an A350 parked far back at E19), the
  door that can be reached goes to the jetway that reaches it best, instead of always the front jetway.
- Every install sets the airport files and GSX profile up again from the backed-up originals.

Fixed
- Canopy shape: the canopy's sides swung out twice as far as the aircraft asked for (the add-on
  assumed a 15 degree range; FlyTampa's canopy has 30). This made one lower corner hang down.
- Canopy shape on AI traffic: the canopy now uses the fit the AI aircraft itself gives for that door
  (most AI models do), instead of one fixed shape measured on the A380. Aircraft without their own
  fit get a light fit (every canopy part at 20%).
- Canopy at the second door (L2 and further back): many aircraft give their nose door's curved fit for
  every door, so the rear jetway's canopy bent as if it stood at the nose. Doors behind the front door
  now get a straight canopy.

## 1.1.1

Fixed
- The **Dock automatically** switch in the EHAM Jetways app could not be switched on: the setting was
  reset by something outside the add-on within a fraction of a second. It now uses its own setting
  name and stays where you put it.

New
- **The app remembers its switches** (Dock automatically, Upper deck, Jetways for AI traffic) after a
  sim restart. Door choices and the debug log still start fresh each flight.
- Debug log: when switched on, the log starts with your stand, the switch settings and GSX's state.

Tip
- Only want the jetways to move when you press GSX's jetway button? Switch Dock automatically off.
  Then GSX boarding/deboarding, arrival and the beacon no longer move them; retract them with the GSX
  button before pushback.

## 1.1

New
- **Jetways for AI traffic (option).** A new switch in the EHAM Jetways EFB app. The sim and BeyondATC
  can't move the jetways at the 34 double stands, so the add-on now docks them for AI aircraft itself:
  - the front jetway docks to L1, and on a wide-body the second jetway also docks to L2. A narrow-body
    gets one jetway,
  - some AI wide-body models (for example A330s) don't include their front door. Their only usable
    door is then L2, and the rear jetway takes it,
  - it docks about 20-30 seconds after an AI aircraft stops at a double stand, or right away when
    BeyondATC requests the jetway,
  - the jetways retract when the AI's beacon comes on, when it moves, or when it disappears,
  - an AI aircraft only gets the jetways of the stand it is really parked on (the sim's own parking
    spots are used, so an aircraft on the stand next door is left alone),
  - it works with any AI traffic (MSFS, BeyondATC, FSLTL, AIG, ...), as long as the AI model reports
    its door positions,
  - it's off by default. With the option off, nothing is scanned.
- With Debug log on, the log also lists the door points each AI aircraft reports.

Notes
- At the other stands nothing changes: BeyondATC and the sim dock those jetways as before.
- Tip: if BeyondATC keeps running while you restart MSFS, it may stop docking jetways at every
  airport. Restart BeyondATC after MSFS has started.

## 1.0.6

Fixed
- The installer stopped with "The specified path, file name, or both are too long" when another
  add-on in the Community folder has very long file paths. Folders it can't read are now skipped, and
  long paths are supported.

## 1.0.5

Fixed
- Narrow-bodies (737, A320, ...) at a double stand: the second jetway no longer tries to dock to a door
  far behind the wing. Only the front jetway docks, like at the real airport. Pick a door for jetway 2
  in the app if you want both.

## 1.0.4

Changed
- The installer is now a Windows program (EHAM-Double-Jetways-Setup.exe). Python is no longer needed.

## 1.0.3

Fixed
- Automatic docking (arrival, GSX boarding/deboarding) stopped working after a flight was loaded.
- GSX's jetway button is now picked up reliably.
