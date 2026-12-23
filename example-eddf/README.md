# Example: EDDF Jetways for Aerosoft Frankfurt

The source of a complete add-on, version 2.1.0. Written for Aerosoft Mega Airport Frankfurt 1.1.2. It has 60 stands with
two or three jetways, and it also drives the jetways at the single-jetway stands.

The guides follow [example-yssy](../example-yssy), so start there. Look here when your airport has:

- **second sim jetways on sub-spots (MARS stands)**: the sim only ever docks one of them, here they all dock;
- **an upper-deck jetway that is one solid model**: at A54, A58, A62 and A66 it is replaced by a raised copy of another
  jetway, standing on the column of the original;
- **jetways in different families**, each with its own rig: see `tools/build_jetways.py`.

Also worth reading:

- **GSX passengers through every jetway**: `tools/wasm/asjw.cpp`, explained in
  [GSX boarding](../docs/8-gsx-boarding.md).
- **An installer without an exe**: `tools/release/script/`. `Install.bat` starts `install.ps1`, a readable script.
- **Model patches**: `tools/release/make_patches.py` stores only our own changes to a jetway model. The installer applies
  them to the user's own copy. This works for any glTF, so it is the easiest one to reuse. See
  [Release](../docs/5-release.md).

**No files from Aerosoft are included**, nor is the data the scripts make from them (`stands.json`, `stands.h`, the
patches). You need your own copy of the scenery to build it. The full command list is in `project/README.txt`.

If you make your own add-on from this, give it your own name, prefix, package name and icon, and credit this project as
the [licence](../LICENSE.md) asks.
