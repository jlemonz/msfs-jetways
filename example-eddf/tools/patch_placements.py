"""Development: give Aerosoft's Terminal 3 SimObject jetway placements (19 stands: H1, H3-H6, J1-J13, J17) the
titles of our copies, in Aerosoft's EDDF_Placements.bgl itself - as the installer does. Our titles have exactly the
same length as Aerosoft's, so only those title bytes change. A backup of the original is made first.

usage: python patch_placements.py <aerosoft-airport-eddf-frankfurt folder> <stands.json>            patch
       python patch_placements.py <aerosoft-airport-eddf-frankfurt folder> --restore                 restore the backup
"""
import json
import os
import shutil
import struct
import sys

as_pkg = sys.argv[1]
bgl = os.path.join(as_pkg, 'scenery', 'EDDF', 'scenery', 'EDDF_Placements.bgl')
backup = os.path.join(os.environ['LOCALAPPDATA'], 'EDDF-Jetways-dev', 'backup', 'EDDF_Placements.bgl.orig')
if sys.argv[2] == '--restore':
    shutil.copyfile(backup, bgl)
    idx = os.path.join(os.environ['LOCALAPPDATA'], 'Packages', 'Microsoft.Limitless_8wekyb3d8bbwe', 'LocalCache', 'SceneryIndexes',
                       os.path.basename(os.path.normpath(as_pkg)) + '.dat')
    if os.path.exists(idx):
        os.remove(idx)
    print('restored', bgl, 'from', backup)
    sys.exit(0)
if not os.path.exists(backup):
    os.makedirs(os.path.dirname(backup), exist_ok=True)
    shutil.copyfile(bgl, backup)
    print('backup:', backup)
b = bytearray(open(backup, 'rb').read())          # always from the original
jws = [j for s in json.load(open(sys.argv[2])) for j in s['jetways'] if j.get('static_simobject')]
n = 0
for j in jws:
    p = j['static_offset']
    rid, rs = struct.unpack_from('<HH', b, p)
    L = struct.unpack_from('<I', b, p + 48)[0]
    old = b[p + 52:p + 52 + L].decode('latin1')
    assert rid == 0x19 and old == j['static_model'] and len(j['title']) == L, 'unexpected placement at %s' % j['id']
    b[p + 52:p + 52 + L] = j['title'].encode()
    n += 1
open(bgl, 'wb').write(b)
# MSFS's scenery index of the package still lists the old objects: delete it (as Aerosoft's refresh script does)
idx = os.path.join(os.environ['LOCALAPPDATA'], 'Packages', 'Microsoft.Limitless_8wekyb3d8bbwe', 'LocalCache', 'SceneryIndexes',
                   os.path.basename(os.path.normpath(as_pkg)) + '.dat')
if os.path.exists(idx):
    os.remove(idx)
    print('deleted the scenery index', idx)
print('%s: %d Terminal 3 jetway placements pointed to our copies (only their title bytes changed)' % (bgl, n))
