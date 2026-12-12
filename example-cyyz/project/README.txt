CYYZ Jetways - MSFS 2024 SDK project (development, personal use)

Setup (as KLAS / KSFO Jetways: FlyTampa's airport record is the MSFS 2024 kind; see ..\docs)
  Community:  zz-cyyz-jetways-records = everything that must exist at sim start:
                - tojw_cyyz_airport.bgl  FlyTampa's airport record with the built stands' jetway records pointed at
                                         the invisible tojw_none (a jetway spawned from a 0x113 record ignores our
                                         animations - KSFO lesson)
                - tojw_cyyz_jetways.bgl  our record-jetway copies (R) placed as scenery on the records' spots
                - every copy (SimObjects\Misc\TOJW_<id>) and tojw_none
              A change here needs an MSFS restart. FlyTampa's own files are never changed by the dev setup, so the
              placed second jetways (P: FlyTampa's own SimObject placements in cyyz_objects.bgl) only become ours
              with the installer (it retitles them in place). Test the P jetways with the release installer.
              Note: the BeyondATC taxi mod z-ntnv-cyyz has its own CYYZ airport record (0x56, 99 jetway records):
              with it in Community the dev override may lose to it - test with the installer, which patches it too.
  This project (Developer Mode, File > Open Project... > cyyz-jetways.xml, then Build All):
              the WASM module (dev build: log always on). The EFB app is the shared one: build ..\efb-app and copy
              its dist\jetways-efb to Community.
              If MSFS asks for the package type: "Custom sim object" (as for EDDF/EHAM).

Rebuild (from this example folder; P = the flytampa-airport-cyyz-toronto-pearson folder)
  python tools\make_stands.py P tools\stands.json
  python tools\build_jetways.py P tools\stands.json 175 build\dev        (or 141,175 / ALL / ALL+SINGLES)
  sh tools\wasm\build.sh
  python tools\make_project.py build\dev            -> then Build All in the sim
  python tools\dev_install.py                       (MSFS closed: copies the records package to Community)

Release (MSFS closed for an installer test; FlyTampa's package unchanged)
  python tools\release\make_release.py P 1.0.0     -> dist\CYYZ-Jetways (+ zip): CYYZ-Jetways-Setup.exe, package, setup
                                                    (also rebuilds stands.h / tojw.wasm for ALL+SINGLES, release mode)
  While the release is installed, P's cyyz_objects.bgl is patched: use the original from the installer backup
  (%LOCALAPPDATA%\CYYZ-Jetways\backup) in a copy of P.
  Dev setup and release never together: python tools\dev_install.py --remove before installing the release.

Checks
  python tools\check_model.py <built gltf> <FlyTampa gltf> <model.xml>     parked pose = FlyTampa's rest pose
  python tools\check_solve.py <built gltf> <model.xml> <geometry numbers>  solve() against the posed model
  python tools\check_hood_frame.py <gltf>                                   canopy frame vs bellows (skinning)
  python tools\analysis\mesh_bounds.py <gltf>                               mesh boxes per node (LOD comparison)

Move a jetway by hand / commands (sim running):  tools\cmd.ps1 "prefix TOJW_175R_" "ROT 60"
                                                 tools\cmd.ps1 dock | undock | park | status | doors | jetways | cfg
Log: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2024\cyyz-jetways-dev\work\tojw.log
     (release: ...\WASM\MSFS2024\cyyz-jetways\work\tojw.log, with "Debug log" on in the app)

Remove the dev setup (MSFS closed): python tools\dev_install.py --remove, and close this project in Developer Mode.
