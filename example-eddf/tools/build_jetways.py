"""Build EDDF's code-driven jetways from the user's own Aerosoft Frankfurt install.

usage: python build_jetways.py <aerosoft-airport-eddf-frankfurt folder> <stands.json> <stands, e.g. B45 or B45,D4 or ALL> <build folder>

For every jetway of the chosen stands (stands.json from make_stands.py):
  - a copy of Aerosoft's animated jetway model (all LODs) with JW2_* animations for the parts the sim
    normally moves by IK, driven by L:ASJW_<id>_<NAME> (see build_model) -> <build>/SimObjects/Misc/ASJW_<id>
  - its geometry, measured from the model's rig, for the controller -> tools/wasm/stands.h
Static jetways: placement on the static's spot + exclusion + the pillar placed again -> <build>.scene.json
  (tools/make_project.py turns it into the SDK project's scenery XML).
Sim jetway records: an airport-only override BGL (Aerosoft's airport record with those records' SimObject
  titles pointed at our copies, nothing else changed) -> <build>/airport/zz-eddf-jetways-airport (Community).
Nothing in Aerosoft's package is changed.
"""
import json
import math
import ntpath
import os
import shutil
import struct
import sys
import time
import uuid

as_pkg, stands_path, want, build = sys.argv[1:5]
here = os.path.dirname(os.path.abspath(__file__))
PLACEMENTS = os.path.join(as_pkg, 'scenery', 'EDDF', 'scenery', 'EDDF_Placements.bgl')
JW_DIRS = [os.path.join(as_pkg, 'SimObjects', 'Misc', d) for d in ('EDDF_SimObjects_Jetways', 'EDDF_SimObjects_Jetways_T3')]
stands = json.load(open(stands_path))
# ALL = every multi-jetway stand; SINGLES = the single-jetway stands (installer option); ALL+SINGLES = both
W = want.upper().split('+')
sel = [s for s in stands if (s['multi'] and ('ALL' in W or s['name'] in want.upper().split(',')))
       or (not s['multi'] and 'SINGLES' in W)]
# A static jetway without an animated twin (Aerosoft's Tall / short ones) stays Aerosoft's static model for
# now; the stand's other jetways are replaced (seen: B46 with an A380 had none working while it was skipped).
kept = []
for s in sel:
    keep = [j for j in s['jetways'] if not j['model']]
    if keep:
        kept += ['%s (%s)' % (j['id'], j['static_model']) for j in keep]
        s['jetways'] = [j for j in s['jetways'] if j['model']]
sel = [s for s in sel if any(j['kind'] == 'record' for j in s['jetways'])]
if kept:
    print('left as Aerosoft static jetways (no animated twin yet):', ', '.join(kept))
if not sel:
    sys.exit('no buildable stands chosen')

FPS = 30.0
T_END = 100 / FPS             # L:var value 0..100 maps onto 0..T_END seconds of key range (frame = value)
Y, Z, X = (0, 1, 0), (0, 0, 1), (1, 0, 0)
ROT_RANGE, TILT_RANGE, CAB_RANGE = 180.0, 15.0, 180.0
T3_OVEREXT = 1.5               # Terminal 3 jetways: telescope range x this (Aerosoft's own range is too short for wide-bodies)
LEG_MIN, LEG_MAX = -6.0, 14.0  # LegsBottom translation X (model units); Aerosoft's IK allows -6..6, the raised
                               # upper-deck jetways need ~7 (module: same range, LEG_MIN / LEG_MAX in asjw.cpp)
HOOD_SRC = [('Link_Bend_L', 'HOOD_BEND_L'), ('Link_Bend_R', 'HOOD_BEND_R'),
            ('Link_Deployment_L', 'HOOD_DEP_L'), ('Link_Deployment_R', 'HOOD_DEP_R'),
            ('Link_Horizontal_Top', 'HOOD_TOP_H'), ('Link_Vertical_Top', 'HOOD_TOP_V')]


# ------------------------------------------------------------------------------------------------ maths
def quat(axis, deg):
    s = math.sin(math.radians(deg) / 2)
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(math.radians(deg) / 2)]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def trs_mat(t, r, sc):
    """4x4 matrix (glTF column-major, flat 16) of translation, rotation (quaternion), scale."""
    x, y, z, w = r
    R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    m = [0.0] * 16
    for c in range(3):
        for rr in range(3):
            m[c * 4 + rr] = R[rr][c] * sc[c]
    m[12], m[13], m[14], m[15] = t[0], t[1], t[2], 1.0
    return m


def mat_mul(a, b):
    """a * b, both column-major flat 16."""
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return [vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx)]


# ------------------------------------------------------------------------------------------------ model
# ------------------------------------------------------------------ Aerosoft's Tall walkway: its column
_LIB = {}


def library_glb(guid):
    """A static model from Aerosoft's model library BGL: (glTF json, binary chunk)."""
    if guid not in _LIB:
        import mmap
        lib = os.path.join(as_pkg, 'scenery', 'EDDF', 'scenery', 'EDDF_modelLibrary.BGL')
        with open(lib, 'rb') as fh:
            m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
            i = m.find(guid.upper().encode())
            assert i >= 0, 'model %s not in the model library' % guid
            k = m.find(b'glTF', i)
            clen = struct.unpack_from('<I', m, k + 12)[0]
            g, _ = json.JSONDecoder().raw_decode(m[k + 20:k + 20 + clen].decode('utf-8', 'replace'))
            bo = k + 20 + clen
            _LIB[guid] = (g, bytes(m[bo + 8:bo + 8 + struct.unpack_from('<I', m, bo)[0]]))
    return _LIB[guid]


