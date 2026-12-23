"""Assemble the shareable release: dist/EDDF-Jetways (+ .zip). Port of the EHAM release script.

Only our own files go in: the WASM module (release build), the EFB app, the scenery placements (our jetways
on the static jetways' spots, the exclusions and the pillars placed again - references to Aerosoft's library
objects by id only), the jetway list, per jetway our own files (sim.cfg, model.xml, ...) and one model patch per
model file (setup/patches, made by make_patches.py: our edits of Aerosoft's glTF and our own bytes of its .bin), and
the installer: readable scripts (Install.bat / Uninstall.bat start setup/install.ps1; until 2.0.18 it was a compiled
EDDF-Jetways-Setup.exe, as EDDM, ENGM and YSSY before). No Aerosoft files: the installer rebuilds each jetway on the
user's PC from their own Aerosoft Frankfurt installation, after checking that it is the same file (SHA-256).

usage: python tools/release/make_release.py <aerosoft-airport-eddf-frankfurt folder> [version]
  (Aerosoft's unchanged package; builds everything first: make_stands, build_jetways ALL+SINGLES, the module in
   release mode)
"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
tools = os.path.dirname(here)
root = os.path.dirname(tools)
aerosoft = sys.argv[1]
version = sys.argv[2] if len(sys.argv) > 2 else '1.0.5'
NAME = 'eddf-jetways'
SHARED = os.path.join(os.path.dirname(root), 'efb-app')   # the shared EFB app project
py = sys.executable


def run(*a):
    subprocess.run(list(a), check=True)


# ---- build: stand list, every jetway (for the data and stands.h), the module in release mode
run(py, '-I', os.path.join(tools, 'make_stands.py'), aerosoft, os.path.join(tools, 'stands.json'))
run(py, '-I', os.path.join(tools, 'build_jetways.py'), aerosoft, os.path.join(tools, 'stands.json'), 'ALL+SINGLES',
    os.path.join(root, 'build', 'release'))
run('sh', os.path.join(tools, 'wasm', 'build.sh'), 'release')

dist = os.path.join(root, 'dist', 'EDDF-Jetways')
if os.path.isdir(dist):
    shutil.rmtree(dist)
pkg = os.path.join(dist, 'package', NAME)
setup = os.path.join(dist, 'setup')
os.makedirs(os.path.join(pkg, 'modules'))
os.makedirs(os.path.join(pkg, 'scenery'))
os.makedirs(setup)

# ---- package: module, EFB app, scenery placements
shutil.copyfile(os.path.join(tools, 'wasm', 'asjw.wasm'), os.path.join(pkg, 'modules', 'eddf_jetways.wasm'))
# the EFB app is the shared "Jetways" app (../efb-app, built there with tools/build.py),
# shipped as its own package next to ours; the installer adds it unless a newer one is installed
shared_pkg = os.path.join(SHARED, 'dist', 'jetways-efb')
assert os.path.isfile(os.path.join(shared_pkg, 'manifest.json')), 'build the shared EFB app first: ' + SHARED
shutil.copytree(shared_pkg, os.path.join(dist, 'package', 'jetways-efb'))

# scenery BGL (as the SDK compiles it, written here so no SDK is needed): one SceneryObject section with
# our SimObject placements (0x19) and the pillars placed again (0x0B), and the exclusions (0x2E, flags 0x80 =
# library objects only, like excludeLibraryObjects="TRUE"); cells as in Aerosoft's EDDF_Placements.bgl
lonr = lambda d: round((d + 180) * (3 * 0x10000000) / 360)
latr = lambda d: round((90 - d) * (2 * 0x10000000) / 180)
pb = open(os.path.join(aerosoft, 'scenery', 'EDDF', 'scenery', 'EDDF_Placements.bgl'), 'rb').read()
hdr_cell = struct.unpack_from('<I', pb, 0x18)[0]
cell = None
for sec in range(struct.unpack_from('<I', pb, 0x14)[0]):
    t, _, nsub, off, _ = struct.unpack_from('<IIIII', pb, 0x38 + sec * 20)
    if t == 0x25:
        cell = struct.unpack_from('<I', pb, off)[0]
scene = json.load(open(os.path.join(root, 'build', 'release.scene.json')))
recs, excl = [], []
for e in scene:
    if e['kind'] == 'simobject':
        nm = e['title'].encode() + b'\0\0'
        recs.append(struct.pack('<HHIIiHHHHHH16sfI', 0x19, 52 + len(nm), lonr(e['lon']), latr(e['lat']), round(e.get('alt_m', 0) * 1000), 1, 0, 0,
                                round(e['heading'] * 65536 / 360) & 0xFFFF, 0, 0, b'\0' * 16, 1.0, len(e['title'])) + nm)
    elif e['kind'] == 'library':
        import uuid
        recs.append(struct.pack('<HHIIiHHHHHH16s16sf', 0x0B, 64, lonr(e['lon']), latr(e['lat']), 0, 1, 0, 0,
                                round(e['heading'] * 65536 / 360) & 0xFFFF, 0, 0, b'\0' * 16, uuid.UUID(e['guid']).bytes_le, e['scale']))
    elif e['kind'] == 'exclusion':
        dlat = e['half_m'] / 111320.0
        dlon = e['half_m'] / (111320.0 * math.cos(math.radians(e['lat'])))
        excl.append(struct.pack('<5I', 0x80, lonr(e['lon'] - dlon), latr(e['lat'] + dlat), lonr(e['lon'] + dlon), latr(e['lat'] - dlat)))
hdr = bytearray(0x38)
struct.pack_into('<II', hdr, 0, 0x19920201, 0x38)
hdr[0x10:0x14] = bytes.fromhex('03180508')
struct.pack_into('<II', hdr, 0x14, 2, hdr_cell)
rec, exc = b''.join(recs), b''.join(excl)
sub_off = 0x38 + 40
data_off = sub_off + 32
bgl = bytes(hdr) + struct.pack('<5I', 0x25, 1, 1, sub_off, 16) + struct.pack('<5I', 0x2E, 6, 1, sub_off + 16, 16) + \
    struct.pack('<4I', cell, len(recs), data_off, len(rec)) + struct.pack('<4I', 2, len(excl), data_off + len(rec), len(exc)) + rec + exc
open(os.path.join(pkg, 'scenery', 'eddf_jetways.bgl'), 'wb').write(bgl)
json.dump({
    'dependencies': [], 'content_type': 'SCENERY',
    'title': 'EDDF Jetways (for Aerosoft Mega Airport Frankfurt)',
    'manufacturer': '', 'creator': 'EDDF Jetways', 'package_version': version,
    'minimum_game_version': '1.39.12',
    'package_order_hint': 'CUSTOM_SIMOBJECTS',
    'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=4)

# ---- setup data: the jetways to build and the records they replace
shutil.copyfile(os.path.join(root, 'build', 'release.jetways.json'), os.path.join(setup, 'jetways.json'))

# ---- the jetways: our own files per SimObject, and the model patches (no Aerosoft data)
sys.path.insert(0, here)
import hashlib
import make_patches
rel_misc = os.path.join(root, 'build', 'release', 'SimObjects', 'Misc')
jlist = json.load(open(os.path.join(root, 'build', 'release.jetways.json')))['jetways']
by_id = {j['id']: j for j in jlist}
LIB = 'scenery/EDDF/scenery/EDDF_modelLibrary.BGL'
os.makedirs(os.path.join(setup, 'objects'))
os.makedirs(os.path.join(setup, 'patches'))
patches, objects, src_cache = {}, [], {}


def source(desc):
    """(glTF JSON bytes, .bin bytes) of an Aerosoft source and its description with the SHA-256 of each."""
    k = json.dumps(desc, sort_keys=True)
    if k not in src_cache:
        if 'lib' in desc:
            js, b = make_patches.library_glb(os.path.join(aerosoft, LIB), desc['lib'])
        else:
            f = os.path.join(aerosoft, desc['file'])
            js, b = open(f, 'rb').read(), open(f[:-5] + '.bin', 'rb').read()
        src_cache[k] = (js, b, dict(desc, json_sha256=make_patches.sha(js), bin_sha256=make_patches.sha(b)))
    return src_cache[k]


for obj in sorted(os.listdir(rel_misc)):
    od = os.path.join(rel_misc, obj)
    col = obj.endswith('_COL')
    j = by_id[obj[5:-4] if col else obj[5:]]
    keys = []
    for dp, dn, fn in os.walk(od):
        for f in fn:
            rp = os.path.relpath(os.path.join(dp, f), od)
            if os.path.dirname(rp) == 'model' and f.lower().endswith(('.gltf', '.bin')):
                continue
            dst = os.path.join(setup, 'objects', obj, rp)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(dp, f), dst)
    md = os.path.join(od, 'model')
    for f in sorted(x for x in os.listdir(md) if x.lower().endswith('.gltf')):
        g, b = os.path.join(md, f), os.path.join(md, f[:-5] + '.bin')
        key = hashlib.sha256(open(g, 'rb').read() + open(b, 'rb').read()).hexdigest()[:16]
        keys.append(key)
        if key in patches:
            continue
        if col:
            descs = [{'lib': j['column']['tall']['guid']}]
        else:
            mdir = 'SimObjects/Misc/%s/model.%s/' % (j['model_dir'], j['model'])
            descs = [{'file': mdir + f}]
            lod0 = mdir + j['model'] + '_LOD0.gltf'
            if descs[0]['file'] != lod0 and os.path.isfile(os.path.join(aerosoft, lod0)):
                descs.append({'file': lod0})
        srcs = [source(d) for d in descs]
        body, own = make_patches.make(g, b, srcs[0][0], [s[1] for s in srcs], [s[2] for s in srcs])
        body = dict({'out': f}, **body)
        json.dump(body, open(os.path.join(setup, 'patches', key + '.json'), 'w'), separators=(',', ':'))
        open(os.path.join(setup, 'patches', key + '.bin'), 'wb').write(own)
        patches[key] = (obj, f, len(body['ops']), len(own))
    objects.append({'name': obj, 'patches': keys})
json.dump({'objects': objects}, open(os.path.join(setup, 'objects.json'), 'w'), indent=1)
psize = sum(os.path.getsize(os.path.join(setup, 'patches', x)) for x in os.listdir(os.path.join(setup, 'patches')))
print('%d jetway objects, %d model patches, %.1f MB' % (len(objects), len(patches), psize / 1e6))

# ---- the installer: readable scripts. Install.bat / Uninstall.bat start setup\install.ps1.
shutil.copyfile(os.path.join(here, 'script', 'install.ps1'), os.path.join(setup, 'install.ps1'))
for bat in ('Install.bat', 'Uninstall.bat'):
    shutil.copyfile(os.path.join(here, 'script', bat), os.path.join(dist, bat))
for doc in ('README.md', 'HOW-IT-WORKS.md', 'CHANGELOG.md'):
    shutil.copyfile(os.path.join(here, doc), os.path.join(dist, doc))

zip_base = os.path.join(root, 'dist', 'EDDF-Jetways-%s' % version)
shutil.make_archive(zip_base, 'zip', os.path.join(root, 'dist'), 'EDDF-Jetways')
print('release in', dist, '(%d placements, %d exclusions in the scenery file)' % (len(recs), len(excl)))
print('zip:', zip_base + '.zip')
