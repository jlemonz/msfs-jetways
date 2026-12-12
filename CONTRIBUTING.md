# Contributing

## Adding your airport to the Jetways app

Open a pull request with:

1. your line in `AIRPORTS` (`JetwaysApp.js`),
2. your package name in `AIRPORT_PKGS` (`SharedEfb.cs`),
3. your prefix added to the list in `docs/1-how-it-works.md`.

Leave `VERSION` as it is: it is raised when the pull request is merged, so that two airports never get the same number.

In the description, say which scenery and version you tested with, and that docking, undocking and the stand name work.

## Licence of your contribution

By opening a pull request you agree that your contribution is shared under this repository's [licence](LICENSE.md), and
that the author may also give others permission for uses beyond it.

## Other changes

Corrections, new lessons and tools for other scenery developers' jetways are welcome.

Before you commit:

```
python -I tools/check_repo.py
```

It stops on scenery files (models, textures, BGLs), generated data and personal paths. Please don't work around it.