_COMP = {5120: 'b', 5121: 'B', 5122: 'h', 5123: 'H', 5125: 'I', 5126: 'f'}
_NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def add_column(gl, col):
    """Add the column of Aerosoft's Tall walkway (its mesh near its origin, below col['top'] m) to this model, as
    a still part at the model's root, turned col['rot_y'] degrees to match the copy's heading. Triangles that
    reach above the top are cut there (their upper vertices moved down to it); the rest is left out."""
    tg, tb = library_glb(col['guid'])
    node = next(nd for nd in tg['nodes'] if 'mesh' in nd and len(tg['meshes'][nd['mesh']]['primitives']) > 1)
    ty = node.get('translation', [0, 0, 0])[1]
    top = struct.unpack('<f', struct.pack('<f', col['top'] - ty))[0]   # in the mesh's own units (as a float32)

    def read(ai):
        a = tg['accessors'][ai]; bv = tg['bufferViews'][a['bufferView']]
        c = _COMP[a['componentType']]; n = _NCOMP[a['type']]
        st = bv.get('byteStride', n * struct.calcsize(c)); off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [struct.unpack_from('<%d%s' % (n, c), tb, off + k * st) for k in range(a['count'])], a
    # The model is in Asobo's optimized layout (ASOBO_asset_optimized): the sim only takes primitives in that
    # layout, so the column is written the way Aerosoft's model has it - one interleaved vertex list, one 16-bit
    # index list, the primitives as ranges of it (ASOBO_primitive). A plain glTF mesh hid the whole jetway.
    src = tg['meshes'][node['mesh']]['primitives']
    attrs0 = src[0]['attributes']
    assert all(p['attributes'] == attrs0 for p in src), 'unexpected Aerosoft walkway model'
    pa = tg['accessors'][attrs0['POSITION']]
    assert pa['componentType'] == 5126
    pos, _ = read(attrs0['POSITION'])
    r2 = col['radius'] ** 2
    kept = []                                                   # (source primitive, kept vertex indices)
    for p in src:
        idx = [t[0] for t in read(p['indices'])[0]]
        ap = p.get('extras', {}).get('ASOBO_primitive', {})     # Asobo: primitives share one index list
        if 'PrimitiveCount' in ap:
            st = ap.get('StartIndex', 0)
            idx = idx[st:st + 3 * ap['PrimitiveCount']]
        bv0 = ap.get('BaseVertexIndex', 0)
        idx = [v + bv0 for v in idx]
        keep = []
        for t in range(0, len(idx), 3):
            tri = idx[t:t + 3]
            if all(pos[v][0] ** 2 + pos[v][2] ** 2 < r2 for v in tri) and min(pos[v][1] for v in tri) < top:
                keep += tri
        if keep:
            kept.append((p, keep))
    used = sorted({v for _, k in kept for v in k}); remap = {v: k for k, v in enumerate(used)}
    assert len(used) < 65536
    vbv = tg['bufferViews'][pa['bufferView']]
    stride = vbv['byteStride']
    voff = vbv.get('byteOffset', 0) + pa.get('byteOffset', 0)
    vdata = bytearray()
    for v in used:
        rec = bytearray(tb[voff + v * stride:voff + (v + 1) * stride])
        y = struct.unpack_from('<f', rec, 4)[0]
        if y > top:
            struct.pack_into('<f', rec, 4, top)
        vdata += rec
    vview = gl.add_view(bytes(vdata))
    gl.g['bufferViews'][vview].update({'byteStride': stride, 'target': 34962})
    vals = [struct.unpack_from('<3f', vdata, k * stride) for k in range(len(used))]
    attrs = {}
    for name, ai in attrs0.items():
        a = tg['accessors'][ai]
        acc = {'bufferView': vview}
        if a.get('byteOffset'):
            acc['byteOffset'] = a['byteOffset']
        acc.update({'componentType': a['componentType'], 'count': len(used), 'type': a['type']})
        if a.get('normalized'):
            acc['normalized'] = True
        if name == 'POSITION':
            acc['min'] = [min(v[i] for v in vals) for i in range(3)]
            acc['max'] = [max(v[i] for v in vals) for i in range(3)]
        gl.g['accessors'].append(acc)
        attrs[name] = len(gl.g['accessors']) - 1
    ind = [remap[v] for _, k in kept for v in k]
    iview = gl.add_view(struct.pack('<%dH' % len(ind), *ind))
    gl.g['bufferViews'][iview]['target'] = 34963
    gl.g['accessors'].append({'bufferView': iview, 'componentType': 5123, 'count': len(ind), 'type': 'SCALAR'})
    iacc = len(gl.g['accessors']) - 1
    prims = []
    mat_map = {}
    start = 0
    for p, keep in kept:
        ap = p.get('extras', {}).get('ASOBO_primitive', {})
        info = {'PrimitiveCount': len(keep) // 3}
        if start:
            info['StartIndex'] = start
        info['VertexType'] = ap.get('VertexType', 'VTX')
        info['VertexVersion'] = ap.get('VertexVersion', 2)
        prim = {'attributes': dict(attrs), 'indices': iacc}
        if 'material' in p:
            prim['material'] = copy_material(gl, tg, p['material'], mat_map)
        prim['mode'] = 4
        prim['extras'] = {'ASOBO_primitive': info}
        prims.append(prim)
        start += len(keep)
    # the model's bounding box (in its parts' own frames) must hold the column too
    bb = gl.g.get('asset', {}).get('extensions', {}).get('ASOBO_asset_optimized')
    if bb and 'BoundingBoxMin' in bb:
        r = max(max(abs(v[0]), abs(v[2])) for v in vals)
        lo = [-r, min(v[1] for v in vals), -r]; hi = [r, max(v[1] for v in vals), r]
        bb['BoundingBoxMin'] = [min(x, y) for x, y in zip(bb['BoundingBoxMin'], lo)]
        bb['BoundingBoxMax'] = [max(x, y) for x, y in zip(bb['BoundingBoxMax'], hi)]
    gl.g['meshes'].append({'name': 'JW2_Column', 'primitives': prims})
    q = quat(Y, col['rot_y'])
    gl.g['nodes'].append({'name': 'JW2_Column', 'mesh': len(gl.g['meshes']) - 1, 'translation': [0.0, ty, 0.0],
                          'rotation': q, 'extensions': {'ASOBO_unique_id': {'id': 'JW2_Column'}}})
    gl.g['scenes'][0]['nodes'].append(len(gl.g['nodes']) - 1)
    gl.idx['JW2_Column'] = len(gl.g['nodes']) - 1


def column_title(j):
    return 'asjw_%s_col' % j['id'].lower()


def build_column(j, out_dir):
    """The column under a raised walkway copy (A54-A66) as a SimObject of its own, placed on the same spot: if
    it fails to load, the jetway still shows."""
    if j['column'].get('tall'):   # since 2.0.14: the Tall walkway's own column and entry box (still, no bones moved)
        gl = tall_rig(('FIXED',), cab=False)   # no entry box: "try removing ... the white thingy" (user 2026-12-16)
        gl.g.pop('animations', None)
        return save_column(j, out_dir, gl)
    tg, _ = library_glb(j['column']['guid'])
    gl = Gltf.__new__(Gltf)
    asset = json.loads(json.dumps(tg['asset']))
    bb = asset.get('extensions', {}).get('ASOBO_asset_optimized')
    if bb:
        bb['BoundingBoxMin'], bb['BoundingBoxMax'] = [1e9] * 3, [-1e9] * 3
    gl.g = {'asset': asset, 'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [], 'accessors': [],
            'bufferViews': [], 'buffers': [{'byteLength': 0}], 'materials': [], 'textures': [], 'images': [],
            'extensionsUsed': [], 'extensionsRequired': list(tg.get('extensionsRequired', []))}
    gl.bin = bytearray()
    gl.idx = {}
    add_column(gl, j['column'])
    save_column(j, out_dir, gl)


def save_column(j, out_dir, gl):
    obj_dir = os.path.join(out_dir, 'SimObjects', 'Misc', 'ASJW_%s_COL' % j['id'])
    os.makedirs(os.path.join(obj_dir, 'model'))
    os.makedirs(os.path.join(obj_dir, 'texture'))
    jw_dir, _ = find_model(j['model'])
    open(os.path.join(obj_dir, 'texture', 'texture.cfg'), 'w').write(
        '[fltsim]\nfallback.1=..\\..\\%s\\texture\nfallback.2=..\\..\\..\\..\\scenery\\EDDF\\scenery\\TEXTURE\n'
        % os.path.basename(jw_dir))
    gl.save(os.path.join(obj_dir, 'model', 'column.gltf'))
    open(os.path.join(obj_dir, 'model', 'model.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="utf-8" ?>\n<!-- Column of Aerosoft\'s EDDF Tall walkway (%s), cut from the user\'s own '
        'install. Personal use only. -->\n<ModelInfo version="1.1" guid="{%s}">\n\t<LODS>\n'
        '\t\t<LOD MinSize="0" ModelFile="column.gltf"/>\n\t</LODS>\n</ModelInfo>\n' % (j['id'], uuid.uuid4()))
    open(os.path.join(obj_dir, 'model', 'model.CFG'), 'w').write('[models]\nnormal=model.xml\n')
    open(os.path.join(obj_dir, 'sim.cfg'), 'w').write(
        '[fltsim.0]\ntitle=%s\nmodel=\ntexture=\n\n[General]\ncategory=StaticObject\n\n'
        '[Surface]\nIgnoreObjectsCollision=1\n' % column_title(j))


def copy_material(gl, tg, mi, mat_map):
    """Aerosoft's material (with its textures and images) into this model; returns its index here."""
    if mi in mat_map:
        return mat_map[mi]
    # a material of that name already here: use it (the sim refuses a model with two materials of one name -
    # 2.0.8/2.0.9's walkway: "duplicate material name 'EDDF_Jetway_001'")
    name = tg['materials'][mi].get('name')
    have = next((k for k, x in enumerate(gl.g.get('materials', [])) if name is not None and x.get('name') == name), None)
    if have is not None:
        mat_map[mi] = have
        return have
    import copy
    m = copy.deepcopy(tg['materials'][mi])

    def img(i):
        uri = tg['images'][i].get('uri')
        imgs = gl.g.setdefault('images', [])
        for k, im in enumerate(imgs):
            if uri and ntpath.basename(im.get('uri', '')).upper() == ntpath.basename(uri).upper():
                return k
        imgs.append(copy.deepcopy(tg['images'][i]))
        return len(imgs) - 1

    def tex(t):
        src = copy.deepcopy(tg['textures'][t])
        ext = src.get('extensions', {}).get('MSFT_texture_dds')
        if ext is not None:
            ext['source'] = img(ext['source'])
        if 'source' in src:
            src['source'] = img(src['source'])
        src.pop('sampler', None)
        gl.g.setdefault('textures', []).append(src)
        return len(gl.g['textures']) - 1

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k.endswith('Texture') and isinstance(v, dict) and 'index' in v:
                    v['index'] = tex(v['index'])
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(m)
    gl.g['materials'].append(m)
    mat_map[mi] = len(gl.g['materials']) - 1
    for e in tg.get('extensionsUsed', []):
        if e not in gl.g.setdefault('extensionsUsed', []):
            gl.g['extensionsUsed'].append(e)
    return mat_map[mi]


# ------------------------------------------------------------------ Aerosoft's Tall walkway (A54-A66), cut into parts
# Aerosoft's 002_Tall is one solid model with no bones: a high walkway on a column, a straight tunnel, a wheel leg
# and a cab. The installer cuts that mesh (from the user's own model library) into the parts of a jetway rig with the
# node names of Aerosoft's animated jetways, so the rest of this build and the module treat it like any other jetway.
# All numbers in the static model's frame (metres; tunnel along +Z, Y up), measured from the model:
TALL_MODEL = 'EDDF_Jetways_002_Tall'
TALL = {
    'guid': '4c778a72-9731-4fe9-a09b-f7b834837135',
    'rot': 1.5,                  # the tunnel starts here; before it the rotunda, its column and the stub to the pier stay still
    'col_y': 8.5, 'col_z': 3.2,  # the column: below col_y, within col_z of the rotunda (still)
    'side': 3.0,                 # further than this to the side: not part of the walkway (still)
    'cut1': 8.0, 'cut2': 14.0,   # where the bones of tunnel sections 2 and 3 sit (any point on the axis would do)
    'tubes': [[2.0, 15.45], [3.95, 18.65], [7.9, 22.3]],   # Aerosoft modelled three tubes, one inside the other
    'tube_w': [1.125, 1.255],    # (narrow from the rotunda, the middle one, the wide one with leg and cab): a triangle
    'tube_roof': [12.31, 12.5],  # wider / higher than these is of tube 2 / 3, and it must fit in its tube's length
                                 # (2.0.0-2.0.3 cut the tunnel by length and copied ends - "3-4 parts", user 2026-12-15)
    'cab_cut': 24.5,             # the static's cab from here on (door frame, solid canopy) is left out (its round knob stays): the
                                 # walkway gets Aerosoft's own rigged cab instead (cab_src; 2.0.3-2.0.7 cut and moved
                                 # the static's: the skirt "didn't stay attached", the cab "doesn't align" - user 2026-12-15)
    'cab_src': 'EDDF_Jetways_002_v02',   # the jetway whose cab, canopy (bellows, rim, top hood) and their animations it gets
    'cap_drop': 1.0,             # the two brackets on the tunnel above the wheel leg's poles stand 1.0 m above the roof
    'cap_box': [1.30, 16.0, 20.0, 12.65],   # ("floating caps" - user): squashed onto it. Every vertex further out than
    'cap_top': 13.69,            # |x| 1.30, between z 16 and 20, above y 12.65 (the roof is below) goes from 12.65..cap_top
                                 # to 12.65..cap_top - cap_drop, in order (2.0.8-2.0.10 moved them all down 1 m: the parts
                                 # between swapped over and turned inside out, "see-through" - user 2026-12-16)
    'knob_top_y': 12.3,          # the knob's roof (above this) and its box at the side (further out than knob_side)
    'knob_side': 1.8,            # turn with the cab (KNOB, on Pivot)
    'cable_y': 12.6,             # the static's cables on its knob roof are above this (graft_cab's cab has its own)
    'tube_drop': 0.10,           # the tunnel (tubes, its round end, the leg's poles) sits this much lower than in Aerosoft's
                                 # static: it stood 10 cm high at the rotunda and at the cab (user 2026-12-16)
    'leg_z': [16.5, 19.2], 'leg_y': 9.2,   # the wheel leg, below the tunnel: its two poles hang from the tunnel (LEGTOP),
    'pole_y': 2.15, 'wheel_y': 1.11,       # their cross beam follows the ground (LEGBOT) and only the wheel unit below it
                                           # steers (WHEELS); all of it steered before (user test 2026-12-15)
    'drum_r': 1.75, 'box_z': 0.3,          # the rotunda's top turns with the tunnel; only its box to the pier (outside
                                           # drum_r, behind box_z) stays where Aerosoft put it; the bracket under its
    'drum_y': 7.5,                         # mouth (above drum_y, in front of box_z) turns with it
    'floor': 9.55, 'cab_pivot': 23.4, 'cab_front': 26.8, 'leg_at': 17.8, 'leg_low': 2.0,
    'tele': [[5.0, 14.9], [4.5, 13.6]],    # tubes 2 and 3: shortest / longest position (rest: 6.5 / 6.0); longest keeps each
                                           # tube's unglazed back end (tube 2: to 7.0, tube 3: to 11.0) inside the tube before
                                           # (fronts 15.45 / 18.65) - further, the walkway was see-through (user 2026-12-15)
    'wheel_r': 0.5, 'dep_max': 30.0,
    'box_turn': -55.0,           # the box to the pier turned this much (deg, - = clockwise seen from above) on the spot
    'box_pivot': [-1.24, 1.24],  # where it meets the rotunda (rig x, z). 2.0.1-2.0.5 turned it about the rotunda's axis,
                                 # which only moved it round the drum and looked the same - "nothing changed" (user). Before:
                                 # (same sense as 2.0.1's
                                 # -15, "still not straight"; -53 also turned the mouth: "wrong way"; 0 in 2.0.4: "the
                                 # base still needs to turn more" - user 2026-12-15). The mouth turns with the tunnel (DRUM)
}
TALL_PARTS = ['FIXED', 'BOX', 'DRUM', 'A', 'B', 'C', 'LEGTOP', 'LEGBOT', 'WHEELS', 'KNOB']   # (and 'CAB': left out)
TALL_BONE = {'FIXED': 'RIG', 'BOX': 'RIG', 'DRUM': 'Rotation_Base', 'A': 'Bone01', 'B': 'Bone02', 'C': 'Bone03',
             'LEGTOP': 'LegsTop', 'LEGBOT': 'LegsBottom', 'WHEELS': 'Wheel_Ctrl_Orient', 'KNOB': 'Pivot'}


def tall_tube(tri):
    """The tunnel tube (A, B, C) of a triangle (its three points, static frame): by its size, then its length."""
    T = TALL
    mx = max(abs(p[0]) for p in tri); my = max(p[1] for p in tri)
    z0 = min(p[2] for p in tri); z1 = max(p[2] for p in tri)
    k = 3 if mx > T['tube_w'][1] or my > T['tube_roof'][1] else 2 if mx > T['tube_w'][0] or my > T['tube_roof'][0] else 1
    R = T['tubes']
    fits = [j for j in (1, 2, 3) if R[j - 1][0] - 0.1 <= z0 and z1 <= R[j - 1][1] + 0.1]
    if k not in fits:
        if fits:
            k = min(fits, key=lambda j: (abs(j - k), -j))
        else:
            k = max((3, 2, 1), key=lambda j: min(z1, R[j - 1][1]) - max(z0, R[j - 1][0]))
    return 'ABC'[k - 1]


def tri_thin(tri):
    """A long, thin triangle (a cable): longest edge over 1 m, area under 3 cm per metre of it."""
    L = max(math.dist(tri[i], tri[j]) for i in range(3) for j in range(i + 1, 3))
    ab = [tri[1][c] - tri[0][c] for c in range(3)]
    ac = [tri[2][c] - tri[0][c] for c in range(3)]
    cr = [ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]]
    return L > 1.0 and 0.5 * math.sqrt(sum(c * c for c in cr)) / L < 0.03


def tall_parts(c, tri=None):
    """The part a triangle (centroid c, its points tri; static frame) belongs to, as a one-item list."""
    T = TALL
    x, y, z = c
    tri = tri or [c, c, c]
    if z < T['rot'] and y >= T['col_y']:
        return ['BOX'] if math.hypot(x, z) >= T['drum_r'] and z < T['box_z'] else ['DRUM']
    if T['drum_y'] <= y < T['col_y'] and T['box_z'] <= z < T['col_z'] and abs(x) <= T['side']:
        return ['DRUM']
    if abs(x) > T['side'] or z < T['rot'] or (y < T['col_y'] and abs(z) < T['col_z']):
        return ['FIXED']
    if T['leg_z'][0] <= z <= T['leg_z'][1] and y < T['leg_y']:
        return ['LEGTOP'] if y >= T['pole_y'] else ['LEGBOT'] if y >= T['wheel_y'] else ['WHEELS']
    if z >= T['cab_cut']:                # the static's cab: replaced by Aerosoft's rigged one (graft_cab)
        return ['CAB']
    if z >= T['tubes'][2][1] - 0.1:      # the round knob at the tunnel's end: with the wide tube (as Aerosoft's own)
        # but not the static's two cables from the pin on its roof to its (left out) cab: Aerosoft's cab brings its
        # own, which turn with it ("2 lines which should align to the canopy" - user 2026-12-16): long, thin, on the
        # roof, running both across and along
        xs, zs = [p[0] for p in tri], [p[2] for p in tri]
        if min(p[1] for p in tri) > T['cable_y'] and max(xs) - min(xs) > 0.3 and max(zs) - min(zs) > 0.3 \
                and tri_thin(tri):
            return ['CAB']
        # its roof (cut for the static's own cab, with a box on one side) turns with the cab, as the static's own cab
        # stood to it: "the round thing doesn't rotate when turning the head" (user 2026-12-16)
        if min(p[1] for p in tri) >= T['knob_top_y'] or max(abs(p[0]) for p in tri) > T['knob_side']:
            return ['KNOB']
        return ['C']
    return [tall_tube(tri)]


def tall_bones():
    """The rig's nodes (name, parent, translation, rotation), in its own frame: tunnel along +X, Y up."""
    T = TALL
    return [('RIG', None, [0, 0, 0], [0, 0, 0, 1]),
            ('Rotation_Base', 'RIG', [0, 0, 0], [0, 0, 0, 1]),
            ('Bone01', 'Rotation_Base', [T['rot'], T['floor'], 0], [0, 0, 0, 1]),
            ('Bone02', 'Bone01', [T['cut1'] - T['rot'], 0, 0], [0, 0, 0, 1]),
            ('Bone03', 'Bone02', [T['cut2'] - T['cut1'], 0, 0], [0, 0, 0, 1]),
            ('Pivot', 'Bone03', [T['cab_pivot'] - T['cut2'], 0, 0], [0, 0, 0, 1]),
            ('LegsTop', 'Bone03', [T['leg_at'] - T['cut2'], 0, 0], quat(Z, -90)),       # its +X points down
            ('LegsBottom', 'LegsTop', [T['floor'] - T['leg_low'], 0, 0], [0, 0, 0, 1]),
            ('LegsContact', 'LegsBottom', [T['leg_low'], 0, 0], [0, 0, 0, 1]),
            ('Wheel_Ctrl_Orient', 'LegsBottom', [0, 0, 0], [0, 0, 0, 1]),
            ('Wheel_Ctrl_Rotate', 'Wheel_Ctrl_Orient', [0, 0, 0], [0, 0, 0, 1])]


def mat_solve3(m, d):
    """The vector v with (m's 3x3 part) v = d (column-major 4x4 m)."""
    a = [[m[0], m[4], m[8]], [m[1], m[5], m[9]], [m[2], m[6], m[10]]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    out = []
    for c in range(3):
        b = [row[:] for row in a]
        for r in range(3):
            b[r][c] = d[r]
        out.append((b[0][0] * (b[1][1] * b[2][2] - b[1][2] * b[2][1]) - b[0][1] * (b[1][0] * b[2][2] - b[1][2] * b[2][0])
                    + b[0][2] * (b[1][0] * b[2][1] - b[1][1] * b[2][0])) / det)
    return out


def graft_views(gl):
    """The cab model's data blocks (bufferViews), all of them, first in the file, in Aerosoft's order and with their
    names - as in their own jetways (inverse bind matrices at 0, then animation, vertex and index blocks). With them
    in the middle of the file and unnamed (2.0.8) the sim drew nothing of the walkway."""
    src = os.path.join(find_model(TALL['cab_src'])[1], TALL['cab_src'] + '_LOD0.gltf')
    sg = json.load(open(src))
    sb = open(src[:-5] + '.bin', 'rb').read()
    assert not gl.g['bufferViews'], 'the cab data must come first'
    bvmap = {}
    for i, v in enumerate(sg['bufferViews']):
        o = v.get('byteOffset', 0)
        k = gl.add_view(sb[o:o + v['byteLength']])
        for key in ('byteStride', 'target', 'name'):
            if key in v:
                gl.g['bufferViews'][k][key] = v[key]
        bvmap[i] = k
    gl.graft = (sg, sb, bvmap)


def graft_cab(gl):
    """Aerosoft's own cab on the Tall rig (TALL['cab_src'], LOD0): every node below their Pivot - cab, door, glass,
    canopy rim and bellows with their bones, top hood, door contact, lights - with their meshes, materials and skins
    (Aerosoft's skins are bound relative to their joints, Pivot first), and the canopy's animations (Link_*: build_model
    turns them into ours, as on their jetways). Our Pivot takes their Pivot's rest rotation (the cab sits turned at
    rest, as theirs); both pivots are at the door sill, at the cab's turning point."""
    import copy
    sg, sb, bvmap = gl.graft
    SN = sg['nodes']
    spiv = next(i for i, n in enumerate(SN) if n.get('name') == 'Pivot')
    sub, st = [], list(reversed(SN[spiv].get('children', [])))
    while st:
        i = st.pop()
        sub.append(i)
        st += list(reversed(SN[i].get('children', [])))
    tp = gl.idx['Pivot']
    gl.g['nodes'][tp]['rotation'] = [float(v) for v in SN[spiv].get('rotation', [0, 0, 0, 1])]
    # MSFS places a skinned part (canopy rim, bellows, cables) from its skeleton's (Pivot's) own offset to its parent:
    # their points are stored relative to that parent. Pivot gets Aerosoft's offset (15.3 m) and a new parent takes
    # the rest (with our own offset the skirt "floats 3 m to the right" - user 2026-12-16)
    own, theirs = gl.g['nodes'][tp]['translation'], [float(v) for v in SN[spiv].get('translation', [0, 0, 0])]
    pp = next(i for i, n in enumerate(gl.g['nodes']) if tp in n.get('children', []))
    gl.g['nodes'].append({'name': 'JW2_CabSkin', 'translation': [a - b for a, b in zip(own, theirs)], 'children': [tp],
                          'extensions': {'ASOBO_unique_id': {'id': 'JW2_CabSkin'}}})
    kids = gl.g['nodes'][pp]['children']
    kids[kids.index(tp)] = len(gl.g['nodes']) - 1
    gl.idx['JW2_CabSkin'] = len(gl.g['nodes']) - 1
    gl.g['nodes'][tp]['translation'] = theirs
    nmap = {spiv: tp}
    for i in sub:
        assert SN[i].get('name') not in gl.idx, 'cab node %s already in the rig' % SN[i].get('name')
        nmap[i] = len(gl.g['nodes']) + len(nmap) - 1
    accmap, mat_map = {}, {}

    def acc(ai):
        if ai not in accmap:
            a = copy.deepcopy(sg['accessors'][ai])
            a['bufferView'] = bvmap[a['bufferView']]
            gl.g['accessors'].append(a)
            accmap[ai] = len(gl.g['accessors']) - 1
        return accmap[ai]
    new = []
    for i in sub:
        n = copy.deepcopy(SN[i])
        if 'children' in n:
            n['children'] = [nmap[c] for c in n['children']]
        if 'mesh' in n:
            m = copy.deepcopy(sg['meshes'][n['mesh']])
            for p in m['primitives']:
                p['attributes'] = {k: acc(v) for k, v in p['attributes'].items()}
                if 'indices' in p:
                    p['indices'] = acc(p['indices'])
                if 'material' in p:
                    p['material'] = copy_material(gl, sg, p['material'], mat_map)
            gl.g['meshes'].append(m)
            n['mesh'] = len(gl.g['meshes']) - 1
        if 'skin' in n:
            s = copy.deepcopy(sg['skins'][n['skin']])
            assert all(j in nmap for j in s['joints']), 'a cab skin reaches outside the cab'
            s['joints'] = [nmap[j] for j in s['joints']]
            if 'skeleton' in s:
                s['skeleton'] = nmap[s['skeleton']]
            if 'inverseBindMatrices' in s:
                s['inverseBindMatrices'] = acc(s['inverseBindMatrices'])
            gl.g.setdefault('skins', []).append(s)
            n['skin'] = len(gl.g['skins']) - 1
        new.append(n)
    for i, n in zip(sub, new):
        assert len(gl.g['nodes']) == nmap[i]
        gl.g['nodes'].append(n)
        gl.idx[n.get('name')] = nmap[i]
    gl.g['nodes'][tp].setdefault('children', []).extend(nmap[c] for c in SN[spiv].get('children', []))
    for a in sg['animations']:
        if a['name'] not in [s for s, _ in HOOD_SRC]:
            continue
        assert all(c['target']['node'] in nmap for c in a['channels']), 'canopy animation outside the cab'
        gl.g['animations'].append({'name': a['name'],
                                   'samplers': [{'input': acc(s['input']), 'output': acc(s['output']),
                                                 'interpolation': s.get('interpolation', 'LINEAR')} for s in a['samplers']],
                                   'channels': [{'sampler': c['sampler'], 'target': {'node': nmap[c['target']['node']],
                                                                                    'path': c['target']['path']}}
                                                for c in a['channels']]})


def mat_inv_rigid(m):
    """Inverse of a rotation (x uniform scale) + translation matrix (column-major flat 16)."""
    s2 = m[0] * m[0] + m[1] * m[1] + m[2] * m[2]
    r = [0.0] * 16
    for c in range(3):
        for k in range(3):
            r[c * 4 + k] = m[k * 4 + c] / s2
    for k in range(3):
        r[12 + k] = -sum(r[c * 4 + k] * m[12 + c] for c in range(3))
    r[15] = 1.0
    return r


def mat_trs(m):
    """Translation, rotation (quaternion), uniform scale of a rigid matrix."""
    s = math.sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2])
    R = [[m[c * 4 + k] / s for c in range(3)] for k in range(3)]   # R[row][col]
    tr = R[0][0] + R[1][1] + R[2][2]
    if tr > 0:
        w = math.sqrt(1 + tr) * 2
        q = [(R[2][1] - R[1][2]) / w, (R[0][2] - R[2][0]) / w, (R[1][0] - R[0][1]) / w, w / 4]
    elif R[0][0] > R[1][1] and R[0][0] > R[2][2]:
        w = math.sqrt(1 + R[0][0] - R[1][1] - R[2][2]) * 2
        q = [w / 4, (R[0][1] + R[1][0]) / w, (R[0][2] + R[2][0]) / w, (R[2][1] - R[1][2]) / w]
    elif R[1][1] > R[2][2]:
        w = math.sqrt(1 + R[1][1] - R[0][0] - R[2][2]) * 2
        q = [(R[0][1] + R[1][0]) / w, w / 4, (R[1][2] + R[2][1]) / w, (R[0][2] - R[2][0]) / w]
    else:
        w = math.sqrt(1 + R[2][2] - R[0][0] - R[1][1]) * 2
        q = [(R[0][2] + R[2][0]) / w, (R[1][2] + R[2][1]) / w, w / 4, (R[1][0] - R[0][1]) / w]
    return [m[12], m[13], m[14]], q, s


