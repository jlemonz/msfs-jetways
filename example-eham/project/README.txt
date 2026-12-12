EHAM Double Jetways - MSFS 2024 SDK project (development)

What it does
  At FlyTampa's 34 double stands the static second jetway is hidden and replaced by a moving copy, and the sim's own
  jetway record is pointed at a second copy. 46 single stands get a copy too, but only through the installer.
  The EFB app is the shared one: build ..\efb-app and copy its dist\jetways-efb to Community.

Build (from this example folder; P = the flytampa-amsterdam folder, A = its scenery\amsterdam\airport\ft_eham_airport.bgl)
  Use an unchanged A: once the installer has run, take its backup (.orig).
  mkdir work
  python tools\find_doubles.py A A work\doubles.json
  python tools\make_stands.py work\doubles.json DEFG tools\stands.json tools\wasm\stands.h FULL RETARGET
        FULL and RETARGET are comma lists of stands that get both jetways. The release uses all 34 for both:
        D2,D4,D10,D47,D49,D53,D57,E2,E3,E5,E6,E7,E8,E9,E17,E18,E19,E20,E22,E24,F3,F4,F5,F6,F7,F8,F9,G3,G4,G5,G6,G7,G8,G9
  python tools\make_singles.py A                    single stands; rewrites tools\wasm\stands.h with all stands
  python tools\build_stands.py P                    jetway copies + scenery XML in project\PackageSources
  sh tools\wasm\build.sh, then copy tools\wasm\jw2.wasm to project\PackageSources\modules\ft_eham_jw2.wasm

Try it in the sim
  python tools\make_records_package.py <Community>  jetways the airport records need at sim start
  python tools\ft_remove_jetways.py <original A> <new A> ALL --retarget     (keep the original!)
  Developer Mode: File > Open Project... > ft-eham-jetway2.xml, then Build All.
  Commands: tools\jw2_cmd.ps1 "ROT 25"

Release
  Build All first: the release takes the compiled scenery from project\Packages.
  python tools\release\make_release.py 1.3.2       -> dist\EHAM-Double-Jetways (+ zip)

Log: %LOCALAPPDATA%\Packages\Microsoft.Limitless_8wekyb3d8bbwe\LocalState\WASM\MSFS2024\ft-eham-jetway2-f4\work\jw2.log
