"""Build the second-jetway copies for every stand in tools/stands.json into the SDK project.

- one SimObject per stand (FT_EHAM_JW2_<stand>), with that stand's L:var prefix and the
  same advert as FlyTampa's static jetway it replaces
- textures stored once (in the first stand's folder), the others use a texture.cfg fallback
- scenery XML: every jetway on its static jetway's spot + an exclusion around that spot

usage: python build_stands.py <flytampa-amsterdam folder>
"""
import json
import os
import shutil
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
ft_pkg = sys.argv[1]
stands = json.load(open(os.path.join(here, 'stands.json')))
pairs = {p['stand']: p for p in json.load(open(os.path.join(root, 'work', 'doubles.json'))) if p['dist_m'] < 10}
base_cfg = json.load(open(os.path.join(here, 'jw2_f4.json')))
src = os.path.join(root, 'project', 'PackageSources')
sim_dir = os.path.join(src, 'SimObjects')
if os.path.isdir(sim_dir):
    shutil.rmtree(sim_dir)
work = os.path.join(root, 'work', 'build')
models = os.listdir(os.path.join(ft_pkg, 'SimObjects', 'Landmarks', 'FT_eham_jetways'))
tex_owner = None
jobs = []   # (stand name, lvar prefix, model, lat, lon, heading, exclude)


def parked_rest(heading, park_bearing):
    """The model's start pose = the module's parked pose (tools/wasm/jw2.cpp park(): tunnel to the
    park bearing, fully retracted), so nothing jumps or swings when the module takes over."""
    a = ((heading - 90 - park_bearing) + 180) % 360 - 180          # ROT_OFFSET -90, ROT_SIGN +1
    return dict(base_cfg['rest'], ROT=round(50 + a / 3.6, 3), EXT2=0, EXT3=0)

for st in stands:
    s = st['stand']
    ad = pairs[s]['model'].replace('turn_', '').replace('voyag', 'voyage')
    model = 'TypeA_' + ad if 'model.TypeA_' + ad in models else 'TypeA_granny'
    jobs.append((s, st['lvar_prefix'], model, st['lat'], st['lon'], st['heading'], st['exclude'], parked_rest(st['heading'], st['park_bearing'])))
    f = st.get('full')
    if f:   # full stand: our jetway "A" on the spot of the removed sim jetway, same advert as that one
        m = f['model'] if 'model.' + f['model'] in models else 'TypeA_granny'
        jobs.append((f['stand'], f['lvar_prefix'], m, f['lat'], f['lon'], f['heading'], None, parked_rest(f['heading'], f['park_bearing'])))
for s, lvp, model, lat, lon, hdg, exclude, rest in jobs:
    cfg = dict(base_cfg, stand=s, lvar_prefix=lvp, source_model=model, lat=lat, lon=lon, heading=hdg, exclude=exclude, rest=rest)
    cfg_path = os.path.join(work, s + '.json')
    os.makedirs(work, exist_ok=True)
    json.dump(cfg, open(cfg_path, 'w'), indent=1)
    out = os.path.join(work, s)
    r = subprocess.run([sys.executable, '-I', os.path.join(here, 'build_jw2.py'), ft_pkg, out, cfg_path],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit('build failed for %s:\n%s' % (s, r.stderr))
    obj = 'FT_EHAM_JW2_' + s
    dst = os.path.join(sim_dir, 'Landmarks', obj)
    shutil.copytree(os.path.join(out, 'SimObjects', 'Landmarks', obj), dst)
    if tex_owner is None:
        tex_owner = obj
    else:
        shutil.rmtree(os.path.join(dst, 'texture'))
        os.makedirs(os.path.join(dst, 'texture'))
        open(os.path.join(dst, 'texture', 'texture.cfg'), 'w').write(
            '[fltsim]\nfallback.1=..\\..\\%s\\texture\n' % tex_owner)
    print('%-4s %-18s -> %s' % (s, model, obj))

# scenery XML for all stands
title = lambda s: 'ft_eham_jw2_' + s.lower() + ('_' if len('ft_eham_jw2_' + s) % 2 else '')
import math
parts = []
for st in stands:
    f = st.get('full')
    if f and not f.get('retarget'):   # retargeted: the airport's jetway record spawns it
        parts.append(f'''    <SceneryObject displayName="Jetway A {st['stand']}" lat="{f['lat']:.7f}" lon="{f['lon']:.7f}" alt="0.0"
                   altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE"
                   pitch="0.0" bank="0.0" heading="{f['heading']:.2f}" imageComplexity="VERY_SPARSE">
        <SimObject containerTitle="{title(f['stand'])}"/>
    </SceneryObject>''')
    ex = st['exclude']
    dlat = ex['half_size_m'] / 111320.0
    dlon = ex['half_size_m'] / (111320.0 * math.cos(math.radians(ex['lat'])))
    parts.append(f'''    <SceneryObject displayName="Second jetway {st['stand']}" lat="{st['lat']:.7f}" lon="{st['lon']:.7f}" alt="0.0"
                   altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE"
                   pitch="0.0" bank="0.0" heading="{st['heading']:.2f}" imageComplexity="VERY_SPARSE">
        <SimObject containerTitle="{title(st['stand'])}"/>
    </SceneryObject>
    <ExclusionRectangle displayName="Hide static jetway {st['stand']}"
                        latitudeMinimum="{ex['lat'] - dlat:.8f}" latitudeMaximum="{ex['lat'] + dlat:.8f}"
                        longitudeMinimum="{ex['lon'] - dlon:.8f}" longitudeMaximum="{ex['lon'] + dlon:.8f}"
                        excludeLibraryObjects="TRUE"/>''')
scene = os.path.join(src, 'scene')
if os.path.isdir(scene):
    shutil.rmtree(scene)
os.makedirs(scene)
open(os.path.join(scene, 'ft_eham_jw2_stands.xml'), 'w', encoding='utf-8').write(
    '<?xml version="1.0" encoding="utf-8"?>\n<FSData version="9.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xsi:noNamespaceSchemaLocation="bglcomp.xsd">\n    <!-- Code-driven second jetways: each stands where FlyTampa\'s static one stood -->\n'
    + '\n'.join(parts) + '\n</FSData>\n')
print('scenery: %d jetways + %d exclusions' % (len(jobs), len(stands)))