def tall_rig(parts=None, cab=True):
    """Aerosoft's Tall walkway (from the user's model library) as a jetway rig: a glTF (Gltf object) with the bones of
    tall_bones() and its triangles under them (tall_parts), in Asobo's optimized layout like Aerosoft's own models:
    per part and source mesh one interleaved vertex list (the vertices copied byte for byte) and one 16-bit index list.
    Each part's mesh hangs in a node of its own below its bone, placed so that at rest everything is where it was."""
    import copy
    tg, tb = library_glb(TALL['guid'])
    nodes = tg['nodes']
    par = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def wmat(i):   # a source node's matrix in the static's frame
        n = nodes[i]
        m = trs_mat(n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1]), n.get('scale', [1, 1, 1]))
        return mat_mul(wmat(par[i]), m) if i in par else m
    MR = trs_mat([0, 0, 0], quat(Y, 90), [1, 1, 1])               # static frame -> rig frame: +Z (tunnel) -> +X
    out = {k: copy.deepcopy(tg[k]) for k in ('asset', 'materials', 'textures', 'images', 'samplers', 'extensionsUsed',
                                            'extensionsRequired') if k in tg}
    out.update({'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [], 'meshes': [], 'accessors': [], 'bufferViews': [],
                'buffers': [{'byteLength': 0}], 'animations': []})
    gl = Gltf.__new__(Gltf)
    gl.g, gl.bin, gl.idx = out, bytearray(), {}
    bw = {}
    for name, parent, t, r in tall_bones():
        gl.g['nodes'].append({'name': name, 'translation': [float(v) for v in t], 'rotation': [float(v) for v in r],
                              'extensions': {'ASOBO_unique_id': {'id': name}}})
        gl.idx[name] = len(gl.g['nodes']) - 1
        if parent:
            gl.g['nodes'][gl.idx[parent]].setdefault('children', []).append(gl.idx[name])
        bw[name] = mat_mul(bw[parent], trs_mat(t, r, [1, 1, 1])) if parent else trs_mat(t, r, [1, 1, 1])

    def read(ai):
        a = tg['accessors'][ai]; bv = tg['bufferViews'][a['bufferView']]
        c = _COMP[a['componentType']]; n = _NCOMP[a['type']]
        st = bv.get('byteStride', n * struct.calcsize(c)); off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [struct.unpack_from('<%d%s' % (n, c), tb, off + k * st) for k in range(a['count'])]
    if cab:
        graft_views(gl)
    lo, hi = [1e9] * 3, [-1e9] * 3
    holders = []
    for part in parts or TALL_PARTS:
        for si, sn in enumerate(nodes):
            if 'mesh' not in sn and 'extensions' not in sn:
                continue
            W = wmat(si)
            turn = trs_mat([0, 0, 0], [0, 0, 0, 1], [1, 1, 1])
            if part == 'BOX':          # turned on the spot where it meets the rotunda
                bp = TALL['box_pivot']
                turn = mat_mul(trs_mat([bp[0], 0, bp[1]], quat(Y, TALL['box_turn']), [1, 1, 1]),
                               trs_mat([-bp[0], 0, -bp[1]], [0, 0, 0, 1], [1, 1, 1]))
            elif part in ('A', 'B', 'C', 'LEGTOP', 'KNOB'):   # the tunnel a little lower
                turn = trs_mat([0, -TALL['tube_drop'], 0], [0, 0, 0, 1], [1, 1, 1])
            H = mat_mul(mat_inv_rigid(bw[TALL_BONE[part]]), mat_mul(turn, mat_mul(MR, W)))
            name = 'JW2_%s_%s' % (part, sn.get('name', si))
            if 'mesh' not in sn:       # a light: with the part it stands in
                if tall_parts([W[12], W[13], W[14]])[0] != part:
                    continue
                t, q, sc = mat_trs(H)
                holders.append((part, {'name': name, 'translation': t, 'rotation': q, 'extensions': copy.deepcopy(sn['extensions'])}))
                continue
            src = tg['meshes'][sn['mesh']]['primitives']
            attrs0 = src[0]['attributes']
            assert all(p['attributes'] == attrs0 for p in src), 'unexpected Aerosoft walkway model'
            pos = read(attrs0['POSITION'])
            kept = []
            for p in src:
                idx = [v[0] for v in read(p['indices'])]
                ap = p.get('extras', {}).get('ASOBO_primitive', {})
                if 'PrimitiveCount' in ap:
                    st = ap.get('StartIndex', 0)
                    idx = idx[st:st + 3 * ap['PrimitiveCount']]
                bv0 = ap.get('BaseVertexIndex', 0)
                keep = []
                for k in range(0, len(idx) - 2, 3):
                    tri = [idx[k] + bv0, idx[k + 1] + bv0, idx[k + 2] + bv0]
                    pts = [[W[a] * pos[v][0] + W[4 + a] * pos[v][1] + W[8 + a] * pos[v][2] + W[12 + a] for a in range(3)] for v in tri]
                    c = [sum(p[a] for p in pts) / 3 for a in range(3)]
                    if part in tall_parts(c, pts):
                        keep += tri
                if keep:
                    kept.append((p, keep))
            if not kept:
                continue
            used = sorted({v for _, k in kept for v in k}); remap = {v: k for k, v in enumerate(used)}
            assert len(used) < 65536
            pa = tg['accessors'][attrs0['POSITION']]
            vbv = tg['bufferViews'][pa['bufferView']]
            stride = vbv['byteStride']
            base = pa.get('byteOffset', 0)        # this mesh's vertices in the model's shared vertex list
            voff = vbv.get('byteOffset', 0) + base
            vdata = bytearray(b''.join(tb[voff + v * stride:voff + (v + 1) * stride] for v in used))
            vals = [list(pos[v]) for v in used]
            cx, cz0, cz1, cy = TALL['cap_box']
            pa_rel = pa.get('byteOffset', 0) - base
            assert pa['componentType'] == 5126
            for k, v in enumerate(vals):   # the columns' caps lowered to the roof
                p = [W[a] * v[0] + W[4 + a] * v[1] + W[8 + a] * v[2] + W[12 + a] for a in range(3)]
                if abs(p[0]) > cx and cz0 <= p[2] <= cz1 and p[1] > cy:
                    s = (TALL['cap_top'] - TALL['cap_drop'] - cy) / (TALL['cap_top'] - cy)
                    d = mat_solve3(W, [0, (p[1] - cy) * (s - 1), 0])
                    vals[k] = [v[a] + d[a] for a in range(3)]
                    struct.pack_into('<3f', vdata, k * stride + pa_rel, *vals[k])
            vview = gl.add_view(bytes(vdata))
            gl.g['bufferViews'][vview].update({'byteStride': stride, 'target': 34962})
            attrs = {}
            for an, ai in attrs0.items():
                a = tg['accessors'][ai]
                acc = {'bufferView': vview}
                rel = a.get('byteOffset', 0) - base   # the attribute's place in the vertex
                assert a['bufferView'] == pa['bufferView'] and 0 <= rel < stride, 'unexpected Aerosoft walkway model'
                if rel:
                    acc['byteOffset'] = rel
                acc.update({'componentType': a['componentType'], 'count': len(used), 'type': a['type']})
                if a.get('normalized'):
                    acc['normalized'] = True
                if an == 'POSITION':
                    acc['min'] = [min(v[i] for v in vals) for i in range(3)]
                    acc['max'] = [max(v[i] for v in vals) for i in range(3)]
                gl.g['accessors'].append(acc)
                attrs[an] = len(gl.g['accessors']) - 1
            ind = [remap[v] for _, k in kept for v in k]
            iview = gl.add_view(struct.pack('<%dH' % len(ind), *ind))
            gl.g['bufferViews'][iview]['target'] = 34963
            gl.g['accessors'].append({'bufferView': iview, 'componentType': 5123, 'count': len(ind), 'type': 'SCALAR'})
            iacc = len(gl.g['accessors']) - 1
            prims, start = [], 0
            for p, keep in kept:
                ap = p.get('extras', {}).get('ASOBO_primitive', {})
                info = {'PrimitiveCount': len(keep) // 3}
                if start:
                    info['StartIndex'] = start
                info['VertexType'] = ap.get('VertexType', 'VTX')
                info['VertexVersion'] = ap.get('VertexVersion', 2)
                prim = {'attributes': dict(attrs), 'indices': iacc, 'mode': 4, 'extras': {'ASOBO_primitive': info}}
                if 'material' in p:
                    prim['material'] = p['material']
                prims.append(prim)
                start += len(keep)
            gl.g['meshes'].append({'name': name, 'primitives': prims})
            t, q, sc = mat_trs(H)
            nd = {'name': name, 'mesh': len(gl.g['meshes']) - 1, 'translation': t, 'rotation': q}
            if abs(sc - 1) > 1e-6:
                nd['scale'] = [sc, sc, sc]
            holders.append((part, nd))
            for v in vals:      # the model's bounding box: every vertex at rest, in the rig's frame
                w = mat_mul(turn, mat_mul(MR, W))
                for a in range(3):
                    x = w[a] * v[0] + w[4 + a] * v[1] + w[8 + a] * v[2] + w[12 + a]
                    lo[a] = min(lo[a], x); hi[a] = max(hi[a], x)
    for part, nd in holders:
        nd['extensions'] = dict(nd.get('extensions', {}), ASOBO_unique_id={'id': nd['name']})
        gl.g['nodes'].append(nd)
        gl.idx[nd['name']] = len(gl.g['nodes']) - 1
        gl.g['nodes'][gl.idx[TALL_BONE[part]]].setdefault('children', []).append(len(gl.g['nodes']) - 1)
    if cab:
        graft_cab(gl)
    # bounding box: the parts at rest, and room for them to move (swing, extend, tilt)
    reach = hi[0] + TALL['tele'][0][1] + TALL['tele'][1][1]
    bb = gl.g['asset'].setdefault('extensions', {}).setdefault('ASOBO_asset_optimized', {})
    bb['BoundingBoxMin'] = [-reach, lo[1] - 4.0, -reach]
    bb['BoundingBoxMax'] = [reach, hi[1] + 4.0, reach]
    return gl


def find_model(model):
    for d in JW_DIRS:
        p = os.path.join(d, 'model.' + model)
        if os.path.isdir(p):
            return d, p
    sys.exit('model %s not found in %s' % (model, JW_DIRS))


def model_xmls(jw_dir, src):
    """The model's own XML, its animations_*.xml (IK limits) and behaviors_*.xml (canopy, wheel)."""
    name = next(f for f in os.listdir(src) if f.endswith('.xml'))
    xml = open(os.path.join(src, name), encoding='utf-8', errors='replace').read()
    an = open(os.path.join(jw_dir, xml.split('Include File=".\\..\\')[1].split('"')[0]), encoding='utf-8', errors='replace').read()
    be = open(os.path.join(jw_dir, xml.split('IncludeBase File=".\\..\\')[1].split('"')[0]), encoding='utf-8', errors='replace').read()
    lods = [(p.split('MinSize="')[1].split('"')[0], p.split('ModelFile="')[1].split('"')[0]) for p in xml.split('<LOD ')[1:]]
    tele = []                                      # telescope sections: (min, max) in file order
    for blk in an.split('<IKConstraint>')[1:]:
        node = blk.split('<Node>')[1].split('</Node>')[0]
        if '<X ' in blk and not node.startswith('Legs'):
            tele.append((float(blk.split('<X ')[1].split('min="')[1].split('"')[0]),
                         float(blk.split('<X ')[1].split('max="')[1].split('"')[0])))
    # Terminal 3 jetways: Aerosoft's telescope limits are short (made for narrow-bodies); at the user's request they
    # may extend 1.5x as far, so wide-bodies get both jetways (J6: the A380's L1 was 4.2 m beyond J6S's 16.6 m)
    if os.path.basename(jw_dir).endswith('_T3'):
        tele = [(mn, mx * T3_OVEREXT) for mn, mx in tele]
    xmax = {'tele': tele}

    def tmpl(name, tag):
        blk = be.split('Name="%s"' % name)[1].split('</UseTemplate>')[0]
        return float(blk.split('<%s>' % tag)[1].split('</%s>' % tag)[0])
    return lods, xmax, {'dep_max_l': tmpl('ASOBO_Jetway_Hood_Left_Deployment', 'MAX_ANGLE'),
                        'dep_max_r': tmpl('ASOBO_Jetway_Hood_Right_Deployment', 'MAX_ANGLE'),
                        'wheel_r': tmpl('ASOBO_Jetway_Wheel_Roll', 'WHEEL_RADIUS')}


BONES = {'tilt': ('Bone01', 'BridgeA'), 'ext2': ('Bone02', 'BridgeB'), 'ext3': ('Bone03', 'BridgeC')}


class Gltf:
    def bone(self, key):   # None: the model has no such bone (Terminal 3 jetways with one telescope section)
        return next((n for n in BONES[key] if n in self.idx), None)

    def __init__(self, path):
        self.g = json.load(open(path))
        self.bin = bytearray(open(path[:-5] + '.bin', 'rb').read())
        self.idx = {n.get('name'): i for i, n in enumerate(self.g['nodes'])}

    def node(self, name):
        return self.g['nodes'][self.idx[name]]

    def rest_r(self, name):
        return self.node(name).get('rotation', [0, 0, 0, 1])

    def rest_t(self, name):
        return self.node(name).get('translation', [0, 0, 0])

    def world(self):
        nodes, par, memo = self.g['nodes'], {}, {}
        for i, n in enumerate(nodes):
            for c in n.get('children', []):
                par[c] = i

        def w(i):   # (position, rotation, uniform scale) in model space; the rig root is scaled (0.85, seen live)
            if i not in memo:
                n = nodes[i]
                t, r = n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1])
                sc = n.get('scale', [1, 1, 1])
                uneven = max(sc) - min(sc) > 1e-4        # (decorative nodes in some models; never on the measured bones)
                if i in par:
                    pt, pr, ps = w(par[i])
                    memo[i] = ([a + b for a, b in zip(pt, qrot(pr, [ps * x for x in t]))], qmul(pr, r),
                               None if uneven or ps is None else ps * sc[0])
                else:
                    memo[i] = (list(t), list(r), None if uneven else sc[0])
            return memo[i]
        return {nodes[i].get('name'): w(i) for i in range(len(nodes))}

    def add_view(self, data):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        self.g['bufferViews'].append({'buffer': 0, 'byteOffset': off, 'byteLength': len(data)})
        return len(self.g['bufferViews']) - 1

    def add_accessor(self, values, kind):
        flat = [x for v in values for x in (v if isinstance(v, (list, tuple)) else [v])]
        acc = {'bufferView': self.add_view(struct.pack('<%df' % len(flat), *flat)), 'componentType': 5126,
               'count': len(values), 'type': kind}
        if kind == 'SCALAR':
            acc['min'], acc['max'] = [min(flat)], [max(flat)]
        self.g['accessors'].append(acc)
        return len(self.g['accessors']) - 1

    def add_anim(self, name, node, path, frames):
        kind = 'VEC4' if path == 'rotation' else 'VEC3'
        smp = {'input': self.add_accessor([v / 100 * T_END for v, _ in frames], 'SCALAR'),
               'output': self.add_accessor([x for _, x in frames], kind), 'interpolation': 'LINEAR'}
        self.g['animations'].append({'name': name, 'samplers': [smp],
                                     'channels': [{'sampler': 0, 'target': {'node': self.idx[node], 'path': path}}]})

    def insert_parent(self, child, new_name):
        """A new node between child and its parent, with no transform of its own: the child keeps its translation
        (Aerosoft's 002 / Terminal 3 skinned parts are anchored to Pivot - moving Pivot's offset into a parent node
        left the canopy rim and bellows floating metres away, seen at A50 / A52)."""
        ci = self.idx[child]
        par = next(i for i, n in enumerate(self.g['nodes']) if ci in n.get('children', []))
        self.g['nodes'].append({'name': new_name, 'children': [ci], 'extensions': {'ASOBO_unique_id': {'id': new_name}}})
        ni = len(self.g['nodes']) - 1
        kids = self.g['nodes'][par]['children']
        kids[kids.index(ci)] = ni
        self.idx[new_name] = ni
        # MSFS builds a skinned mesh's bone hierarchy from the skin's joint list: a node that is not a joint is
        # skipped there, so skinned parts below it did not follow its animation (the canopy bars / cables of the
        # cab did not level with the cab and hung or stuck out when docked, seen at B45 and many others). Make the
        # new node a joint, just before the child, in every skin that has the child.
        # (only where the old parent is a joint too: where the child is the skin's first joint, the sim takes its
        # whole node chain - Aerosoft's 002 / Terminal 3 canopy skins - and nothing changes there)
        for skin in self.g.get('skins', []):
            if ci not in skin['joints'] or par not in skin['joints']:
                continue
            pos = skin['joints'].index(ci)
            ibm = self.read_acc(skin['inverseBindMatrices'])
            # new node world = child world * (child local)^-1  ->  its inverse bind = child local * child inverse bind
            n = self.g['nodes'][ci]
            ibm.insert(pos, mat_mul(trs_mat(n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1]),
                                            n.get('scale', [1, 1, 1])), ibm[pos]))
            skin['joints'].insert(pos, ni)
            skin['inverseBindMatrices'] = self.add_accessor(ibm, 'MAT4')
            si = self.g['skins'].index(skin)
            done = set()
            for nd in self.g['nodes']:
                if nd.get('skin') != si or 'mesh' not in nd:
                    continue
                for prim in self.g['meshes'][nd['mesh']]['primitives']:
                    for attr in ('JOINTS_0', 'JOINTS_1'):
                        a = prim['attributes'].get(attr)
                        if a is None or a in done:
                            continue
                        done.add(a)
                        self.shift_joints(a, pos)

    def read_acc(self, i):
        a = self.g['accessors'][i]
        bv = self.g['bufferViews'][a['bufferView']]
        n = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        st = bv.get('byteStride', 4 * n)
        return [list(struct.unpack_from('<%df' % n, self.bin, off + k * st)) for k in range(a['count'])]

    def shift_joints(self, i, pos):
        """Vertex joint indices from pos on, one up (a joint was inserted at pos)."""
        a = self.g['accessors'][i]
        bv = self.g['bufferViews'][a['bufferView']]
        fmt = {5121: 'B', 5123: 'H'}[a['componentType']]
        size = struct.calcsize(fmt)
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        st = bv.get('byteStride', 4 * size)
        for k in range(a['count']):
            p = off + k * st
            v = list(struct.unpack_from('<4' + fmt, self.bin, p))
            v = [x + 1 if x >= pos else x for x in v]
            assert max(v) < (256 if fmt == 'B' else 65536), 'too many joints'
            struct.pack_into('<4' + fmt, self.bin, p, *v)

    def save(self, path):
        base = os.path.basename(path)[:-5]
        self.g['buffers'][0]['byteLength'] = len(self.bin)
        self.g['buffers'][0]['uri'] = base + '.bin'
        json.dump(self.g, open(path, 'w'))
        open(path[:-5] + '.bin', 'wb').write(self.bin)


