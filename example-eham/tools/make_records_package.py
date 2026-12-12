"""Put the jetway "A" SimObjects of retargeted stands into their own small Community package.

A retargeted stand's jetway record (tools/ft_remove_jetways.py --retarget) spawns our jetway A by its
title when the airport loads - at sim start, before a Developer Mode project is built. So those
SimObjects have to be in a normal Community package. This moves them out of the SDK project (no
duplicate titles) and builds the package; textures come from FlyTampa's own jetway folder.

usage: python make_records_package.py <Community folder>
Run after tools/build_stands.py. Needs a sim restart to take effect.
"""
import json
import os
import shutil
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
community = sys.argv[1]
pkg = os.path.join(community, 'ft-eham-jetway2-records')
proj_sim = os.path.join(root, 'project', 'PackageSources', 'SimObjects', 'Landmarks')

stands = [s['full'] for s in json.load(open(os.path.join(here, 'stands.json'))) if s.get('full', {}).get('retarget')]
if os.path.isdir(pkg):
    shutil.rmtree(pkg)
dst_root = os.path.join(pkg, 'SimObjects', 'Landmarks')
os.makedirs(dst_root)
for f in stands:
    name = 'FT_EHAM_JW2_' + f['stand']
    src = os.path.join(proj_sim, name)
    dst = os.path.join(dst_root, name)
    shutil.copytree(src, dst)
    shutil.rmtree(src)                                       # not in the project any more
    tex = os.path.join(dst, 'texture')
    shutil.rmtree(tex)
    os.makedirs(tex)
    open(os.path.join(tex, 'texture.cfg'), 'w').write('[fltsim]\nfallback.1=..\\..\\FT_eham_jetways\\texture\n')
    print('moved', name)

content, total = [], 0
for d, _, files in os.walk(pkg):
    for fn in files:
        p = os.path.join(d, fn)
        rel = os.path.relpath(p, pkg).replace('\\', '/')
        if rel in ('layout.json', 'manifest.json'):
            continue
        st = os.stat(p)
        content.append({'path': rel, 'size': st.st_size, 'date': int(st.st_mtime * 10_000_000) + 116444736000000000})
        total += st.st_size
json.dump({'content': sorted(content, key=lambda c: c['path'])}, open(os.path.join(pkg, 'layout.json'), 'w'), indent=2)
json.dump({'dependencies': [], 'content_type': 'SCENERY', 'title': 'EHAM jetways - jetway records (personal use)',
           'manufacturer': '', 'creator': 'personal', 'package_version': '0.1.0', 'minimum_game_version': '1.0.0',
           'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
           'total_package_size': '%020d' % total}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=4)
print('package %s: %d files, %d bytes' % (pkg, len(content), total))
