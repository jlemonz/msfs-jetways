"""Assemble the shareable release: dist/EDDM-Jetways (+ .zip). Port of the EDDF / EHAM release script.

Only our own files go in: the WASM module (release build), the EFB app, the scenery placements (our jetways
on the static jetways' spots and the exclusions), the jetway list and the installer (Setup.cs). No sim-wings
files: the setup builds the jetways on the user's PC from their own sim-wings Munich installation.

usage: python tools/release/make_release.py <simwings-airport-eddm-munich folder> [version]
  (builds everything first: make_stands, build_jetways ALL+SINGLES, the module in release mode)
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
vendor = sys.argv[1]
version = sys.argv[2] if len(sys.argv) > 2 else '1.0.0'
NAME = 'eddm-jetways'
SHARED = os.path.join(os.path.dirname(root), 'efb-app')   # the shared EFB app project
py = sys.executable


def run(*a):
    subprocess.run(list(a), check=True)


# ---- build: stand list, every jetway (for the data and stands.h), the module in release mode
run(py, '-I', os.path.join(tools, 'make_stands.py'), vendor, os.path.join(tools, 'stands.json'))
run(py, '-I', os.path.join(tools, 'build_jetways.py'), vendor, os.path.join(tools, 'stands.json'), 'ALL+SINGLES',
    os.path.join(root, 'build', 'release'))
run('sh', os.path.join(tools, 'wasm', 'build.sh'), 'release')

dist = os.path.join(root, 'dist', 'EDDM-Jetways')
if os.path.isdir(dist):
    shutil.rmtree(dist)
pkg = os.path.join(dist, 'package', NAME)
setup = os.path.join(dist, 'setup')
os.makedirs(os.path.join(pkg, 'modules'))
os.makedirs(os.path.join(pkg, 'scenery'))
os.makedirs(setup)

# ---- package: module, EFB app, scenery placements
shutil.copyfile(os.path.join(tools, 'wasm', 'mujw.wasm'), os.path.join(pkg, 'modules', 'eddm_jetways.wasm'))
# the EFB app is the shared "Jetways" app (../efb-app, built there with tools/build.py),
# shipped as its own package next to ours; the installer adds it unless a newer one is installed
shared_pkg = os.path.join(SHARED, 'dist', 'jetways-efb')
assert os.path.isfile(os.path.join(shared_pkg, 'manifest.json')), 'build the shared EFB app first: ' + SHARED
shutil.copytree(shared_pkg, os.path.join(dist, 'package', 'jetways-efb'))

# scenery BGL (as the SDK compiles it, written here so no SDK is needed): one SceneryObject section with
# our SimObject placements (0x19) and the pillars placed again (0x0B), and the exclusions (0x2E, flags 0x80 =
# library objects only, like excludeLibraryObjects="TRUE"); cells as in sim-wings' EDDMAirport.bgl
lonr = lambda d: round((d + 180) * (3 * 0x10000000) / 360)
latr = lambda d: round((90 - d) * (2 * 0x10000000) / 180)
pb = open(os.path.join(vendor, 'scenery', 'simwings', 'EDDM', 'EDDMAirport.bgl'), 'rb').read()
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
        recs.append(struct.pack('<HHIIiHHHHHH16sfI', 0x19, 52 + len(nm), lonr(e['lon']), latr(e['lat']), 0, 1, 0, 0,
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
open(os.path.join(pkg, 'scenery', 'eddm_jetways.bgl'), 'wb').write(bgl)
json.dump({
    'dependencies': [], 'content_type': 'SCENERY',
    'title': 'EDDM Jetways (for sim-wings Munich)',
    'manufacturer': '', 'creator': 'EDDM Jetways', 'package_version': version,
    'minimum_game_version': '1.39.12',
    'package_order_hint': 'CUSTOM_SIMOBJECTS',
    'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=4)

# ---- setup data: the jetways to build and the records they replace
shutil.copyfile(os.path.join(root, 'build', 'release.jetways.json'), os.path.join(setup, 'jetways.json'))

# ---- the installer: Setup.cs compiled with the C# compiler that comes with Windows
src = open(os.path.join(here, 'Setup.cs'), encoding='utf-8').read().replace('@VERSION@', version)
gen = os.path.join(root, 'build', 'Setup.gen.cs')
open(gen, 'w', encoding='utf-8').write(src)
csc = os.path.join(os.environ['WINDIR'], 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
run(csc, '/nologo', '/target:winexe', '/optimize+', '/platform:anycpu', '/win32manifest:' + os.path.join(here, 'Setup.manifest'),
    '/win32icon:' + os.path.join(here, 'Setup.ico'),
    '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', '/out:' + os.path.join(dist, 'EDDM-Jetways-Setup.exe'), gen, os.path.join(SHARED, 'installer', 'SharedEfb.cs'))
for doc in ('README.md', 'HOW-IT-WORKS.md', 'CHANGELOG.md'):
    shutil.copyfile(os.path.join(here, doc), os.path.join(dist, doc))

zip_base = os.path.join(root, 'dist', 'EDDM-Jetways-%s' % version)
shutil.make_archive(zip_base, 'zip', os.path.join(root, 'dist'), 'EDDM-Jetways')
print('release in', dist, '(%d placements, %d exclusions in the scenery file)' % (len(recs), len(excl)))
print('zip:', zip_base + '.zip')
