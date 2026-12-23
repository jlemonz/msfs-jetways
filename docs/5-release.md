# 5. Release

## Use a script, not an exe

Our first installers were small C# programs. Antivirus engines kept taking them for malware, although nothing was wrong
with them: they were unsigned, new, and changed other programs' files. The current installers are **readable scripts**:

| File | What |
|---|---|
| `Install.bat`, `Uninstall.bat` | what the user double-clicks; they only start the script |
| `setup\install.ps1` | the whole installer, in Windows PowerShell 5.1, which every Windows 10 and 11 has |

Users can open it and read what it does. It needs no administrator rights and no internet connection.

**Start from `example-eddm/tools/release/script/` or `example-eddf/tools/release/script/`.** The older examples (YSSY,
CYYZ, EHAM) still have the C# version, `Setup.cs`. Read it if you like, but don't copy it for a new airport.

## Share changes, not models

The download must not contain anything from the scenery developer. There are two ways, and both work:

| Way | Example | Good when |
|---|---|---|
| **Patches.** `make_patches.py` stores each jetway model as your edits of the glTF plus your own bytes of its `.bin` | `example-eddf/` | always; it doesn't care what you changed |
| **Build it again.** The script adds the animations to the user's own model | `example-eddm/` | the changes are the same for every jetway |

The Frankfurt script checks every source model by SHA-256 first, and stops before changing anything if it is another
version. Where a patch needs bytes that come from the original model, it stores a reference (offset and length) into
the user's own file, not the bytes. `make_patches.py` checks each patch against your own build; `compare_bins.py`
compares an installed result with it.

```
cd efb-app
python -I tools/build.py
cd ../example-eddf
python tools/release/make_release.py <unchanged scenery folder> 1.0.0
```

The result is a folder and a zip in `example-eddf/dist`.

## What the installer does

1. Finds the Community folder, the scenery and the GSX profiles, and shows them.
2. **Builds everything in a work folder first.** Your user's files are only touched when all of that worked.
3. Backs up every file it is going to change.
4. Copies your package, the jetways and the shared EFB app to Community. The app is skipped if the same or a newer
   version is there.
5. Points the sim jetway records at the copies, or at an invisible object. It does the same in other add-ons that carry
   their own copy of the airport, matching jetways by position.
6. Hides the scenery's fixed jetways.
7. Sets the stands in the GSX profile. See [GSX boarding](8-gsx-boarding.md).

If something fails halfway, it puts the originals back. It also deletes the changed packages' files in
`LocalCache\SceneryIndexes`; otherwise the sim keeps using its old index.

The menu has a second choice: **prepare it on the Desktop**. That changes nothing in Community, and gives the user a
folder with only the new and changed files to paste in themselves.

## Other people's files are never what you expect

- **Look at the place, not only the name.** Our installer once took a Kuwait airport for a Munich add-on, because it
  used the same jetway models. Check that the jetways stand at your airport.
- **Only stop for the scenery itself.** If another add-on's file can't be read, skip it with a warning and go on.
- **Write the details to a log:** file, record type and size. That is what you need when a user reports an error.
- **A parking mod can move jetways** a few metres between versions, so allow some distance when you match them.

## The shared app in your installer

Ship `efb-app/dist/jetways-efb` in your `package` folder. In the scripts, look for `$EFB`: install it only when yours is
newer, and remove it on uninstall only when no other Jetways airport is left. Add your package to `$AirportPkgs`.

For a C# installer, `efb-app/installer/SharedEfb.cs` does the same.

## Before you upload

- [ ] Install on a clean scenery package, then uninstall: every file is byte for byte what it was.
- [ ] Install twice in a row: the result is the same.
- [ ] No scenery files in the zip.
- [ ] Try it in the sim by day and by night.
- [ ] Make the installer fail on purpose (a damaged scenery file, another add-on in the way): nothing may be changed.
- [ ] Scan the zip on VirusTotal. Every new zip needs a new scan. If an engine reports it, report the false positive to
      that vendor.
