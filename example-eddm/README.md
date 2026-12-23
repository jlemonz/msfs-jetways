# Example: EDDM Jetways for sim-wings Munich

The source of a complete add-on, version 2.0.1. Written for sim-wings Munich 2.5.1. It has 28 stands with two or three jetways, and it
also drives the jetways at the single-jetway stands.

The guides follow [example-yssy](../example-yssy), so start there. Look here when your airport has:

- **second and third jetways that are separate fixed models** (static library objects): `tools/verify_statics.py` finds
  the moving jetway that matches each one and measures its pose, the scenery file hides the fixed ones, and the copies
  stand in the same pose;
- **an upper-deck jetway for the A380**: a raised copy of another jetway, see `raise_m` in `tools/make_stands.py`;
- **a parking mod with its own copy of the airport** (here "zparking-airport-eddm-parking" by JustASimPilot): other
  stand names, turned jetways and extra ones. The installer sets up its airport file too, and the module takes the stand
  from the sim's list of which jetway serves which parking spot;
- **an A380 docked on both sides**: the jetway of the neighbouring stand docks the front right door (R1).

Also worth reading:

- **GSX passengers through every jetway**: `tools/wasm/mujw.cpp`, explained in [GSX boarding](../docs/8-gsx-boarding.md).
  This is the most complete version: it also keeps the passengers on the floor and sets where they start.
- **An installer without an exe**: `tools/release/script/`. `Install.bat` starts `install.ps1`, a readable script. See
  [Release](../docs/5-release.md).

**No files from sim-wings or the parking mod are included**, nor is the data the scripts make from them (`stands.json`,
`static_poses.json`, `zparking_jetways.json`, `stands.h`). You need your own copy of the scenery to build it. The full
command list is in `project/README.txt`.

If you make your own add-on from this, give it your own name, prefix, package name and icon, and credit this project as
the [licence](../LICENSE.md) asks.
