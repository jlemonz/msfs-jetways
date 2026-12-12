YSSY Jetways - MSFS 2024 SDK project (development, personal use)

Setup (as CYYZ / KLAS Jetways; FlyTampa's YSSY airport record is the older 0x56 kind; see ..\docs)
  Community:  zz-yssy-jetways-records = everything that must exist at sim start:
                - syjw_yssy_airport.bgl  FlyTampa's airport record (Syd_build.bgl) with the built stands' jetway
                                         records pointed at the invisible syjw_none
                - syjw_yssy_jetways.bgl  our record-jetway copies (R) placed as scenery on the records' spots, and
                                         our copies of FlyTampa's static jetways (S) on the statics' rotundas
                - every copy (SimObjects\Misc\SYJW_<id>) and syjw_none
              A change here needs an MSFS restart. FlyTampa's own files are never changed by the dev setup, so
              FlyTampa's static jetways (triangles of two merged library models in ft_yssy_modelLib.BGL) still
              show next to our S copies: only the installer hides them. Test the S jetways with the release installer.
  This project (Developer Mode, File > Open Project... > yssy-jetways.xml, then Build All):
              the WASM module (dev build: log always on). The EFB app is the shared one: build ..\efb-app and copy
              its dist\jetways-efb to Community.
              If MSFS asks for the package type: "Custom sim object" (as for EDDF/EHAM).

Rebuild (from this example folder; P = the flytampa-airport-yssy-sydney-kingsford-smith folder)
  python tools\make_stands.py P tools\stands.json
  python tools\analysis\scan.py P docs\analysis-data\scan.json
  python tools\analysis\static_jetways.py P docs\analysis-data\scan.json tools\statics.json   (FlyTampa's statics)
  python tools\build_jetways.py P tools\stands.json 61 build\dev         (or 8,61 / ALL / ALL+SINGLES)
  sh tools\wasm\build.sh
  python tools\make_project.py build\dev            -> then Build All in the sim
  python tools\dev_install.py                       (MSFS closed: copies the records package to Community)

Release (MSFS closed for an installer test; FlyTampa's package unchanged)
  python tools\release\make_release.py P 1.0.0     -> dist\YSSY-Jetways (+ zip): YSSY-Jetways-Setup.exe, package, setup
                                                    (also rebuilds stands.h / syjw.wasm for ALL+SINGLES, release mode)
  While the release is installed, P's scenery\global\scenery\ft_yssy_modelLib.BGL is patched (FlyTampa's static
  jetways hidden): make_stands / static_jetways need the unpatched file - build while the release is not installed
  (static_jetways.py stops on a patched library: no static jetway found).
  Dev setup and release never together: python tools\dev_install.py --remove before installing the release.

Checks
  python tools\check_model.py <built gltf> <FlyTampa gltf> <model.xml>     parked pose = FlyTampa's rest pose
  python tools\check_solve.py <built gltf> <model.xml> <geometry numbers>  solve() against the posed model
  python tools\check_hood_frame.py <gltf>                                   canopy frame vs bellows (skinning)
  python tools\analysis\mesh_bounds.py <gltf>                               mesh boxes per node (LOD comparison)

Move a jetway by hand / commands (sim running):  tools\cmd.ps1 "prefix SYJW_61R_" "ROT 60"
                                                 tools\cmd.ps1 dock | undock | park | status | doors | jetways | cfg
Log: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2024\yssy-jetways-dev\work\syjw.log
     (release: ...\WASM\MSFS2024\yssy-jetways\work\syjw.log, with "Debug log" on in the app)

Remove the dev setup (MSFS closed): python tools\dev_install.py --remove, and close this project in Developer Mode.
