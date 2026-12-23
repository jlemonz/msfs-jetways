# Moving jetways for MSFS 2024 airports

How to give an airport in Microsoft Flight Simulator 2024 **jetways that dock to the doors you choose, with two or
three jetways at one stand**, and how to show that airport in the shared **Jetways** EFB app.

The sim can only move one jetway per stand, and it picks the door itself. Here every jetway is a copy of the
airport's own jetway model, driven by a small WASM module.

## Use AI to build it

With an AI coding assistant, such as Claude Code or ChatGPT's Codex, and this repository as the example, you can have a
**working mod in around 2 to 3 hours**. Doing it all by hand is almost impossible: it means editing binary airport
files, adding animations to 3D models and writing a WASM module. All add-ons here were built with AI.

[Build it with AI](docs/7-build-with-ai.md) has a prompt to start with, and what you still have to check yourself.

## Start here

| I want to... | Read |
|---|---|
| understand the idea | [1. How it works](docs/1-how-it-works.md) |
| give an airport moving jetways | [2. Add an airport](docs/2-add-an-airport.md) |
| show my airport in the Jetways app | [3. Add your airport to the EFB app](docs/3-efb-app.md) |
| look up an L:var or command | [4. The module channel](docs/4-module-channel.md) |
| make an installer and share it | [5. Release](docs/5-release.md) |
| find out why something looks wrong | [6. Lessons and pitfalls](docs/6-lessons.md) |
| build it with an AI assistant | [7. Build it with AI](docs/7-build-with-ai.md) |
| let GSX passengers walk through two or three jetways | [8. GSX boarding](docs/8-gsx-boarding.md) |

## What is in here

| Folder | What |
|---|---|
| `efb-app/` | the shared EFB app "Jetways", its build script, and the installer code that adds it |
| `starter-module/` | a small WASM module that speaks the app's whole channel: the place to start your own |
| `example-yssy/` | a complete, released add-on: YSSY Jetways for FlyTampa Sydney. **The guides follow this one** |
| `example-cyyz/` | the same for FlyTampa Toronto: MSFS 2024 airport record, jetways placed as SimObjects |
| `example-eddm/` | the same for sim-wings Munich: fixed second jetways, an A380 upper-deck jetway, a parking mod, **GSX boarding** and a **script installer** |
| `example-eddf/` | the same for Aerosoft Frankfurt: MARS stands, raised upper-deck jetways, **GSX boarding** and a **script installer** with model patches |
| `example-eham/` | the first airport, FlyTampa Amsterdam: older code, good for reading |
| `tools/check_repo.py` | checks that no scenery files or personal paths are about to be shared |

## What you need

- MSFS 2024 and its SDK (the scripts expect `C:\MSFS 2024 SDK`)
- Python 3.14 or later (the model library reader uses its built-in zstd support)
- Git for Windows, for `sh` (the module build scripts)
- Windows PowerShell 5.1 (part of Windows), for the installer
- optional: Node.js, to test the GSX boarding without the sim
- the airport scenery you want to work on, with readable files (Marketplace packages are often encrypted)
- an AI coding assistant, or good knowledge of Python, C++ and glTF

Adding an airport is not a matter of filling in a form: each scenery developer builds jetways a little differently.

## Rules for sharing

- **Never share the scenery developer's files**, or files made from them: models, textures, BGLs. Your installer
  builds the jetways on the user's PC, from the scenery that user owns. See [5. Release](docs/5-release.md).
- Read the scenery's licence first. If you are not sure it allows this, ask the developer.
- Back up every file you change, and put it back on uninstall.

## Licence

Free to use, change and share. **Scenery developers may include it in their airports, also in paid ones.** Selling the
jetway solution itself is not allowed. Please give credit in one line:
"Moving jetways based on msfs-jetways by jlemonz." The full terms are in
[LICENSE.md](LICENSE.md).

Not affiliated with Microsoft, Asobo, FlyTampa, sim-wings, Aerosoft, FSDreamTeam or any other scenery developer.
