# EDDF Jetways: changelog

## 2.1.0

- **Installer: a readable script instead of a program** (as EDDM, ENGM and YSSY). `Install.bat` / `Uninstall.bat`
  start `setup\install.ps1`; `EDDF-Jetways-Setup.exe` is gone (antivirus programs take such home-made programs for
  malware). The download holds our changes to Aerosoft's jetway models as patches; the script checks each Aerosoft
  model first (SHA-256) and makes exactly the same jetways as before. New: option 2 prepares everything in a folder
  on the Desktop to copy into Community yourself.

## 2.0.18

- **AI 787-10 (from EHAM):** simplified AI 787-10 models list only L1 and a door near the tail. Their L1 was taken
  for bad data and moved; now it stays and an estimated L2 is added, so they get their jetways.

## 2.0.17

- **GSX walking passengers at the 002 jetways (A50-A66):** they start on the rotunda's floor now, not about 35 cm
  below it.

## 2.0.16

- **A54-A66 third jetway:** the air-con pipe along the tunnel's side and the brackets holding it are left out too.
- **A54-A66 third jetway:** the white entry box between the rotunda and the pier is left out; only the column stays.

## 2.0.15

- **A54-A66 third jetway, wheel leg:** its two posts are 4.29 m longer (as much as the jetway is raised), so they
  reach from the wheels up to the tunnel again.
- **A54-A66 third jetway:** the air-con hoses under the tunnel's end are left out.

## 2.0.14

- **A54-A66 third jetway rebuilt:** instead of Aerosoft's solid Tall walkway cut into parts, it is now the same jetway
  as the stand's first one (002_v02, with its own cab, canopy, skirt, rotunda and wheel leg), raised to the walkway's
  floor (9.55 m), standing on the walkway's own column and entry box. Only the round rotunda turns, as on the others.

## 2.0.13

- **A54-A66 walkway, round roof at the cab:** the roof of the round end and the grey box at its side were cut for the
  walkway's own cab and stood still. They now turn with the cab, standing to it as they stood to the old cab.

## 2.0.12

- **A54-A66 walkway, canopy skirt floating:** the sim places the cab's skirt, rim and cables from the cab pivot's own
  distance to the node above it, as stored in Aerosoft's model (15.3 m). The walkway now keeps that distance, with an
  extra node taking up the rest, so the skirt sits on the cab and moves with it.
- **A54-A66 walkway, cables on the round roof:** the walkway's own two cables (to its old cab) are left out; Aerosoft's
  cab brings its own, which turn with the canopy.
- **A54-A66 walkway, entry box:** turned further to the right, 55 degrees in all (2.0.7-2.0.11: 40).

## 2.0.11

- **A54-A66 walkway, brackets above the wheel leg:** the two brackets on the tunnel roof above the leg's poles were
  lowered by moving their upper corners down a metre, which turned part of them inside out (see-through). They are
  now squashed flat onto the roof, keeping their shape in order.
- **A54-A66 walkway, height:** the tunnel sits 10 cm lower, so it meets the rotunda and the cab without a step.

## 2.0.10

- **A54-A66 walkway missing (2.0.8, 2.0.9):** the cab taken from Aerosoft's other jetways brought a material with
  the same name as one the walkway already has, and the sim refuses a model with two materials of one name (its log:
  "duplicate material name 'EDDF_Jetway_001'"). The cab now uses the walkway's material of that name. Its data is
  also stored in the same order and with the same names as in Aerosoft's jetways.

## 2.0.8

