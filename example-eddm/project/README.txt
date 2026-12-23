EDDM Jetways - MSFS 2024 SDK project (development, personal use)

Setup (as EDDF Jetways)
  Community:  zz-eddm-jetways-records = the airport override (sim-wings' airport record with the 28
              multi-jetway stands' jetway records pointed at our copies) + those R jetways. They must exist
              when the airport loads. A change here needs an MSFS restart.
  This project (Developer Mode, File > Open Project... > eddm-jetways.xml, then Build All):
              the S jetways (on the static jetways' spots), the WASM module (dev build: log always on)
              and the scenery file (our S jetways + exclusions). The EFB app is the shared one: build
              ..\efb-app and copy its dist\jetways-efb to Community.
              If MSFS asks for the package type: "Custom sim object" (as for EDDF/EHAM).
  Nothing in sim-wings' package is changed in this setup (the airport override sits above it).

Rebuild (from this example folder; P = the simwings-airport-eddm-munich folder)
  python tools\verify_statics.py P                  (once: measures the static jetways -> tools\static_poses.json)
  python tools\make_stands.py P tools\stands.json
  python tools\make_zparking.py Z tools\stands.json tools\zparking_jetways.json
                                                    (optional; Z = the original EDDM.bgl of the zparking parking mod)
  python tools\build_jetways.py P tools\stands.json ALL build\dev
  sh tools\wasm\build.sh
  python tools\make_project.py build\dev            -> then Build All in the sim
  copy build\dev\records\zz-eddm-jetways-records to Community only when the stand list changes (restart)

Move a jetway by hand / commands (sim running):  tools\cmd.ps1 "prefix MUJW_A204S_" "ROT 60"
                                                 tools\cmd.ps1 dock | undock | park | status | doors | jetways | cfg
Log: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2024\eddm-jetways-dev\work\mujw.log

Test the GSX boarding without the sim (after building):
  node tools\wasm\test\gsx_sim.mjs tools\wasm\mujw.wasm A204 B77W gsx

Before testing the release installer: close the sim, close this project in Developer Mode, and move
zz-eddm-jetways-records out of Community (the release must not meet the dev objects).

While the release is installed, sim-wings' EDDMAirport.bgl carries our jetway names. Then build from
a copy of the package with the original airport file (from the installer's backup in %LOCALAPPDATA%\EDDM-Jetways\backup)
instead of the Community folder, e.g.
  python tools\release\make_release.py build\vendor-orig\simwings-airport-eddm-munich 2.0.1
  (build the shared app in ..\efb-app first)
