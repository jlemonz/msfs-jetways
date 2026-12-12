"""Assemble the shareable release: dist/EHAM-Double-Jetways (+ .zip).

Only our own files go in: the WASM module, the EFB app, the scenery placements (SDK-compiled from
project/PackageSources/scene), the stand table and the installer (Setup.cs). No FlyTampa files: the setup
builds the jetways on the user's PC from their own FlyTampa installation.

usage: python tools/release/make_release.py [version]
"""
import json
import os
import shutil
import sys

here = os.path.dirname(os.path.abspath(__file__))
tools = os.path.dirname(here)
root = os.path.dirname(tools)
version = sys.argv[1] if len(sys.argv) > 1 else '1.0.0'
NAME = 'eham-double-jetways'
SHARED = os.path.join(os.path.dirname(root), 'efb-app')   # the shared EFB app project
dist = os.path.join(root, 'dist', 'EHAM-Double-Jetways')
if os.path.isdir(dist):
    shutil.rmtree(dist)
pkg = os.path.join(dist, 'package', NAME)
setup = os.path.join(dist, 'setup')
os.makedirs(os.path.join(pkg, 'modules'))
os.makedirs(os.path.join(pkg, 'scenery'))
os.makedirs(setup)

# package: module, EFB app, scenery placements
shutil.copyfile(os.path.join(tools, 'wasm', 'jw2.wasm'), os.path.join(pkg, 'modules', 'eham_double_jetways.wasm'))
# the EFB app is the shared "Jetways" app (../efb-app, built there with tools/build.py),
# shipped as its own package next to ours; the installer adds it unless a newer one is installed
shared_pkg = os.path.join(SHARED, 'dist', 'jetways-efb')
assert os.path.isfile(os.path.join(shared_pkg, 'manifest.json')), 'build the shared EFB app first: ' + SHARED
shutil.copytree(shared_pkg, os.path.join(dist, 'package', 'jetways-efb'))
built = os.path.join(root, 'project', 'Packages', 'ft-eham-jetway2-f4', 'scenery', 'ft_eham_jw2_stands.bgl')
shutil.copyfile(built, os.path.join(pkg, 'scenery', 'eham_double_jetways.bgl'))
json.dump({
    'dependencies': [], 'content_type': 'SCENERY',
    'title': 'EHAM Double Jetways (for FlyTampa Amsterdam)',
    'manufacturer': '', 'creator': 'EHAM Double Jetways', 'package_version': version,
    'minimum_game_version': '1.9.24',
    'package_order_hint': 'CUSTOM_SIMOBJECTS',
    'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=4)

# setup: scripts + data
# (Setup.cs does the same as build_jw2.py and ft_remove_jetways.py; those are not shipped)
pairs = {p['stand']: p for p in json.load(open(os.path.join(root, 'work', 'doubles.json'))) if p['dist_m'] < 10}
stands = []
for st in json.load(open(os.path.join(tools, 'stands.json'))):
    ad = pairs[st['stand']]['model'].replace('turn_', '').replace('voyag', 'voyage')
    f = dict(st['full'])
    f.pop('retarget', None)
    stands.append({'stand': st['stand'], 'lvar_prefix': st['lvar_prefix'], 'model': 'TypeA_' + ad,
                   'lat': st['lat'], 'lon': st['lon'], 'heading': st['heading'], 'park_bearing': st['park_bearing'],
                   'full': f})
json.dump(stands, open(os.path.join(setup, 'stands.json'), 'w'), indent=1)
# single stands (installer option; tools/make_singles.py)
shutil.copyfile(os.path.join(tools, 'singles.json'), os.path.join(setup, 'singles.json'))
base = json.load(open(os.path.join(tools, 'jw2_f4.json')))
json.dump({'rest': base['rest']}, open(os.path.join(setup, 'jetway_base.json'), 'w'), indent=1)

# the installer: Setup.cs compiled with the C# compiler that comes with Windows
import subprocess
src = open(os.path.join(here, 'Setup.cs'), encoding='utf-8').read().replace('@VERSION@', version)
gen = os.path.join(root, 'work', 'Setup.gen.cs')
open(gen, 'w', encoding='utf-8').write(src)
csc = os.path.join(os.environ['WINDIR'], 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
subprocess.run([csc, '/nologo', '/target:winexe', '/optimize+', '/platform:anycpu',
                '/win32manifest:' + os.path.join(here, 'Setup.manifest'), '/r:System.Windows.Forms.dll',
                '/r:System.Drawing.dll', '/out:' + os.path.join(dist, 'EHAM-Double-Jetways-Setup.exe'), gen, os.path.join(SHARED, 'installer', 'SharedEfb.cs')], check=True)
shutil.copyfile(os.path.join(here, 'README.md'), os.path.join(dist, 'README.md'))
shutil.copyfile(os.path.join(here, 'HOW-IT-WORKS.md'), os.path.join(dist, 'HOW-IT-WORKS.md'))
shutil.copyfile(os.path.join(here, 'CHANGELOG.md'), os.path.join(dist, 'CHANGELOG.md'))

zip_base = os.path.join(root, 'dist', 'EHAM-Double-Jetways-%s' % version)
shutil.make_archive(zip_base, 'zip', os.path.join(root, 'dist'), 'EHAM-Double-Jetways')
print('release in', dist)
print('zip:', zip_base + '.zip')