- **A54-A66 walkway, cab and canopy:** the walkway now has Aerosoft's own cab from their other jetways, with its
  working canopy: the bellows bend and reach out to the fuselage and the top hood comes down, exactly as on the
  other two jetways at the stand (and as at B46's upper-deck jetways). The walkway's own solid cab (which 2.0.3-2.0.7
  cut up and moved) is left out; its round end on the tunnel stays. Parked, the cab sits turned like Aerosoft's
  other jetways.
- **A54-A66 walkway, wheel leg:** the caps on the two columns beside the tunnel sat about a metre above the roof;
  they are lowered onto it.
- **Upper-deck doors:** the extra cab turn of 2.0.5-2.0.7 is gone again (it was for the walkway's own cab, and it
  also turned B46's cabs): the canopy now fits the fuselage itself.
- **Terminal 3 jetways (H and J gates, e.g. J7): wheels.** They tumbled around the wrong axis instead of rolling:
  Aerosoft's Terminal 3 models have their wheel bone turned 90 degrees, and the roll ran about the bone's own axis.
  The wheels now roll about their axle on every model.

## 2.0.7

- **A54-A66 walkway, skirt:** the canopy's bellows (the skirt) now tilt their top forward onto the fuselage when
  docked; the roof slab above stays as it is (2.0.5/2.0.6 tilted the slab).
- **Upper-deck doors:** the cab turns 12 degrees further to the right (2.0.5/2.0.6: 5), to line up with the fuselage.
- **A54-A66 walkway, entry box:** turned 40 degrees to the right on the spot (2.0.6: 25).
- **README:** how to add the upper-deck exit to the aircraft's GSX profile, so passengers also walk through
  the upper-deck walkway.

## 2.0.6

- **A54-A66 walkway, entry box:** now turned 25 degrees to the right on the spot where it meets the round tower.
  2.0.1-2.0.5 turned it around the tower's centre, which only moved it round the tower and looked the same.
- **A54-A66 walkway, cap:** tilts down 25 degrees when docked (2.0.5: 12).

## 2.0.5

- **A54-A66 walkway, round end:** the box from the round tower to the pier is turned 30 degrees (only the box; the
  tunnel's opening keeps turning with the tunnel).
- **A54-A66 walkway, cap:** the whole roof slab over the canopy (with its two lights) now tilts down onto the
  fuselage; 2.0.4 tilted only the folding top behind it.
- **A54-A66 walkway, no more see-through tunnel:** the tubes slide out at most so far that their back ends, which
  Aerosoft left without glass, stay inside the tube before (an A380's upper deck needs about half of that).
- **Upper-deck doors:** the cab turns 5 degrees further to the right, to sit square on the A380's upper deck.

## 2.0.4

- **A54-A66 walkway, tunnel:** Aerosoft modelled three tubes inside each other; each tube now slides out of the one
  before as a whole. Before, the tunnel was cut by length with copied pieces, so it looked like 3-4 parts with
  doubled, floating roof parts.
- **A54-A66 walkway, cab:** only the front (door frame and canopy) turns; the round roof stays with the tunnel.
- **A54-A66 walkway, canopy roof:** the roof over the door, with its two lights, now tilts down and slides forward
  onto the fuselage when docked.

## 2.0.3

- **A54-A66 walkway, wheel leg:** the two poles hang straight from the tunnel and the cross beam stays on the ground;
  only the wheel unit under it steers (before, the whole leg with both poles turned).
- **A54-A66 walkway, cab:** the whole cab turns towards the door now, not only the canopy at its front.
- **A54-A66 walkway, round end:** its top turns with the tunnel, so the opening always faces the tunnel; the box to the
  pier stays where Aerosoft put it (2.0.1 and 2.0.2 turned it, the wrong way).

## 2.0.2

- **A54-A66 walkway no longer flickers or looks doubled:** its tunnel sections now slide inside each other like a
  real jetway's (each one a little smaller than the one before); before, the overlapping parts were the same size.
- **A54-A66 walkway: the box from the round end to the pier now points straight at the building**
  (turned 53 degrees clockwise in total; 15 was not enough).

## 2.0.1

- **A54-A66 walkway reaches the A380's upper deck:** it came 2.8 m short at A54 (user test). Its tunnel now
  extends 4 m further (22.5 m instead of 18.5 m of telescope).
- **A54-A66 walkway: the box from the round end to the pier is turned 15 degrees clockwise** (seen from
  above), to meet the building better.

## 2.0.0

- **The high upper-deck walkways at A54, A58, A62 and A66 move now.** Aerosoft's walkway is one solid
  static model; the installer now cuts it (on your PC, from your Aerosoft files) into the parts of a real
  jetway: rotunda, three tunnel sections, the leg with its wheels, and the cab. It swings, extends, turns
  its cab and keeps its wheels on the ground like the others, so these stands dock all three doors of an
  A380 (M1, M2 and the upper deck).
- **GSX passengers walk through the jetways (GSX 4.1 and newer).** The add-on now talks to GSX the way
  iniBuilds' and Gaya's airports do: GSX learns which jetway reaches which door, sends the jetways itself,
  and gets the walking line through each docked jetway. With older GSX, boarding works as before.
- When GSX talks to the add-on, the automatic mode waits 20 seconds for GSX to send the jetways at
  boarding, and docks them itself only if GSX does not.
- Cockpit windows that some aircraft list as doors (TFDi MD-11) are no longer used as a door.
- GSX profile: the A54–A66 walkways get their floor height (9.55 m).

## 1.0.6

- **The single stands are always included now; the installer option is gone.** AI traffic gets a
  jetway at every stand; with BeyondATC the add-on docks them for AI instead. To update, just click **Install**.
- **One EFB app for all Jetways airports:** the app is now called "Jetways" (package `jetways-efb`) and is shared
  with the other Jetways add-ons (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY). It shows the airport
  you are parked at; at no stand it lists your Jetways airports. The old "EDDF Jetways" app is removed; if it was
  one of your EFB favourites, add "Jetways" instead. Your settings are kept.
- The installer installs the shared app, or updates it when its copy is newer; Uninstall leaves it while another
  Jetways airport is still installed.

## 1.0.5

- **AI A321neo and E190 (FSLTL) docked at the middle of the fuselage:** they list only their front and rear
  door (31 m and 23 m apart), and that was taken for bad door data, so L1 was moved to mid-cabin. That check
  is now for wide-bodies only (where it still fixes the FSLTL 747-8).
- **Door height with the aircraft's pitch:** the door heights now take the aircraft's nose-up or nose-down
  attitude into account. A front door far ahead of the aircraft's centre sat a little lower than the jetway
  thought on a nose-down aircraft (the front jetway docked slightly too high).
- **Wheels turn first:** before the jetway swings, extends or retracts, its wheels now turn to the direction
  it is about to drive, and only then does it move, like a real jetway.
- **Docks 20 cm closer to the fuselage:** the cab stopped with a visible gap at the door (A350 at A50).

## 1.0.4

- **AI A340:** like the A330 AI models, it lists only one door on the left, which is L2; the jetways docked
  it as L1 and an estimated door behind it. It now gets L1 estimated in front of that door (8 m on the
  A340-200, 12 m on the others), as the A330 does.
- **AI A330-200:** its estimated L1 is now 8 m in front of the listed door instead of 10 m (the front jetway
  stood about 2 m too far forward).

## 1.0.3

- **A door slightly too close for the jetway** (A69 with a 747-8i: L1 0.5 m closer than the front jetway's
  shortest length) made that jetway take another door, e.g. the upper deck. The 002 jetways (A gates) now
  retract 1.4 m further (as far as Aerosoft's own short 002 jetway), and a door up to 1 m closer still is
  met at a slight angle, as a real jetway does: the cab turns up to 15 degrees off square to the fuselage.

## 1.0.2

- **Asobo 747-8i:** it lists a main exit 50 m in front of its nose, so the front jetway swung to an empty
  spot (seen at A69). A front door that far ahead of the aircraft's other doors is now ignored; the jetways
  dock the real L1 and L2.
- **747 (Asobo 747-8i):** it lists its doors about 1 m above the sill, so the cab docked too high. The
  doors of a 747 are now taken 1 m lower.
- **Upper-deck jetways (B46, C14, C15, C16):** the cables and the wheel leg at the front stayed at
  main-deck height and floated below the raised tunnel. The jetway is now raised 3 m as a whole, cables
  and wheel leg included.
- **Canopy:** at the upper-deck door it now extends further (the fuselage there is narrower and more curved;
  it left a gap); at the main-deck doors a little less (it pressed into the fuselage).

## 1.0.1

- **AI 747-8 (FSLTL):** its L1 door is listed about 25 m too far forward, in front of the nose, so the
  front jetway swung to an empty spot and the second jetway stayed parked. An AI model whose front door is
  far ahead of its next door now gets L1 estimated at the type's real door spacing.
- **AI A380 (FSLTL)** lists only one main-deck door and no upper-deck door: at the three-jetway stands the
  third jetway now docks an estimated upper-deck door (U1), and the front door (M1) is estimated 11.5 m ahead
  instead of 13 m (the front jetway was 1-2 m too far forward).
- **Canopy side bars and cables of the cab** hung down or stuck out when a jetway docked (most visible on
  the B and C piers): the sim did not level those parts with the cab. They now move with the cab.
- README: the debug log is in the `WASM\MSFS2020` folder (MSFS 2024 uses that name too).

## 1.0.0 (first release)

Working jetways for Aerosoft Mega Airport Frankfurt (EDDF), every jetway at every multi-jetway stand:

- **60 multi-jetway stands, up to three jetways each** (A, B, C, D and E piers and Terminal 3). Static
  jetways, the MARS sub-spot jetways (D4/D4A/D4B, E2, E5, A54, A58, C16) and the 19 Terminal 3 second
  jetways (H1, H3–H6, J1–J13, J17) all become code-driven copies.
- **Upper-deck jetways** at B46, C14, C15 and C16 (Aerosoft's "Tall" jetway = its 001_v02 model raised
  3 m; the copy is built that way, cables and wheel included).
- **The short 002 jetways** at A50–A66 move too (002_v02 with a shorter tunnel).
- **Terminal 3:** the one-section jetways get 1.5 times their telescope range, so both jetways reach
  their door (L1 and L2).
- **Door plan for up to three jetways:** front to back without crossing (L1, L2, U1); the upper-deck
  jetway may pass over a main-deck one; a jetway never docks across one that stays parked.
- **Every Aerosoft jetway model** (001_v01–v04, 002, 003, 004, the Terminal 3 P3 models) with its own
  measurements, incl. the 0.85 scale of Aerosoft's rigs; the cab stays level and the canopy stays on the cab.
- **AI traffic:** AI aircraft get their jetways too. For AI models that list only one door, the other doors
  are estimated (L2 at the type's real door spacing; an A330 gets L1 ahead of the listed door).
- **Single-stand option:** the 28 single-jetway stands.
- The installer clears MSFS's scenery cache of Aerosoft Frankfurt after changing its airport file.
- Docking in steps, canopy fit from the aircraft, wheels steering and rolling, GSX jetway
  button and boarding / deboarding, automatic docking on arrival (on by default), retract on beacon /
  departure / moving, parking at every flight load, saved app switches, debug log off by default.

Known: the high upper-deck walkways at A54–A66 stay Aerosoft's static model (one solid mesh, no moving
parts). The other jetways at those stands work.

---

Also by the same author: **EHAM Double Jetways** for FlyTampa Amsterdam Schiphol, both jetways working at
all double stands. Available on flightsim.to.