def geometry(gl, xmax, beh):
    """The jetway's measurements for the controller (metres, model axes: +X = tunnel at rest, Y up).
    Measured on the unmodified model, rest pose."""
    W = gl.world()
    b1n, b2n, b3n = gl.bone('tilt'), gl.bone('ext2'), gl.bone('ext3')
    for n in [x for x in ('Rotation_Base', b1n, b2n, b3n) if x]:
        r = gl.rest_r(n)
        assert abs(r[3]) > 0.9999, 'rest rotation on %s - geometry assumes none' % n
    rb, b1 = W['Rotation_Base'][0], W[b1n][0]
    S = W[b1n][2]                                  # scale of the tunnel's frame (Aerosoft: the RIG root, 0.85)
    t2, t3, tp = gl.rest_t(b2n), gl.rest_t(b3n) if b3n else [0.0, 0.0, 0.0], gl.rest_t('Pivot')
    if 'JW2_CabSkin' in gl.idx:   # the Tall walkway: Pivot's offset from Bone03 split over JW2_CabSkin (graft_cab)
        tp = [a + b for a, b in zip(tp, gl.rest_t('JW2_CabSkin'))]
    tele = xmax['tele']
    (m2, x2), (m3, x3) = tele[0], (tele[1] if len(tele) > 1 and b3n else (t3[0], t3[0]))
    for n in [x for x in ('Rotation_Base', b1n, b2n, b3n, 'Pivot', 'DoorContact', 'LegsTop', 'LegsBottom', 'LegsContact') if x]:
        assert W[n][2] is not None, 'uneven scale above %s - geometry assumes an even scale' % n
    pw, cw = W['Pivot'][0], W['DoorContact'][0]
    cv = [c - p for c, p in zip(cw, pw)]          # pivot -> door contact, cab at rest (model space, metres)
    lt, lb, lc = gl.rest_t('LegsTop'), gl.rest_t('LegsBottom'), gl.rest_t('LegsContact')
    # every value in metres in the sim (model space); the L:var ranges are in the nodes' own units (x S)
    g = {
        'scale': S,
        'axis_x': rb[0], 'axis_z': rb[2],          # rotunda axis (should be the origin)
        'h1': b1[1],                               # tilt pivot (Bone01): height
        'p0': math.hypot(b1[0] - rb[0], b1[2] - rb[2]),  # and distance from the rotunda axis
        'e2_rest': t2[0] * S, 'e3_rest': t3[0] * S, 'e2_max': x2 * S, 'e3_max': x3 * S,
        'e2_min': m2 * S, 'e3_min': m3 * S,
        'piv_x': tp[0] * S, 'piv_dy': (t2[1] + t3[1] + tp[1]) * S,   # cab pivot: tunnel length = e2 + e3 + piv_x
        'cab_fwd': math.hypot(cv[0], cv[2]),       # door contact: horizontal distance from the cab pivot
        'cab_dir0': math.degrees(math.atan2(cv[2], cv[0])),  # its direction at rest (deg from the tunnel, +Z side)
        'cab_dy': cv[1],                           # its height above the cab pivot
        'leg_x': lt[0] * S, 'leg_dy': (t2[1] + t3[1] + lt[1]) * S,   # wheel leg top on Bone03 (along, on the axis)
        'leg_rest': lb[0] * S, 'leg_contact': lc[0] * S,   # leg length (LegsBottom X) at rest; LegsContact below it
        'dep_max_l': beh['dep_max_l'], 'dep_max_r': beh['dep_max_r'], 'wheel_r': beh['wheel_r'],
    }
    # checks: at rest the wheel touches the ground, and the cab pivot is where the model has it
    g['ground_check'] = round(g['h1'] + g['leg_dy'] - g['leg_rest'] - g['leg_contact'], 3)   # raised jetways: = the raise
    L0 = g['e2_rest'] + g['e3_rest'] + g['piv_x']
    g['pivot_check'] = round(math.hypot(g['p0'] + L0 - pw[0], g['h1'] + g['piv_dy'] - pw[1]), 3)
    return g


