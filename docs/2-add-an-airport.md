# 2. Add an airport

`example-yssy/` is a complete add-on. The quickest way to a new airport is to copy it, rename it, and go through the
steps below. The file names here are the example's.

| Your scenery | Best example |
|---|---|
| MSFS 2020 airport record (`0x56`), or fixed jetways merged into a terminal model | `example-yssy/` |
| MSFS 2024 airport record (`0x113`), or second jetways placed as SimObjects | `example-cyyz/` |
| second jetways that are separate fixed library models | `example-eddm/` or `example-eddf/` |
| MARS stands: a second jetway record on a sub-spot | `example-eddf/` |
| a parking or layout mod that replaces the airport file | `example-eddm/` or `example-cyyz/` |

Step 1 shows which kind you have.

**Work on a copy of the scenery package**, never on the installed one. Once your installer has run, the installed
airport file is changed, and building from it gives wrong results.

## Step 1: Find the jetways

```
python -I tools/analysis/scan.py <scenery folder or airport BGL> scan.json
```

This lists the jetway records, parking spots and placed objects. Write down:

- **The airport record type.** `0x56` is the MSFS 2020 kind, with jetways embedded as `0x19` objects. `0x113` is the
  MSFS 2024 kind, often with `0x1D` objects. The title sits at a different offset in each (`obj_title()` in
  `make_stands.py`).
- **The jetway model** each record uses, and the name of its SimObject folder.
- **The number of records per stand.** A second record with a suffix can be a MARS sub-spot: a separate parking spot,
  not a second jetway.

## Step 2: Find the second and third jetways

Scenery developers do this in different ways. Look for all of them:

| How it is made | Found at | What to do with it |
|---|---|---|
| a second sim jetway record on a sub-spot | EDDF | drive both as record jetways |
| the jetway SimObject, placed as scenery | KSFO, CYYZ | change the title of that object, at the same length |
| a fixed library model, placed | EHAM, EDDF, EDDM | exclude it and place your copy there |
| part of a merged terminal model | KBOS, YSSY | hide its triangles in place and place your copy there |

`tools/analysis/find_statics.py` searches the model libraries for likely names, and `static_jetways.py` shows how
fixed jetways were measured inside a merged model. Not everything called "jetbridge" is a jetway: without a cab and
wheels it is usually a fixed corridor.

## Step 3: Make the stand list

Adapt `tools/make_stands.py`: the airport file, the jetway titles, the prefix, and the stand naming. Then:

```
python -I tools/make_stands.py <scenery folder> tools/stands.json
```

The example also reads `tools/statics.json`, the fixed jetways from step 2:

```
python -I tools/analysis/static_jetways.py <scenery folder> scan.json tools/statics.json
```

Run that one first. If your airport has no fixed jetways, take that part out of `make_stands.py`, `make_release.py` and
the installer.

Check a few stands against a chart. The position, heading and model of every jetway come from this file.

## Step 4: Learn the jetway's bones

Open the jetway's glTF and write down which node does what. This is the part that differs most between developers.

| Role | YSSY's node |
|---|---|
| turn (rotunda) | `Rotation_Base` |
| tilt | `bone01` |
| telescopes | `bone02`, `bone03` |
| cab | `pivot` |
| wheel leg, top and bottom | `bone07`, `bone08` |
| wheel steering and rolling | `wheel_orientation`, `wheel_rotation` |

Put the names in `BONES` in `tools/build_jetways.py`. The detailed and simple versions of a model (LODs) can use
different names for the same bones; see `lod_bone_names()`.

Then measure, rather than guess: rotunda height and axis, tunnel lengths, telescope range, cab length, leg contact.
`geometry()` does this and writes the result to `tools/wasm/stands.h` for the module.

## Step 5: Build one stand

```
python -I tools/build_jetways.py <scenery folder> tools/stands.json 61 build/dev
python -I tools/check_model.py <built gltf> <original gltf> <model.xml>
```

`check_model.py` must show that the parked copy matches the original's rest pose. Fix that before you open the sim.

## Step 6: Build the module

Two ways:

- **Start small:** `starter-module/starter.cpp` speaks the whole app channel and moves one L:var. Good for seeing your
  airport in the app and learning the structure.
- **Start complete:** copy `example-yssy/tools/wasm/syjw.cpp`, then change the prefix, the airport code and the stand
  naming. It has the door planning, the movement, GSX, AI traffic and the saved settings.

```
sh tools/wasm/build.sh
```

## Step 7: Test in the sim

1. `python -I tools/make_project.py build/dev`
2. With MSFS closed: `python -I tools/dev_install.py`
3. Start MSFS, turn on Developer Mode, open `project/yssy-jetways.xml`, and choose **Build All**.
4. Park at the stand and move one part at a time:

```
tools\cmd.ps1 "prefix SYJW_61R_" "ROT 60"
tools\cmd.ps1 dock
tools\cmd.ps1 status
```

The log is `syjw.log` in the module's `work` folder; `cmd.ps1` shows its last lines.

Test in this order: each part moves the right way; a narrow-body at L1; a wide-body at L1 and L2; an A380's upper
deck; GSX; leaving the stand; loading a new flight.

## Step 8: Build the rest

Build `ALL` (every stand with more than one jetway) or `ALL+SINGLES` (the single-jetway stands too). Including the
singles gives AI traffic jetways everywhere.

For GSX passengers in every jetway, take the "GSX passengers" part of the module from `example-eddm/`; see
[GSX boarding](8-gsx-boarding.md).

Next: [add your airport to the EFB app](3-efb-app.md).
