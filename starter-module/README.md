# Starter module

A small WASM module that speaks the Jetways app's whole channel. It detects your stand, takes the app's commands and
reports each jetway's state. Docking is a stand-in: one L:var runs from 0 to 100.

It compiles with the MSFS 2024 SDK, but has not been run in the sim.

1. In `starter.cpp`, set `PREFIX`, `AIRPORT_NAME` and `STANDS`.
2. Run `sh build.sh`.
3. Put `starter.wasm` in the `modules` folder of your package and add it to `layout.json` (or build it with the SDK).
4. Add your airport to the app: [docs/3-efb-app.md](../docs/3-efb-app.md).

For door planning and real movement, see `example-yssy/tools/wasm/syjw.cpp`.