# extra retraction (m) below the rest for these models: the telescope may slide this much further in than
# Aerosoft's own animation (A69: a 747-8i's L1 was closer than the 002's shortest tunnel). Aerosoft's 002_short
# static is the 002 with its tunnel exactly this much further in, so the model looks right that short.
RETRACT_EXTRA = {'EDDF_Jetways_002_v02': 3.676, 'EDDF_Jetways_002_v03': 3.676}


def lo_m(j):
    """How far below the rest the telescope animation starts (m): a shortened jetway's shortening, else the
    model's extra retraction."""
    return j.get('shorten_m', 0) or RETRACT_EXTRA.get(j['model'], 0)


def tele_lo(gl, ext_max, shorten_m, floor0=False):
    """Lower end of each telescope animation (model units): 0, or for a shortened jetway (Aerosoft's 002_short)
    the rest translation minus that section's share of the shortening (shared like the sections' ranges)."""
    lo = {'ext2': 0.0, 'ext3': 0.0}
    if shorten_m:
        S = gl.world()[gl.bone('tilt')][2]
        tot = ext_max['ext2'] + ext_max['ext3']
        for k in lo:
            lo[k] = gl.rest_t(gl.bone(k))[0] - shorten_m / S * ext_max[k] / tot
            if floor0:      # extra retraction: never less than the model's own range (which starts at 0)
                lo[k] = min(0.0, lo[k])
    return lo


