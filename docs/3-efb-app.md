# 3. Add your airport to the EFB app

The app has one list of airports. Your module does the rest: if it speaks the [channel](4-module-channel.md), the app
shows your stands, doors and settings without any new pages.

## 1. Add a line to the app

In `efb-app/src/html_ui/efb_ui/efb_apps/JetwaysApp/JetwaysApp.js`, add your airport to `AIRPORTS`:

```js
{ icao: 'XXXX', city: 'My City', scenery: 'Developer My City', p: 'XXJW_', kind: 'multi', stand: 'sfx', word: 'gate' },
```

| Field | What |
|---|---|
| `icao`, `city`, `scenery` | shown in the app |
| `p` | your module's L:var prefix, **without** `APP_` |
| `kind` | always `'multi'` (`'eham'` is an older channel that only EHAM uses) |
| `stand` | always `'sfx'` for a new airport; it says how `STAND` is coded |
| `word` | `'stand'` or `'gate'`, whichever the airport uses |

## 2. Add your package name

In `efb-app/installer/SharedEfb.cs`, add your Community folder name to `AIRPORT_PKGS`. Uninstalling another airport
then leaves the app in place while yours still needs it.

## 3. Raise the version and build

Raise `VERSION` in `JetwaysApp.js` (for example `1.0.0` to `1.1.0`), then:

```
cd efb-app
python -I tools/build.py
python -I tools/test/run_installer_test.py
```

The package is in `efb-app/dist/jetways-efb`.

## 4. Try it

With MSFS closed, copy `dist/jetways-efb` to your Community folder, next to your airport package. Then load a flight:

- **Your airport is in the list.** If not, the module isn't running or `ALIVE` isn't 1.
- **Its page opens when you park at one of your stands.** If not, check `STAND` and `NJW`.
- **The name in the header is right.** If not, check the `STAND` number.
- **Dock and Undock work**, per jetway and for all.

## 5. Share the change

Everyone has the **same** `jetways-efb` package, and installers replace an older version with a newer one. If two
people each release their own version, the one with the higher number wins and the other person's airport disappears
from the list.

So please don't release your own version of `jetways-efb`. Open a pull request with your two lines, and bundle the
version that comes out of it. See [CONTRIBUTING](../CONTRIBUTING.md).
