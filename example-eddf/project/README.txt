EDDF Jetways - MSFS 2024 SDK project (development)

Setup
  Community:  zz-eddf-jetways-records = the airport override (Aerosoft's airport record with the jetway records
              pointed at our copies) + those R jetways. They must exist when the airport loads.
              A change here needs an MSFS restart.
  This project (Developer Mode, File > Open Project... > eddf-jetways.xml, then Build All):
              the S jetways (on the static jetways' spots), the WASM module (dev build: log always on)
              and the scenery file (our S jetways + exclusions). The EFB app is the shared one: build
              ..\efb-app and copy its dist\jetways-efb to Community.
  Never keep R jetways in this project's output: they would load twice.

Rebuild (from this example folder; P = a copy of the aerosoft-airport-eddf-frankfurt folder)
  python tools\make_stands.py P tools\stands.json
  python tools\build_jetways.py P tools\stands.json ALL build\dev
  sh tools\wasm\build.sh
  python tools\make_project.py build\dev            -> then Build All in the sim
  copy build\dev\records\zz-eddf-jetways-records to Community only when the stand list changes (restart)

Move a jetway by hand / commands (sim running):  tools\cmd.ps1 "prefix ASJW_B45S_" "ROT 60"
                                                 tools\cmd.ps1 dock | undock | park | status | doors | jetways | cfg

Test the GSX boarding without the sim (after building):
  node tools\wasm\test\gsx_sim.mjs tools\wasm\asjw.wasm B45 B77W gsx

Release (build the shared app in ..\efb-app first)
  python tools\release\make_release.py P 2.1.0      -> dist\EDDF-Jetways and the zip

While the release is installed, Aerosoft's EDDF_Placements.bgl carries our jetway names. Then P must be a copy of the
package with the original file (from the installer's backup in %LOCALAPPDATA%\EDDF-Jetways\backup).
