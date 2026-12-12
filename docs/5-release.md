# 5. Release

## Share changes, not models

The download must not contain anything from the scenery developer. `example-yssy/tools/release/make_release.py` stores
each jetway model as a **patch**: your added animations and nodes as edits of the glTF, plus the bytes you append to its
`.bin`. The installer applies the patch to the user's own copy, after checking by SHA-256 that it is the expected file.

Where a patch needs bytes that come from the original model, store a reference (offset and length) into the user's own
file, not the bytes. `compare_models.py` and `compare_bins.py` check the installed result against your own build.

```
cd efb-app
python -I tools/build.py
cd ../example-yssy
python -I tools/analysis/scan.py <unchanged scenery folder> scan.json
python -I tools/analysis/static_jetways.py <unchanged scenery folder> scan.json tools/statics.json
python -I tools/release/make_release.py <unchanged scenery folder> 1.0.0
```

The result is a folder and a zip in `example-yssy/dist`.

## What the installer does

`tools/release/Setup.cs` is one C# file, compiled with the compiler that comes with Windows:

1. Copies your package to Community.
2. Installs the shared EFB app, unless the same or a newer version is already there.
3. Builds the jetways from the user's own scenery.
4. Points the sim jetway records at the invisible object, after a backup. It does the same in other add-ons that carry
   their own copy of the airport, matching jetways by position.
5. Hides the scenery's fixed jetways, after a backup.
6. Sets the stands in the GSX profile, after a backup.

It also deletes the changed packages' files in `LocalCache\SceneryIndexes`; otherwise the sim keeps using its old index.

## Adding the shared app to an installer

Compile `efb-app/installer/SharedEfb.cs` together with your `Setup.cs`, and ship `efb-app/dist/jetways-efb` in your
`package` folder.

After copying your own package:

```csharp
Say("  " + SharedEfb.Install(Path.Combine(Here, "package\\" + SharedEfb.PKG), community));
```

After removing your own package on uninstall:

```csharp
string msg = SharedEfb.Uninstall(community, PKG);
if (msg != null) Say(msg);
```

`Uninstall` removes the app only when no other Jetways airport is left.

## Before you upload

- [ ] Install on a clean scenery package, then uninstall: every file is byte for byte what it was.
- [ ] Install twice in a row: the result is the same.
- [ ] No scenery files in the zip.
- [ ] Try it in the sim by day and by night.
- [ ] Scan the installer on VirusTotal. Small unsigned installers are often flagged by a few engines. Version
      information and an icon in the exe can help; otherwise report the false positive to that vendor. Every rebuild is
      a new file and needs a new scan.