def build_model(gl, ext_max, lo=None):
    lo = lo or {'ext2': 0.0, 'ext3': 0.0}
    """Add our animations to one LOD. Returns the parked L:var values."""
    gl.insert_parent('Pivot', 'JW2_CabLevel')
    gl.add_anim('JW2_ROT', 'Rotation_Base', 'rotation',
                [(v, qmul(quat(Y, (v - 50) / 50 * ROT_RANGE), gl.rest_r('Rotation_Base'))) for v in range(0, 101, 5)])
    b1n = gl.bone('tilt')
    gl.add_anim('JW2_TILT', b1n, 'rotation',
                [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), gl.rest_r(b1n))) for v in range(0, 101, 10)])
    # keep the cab level: JW2_CabLevel turns around the cab pivot (Pivot's position P): rotation R plus the shift
    # P - R P, in one animation (two channels)
    P = gl.rest_t('Pivot')
    lev = [(v, quat(Z, (v - 50) / 50 * TILT_RANGE)) for v in range(0, 101, 10)]
    gl.add_anim('JW2_CABLEVEL', 'JW2_CabLevel', 'rotation', lev)
    tr = [(v, [a - b for a, b in zip(P, qrot(q, P))]) for v, q in lev]
    an = gl.g['animations'][-1]
    an['samplers'].append({'input': an['samplers'][0]['input'], 'output': gl.add_accessor([x for _, x in tr], 'VEC3'),
                           'interpolation': 'LINEAR'})
    an['channels'].append({'sampler': 1, 'target': {'node': gl.idx['JW2_CabLevel'], 'path': 'translation'}})
    gl.add_anim('JW2_LEGLEVEL', 'LegsTop', 'rotation',
                [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), gl.rest_r('LegsTop'))) for v in range(0, 101, 10)])
    rest = {}
    for an, key, lv in (('JW2_EXT2', 'ext2', 'EXT2'), ('JW2_EXT3', 'ext3', 'EXT3')):
        node = gl.bone(key)
        if node is None or ext_max[key] <= 0:      # one-section jetway: nothing to telescope here
            rest[lv] = 0
            continue
        t = gl.rest_t(node)
        a, b = lo[key], ext_max[key]
        gl.add_anim(an, node, 'translation', [(v, [a + v / 100 * (b - a), t[1], t[2]]) for v in (0, 100)])
        rest[lv] = round((t[0] - a) / (b - a) * 100, 3)
    gl.add_anim('JW2_CAB', 'Pivot', 'rotation',
                [(v, qmul(quat(Y, (v - 50) / 50 * CAB_RANGE), gl.rest_r('Pivot'))) for v in range(0, 101, 5)])
    t = gl.rest_t('LegsBottom')
    gl.add_anim('JW2_LEG', 'LegsBottom', 'translation',
                [(v, [LEG_MIN + v / 100 * (LEG_MAX - LEG_MIN), t[1], t[2]]) for v in (0, 100)])
    rest['LEG'] = round((t[0] - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100, 3)
    gl.add_anim('JW2_WHEEL_STEER', 'Wheel_Ctrl_Orient', 'rotation',
                [(v, qmul(quat(X, (v - 50) / 50 * 90), gl.rest_r('Wheel_Ctrl_Orient'))) for v in range(0, 101, 5)])
    # the wheels roll about their axle: the leg frame's Z (as on Aerosoft's 001-004 jetways), in the wheel's own frame -
    # Terminal 3's wheel bone sits turned 90 deg, so its own Z ran along the tunnel and the wheels tumbled (J7, user)
    par = {c: i for i, n in enumerate(gl.g['nodes']) for c in n.get('children', [])}

    def wrot(i):
        r = gl.g['nodes'][i].get('rotation', [0, 0, 0, 1])
        return qmul(wrot(par[i]), r) if i in par else r
    po, pr = wrot(par[gl.idx['Wheel_Ctrl_Orient']]), wrot(gl.idx['Wheel_Ctrl_Rotate'])
    axle = [round(a, 6) for a in qrot([-pr[0], -pr[1], -pr[2], pr[3]], qrot(po, Z))]
    gl.add_anim('JW2_WHEEL_ROLL', 'Wheel_Ctrl_Rotate', 'rotation',
                [(v, qmul(gl.rest_r('Wheel_Ctrl_Rotate'), quat(axle, (v - 50) * 36.0))) for v in range(0, 101, 1)])
    for src, _ in HOOD_SRC:
        a = next((x for x in gl.g['animations'] if x['name'] == src), None)
        if a is None:   # Aerosoft's P3_006 LOD0 has no Link_Horizontal_Top: that part stays still in this LOD
            print('    note: %s has no %s - skipped in this LOD' % (gl.g['asset'].get('generator', '')[:0] or 'model', src))
            continue
        t_max = max(gl.g['accessors'][s['input']]['max'][0] for s in a['samplers'])
        samplers = []
        rot = {c['sampler'] for c in a['channels'] if c['target']['path'] == 'rotation'}
        for si, s in enumerate(a['samplers']):
            acc = gl.g['accessors'][s['input']]
            bv = gl.g['bufferViews'][acc['bufferView']]
            off = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
            times = struct.unpack_from('<%df' % acc['count'], gl.bin, off)
            out = s['output']
            if si in rot:
                # rotation keys made continuous: Aerosoft's 002 bellows bones flip a quaternion's sign between two
                # keys (same rotation); interpolated in between it collapses and the bellows floats metres away (seen at A50)
                oa = gl.g['accessors'][out]
                obv = gl.g['bufferViews'][oa['bufferView']]
                oo = obv.get('byteOffset', 0) + oa.get('byteOffset', 0)
                st = obv.get('byteStride', 16)
                q = [list(struct.unpack_from('<4f', gl.bin, oo + k * st)) for k in range(oa['count'])]
                flipped = False
                for k in range(1, len(q)):
                    if sum(x * y for x, y in zip(q[k - 1], q[k])) < 0:
                        q[k] = [-x for x in q[k]]
                        flipped = True
                if flipped:
                    out = gl.add_accessor(q, 'VEC4')
            samplers.append({'input': gl.add_accessor([x / t_max * T_END for x in times], 'SCALAR'),
                             'output': out, 'interpolation': s.get('interpolation', 'LINEAR')})
        gl.g['animations'].append({'name': 'JW2_' + src.upper(), 'channels': [dict(c) for c in a['channels']],
                                   'samplers': samplers})
    rest.update({'ROT': 50, 'TILT': 50, 'TILT_INV': 50, 'CAB': 50, 'WHEEL_STEER': 50, 'WHEEL_ROLL': 50})
    for _, h in HOOD_SRC:
        rest[h] = 0
    rest['HOOD_TOP_H'] = rest['HOOD_TOP_V'] = 50   # Aerosoft's top-hood animations: rest is the middle
    return rest


def smooth(lv, anim, var, speed):
    return f'''		<UseTemplate Name="ASOBO_SimObject_Smooth_VarEvolution">
			<ANIM_NAME>{anim}</ANIM_NAME>
			<VAR_TARGET>L:{lv}{var}, number</VAR_TARGET>
			<VAR_CURRENT>O:XMLVAR_{anim}_CUR</VAR_CURRENT>
			<MIN_POSITION>0</MIN_POSITION>
			<MAX_POSITION>100</MAX_POSITION>
			<SPEED>{speed}</SPEED>
			<ANIMATION_BASE_CODE>(L:{lv}SNAP, number) 1 == if{{ (L:{lv}{var}, number) (&gt;O:XMLVAR_{anim}_CUR) }}</ANIMATION_BASE_CODE>
		</UseTemplate>'''


RAISED_HOSES = {'x': [16.3, 21.45], 'z': [-1.8, 1.25], 'y_below': 4.5}   # 002_v02's two air-con hoses (model space)
# its air-con pipe along the tunnel's left side and the brackets holding it ("also remove the pipe and support beams" -
# user 2026-12-16): every connected piece of the tunnel meshes lying wholly in this box and reaching out past z_out
RAISED_PIPE = {'x': [1.0, 17.5], 'y': [3.75, 5.35], 'z_max': -0.8, 'z_out': -1.4,
               'z_far': -2.4}   # (or reaching out past z_far at all: the brackets' arms under the floor)


def raised_tweaks(gl, raise_m):
    """The walkway copies at A54-A66 (002_v02 raised 4.29 m): the wheel leg's two posts made that much longer, so
    they still reach the tunnel ("it is too short" - user 2026-12-16), and the air-con hoses under the tunnel's end
    left out ("remove the airco hoses"; their triangles made empty)."""
    nodes = gl.g['nodes']
    par = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def wm(i):
        n = nodes[i]
        m = trs_mat(n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1]), n.get('scale', [1, 1, 1]))
        return mat_mul(wm(par[i]), m) if i in par else m
    done = set()
    for i, n in enumerate(nodes):
        name = n.get('name', '')
        beam, bridge = name.startswith('BeamCenter_low'), name.startswith('BridgeC01_low')
        tunnel = name.startswith(('BridgeA01_low', 'BridgeB01_low', 'BridgeC01_low'))
        if 'mesh' not in n or 'skin' in n or not (beam or tunnel):
            continue
        M = wm(i)
        for p in gl.g['meshes'][n['mesh']]['primitives']:
            pa = gl.g['accessors'][p['attributes']['POSITION']]
            pv = gl.g['bufferViews'][pa['bufferView']]
            st, off = pv.get('byteStride', 12), pv.get('byteOffset', 0) + pa.get('byteOffset', 0)
            if beam and p['attributes']['POSITION'] not in done:   # the posts' tops (above 3 m on the leg) moved up
                done.add(p['attributes']['POSITION'])
                up = mat_solve3(M, [0, 1, 0])
                ul = math.sqrt(sum(c * c for c in up))
                d = mat_solve3(M, [0, raise_m, 0])
                for k in range(pa['count']):
                    v = list(struct.unpack_from('<3f', gl.bin, off + k * st))
                    if sum(v[c] * up[c] for c in range(3)) / ul > 3.0:
                        struct.pack_into('<3f', gl.bin, off + k * st, *[v[c] + d[c] for c in range(3)])
                vals = [struct.unpack_from('<3f', gl.bin, off + k * st) for k in range(pa['count'])]
                pa['min'] = [min(v[c] for v in vals) for c in range(3)]
                pa['max'] = [max(v[c] for v in vals) for c in range(3)]
            if tunnel:
                ia = gl.g['accessors'][p['indices']]
                iv = gl.g['bufferViews'][ia['bufferView']]
                isz, fmt = (2, '<H') if ia['componentType'] == 5123 else (4, '<I')
                io = iv.get('byteOffset', 0) + ia.get('byteOffset', 0)
                e = p.get('extras', {}).get('ASOBO_primitive', {})
                s0, b0, cnt = e.get('StartIndex', 0), e.get('BaseVertexIndex', 0), e.get('PrimitiveCount', ia['count'] // 3)
                tris = [[struct.unpack_from(fmt, gl.bin, io + isz * (s0 + 3 * t + q))[0] for q in range(3)] for t in range(cnt)]
                wp = {}
                for t in tris:
                    for k in t:
                        if k not in wp:
                            x, y, z = struct.unpack_from('<3f', gl.bin, off + (k + b0) * st)
                            wp[k] = [M[r] * x + M[4 + r] * y + M[8 + r] * z + M[12 + r] for r in range(3)]
                root = {k: k for k in wp}

                def find(k):
                    while root[k] != k:
                        root[k] = root[root[k]]
                        k = root[k]
                    return k
                for t in tris:
                    for k in t[1:]:
                        u, v = find(t[0]), find(k)
                        if u != v:
                            root[max(u, v)] = min(u, v)
                box = {}
                for k in sorted(wp):
                    r, w = find(k), wp[k]
                    lo, hi = box.get(r, (list(w), list(w)))
                    box[r] = ([min(u, v) for u, v in zip(lo, w)], [max(u, v) for u, v in zip(hi, w)])
                P, R = RAISED_PIPE, RAISED_HOSES
                pipe = {r for r, (lo, hi) in box.items() if P['x'][0] <= lo[0] and hi[0] <= P['x'][1] and P['y'][0] <= lo[1]
                        and hi[1] <= P['y'][1] and (hi[2] <= P['z_max'] and lo[2] < P['z_out'] or lo[2] < P['z_far'])}
                for t, ks in enumerate(tris):
                    gone = find(ks[0]) in pipe or bridge and all(
                        R['x'][0] <= wp[k][0] <= R['x'][1] and R['z'][0] <= wp[k][2] <= R['z'][1] and wp[k][1] < R['y_below']
                        for k in ks)
                    if gone:
                        for q in (1, 2):
                            struct.pack_into(fmt, gl.bin, io + isz * (s0 + 3 * t + q), ks[0])


def build_jetway(j, out_dir):
    """One jetway SimObject. Returns (geometry, parked values, speeds)."""
    tall = j['model'] == TALL_MODEL
    if tall:   # Aerosoft's Tall walkway cut into a rig (tall_rig); textures as Aerosoft's jetways
        jw_dir, src = JW_DIRS[0], None
        lods, xmax = [('0', TALL_MODEL + '_LOD0.gltf')], {'tele': [tuple(x) for x in TALL['tele']]}
        beh = dict(model_xmls(*find_model(TALL['cab_src']))[2], wheel_r=TALL['wheel_r'])   # canopy: as its cab's jetway
    else:
        jw_dir, src = find_model(j['model'])
        lods, xmax, beh = model_xmls(jw_dir, src)
    tele = xmax['tele']
    ext_max = {'ext2': tele[0][1], 'ext3': tele[1][1] if len(tele) > 1 else 0.0}
    obj_dir = os.path.join(out_dir, 'SimObjects', 'Misc', 'ASJW_' + j['id'])
    model_dir = os.path.join(obj_dir, 'model')
    os.makedirs(model_dir)
    os.makedirs(os.path.join(obj_dir, 'texture'))
    open(os.path.join(obj_dir, 'texture', 'texture.cfg'), 'w').write(
        '[fltsim]\nfallback.1=..\\..\\%s\\texture\nfallback.2=..\\..\\..\\..\\scenery\\EDDF\\scenery\\TEXTURE\n'
        % os.path.basename(jw_dir))
    geo, rest = None, None
    for _, f in lods:
        gl = tall_rig() if tall else Gltf(os.path.join(src, f))
        if j.get('column') and j.get('raise_m'):
            raised_tweaks(gl, j['raise_m'])
        if j.get('raise_m'):
            # upper-deck jetway: Aerosoft's static is this model raised. Lift Rotation_Base (RIG's only child), not RIG:
            # RIG is the first bone of the skinned cables / wheel leg, and MSFS does not carry a change of a skin's
            # first bone over to it (seen at B46: those parts stayed 3 m low). In RIG's units (scale 0.85): 3.53.
            # Raised for the measurements only; the saved model keeps Aerosoft's rest pose and gets the raise as an
            # animation track (MSFS does not apply changed rest positions of skinned bones - seen twice).
            rb = gl.node('Rotation_Base')
            t = list(rb.get('translation', [0, 0, 0]))
            S = gl.world()['RIG'][2]
            rb['translation'] = [t[0], t[1] + j['raise_m'] / S, t[2]]
            raise_track = (t, [t[0], t[1] + j['raise_m'] / S, t[2]])
        lo = tele_lo(gl, ext_max, lo_m(j), floor0=not j.get('shorten_m'))
        if geo is None:
            geo = geometry(gl, xmax, beh)
            S = geo['scale']
            geo['e2_lo'], geo['e3_lo'] = lo['ext2'] * S, lo['ext3'] * S
            if lo_m(j):               # the solver may use the extra retraction too
                geo['e2_min'], geo['e3_min'] = min(geo['e2_min'], geo['e2_lo']), min(geo['e3_min'], geo['e3_lo'])
        r = build_model(gl, ext_max, lo)
        if j.get('raise_m'):
            # Aerosoft's rest pose back: the raise is the placement's altitude in our scenery file (the sim applied
            # neither a changed rest position nor a translation track of Rotation_Base - A54 / B46 tests)
            gl.node('Rotation_Base')['translation'] = raise_track[0]
        if j.get('shorten_m'):        # parked: fully in, the length of Aerosoft's short jetway
            r['EXT2'] = r['EXT3'] = 0
        if j.get('raise_m'):
            # parked: the leg reaches the ground again (the rest of the pose is the model's own)
            local = (geo['h1'] + geo['leg_dy'] - geo['leg_contact']) / geo['scale']
            r['LEG'] = round((local - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100, 3)
        rest = rest or r
        gl.save(os.path.join(model_dir, f))
    if j.get('column'):
        build_column(j, out_dir)
    lv = j['lvar_prefix']
    driven = [  # (animation, L:var, speed in L:var units per second); the controller mirrors these
        ('JW2_ROT', 'ROT', 1.2),                                  # ~4.3 deg/s
        ('JW2_TILT', 'TILT', 4.0),
        ('JW2_CABLEVEL', 'TILT_INV', 4.0),
        ('JW2_LEGLEVEL', 'TILT_INV', 4.0),
        ('JW2_EXT2', 'EXT2', round(50 / (ext_max['ext2'] - geo['e2_lo'] / geo['scale']), 3)),   # ~0.5 m/s
        ('JW2_EXT3', 'EXT3', round(50 / (ext_max['ext3'] - geo['e3_lo'] / geo['scale']), 3) if ext_max['ext3'] > 0 else 1.0),
        ('JW2_CAB', 'CAB', 3.0),                                  # ~11 deg/s
        ('JW2_LEG', 'LEG', 5.0),                                  # 0.6 m/s
        ('JW2_WHEEL_STEER', 'WHEEL_STEER', 60.0),
        ('JW2_WHEEL_ROLL', 'WHEEL_ROLL', 4.0),
    ] + [('JW2_' + s.upper(), h, 25.0) for s, h in HOOD_SRC]
    decl = '\n'.join('\t<Animation name="%s" guid="%s" type="Standard"/>' % (a, uuid.uuid4()) for a, _, _ in driven)
    lod_xml = '\n'.join('\t\t<LOD MinSize="%s" ModelFile="%s"/>' % l for l in lods)
    xml = f'''<?xml version="1.0" encoding="utf-8" ?>
<!-- Code-driven copy of Aerosoft {j['model']} ({j['id']}), built from the user's own install. Personal use only.
     Moved by the EDDF Jetways module through L:{lv}*; parked values: see tools/wasm/stands.h -->
<ModelInfo version="1.1" guid="{{{uuid.uuid4()}}}">
	<LODS>
{lod_xml}
	</LODS>
{decl}
</ModelInfo>

<ModelBehaviors>
	<Include Path="Asobo\\Misc\\SimObjects.xml"/>
	<Component ID="JW2_MOVE">
{chr(10).join(smooth(lv, a, v, s) for a, v, s in driven)}
	</Component>
</ModelBehaviors>
'''
    open(os.path.join(model_dir, 'model.xml'), 'w', encoding='utf-8').write(xml)
    open(os.path.join(model_dir, 'model.CFG'), 'w').write('[models]\nnormal=model.xml\n')
    open(os.path.join(obj_dir, 'sim.cfg'), 'w').write(
        '[fltsim.0]\ntitle=%s\nmodel=\ntexture=\n\n[General]\ncategory=StaticObject\nDistanceToNotAnimate=2000\n\n'
        '[Surface]\nIgnoreObjectsCollision=1\n' % j['title'])
    return geo, rest, {v: s for _, v, s in driven}


# ------------------------------------------------------------------------------------------------ BGL
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
latr = lambda d: round((90 - d) * (2 * 0x10000000) / 180)


def retargeted(rec, title):
    """A 0xDE jetway record with its embedded SimObject's title replaced (layout as in the EHAM tools)."""
    osz = struct.unpack_from('<I', rec, 14)[0]
    obj = rec[18:18 + osz]
    oid = struct.unpack_from('<H', obj, 0)[0]
    fixed, gap, after = {0x19: (48, 0, 2), 0x1D: (76, 2, 3)}[oid]
    toff = fixed + 4 + gap
    old_len = struct.unpack_from('<I', obj, fixed)[0]
    assert obj[toff:toff + old_len].isascii() and osz == toff + old_len + after, 'unexpected object layout'
    new_obj = bytearray(obj[:fixed]) + struct.pack('<I', len(title)) + obj[fixed + 4:toff] + title.encode() + b'\0' * after
    struct.pack_into('<H', new_obj, 2, len(new_obj))
    new = bytearray(rec[:18]) + new_obj
    new += b'\0' * (-len(new) % 4)
    struct.pack_into('<I', new, 2, len(new))
    struct.pack_into('<I', new, 14, len(new_obj))
    return bytes(new)


def airport_override(b, retarget):
    """Airport-only BGL: Aerosoft's airport record (section 0x3) and name list (0x27), with the jetway
    records at the given offsets retargeted {offset: title}. Like an airport layout mod: loaded above
    Aerosoft's package, the sim uses this airport record instead of theirs."""
    nsec = struct.unpack_from('<I', b, 0x14)[0]
    secs = [struct.unpack_from('<IIIII', b, 0x38 + s * 20) for s in range(nsec)]
    keep = []
    for t, fl, nsub, off, sz in secs:
        if t in (0x3, 0x27):
            assert nsub == 1
            q, nrec, o, ssz = struct.unpack_from('<IIII', b, off)
            data = bytearray(b[o:o + ssz])
            if t == 0x3:
                rsz = struct.unpack_from('<I', data, 2)[0]
                assert rsz == ssz, 'one airport record expected'
                for p in sorted(retarget, reverse=True):
                    rp = p - o
                    s = struct.unpack_from('<I', data, rp + 2)[0]
                    data[rp:rp + s] = retargeted(bytes(data[rp:rp + s]), retarget[p])
                struct.pack_into('<I', data, 2, len(data))
            keep.append((t, fl, q, nrec, bytes(data)))
    hdr = bytearray(b[:0x38])
    struct.pack_into('<I', hdr, 0x14, len(keep))
    tab = sub = b''
    data = b''
    sec_off = 0x38
    sub_off = sec_off + 20 * len(keep)
    data_off = sub_off + 16 * len(keep)
    for k, (t, fl, q, nrec, d) in enumerate(keep):
        tab += struct.pack('<5I', t, fl, 1, sub_off + 16 * k, 16)
        sub += struct.pack('<4I', q, nrec, data_off + len(data), len(d))
        data += d
    return bytes(hdr) + tab + sub + data


def placements(b):
    out = []
    nsec = struct.unpack_from('<I', b, 0x14)[0]
    for s in range(nsec):
        t, _, nsub, off, _ = struct.unpack_from('<IIIII', b, 0x38 + s * 20)
        if t != 0x25:
            continue
        for k in range(nsub):
            _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
            p = o
            while p < o + ssz:
                rid, rsz = struct.unpack_from('<HH', b, p)
                if rid == 0x0B:
                    lo, la = struct.unpack_from('<II', b, p + 4)
                    out.append((p, b[p:p + rsz], latf(la), lonf(lo), str(uuid.UUID(bytes_le=b[p + 44:p + 60]))))
                p += rsz
    return out


def dist(a, c):
    return math.hypot((a[1] - c[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - c[0]) * 111320)


def write_package(root, title, order_hint):
    items, total = [], 0
    for d, _, fs in os.walk(root):
        for f in fs:
            full = os.path.join(d, f)
            st = os.stat(full)
            total += st.st_size
            items.append({'path': os.path.relpath(full, root).replace(os.sep, '/'), 'size': st.st_size,
                          'date': int(st.st_mtime * 10 ** 7) + 116444736000000000})
    items.sort(key=lambda i: i['path'])
    json.dump({'content': items}, open(os.path.join(root, 'layout.json'), 'w'), indent=2)
    json.dump({'dependencies': [], 'content_type': 'SCENERY', 'title': title, 'manufacturer': '',
               'creator': 'local (personal use)', 'package_version': '0.1.0', 'minimum_game_version': '1.39.12',
               'export_type': 'Community', 'builder': 'Microsoft Flight Simulator 2024',
               'package_order_hint': order_hint, 'total_package_size': str(total),
               'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}}},
              open(os.path.join(root, 'manifest.json'), 'w'), indent=2)


# ------------------------------------------------------------------------------------------------ main
if os.path.isdir(build):
    shutil.rmtree(build)
pb = open(PLACEMENTS, 'rb').read()
objs = placements(pb)
scene, retarget, report = [], {}, []
c_stands, c_jw, geo_seen = [], [], {}
for st in sel:
    first = len(c_jw)
    for j in st['jetways']:
        geo, rest, speed = build_jetway(j, build)
        c_jw.append((j, geo, rest, speed))
        report.append('  %-6s %-7s %-22s -> %s  e2/e3 max %.1f/%.1f, rotunda pivot h %.2f, cab fwd %.2f, scale %.2f, ground check %+.3f, pivot check %.3f' % (
            j['id'], j['kind'], j['model'], j['title'], geo['e2_max'], geo['e3_max'], geo['h1'], geo['cab_fwd'], geo['scale'], geo['ground_check'], geo['pivot_check']))
        if j['kind'] == 'record':
            retarget[j['record_offset']] = j['title']
        elif j.get('static_simobject'):
            pass   # Terminal 3: Aerosoft's SimObject placement gets our title (tools/patch_placements.py / installer)
        else:
            scene.append({'kind': 'simobject', 'name': j['id'], 'title': j['title'], 'lat': j['lat'], 'lon': j['lon'],
                          'heading': j['heading'], 'alt_m': j.get('raise_m', 0)})
            scene.append({'kind': 'exclusion', 'name': j['id'], 'lat': j['lat'], 'lon': j['lon'], 'half_m': 0.05})
            if j.get('column'):
                scene.append({'kind': 'simobject', 'name': j['id'] + '_COL', 'title': column_title(j), 'lat': j['lat'],
                              'lon': j['lon'], 'heading': j['heading']})
            # Aerosoft places the static's pillar on exactly the same point: our exclusion hides it too,
            # so it goes back 12 cm north of that point (invisible), just outside the 5 cm exclusion
            for o in objs:
                if dist((o[2], o[3]), (j['lat'], j['lon'])) < 0.05 and o[4] != j['static_guid']:
                    scene.append({'kind': 'library', 'what': 'pillar of the static jetway at %s' % j['id'], 'guid': o[4],
                                  'lat': o[2] + 0.12 / 111320.0, 'lon': o[3],
                                  'heading': struct.unpack_from('<H', o[1], 22)[0] * 360 / 65536,
                                  'scale': struct.unpack_from('<f', o[1], 60)[0]})
    rec = next(j for j in st['jetways'] if j['kind'] == 'record')
    c_stands.append((st, first, len(c_jw) - first, rec))
json.dump(scene, open(build.rstrip('/\\') + '.scene.json', 'w'), indent=1)
# for the installer (tools/release/script/install.ps1): what to build and which sim jetway record each one replaces
setup_list = []
for st, first, n, rec in c_stands:
    for j, g, rest, sp in c_jw[first:first + n]:
        setup_list.append({'id': j['id'], 'title': j['title'], 'lvar_prefix': j['lvar_prefix'], 'model': j['model'],
                           'model_dir': os.path.basename(JW_DIRS[0] if j['model'] == TALL_MODEL else find_model(j['model'])[0]), 'raise_m': j.get('raise_m', 0), 'shorten_m': lo_m(j), 'retract_only': not j.get('shorten_m'),
                           'kind': j['kind'], 'record': '%s%s' % (st['name'], j['suffix']) if j['kind'] == 'record' else None,
                           'stand': st['name'], 'single': not st['multi'],
                           'simobject': j.get('static_model') if j.get('static_simobject') else None,
                           'column': {'tall': TALL} if (j.get('column') or {}).get('tall') else j.get('column'),
                           'tall': TALL if j['model'] == TALL_MODEL else None,
                           'lat': j['lat'], 'lon': j['lon']})
json.dump({'jetways': setup_list}, open(build.rstrip('/\\') + '.jetways.json', 'w'), indent=1)
# for the SDK project: the jetways placed by our own scenery file (the others are in the Community package)
json.dump([j['id'] for j, g, rest, sp in c_jw if j['kind'] == 'static' and not j.get('static_simobject')],
          open(build.rstrip('/\\') + '.project.json', 'w'))

# Community package loaded at sim start: the airport override. (In the dev
# project the override did not take: the sim reads airports at start and spawns their jetways when a flight
# loads, and a sim jetway record whose SimObject title does not exist yet gets Aerosoft's model - seen live.)
# Development: only the airport file goes to Community (the sim reads airports at start); the jetway objects
# are in the SDK project (tools/make_project.py), as at EHAM - a model change needs only Build All (and a
# flight reload for the jetways spawned by the airport's records).
# The jetways the airport's records point to (R) must exist when the airport loads, so they go with the
# airport file into this Community package (as EHAM's records package); the static-spot (S) jetways are in
# the SDK project (tools/make_project.py).
ap = os.path.join(build, 'records', 'zz-eddf-jetways-records')
os.makedirs(os.path.join(ap, 'scenery'))
open(os.path.join(ap, 'scenery', 'asjw_eddf_airport.bgl'), 'wb').write(airport_override(pb, retarget))
# (and the Terminal 3 jetways Aerosoft places as SimObjects: they too must exist when the scenery loads)
for jw, g, rest, sp in c_jw:
    if jw['kind'] == 'record' or jw.get('static_simobject'):
        shutil.copytree(os.path.join(build, 'SimObjects', 'Misc', 'ASJW_' + jw['id']), os.path.join(ap, 'SimObjects', 'Misc', 'ASJW_' + jw['id']))
write_package(ap, 'EDDF Jetways - airport records + their jetways (dev)', 'CUSTOM_AIRPORT_PATCH')

# stands.h for the controller
H = ['// Generated by tools/build_jetways.py from the user\'s Aerosoft EDDF install - do not edit by hand.',
     '// Geometry in metres / degrees, model axes: +X = tunnel at rest, Y up (see tools/build_jetways.py geometry()).',
     '#pragma once',
     'struct Geom { double h1, p0, e2Max, e3Max, pivX, pivDy, cabFwd, cabDir0, cabDy, legX, legDy, legContact,',
     '              depMaxL, depMaxR, wheelR, scale, e2Min, e3Min, e2Lo, e3Lo; };   // scale: of the tunnel nodes (L:var ranges',
     '              // are in their units); e2Lo / e3Lo: telescope at EXT = 0 (0, or below the rest for a shortened jetway)',
     'struct ParkVal { const char *name; double v; };',
     'struct JwDef { const char *id, *lv, *title; int record; double lat, lon, hdg; const char *model; Geom g;',
     '               const ParkVal *park; int nPark; double spdExt2, spdExt3; };',
     'struct StandDef { const char *name; int first, n; double lat, lon; int single; };   // lat/lon: its first sim jetway; single:',
     '// a single-jetway stand (installer option) - driven only when its jetway object is really in the sim']
for i, (j, g, rest, sp) in enumerate(c_jw):
    H.append('static const ParkVal PARK_%d[] = {%s};' % (i, ', '.join('{"%s", %s}' % kv for kv in sorted(rest.items()))))
H.append('static const JwDef JWS[] = {')
for i, (j, g, rest, sp) in enumerate(c_jw):
    H.append('    {"%s", "%s", "%s", %d, %.8f, %.8f, %.4f, "%s",' % (
        j['id'], j['lvar_prefix'], j['title'], 1 if j['kind'] == 'record' else 0, j['lat'], j['lon'], j['heading'], j['model']))
    H.append('     {%s}, PARK_%d, %d, %s, %s},' % (', '.join('%.4f' % g[k] for k in (
        'h1', 'p0', 'e2_max', 'e3_max', 'piv_x', 'piv_dy', 'cab_fwd', 'cab_dir0', 'cab_dy', 'leg_x', 'leg_dy',
        'leg_contact', 'dep_max_l', 'dep_max_r', 'wheel_r', 'scale', 'e2_min', 'e3_min', 'e2_lo', 'e3_lo')), i, len(rest), sp['EXT2'], sp['EXT3']))
H.append('};')
H.append('static const StandDef STANDS[] = {')
for st, first, n, rec in c_stands:
    H.append('    {"%s", %d, %d, %.8f, %.8f, %d},' % (st['name'], first, n, rec['lat'], rec['lon'], 0 if st['multi'] else 1))
H.append('};')
H.append('static const int NJWS = %d, NSTANDS = %d;' % (len(c_jw), len(c_stands)))
open(os.path.join(here, 'wasm', 'stands.h'), 'w').write('\n'.join(H) + '\n')

print('built %d jetways at %d stands into %s' % (len(c_jw), len(c_stands), build))
print('\n'.join(report))
print('Community package: %s (airport override, %d jetway records retargeted; jetway objects)' % (ap, len(retarget)))
print('scene: %d entries -> %s.scene.json; controller data -> tools/wasm/stands.h' % (len(scene), build.rstrip('/\\')))
