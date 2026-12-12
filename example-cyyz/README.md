# Example: CYYZ Jetways for FlyTampa Toronto

The source of a complete add-on. Written for FlyTampa Toronto 1.5.0. It has 4 stands with two jetways and 96 with one.

It is built the same way as [example-yssy](../example-yssy), so start there. Look here when your airport has:

- **an MSFS 2024 airport record** (`0x113`): the sim's jetway records point at an invisible object and the copies are
  placed as scenery on the same spot;
- **second jetways the scenery places as SimObjects**: the installer changes their titles in place, at the same length;
- **a taxi or layout add-on with its own copy of the airport**: the installer finds the jetways in it by position,
  because the stands can have other names there;
- **jetway lights that are too bright at night**: see `LIGHT_SCALE` and `EMISSIVE_SCALE` in `tools/build_jetways.py`.

**FlyTampa's files are not included**, nor is the data the scripts make from them (`stands.json`, `stands.h`). You need
your own copy of the scenery to build it. The full command list is in `project/README.txt`.

If you make your own add-on from this, give it your own name, prefix, package name and icon, and credit this project as
the [licence](../LICENSE.md) asks.
