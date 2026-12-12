# Example: EHAM Double Jetways for FlyTampa Amsterdam

The source of the first airport. It has 34 stands with two jetways and 46 with one.

**Don't start a new airport from this one.** It works, but the later airports have a better structure. Use
[example-yssy](../example-yssy) or [example-cyyz](../example-cyyz) instead. The differences:

| | EHAM | Later airports |
|---|---|---|
| App channel | an older one, with fixed "jetway A / B" (`kind: 'eham'`) | the channel in [docs/4](../docs/4-module-channel.md) |
| Building the jetways | the installer adds the animations itself, in C# | the installer applies a ready-made patch |
| Sim jetway record | points straight at the copy (works with its MSFS 2020 kind of airport record) | points at an invisible object |
| Scenery placements | compiled by the SDK in Developer Mode | written by `build_jetways.py` |

It is still useful to read for:

- **second jetways that are fixed library models**: `tools/find_doubles.py` finds them and pairs each with its stand, and
  `tools/build_stands.py` hides them with small exclusion rectangles;
- **a short version of the whole idea**: `tools/build_jw2.py` adds all animations to one jetway in about 290 lines.

**FlyTampa's files are not included**, nor is the data the scripts make from them (`doubles.json`, `stands.json`,
`singles.json`, `stands.h`). You need your own copy of the scenery to build it. The command list is in
`project/README.txt`.

If you use parts of this, credit this project as the [licence](../LICENSE.md) asks.
