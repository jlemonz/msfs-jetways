# Example: YSSY Jetways for FlyTampa Sydney

The source of a complete add-on, as a worked example for [docs/2-add-an-airport.md](../docs/2-add-an-airport.md).
Written for FlyTampa Sydney 2.6.0. It has 8 stands with two or three jetways and 47 with one.

**FlyTampa's files are not included**, nor is the data the scripts make from them (`stands.json`, `statics.json`,
`stands.h`). You need your own copy of the scenery to build it.

| Path | What |
|---|---|
| `tools/analysis/` | reads the airport file and model libraries; finds the jetways |
| `tools/make_stands.py` | makes the stand list |
| `tools/build_jetways.py` | makes the jetway copies, the placements and the module's geometry |
| `tools/check_*.py` | checks the built models without the sim |
| `tools/wasm/syjw.cpp` | the module: doors, movement, GSX, AI traffic, app channel |
| `tools/release/` | the release script, the installer and the user documentation |
| `project/` | the MSFS SDK project for testing; its `README.txt` has the full command list |

Comments in the code mention the airports this port came from (EHAM, EDDF, KLAS, CYYZ). They explain why a value is what
it is.

If you make your own add-on from this, give it your own name, prefix, package name and icon, and credit this project as
the [licence](../LICENSE.md) asks.
