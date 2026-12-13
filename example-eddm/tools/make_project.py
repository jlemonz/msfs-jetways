"""Fill the SDK project (project/) from a build of build_jetways.py, for live reloading in Developer Mode.

- SimObjects: the static-spot (S) jetway copies (from the build)
- modules:    the controller (tools/wasm/mujw.wasm)
(the airport file and the R jetways are in the Community package zz-eddm-jetways-records)
- scene:      scenery XML for the SDK to compile: our jetways, the pillars placed again, and the
              exclusions with excludeLibraryObjects="TRUE" (library objects only, so our SimObject on the
              same spot stays visible - the same way as the EHAM project)

usage: python make_project.py <build folder of build_jetways.py, e.g. build/dev>
"""
import json
import math
import os
import shutil
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
build = os.path.abspath(sys.argv[1])
scene = json.load(open(build + '.scene.json'))
proj = os.path.join(root, 'project', 'PackageSources')

for sub in ('SimObjects', 'modules', 'scene', 'airport'):
    p = os.path.join(proj, sub)
    if os.path.isdir(p):
        shutil.rmtree(p)
# only the static-spot (S) jetways: the R ones are in the Community package zz-eddm-jetways-records (they must
# exist when the airport loads - as EHAM's records package)
src_misc = os.path.join(build, 'SimObjects', 'Misc')
for jid in json.load(open(build + '.project.json')):   # only the jetways our scenery file places
    shutil.copytree(os.path.join(src_misc, 'MUJW_' + jid), os.path.join(proj, 'SimObjects', 'Misc', 'MUJW_' + jid))
os.makedirs(os.path.join(proj, 'modules'))
shutil.copy2(os.path.join(here, 'wasm', 'mujw.wasm'), os.path.join(proj, 'modules', 'mujw.wasm'))

parts = []
for s in scene:
    if s['kind'] == 'simobject':
        parts.append(f'''    <!-- Code-driven jetway {s['name']}, exactly where sim-wings' static jetway stood -->
    <SceneryObject displayName="Jetway {s['name']}" lat="{s['lat']:.8f}" lon="{s['lon']:.8f}" alt="0.0"
                   altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE"
                   pitch="0.0" bank="0.0" heading="{s['heading']:.3f}" imageComplexity="VERY_SPARSE">
        <SimObject containerTitle="{s['title']}"/>
    </SceneryObject>''')
    elif s['kind'] == 'library':
        parts.append(f'''    <!-- sim-wings' {s['what']}: it stood on the same point, so the exclusion hides it too; placed again 12 cm away -->
    <SceneryObject displayName="Pillar {s['guid'][:8]}" lat="{s['lat']:.8f}" lon="{s['lon']:.8f}" alt="0.0"
                   altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE"
                   pitch="0.0" bank="0.0" heading="{s['heading']:.3f}" imageComplexity="VERY_SPARSE">
        <LibraryObject name="{{{s['guid'].upper()}}}" scale="{s['scale']:.3f}"/>
    </SceneryObject>''')
    elif s['kind'] == 'exclusion':
        dlat = s['half_m'] / 111320.0
        dlon = s['half_m'] / (111320.0 * math.cos(math.radians(s['lat'])))
        parts.append(f'''    <!-- Hide sim-wings' static jetway {s['name']} (library objects only) -->
    <ExclusionRectangle displayName="Hide static jetway {s['name']}"
                        latitudeMinimum="{s['lat'] - dlat:.8f}" latitudeMaximum="{s['lat'] + dlat:.8f}"
                        longitudeMinimum="{s['lon'] - dlon:.8f}" longitudeMaximum="{s['lon'] + dlon:.8f}"
                        excludeLibraryObjects="TRUE"/>''')
xml = '''<?xml version="1.0" encoding="utf-8"?>
<FSData version="9.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="bglcomp.xsd">
%s
</FSData>
''' % '\n'.join(parts)
os.makedirs(os.path.join(proj, 'scene'))
open(os.path.join(proj, 'scene', 'mujw_jetways.xml'), 'w', encoding='utf-8').write(xml)
print('PackageSources refreshed:', sum(len(f) for _, _, f in os.walk(proj)), 'files')
print(xml)
