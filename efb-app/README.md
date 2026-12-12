# The shared EFB app "Jetways"

One app for every Jetways airport. To add an airport, see [docs/3-efb-app.md](../docs/3-efb-app.md).

| Path | What |
|---|---|
| `src/.../JetwaysApp/` | the app: JavaScript, CSS and icon. `VERSION` in the JavaScript is the package version |
| `tools/build.py` | builds `dist/jetways-efb`, the Community package |
| `installer/SharedEfb.cs` | installs, updates and removes the app from an airport's installer |
| `tools/test/run_installer_test.py` | tests `SharedEfb.cs` on a scratch folder |
