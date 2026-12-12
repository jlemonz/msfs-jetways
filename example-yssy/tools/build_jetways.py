"""Build YSSY's code-driven jetways from the user's own FlyTampa Sydney install (port of the CYYZ / KLAS / KSFO
Jetways builder).

usage: python build_jetways.py <flytampa-airport-yssy-sydney-kingsford-smith folder> <stands.json> <stands, e.g. 61 or 8,61 or ALL> <build folder>

For every jetway of the chosen stands (stands.json from make_stands.py):
  - a copy of FlyTampa's animated jetway model (SimObjects/Landmarks/ft_yssy_jetway_A, one fltsim per variant: A, low,
    opus, opusshort with 3 LODs; short, shortandlow with 1) with JW2_* animations for the parts the sim normally moves
    by IK, driven by L:SYJW_<id>_<NAME> (see build_model) -> <build>/SimObjects/Misc/SYJW_<id>
  - its geometry, measured from the model's rig, for the controller -> tools/wasm/stands.h
Sim jetway records (R): FlyTampa's airport record (Syd_build.bgl) is the MSFS 2020 kind (0x56, jetways embedded as
  0x19 SimObjects). As at CYYZ / KLAS (0x113 there) the records point at an invisible object (airport-only override
  BGL) and our copies are placed as plain scenery on the records' spots (record_placements)
  -> <build>/records/zz-yssy-jetways-records (Community).
Static jetways (S): parts of two merged FlyTampa library models (tools/statics.json). Our copy is placed as plain
  scenery on the static's rotunda; the installer hides FlyTampa's static triangles in place (tools/release/Setup.cs).
"""
import json
import math
import os
import shutil
import struct
import sys
import time
import uuid

as_pkg, stands_path, want, build = sys.argv[1:5]
here = os.path.dirname(os.path.abspath(__file__))
PLACEMENTS = os.path.join(as_pkg, 'scenery', 'world', 'scenery', 'Syd_build.bgl')   # airport record + placements
JW_DIRS = [os.path.join(as_pkg, 'SimObjects', 'Landmarks')]
stands = json.load(open(stands_path))
# ALL = every multi-jetway stand; SINGLES = the single-jetway stands (installer option); ALL+SINGLES = both
W = want.upper().split('+')
sel = [s for s in stands if (s['multi'] and ('ALL' in W or s['name'] in want.upper().split(',')))
       or (not s['multi'] and 'SINGLES' in W)]
# A static jetway without an animated twin would stay the vendor's static model (none at YSSY: every static gets
# FlyTampa's animated model of its stand); the stand's other jetways are replaced.
kept = []
for s in sel:
    keep = [j for j in s['jetways'] if not j['model']]
    if keep:
        kept += ['%s (%s)' % (j['id'], j['static_model']) for j in keep]
        s['jetways'] = [j for j in s['jetways'] if j['model']]
sel = [s for s in sel if any(j['kind'] == 'record' for j in s['jetways'])]
if kept:
    print('left as FlyTampa static jetways (no animated twin):', ', '.join(kept))
if not sel:
    sys.exit('no buildable stands chosen')

FPS = 30.0
T_END = 100 / FPS             # L:var value 0..100 maps onto 0..T_END seconds of key range (frame = value)
Y, Z, X = (0, 1, 0), (0, 0, 1), (1, 0, 0)
ROT_RANGE, TILT_RANGE, CAB_RANGE = 180.0, 15.0, 180.0
LEG_MIN, LEG_MAX = -6.0, 14.0  # leg (IK_Wheels_Ctrl_02) translation X; FlyTampa's IK allows 0.6..6
                               # (module: same range, LEG_MIN / LEG_MAX in syjw.cpp)
NODE_PREFIX = 'SYJW_'                           # every node of our copies (see Gltf.save)
OVERLAP = 0.5   # the tunnel meshes limit the telescopes: a section must keep this much inside the next one (YSSY's
                # jetway B: FlyTampa's IK allows 9 m per section, its shorter tunnels separate at 8.3 / 7.4 m)
SEP = chr(92)   # backslash (FlyTampa's image URIs)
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


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return [vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx)]


# ------------------------------------------------------------------------------------------------ model
def find_model(model):
    """(SimObject folder, model folder) of a FlyTampa jetway title. YSSY: one SimObject (ft_yssy_jetway_A) with six
    [fltsim.N] entries, each model=<x> -> folder model.<x> (model= empty -> model)."""
    for d in JW_DIRS:
        for sub in sorted(os.listdir(d)):
            cfg = os.path.join(d, sub, 'sim.cfg')
            if not os.path.isfile(cfg):
                continue
            for blk in open(cfg, errors='replace').read().split('[')[1:]:
                kv = {l.split('=', 1)[0].strip().lower(): l.split('=', 1)[1].strip() for l in blk.splitlines()[1:] if '=' in l}
                if kv.get('title', '').lower() == model.lower():
                    m = kv.get('model', '')
                    return os.path.join(d, sub), os.path.join(d, sub, 'model.' + m if m else 'model')
    sys.exit('model %s not found in %s' % (model, JW_DIRS))


def model_xmls(jw_dir, src):
    """The model's XML: LODs, IK limits and the canopy / wheel templates (sim-wings has them all in this one file,
    Aerosoft had separate animations_*.xml / behaviors_*.xml)."""
    name = next(f for f in os.listdir(src) if f.endswith('.xml'))
    xml = open(os.path.join(src, name), encoding='utf-8', errors='replace').read()
    lods = [(p.split('MinSize="')[1].split('"')[0], p.split('ModelFile="')[1].split('"')[0]) for p in xml.split('<LOD ')[1:]]
    tele = []                                      # telescope sections: (min, max) in file order
    for blk in xml.split('<IKConstraint>')[1:]:
        node = blk.split('<Node>')[1].split('</Node>')[0]
        if '<X ' in blk and node in BONES['ext2'] + BONES['ext3']:
            tele.append((float(blk.split('<X ')[1].split('min="')[1].split('"')[0]),
                         float(blk.split('<X ')[1].split('max="')[1].split('"')[0])))
    xmax = {'tele': tele}

    def tmpl(name, tag, default=0.0):   # (the N jetway has no wheel templates)
        if 'Name="%s"' % name not in xml:
            return default
        blk = xml.split('Name="%s"' % name)[1].split('</UseTemplate>')[0]
        return float(blk.split('<%s>' % tag)[1].split('</%s>' % tag)[0])
    return lods, xmax, {'dep_max_l': tmpl('ASOBO_Jetway_Hood_Left_Deployment', 'MAX_ANGLE'),
                        'dep_max_r': tmpl('ASOBO_Jetway_Hood_Right_Deployment', 'MAX_ANGLE'),
                        'wheel_r': tmpl('ASOBO_Jetway_Wheel_Roll', 'WHEEL_RADIUS')}


# bone names per model family. FlyTampa YSSY (all six ft_yssy_jetway_* variants) and KLAS (ft_klas_jetway / _low):
# Rotation_Base, bone01 (tilt, 0.415 m BEHIND the rotunda axis), bone02 / bone03 (telescope, IK X 0..12), pivot,
# Bone05 (cab, scaled 0.866), contact, bone07 / bone08 / bone09 (leg), wheel_orientation / wheel_rotation (YSSY's LOD1 /
# LOD2 name them bone018 .., pivot001 ..: lod_bone_names). FlyTampa CYYZ: Translation_Ramp_01 / _02 / _03, Rotation_End,
# IK_Wheels_Ctrl_01 / _02 / _03, Wheel_Ctrl_Orient / Wheel_Ctrl_Rotate.
# Flightbeam FB: Root, Bridge2 / Bridge3, Pivot, Bone001, Dummy_Door, Bone002 / Bone003 / Dummy_Ground.
# (sim-wings / Aerosoft names kept for reference.)
BONES = {'rot': ('Rotation_Base',), 'tilt': ('Translation_Ramp_01', 'bone01', 'Root', 'Bone01', 'Bone_bridge_A'),
         'ext2': ('Translation_Ramp_02', 'bone02', 'Bridge2', 'BRIDGE_B', 'Bone02', 'Bone_Bridge_B'),
         'ext3': ('Translation_Ramp_03', 'bone03', 'Bridge3', 'Bone03', 'Bone_Bridge_C'), 'pivot': ('pivot', 'Pivot', 'Rotation_Head'),
         'contact': ('contact', 'Dummy_Door', 'Door_Control', 'Contact'),
         'legtop': ('IK_Wheels_Ctrl_01', 'bone07', 'Bone002', 'Bone006', 'Bone07', 'Bone_Leg_01'),
         'legbottom': ('IK_Wheels_Ctrl_02', 'bone08', 'Bone003', 'Bone007', 'Bone08', 'Bone_Leg_02'),
         'legcontact': ('IK_Wheels_Ctrl_03', 'bone09', 'Dummy_Ground', 'Ground_Control', 'Bone09', 'Bone_Leg_03'),
         'wsteer': ('wheel_orientation', 'Wheel_Orientation', 'Wheel_Ctrl_Orient'), 'wroll': ('wheel_rotation', 'Wheel_Rotation', 'Wheel_Ctrl_Rotate')}


def vendor_axis(gl, node, pre):
    """The axis the vendor's own animation turns a wheel node about (ENGM lesson: wrong axle = wheels twist):
    pre=True: the rotation is applied before the rest rotation (parent frame, steering), else after it (own frame,
    rolling). The key farthest from the rest pose tells it. FlyTampa KLAS: X for both; Flightbeam: Y steer, Z roll."""
    n = gl.idx[node]
    rest = gl.rest_r(node)
    inv = [-rest[0], -rest[1], -rest[2], rest[3]]
    for an in gl.g['animations']:
        for c in an['channels']:
            if c['target'].get('node') == n and c['target']['path'] == 'rotation' and not an['name'].startswith('JW2_'):
                keys = gl.read_acc(an['samplers'][c['sampler']]['output'])
                rel = [qmul(k, inv) if pre else qmul(inv, k) for k in keys]
                best = max(rel, key=lambda q: sum(x * x for x in q[:3]))
                k = max(range(3), key=lambda i: abs(best[i]))
                if abs(best[k]) > 0.3:
                    return (X, Y, Z)[k]
    return None


class Gltf:
    def bone(self, key):   # None: the model has no such bone (Terminal 3 jetways with one telescope section)
        return next((n for n in BONES[key] if n in self.idx), None)

    def __init__(self, path):
        self.g = json.load(open(path))
        self.bin = bytearray(open(path[:-5] + '.bin', 'rb').read())
        self.idx = {n.get('name'): i for i, n in enumerate(self.g['nodes'])}
        self.g.setdefault('animations', [])   # (FlyTampa YSSY's LOD1 / LOD2 have none)

    def node(self, name):
        return self.g['nodes'][self.idx[name]]

    def parent(self, name):
        ci = self.idx[name]
        return next((n.get('name') for n in self.g['nodes'] if ci in n.get('children', [])), None)

    def rot_node(self):
        """The node turning around the rotunda: Rotation_Base, or (FB: Root carries heading and tilt) the tilt bone's
        parent - our JW2_Rot is inserted right above the tilt bone, with no transform of its own."""
        return self.bone('rot') or self.parent(self.bone('tilt'))

    def tunnel_x(self, bone, W):
        """x extent (model space, rest) of the tunnel section a telescope bone carries: its longest rigid mesh child
        (FlyTampa: Object001 / bodyA00n on Translation_Ramp_01, bodyB00n on _02, bodyC00n on _03; meshes turned
        about Y, so all 8 corners of the mesh's box are transformed)."""
        best = None
        for c in self.node(bone).get('children', []):
            n = self.g['nodes'][c]
            if 'mesh' not in n or 'skin' in n:
                continue
            acc = [self.g['accessors'][p['attributes']['POSITION']] for p in self.g['meshes'][n['mesh']]['primitives']]
            lo = [min(a['min'][k] for a in acc) for k in range(3)]
            hi = [max(a['max'][k] for a in acc) for k in range(3)]
            t, r, sc = W[n['name']]
            xs = [t[0] + qrot(r, [x * sc, y * sc, z * sc])[0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            if best is None or max(xs) - min(xs) > best[1] - best[0]:
                best = (min(xs), max(xs))
        return best

    def rest_r(self, name):
        return self.node(name).get('rotation', [0, 0, 0, 1])

    def read_acc(self, i):
        a = self.g['accessors'][i]
        bv = self.g['bufferViews'][a['bufferView']]
        n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        st = bv.get('byteStride') or 4 * n
        o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [list(struct.unpack_from('<%df' % n, self.bin, o + k * st)) for k in range(a['count'])]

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
                    memo[i] = ([a + b for a, b in zip(pt, qrot(pr, [(1.0 if ps is None else ps) * x for x in t]))], qmul(pr, r),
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

    def save(self, path):
        # Flightbeam's rig uses Asobo's standard jetway bone names (Root, Bridge2, Pivot, Dummy_Door ...): on a copy
        # spawned by a sim jetway record the sim's own jetway system holds those nodes at rest and our animations
        # do nothing (seen live at G3: the placed copy moved, the record one did not). Every node gets our prefix;
        # animations and skins point at nodes by index, so nothing else changes.
        for n in self.g['nodes']:
            if n.get('name') and not n['name'].startswith(NODE_PREFIX):
                n['name'] = NODE_PREFIX + n['name']
            uid = n.get('extensions', {}).get('ASOBO_unique_id')
            if uid and not uid.get('id', '').startswith(NODE_PREFIX):
                uid['id'] = NODE_PREFIX + uid.get('id', '')
        # FlyTampa KLAS: its channels also name their node through ASOBO_animation_retargeting ({"id": "Bone10"}),
        # which the sim matches against the nodes' ASOBO_unique_id. Left at the old id, the copied canopy animations
        # found no node and the canopy never moved (user test at E1 / D53): point them at the renamed ids.
        for a in self.g['animations']:
            for c in a['channels']:
                rt = c['target'].get('extensions', {}).get('ASOBO_animation_retargeting')
                if rt is not None:
                    n = self.g['nodes'][c['target']['node']]
                    rt['id'] = n.get('extensions', {}).get('ASOBO_unique_id', {}).get('id', n.get('name', ''))
        # FlyTampa YSSY's short / shortandlow models name their textures through the A model's folder
        # (..\..\FT_YSSY_JETWAY_A\TEXTURE\...): ours find them through their own texture folder's fallback
        old = '..' + SEP + '..' + SEP + 'FT_YSSY_JETWAY_A' + SEP + 'TEXTURE' + SEP
        for im in self.g.get('images', []):
            u = im.get('uri', '')
            if u.upper().startswith(old):
                im['uri'] = '..' + SEP + 'TEXTURE' + SEP + u[len(old):]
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
    pv, dc, ltn, lbn, lcn = (gl.bone(k) for k in ('pivot', 'contact', 'legtop', 'legbottom', 'legcontact'))
    rbn = gl.rot_node()
    for n in [x for x in (rbn, b1n, b2n, b3n) if x]:
        r = gl.rest_r(n)
        assert abs(r[3]) > 0.9999, 'rest rotation on %s - geometry assumes none' % n
    rb, b1 = W[rbn][0], W[b1n][0]
    S = W[b1n][2]                                  # scale of the tunnel's frame (sim-wings: 1; Aerosoft had 0.85)
    t2, t3, tp = gl.rest_t(b2n), gl.rest_t(b3n) if b3n else [0.0, 0.0, 0.0], gl.rest_t(pv)
    tele = xmax['tele']
    (m2, x2), (m3, x3) = tele[0], (tele[1] if len(tele) > 1 and b3n else (t3[0], t3[0]))
    secs = [gl.tunnel_x(n, W) for n in (b1n, b2n, b3n)] if b3n else [None]
    if all(secs):
        # Each section may slide out until only OVERLAP of it is left inside the next outer one (YSSY's B: FlyTampa's
        # IK limit of 9 m per section is jetway A's; B's shorter tunnels separate at 8.3 / 7.4 m).
        # The tunnel meshes, not FlyTampa's IK limit, set the reach (CYYZ user test at 173A, 2026-12-09: a 777-300ER's
        # front door needed 18.7 / 21.9 m of the IK's 18 m; jetway A's tunnels keep 0.5 m overlap up to
        # 10.84 + 11.45 = 22.3 m, B's up to 8.96 + 7.92 as before).
        (a0, a1), (bb0, bb1), (c0, c1) = secs
        x2 = t2[0] + (a1 - OVERLAP - bb0) / S
        x3 = t3[0] + (bb1 - OVERLAP - c0) / S
    for n in [x for x in (rbn, b1n, b2n, b3n, pv, dc, ltn, lbn, lcn) if x]:
        assert W[n][2] is not None, 'uneven scale above %s - geometry assumes an even scale' % n
    pw, cw = W[pv][0], W[dc][0]
    cv = [c - p for c, p in zip(cw, pw)]          # pivot -> door contact, cab at rest (model space, metres)
    lt, lb, lc = gl.rest_t(ltn), gl.rest_t(lbn), gl.rest_t(lcn)
    # every value in metres in the sim (model space); the L:var ranges are in the nodes' own units (x S)
    g = {
        'scale': S,
        'axis_x': rb[0], 'axis_z': rb[2],          # rotunda axis (CYYZ: 0.15 m off the origin, YSSY: on it - module placeRotunda)
        'h1': b1[1],                               # tilt pivot (Bone01): height
        # and distance from the rotunda axis along the tunnel - signed: FlyTampa's bone01 is 0.415 m behind the axis
        'p0': math.copysign(math.hypot(b1[0] - rb[0], b1[2] - rb[2]), b1[0] - rb[0]),
        'e2_rest': t2[0] * S, 'e3_rest': t3[0] * S, 'e2_max': x2 * S, 'e3_max': x3 * S,
        'e2_min': m2 * S, 'e3_min': m3 * S,
        'piv_x': tp[0] * S, 'piv_dy': (t2[1] + t3[1] + tp[1]) * S,   # cab pivot: tunnel length = e2 + e3 + piv_x
        'cab_fwd': math.hypot(cv[0], cv[2]),       # door contact: horizontal distance from the cab pivot
        'cab_dir0': math.degrees(math.atan2(cv[2], cv[0])),  # its direction at rest (deg from the tunnel, +Z side)
        'cab_dy': cv[1],                           # its height above the cab pivot
        'leg_x': lt[0] * S, 'leg_dy': (t2[1] + t3[1] + lt[1]) * S,   # wheel leg top on the inner tunnel (along, on the axis)
        'leg_rest': lb[0] * S, 'leg_contact': lc[0] * S,   # leg length (LegsBottom X) at rest; LegsContact below it
        'dep_max_l': beh['dep_max_l'], 'dep_max_r': beh['dep_max_r'], 'wheel_r': beh['wheel_r'],
    }
    # checks: at rest the wheel touches the ground, and the cab pivot is where the model has it
    g['ground_check'] = round(g['h1'] + g['leg_dy'] - g['leg_rest'] - g['leg_contact'], 3)   # raised jetways: = the raise
    L0 = g['e2_rest'] + g['e3_rest'] + g['piv_x']
    g['pivot_check'] = round(math.hypot(rb[0] + g['p0'] + L0 - pw[0], g['h1'] + g['piv_dy'] - pw[1], pw[2] - rb[2]), 3)
    return g


def tele_lo(gl, ext_max, shorten_m):
    """Lower end of each telescope animation (model units): 0, or for a shortened jetway (Aerosoft's 002_short)
    the rest translation minus that section's share of the shortening (shared like the sections' ranges)."""
    lo = {'ext2': 0.0, 'ext3': 0.0}
    if shorten_m:
        S = gl.world()[gl.bone('tilt')][2]
        tot = ext_max['ext2'] + ext_max['ext3']
        for k in lo:
            lo[k] = gl.rest_t(gl.bone(k))[0] - shorten_m / S * ext_max[k] / tot
    return lo


def lod_bone_names(gl, src):
    """FlyTampa YSSY's LOD1 / LOD2 have the LOD0 rig under other names (Rotation_Base001, bone018 .. bone023,
    pivot001, BONE018_1, contact001 ...; LOD2: ..002, bone024 ..). Every bone (node without a mesh) of this LOD gets
    the name of its LOD0 twin: same place in the tree, same rest translation / rotation (Bone10 / Bone11, which have
    the same transform, told apart by their children). Meshes keep their names."""
    sn, tn = src.g['nodes'], gl.g['nodes']
    close = lambda a, b: all(abs(x - y) < 1e-3 for x, y in zip(a, b))
    same = lambda s, t: (close(s.get('translation', [0, 0, 0]), t.get('translation', [0, 0, 0])) and
                         close(s.get('rotation', [0, 0, 0, 1]), t.get('rotation', [0, 0, 0, 1])))
    bones = lambda nodes, i: [c for c in nodes[i].get('children', []) if 'mesh' not in nodes[c]]

    def sig(nodes, i, d=3):
        n = nodes[i]
        return (tuple(round(x, 3) for x in n.get('translation', [0, 0, 0])),
                tuple(sorted(sig(nodes, c, d - 1) for c in bones(nodes, i))) if d else ())
    pairs = {}

    def walk(si, ti):
        pairs[ti] = si
        sc = bones(sn, si)
        for tc in bones(tn, ti):
            cand = [c for c in sc if same(sn[c], tn[tc]) and c not in pairs.values()]
            if len(cand) > 1:
                cand = [c for c in cand if sig(sn, c) == sig(tn, tc)] or cand
            if len(cand) == 1:
                walk(cand[0], tc)
    sr = [i for i in src.g['scenes'][0]['nodes'] if 'mesh' not in sn[i]]
    tr = [i for i in gl.g['scenes'][0]['nodes'] if 'mesh' not in tn[i]]
    walk(sr[0], tr[0])
    renamed = 0
    for ti, si in pairs.items():
        name = sn[si].get('name')
        if tn[ti].get('name') != name:
            tn[ti]['name'] = name
            uid = tn[ti].get('extensions', {}).get('ASOBO_unique_id')
            if uid is not None:
                uid['id'] = name
            renamed += 1
    gl.idx = {n.get('name'): i for i, n in enumerate(tn)}
    print('    %d bones named as in LOD0' % renamed)


def borrow_head_mesh(gl, src):
    """FlyTampa's LOD1 cab ('head') lacks the small part on the roof and the air-conditioning unit under the cab: they
    popped in up close (KBOS). LOD1 gets LOD0's cab mesh (same node on the cab bone, same transform and material).
    YSSY: head001 (LOD0, 1940 vertices) / head002 (LOD1, 1088 - 0.3 m narrower: the AC unit is missing)."""
    is_head = lambda n: n.get('name', '').rstrip('0123456789') == 'head' and 'mesh' in n
    hs = [n for n in src.g['nodes'] if is_head(n)]
    ht = [n for n in gl.g['nodes'] if is_head(n)]
    if not hs or not ht or any(hs[0].get(k) != ht[0].get(k) and
                               not all(abs(a - b) < 1e-3 for a, b in zip(hs[0].get(k, []), ht[0].get(k, [])))   # (YSSY: 0.17 mm)
                               for k in ('translation', 'rotation', 'scale')):
        print('    note: cab mesh not copied (no matching head node)')
        return
    mats = {m.get('name'): i for i, m in enumerate(gl.g.get('materials', []))}
    views, accs = {}, {}

    def acc(i):
        if i not in accs:
            a = dict(src.g['accessors'][i])
            v = a['bufferView']
            if v not in views:
                bv = src.g['bufferViews'][v]
                o = bv.get('byteOffset', 0)
                nv = gl.add_view(bytes(src.bin[o:o + bv['byteLength']]))
                for k in ('byteStride', 'target'):
                    if k in bv:
                        gl.g['bufferViews'][nv][k] = bv[k]
                views[v] = nv
            a['bufferView'] = views[v]
            gl.g['accessors'].append(a)
            accs[i] = len(gl.g['accessors']) - 1
        return accs[i]

    prims = []
    for pr in src.g['meshes'][hs[0]['mesh']]['primitives']:
        mn = src.g['materials'][pr['material']].get('name') if 'material' in pr else None
        if 'material' in pr and mn not in mats:
            print('    note: cab mesh not copied (material %s missing in this LOD)' % mn)
            return
        q = json.loads(json.dumps(pr))
        q['attributes'] = {k: acc(v) for k, v in pr['attributes'].items()}
        if 'indices' in pr:
            q['indices'] = acc(pr['indices'])
        if 'material' in pr:
            q['material'] = mats[mn]
        prims.append(q)
    m = json.loads(json.dumps(src.g['meshes'][hs[0]['mesh']]))
    m['primitives'] = prims
    gl.g['meshes'].append(m)
    ht[0]['mesh'] = len(gl.g['meshes']) - 1
    print('    cab mesh from LOD0 (%d vertices)' % sum(src.g['accessors'][p['attributes']['POSITION']]['count'] for p in src.g['meshes'][hs[0]['mesh']]['primitives']))


def borrow_hood_anims(gl, src):
    """FlyTampa's LOD1 has no separate canopy animations (one 'All Animations' timeline), so in that LOD the canopy
    stayed retracted and popped in up close (KBOS). Copy LOD0's canopy animations onto LOD1's canopy bones: the same
    hierarchy, some bones renamed (Bone11 -> BONE015_1, ...): matched by a child of the same name, or by the parent
    and the rest position."""
    sidx = src.idx
    spar = {c: i for i, n in enumerate(src.g['nodes']) for c in n.get('children', [])}
    tpar = {c: i for i, n in enumerate(gl.g['nodes']) for c in n.get('children', [])}

    def mapped(si):
        n = src.g['nodes'][si]
        if n.get('name') in gl.idx:
            return gl.idx[n['name']]
        for c in n.get('children', []):
            cn = src.g['nodes'][c].get('name')
            if cn in gl.idx and gl.idx[cn] in tpar:
                return tpar[gl.idx[cn]]
        if si in spar:
            tp = mapped(spar[si])
            if tp is not None:
                cand = [c for c in gl.g['nodes'][tp].get('children', [])
                        if all(abs(a - b) < 1e-3 for a, b in zip(gl.g['nodes'][c].get('translation', [0, 0, 0]), n.get('translation', [0, 0, 0])))]
                if len(cand) == 1:
                    return cand[0]
        return None

    def values(i):
        a = src.g['accessors'][i]
        bv = src.g['bufferViews'][a['bufferView']]
        nc = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4}[a['type']]
        st = bv.get('byteStride', 4 * nc)
        o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        v = [list(struct.unpack_from('<%df' % nc, src.bin, o + k * st)) for k in range(a['count'])]
        return [x[0] for x in v] if nc == 1 else v

    # all or nothing: a LOD without the canopy (JetBlue's LOD2) keeps its own nodes untouched
    need = [c['target']['node'] for x in src.g['animations'] if x['name'] in dict(HOOD_SRC) for c in x['channels']]
    if any(mapped(i) is None for i in need):
        print('    note: this LOD has no canopy bones - canopy animations not copied')
        return
    for name, _ in HOOD_SRC:
        if any(x['name'] == name for x in gl.g['animations']):
            continue
        a = next((x for x in src.g['animations'] if x['name'] == name), None)
        if a is None:
            continue
        chans, smps = [], []
        for c in a['channels']:
            t = mapped(c['target']['node'])
            if t is None:
                print('    note: LOD bone for %s (%s) not found' % (src.g['nodes'][c['target']['node']].get('name'), name))
                chans = None
                break
            sm = a['samplers'][c['sampler']]
            kind = {'translation': 'VEC3', 'scale': 'VEC3', 'rotation': 'VEC4'}[c['target']['path']]
            smps.append({'input': gl.add_accessor(values(sm['input']), 'SCALAR'), 'output': gl.add_accessor(values(sm['output']), kind),
                         'interpolation': sm.get('interpolation', 'LINEAR')})
            chans.append({'sampler': len(smps) - 1, 'target': {'node': t, 'path': c['target']['path']}})
        if chans:
            gl.g['animations'].append({'name': name, 'channels': chans, 'samplers': smps})
            print('    %s: canopy animation from LOD0 on %s' % (name, sorted({gl.g['nodes'][c['target']['node']].get('name') for c in chans})))


def build_model(gl, ext_max, lo=None):
    lo = lo or {'ext2': 0.0, 'ext3': 0.0}
    """Add our animations to one LOD. Returns the parked L:var values."""
    pv = gl.bone('pivot')
    gl.insert_parent(pv, 'JW2_CabLevel')
    b1n = gl.bone('tilt')
    rbn = gl.bone('rot')
    if rbn is None:                 # FB: Root turns and tilts - the turn goes on a new parent with no transform
        gl.insert_parent(b1n, 'JW2_Rot')
        rbn = 'JW2_Rot'
    gl.add_anim('JW2_ROT', rbn, 'rotation',
                [(v, qmul(quat(Y, (v - 50) / 50 * ROT_RANGE), gl.rest_r(rbn))) for v in range(0, 101, 5)])
    gl.add_anim('JW2_TILT', b1n, 'rotation',
                [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), gl.rest_r(b1n))) for v in range(0, 101, 10)])
    # keep the cab level: JW2_CabLevel turns around the cab pivot (Pivot's position P): rotation R plus the shift
    # P - R P, in one animation (two channels)
    P = gl.rest_t(pv)
    lev = [(v, quat(Z, (v - 50) / 50 * TILT_RANGE)) for v in range(0, 101, 10)]
    gl.add_anim('JW2_CABLEVEL', 'JW2_CabLevel', 'rotation', lev)
    tr = [(v, [a - b for a, b in zip(P, qrot(q, P))]) for v, q in lev]
    an = gl.g['animations'][-1]
    an['samplers'].append({'input': an['samplers'][0]['input'], 'output': gl.add_accessor([x for _, x in tr], 'VEC3'),
                           'interpolation': 'LINEAR'})
    an['channels'].append({'sampler': 1, 'target': {'node': gl.idx['JW2_CabLevel'], 'path': 'translation'}})
    ltn, lbn = gl.bone('legtop'), gl.bone('legbottom')
    gl.add_anim('JW2_LEGLEVEL', ltn, 'rotation',
                [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), gl.rest_r(ltn))) for v in range(0, 101, 10)])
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
    gl.add_anim('JW2_CAB', pv, 'rotation',
                [(v, qmul(quat(Y, (v - 50) / 50 * CAB_RANGE), gl.rest_r(pv))) for v in range(0, 101, 5)])
    t = gl.rest_t(lbn)
    gl.add_anim('JW2_LEG', lbn, 'translation',
                [(v, [LEG_MIN + v / 100 * (LEG_MAX - LEG_MIN), t[1], t[2]]) for v in (0, 100)])
    rest['LEG'] = round((t[0] - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100, 3)
    ws, wr = gl.bone('wsteer'), gl.bone('wroll')
    if ws:   # steering / rolling about the axes of the vendor's own wheel animations (FlyTampa: X and X)
        sa = vendor_axis(gl, ws, True) or Y
        gl.add_anim('JW2_WHEEL_STEER', ws, 'rotation',
                    [(v, qmul(quat(sa, (v - 50) / 50 * 90), gl.rest_r(ws))) for v in range(0, 101, 5)])
    if wr:
        ra = vendor_axis(gl, wr, False) or Z
        gl.add_anim('JW2_WHEEL_ROLL', wr, 'rotation',
                    [(v, qmul(gl.rest_r(wr), quat(ra, (v - 50) * 36.0))) for v in range(0, 101, 1)])
    for src, _ in HOOD_SRC:
        a = next((x for x in gl.g['animations'] if x['name'] == src), None)
        if a is None:   # a LOD without that canopy part: it stays still in this LOD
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
    rest['HOOD_TOP_H'] = rest['HOOD_TOP_V'] = 50   # the top-hood animations: rest is the middle
    return rest


def hood_frame_skin(gl):
    """FlyTampa's canopy: the white side frame (mesh Door) is skinned to the bend joints differently from the rubber
    bellows next to it (Capote): around the second joint the frame still follows the first. Fully bent the frame drifts
    up to 0.2 m off the rubber - the kink and gap the user saw with the PMDG 777 (E2R, 2026-12-09). Each frame vertex
    on the bend joints gets the joints and weights of the nearest rubber vertex (bind pose), so they bend together.
    YSSY: the same canopy (Door001 / Capote001 in LOD0, ..002 in LOD1, none in LOD2) with Asobo's joint names
    (DoorLeft_CTRL2 .. DoorRight_CTRL009); the frame drifted up to 0.76 m bent (tools/check_hood_frame.py).
    The bend joints are the ones FlyTampa's Link_Bend_L / _R animations turn."""
    g, nodes = gl.g, gl.g['nodes']
    base = lambda n: n.get('name', '').rstrip('0123456789')
    dn = next((n for n in nodes if base(n) == 'Door' and 'skin' in n and 'mesh' in n), None)
    cn = next((n for n in nodes if base(n) == 'Capote' and 'skin' in n and 'mesh' in n), None)
    if dn is None or cn is None:
        return
    HOOD_CHAIN = {nodes[c['target']['node']].get('name') for a in g['animations'] if a['name'] in ('Link_Bend_L', 'Link_Bend_R')
                  for c in a['channels']}
    if not HOOD_CHAIN:
        raise SystemExit('hood_frame_skin: no Link_Bend animations')

    def read(i):
        a = g['accessors'][i]
        bv = g['bufferViews'][a['bufferView']]
        n = {'VEC3': 3, 'VEC4': 4}[a['type']]
        f, sz = {5126: ('f', 4), 5123: ('H', 2), 5121: ('B', 1)}[a['componentType']]
        st = bv.get('byteStride') or n * sz
        o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [struct.unpack_from('<%d%s' % (n, f), gl.bin, o + k * st) for k in range(a['count'])]

    dj = [nodes[j].get('name') for j in g['skins'][dn['skin']]['joints']]
    cj = [nodes[j].get('name') for j in g['skins'][cn['skin']]['joints']]
    cat = g['meshes'][cn['mesh']]['primitives'][0]['attributes']
    cp, cjo, cw = read(cat['POSITION']), read(cat['JOINTS_0']), read(cat['WEIGHTS_0'])
    for prim in g['meshes'][dn['mesh']]['primitives']:
        at = prim['attributes']
        if 'JOINTS_0' not in at:
            continue
        if g['accessors'][at['JOINTS_0']]['componentType'] != 5123 or g['accessors'][at['WEIGHTS_0']]['componentType'] != 5123:
            raise SystemExit('hood_frame_skin: unexpected joint / weight format')
        dp, djo, dw = read(at['POSITION']), read(at['JOINTS_0']), read(at['WEIGHTS_0'])
        nj, nw, changed = [], [], 0
        for v, j, w in zip(dp, djo, dw):
            if not any(w[k] and dj[j[k]] in HOOD_CHAIN for k in range(4)):
                nj.append(tuple(j)); nw.append(tuple(w))
                continue
            q = min(range(len(cp)), key=lambda i: sum((a - b) ** 2 for a, b in zip(cp[i], v)))
            names = [cj[cjo[q][k]] if cw[q][k] else None for k in range(4)]
            if any(nm is not None and nm not in dj for nm in names):
                raise SystemExit('hood_frame_skin: joint %s not in the frame skin' % names)
            nj.append(tuple(dj.index(nm) if nm else 0 for nm in names)); nw.append(tuple(cw[q]))
            changed += nj[-1] != tuple(j) or nw[-1] != tuple(w)
        # The frame's attributes are interleaved in one vertex view (FlyTampa / Asobo exporter, stride 48); a mesh with
        # its joints / weights moved to views of their own was not drawn at all (the white frame vanished, user test
        # 2026-12-09). So: copy the frame's whole vertex block, write the new joints / weights into the copy, and
        # point every attribute of the frame at that copy (same stride, offsets and target).
        accs = {k: g['accessors'][i] for k, i in at.items()}
        views = {a['bufferView'] for a in accs.values()}
        if len(views) != 1:
            raise SystemExit('hood_frame_skin: frame attributes not in one vertex view')
        view = g['bufferViews'][views.pop()]
        st = view['byteStride']
        lo = min(a.get('byteOffset', 0) for a in accs.values())
        base = view.get('byteOffset', 0) + lo
        block = bytearray(gl.bin[base:base + st * len(dp)])
        jo, wo = accs['JOINTS_0'].get('byteOffset', 0) - lo, accs['WEIGHTS_0'].get('byteOffset', 0) - lo
        for k in range(len(dp)):
            struct.pack_into('<4H', block, k * st + jo, *nj[k])
            struct.pack_into('<4H', block, k * st + wo, *nw[k])
        vi = gl.add_view(bytes(block))
        g['bufferViews'][vi].update({'byteStride': st, 'target': view.get('target', 34962),
                                     'name': view.get('name', 'BufferViewVertex') + '_SYJW_frame'})
        for key, a in accs.items():
            na = dict(a)
            na['bufferView'] = vi
            na['byteOffset'] = a.get('byteOffset', 0) - lo
            g['accessors'].append(na)
            at[key] = len(g['accessors']) - 1
        print('    canopy frame: %d of %d vertices re-skinned to follow the bellows' % (changed, len(dp)))


def hide_lights(gl):
    """sim-wings' warning lights (FlashLight / FloodLight) are switched by the sim's jetway wheel speed, which
    these code-driven objects never have: hidden, as the parked sim jetways show them."""
    for n in ('FlashLight', 'FloodLight'):
        if n in gl.idx:
            node = gl.node(n)
            node['scale'] = [0.0, 0.0, 0.0]


# speed of these from an L:var the module sets per move (RPN in the template's SPEED), so they finish together
SYNCED = {'TILT': '(L:%sTILT_SPEED, number)', 'TILT_INV': '(L:%sTILT_SPEED, number)', 'LEG': '(L:%sLEG_SPEED, number)'}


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


# FlyTampa's animated jetway at rest: the lower rotunda plate (rotator mesh) and the cab head's lower plate, model
# heights (m), per model folder; measured from the plates (18 vertices, 2.78 m across) as tools/analysis does
ROT_PLATE_Z = {'model': 4.681, 'model.opus': 4.681, 'model.low': 3.894}
HEAD_PLATE_Z = {'model': 4.663, 'model.opus': 4.663, 'model.low': 4.005}


def static_pose(j, sub):
    """Our copy of a FlyTampa static jetway in the static's own pose (user test 2026-12-10: the copies stood up to
    1.7 m too high and 3 m too short next to the terminal's walkways). FlyTampa's statics are a separate model: their
    rotunda is 0.7..1.7 m lower than the animated jetway's and their tunnel climbs to the cab. So the copy's rotunda is
    lowered to the static's (raise_m < 0: the column shortened, the tilt pivot lowered) and it parks with the static's
    tilt and length (park_tilt, park_dist_m: rotunda axis to cab axis)."""
    if 'static_rot_z' not in j:
        return
    # User test 2026-12-10 (3): the static's own height and downward tilt looked too low and pitched down next to the
    # moving jetways at the same pier. Now: FlyTampa's normal height and a level tunnel (as its animated jetway at
    # rest); only the static's length is kept, so the cab parks where the static's cab was.
    j['park_dist_m'] = j['static_cab_dist_m']


def build_jetway(j, out_dir):
    """One jetway SimObject. Returns (geometry, parked values, speeds)."""
    jw_dir, src = find_model(j['model'])
    static_pose(j, os.path.basename(src))
    lods, xmax, beh = model_xmls(jw_dir, src)
    tele = xmax['tele']
    ext_max = {'ext2': tele[0][1], 'ext3': tele[1][1] if len(tele) > 1 else 0.0}
    obj_dir = os.path.join(out_dir, 'SimObjects', 'Misc', 'SYJW_' + j['id'])
    model_dir = os.path.join(obj_dir, 'model')
    os.makedirs(model_dir)
    os.makedirs(os.path.join(obj_dir, 'texture'))
    # FlyTampa's textures: all six variants share SimObjects/Landmarks/ft_yssy_jetway_A/texture
    open(os.path.join(obj_dir, 'texture', 'texture.cfg'), 'w').write(
        '[fltsim]\nfallback.1=..\\..\\..\\Landmarks\\%s\\texture\n' % os.path.basename(jw_dir))
    geo, rest = None, None
    lod0 = Gltf(os.path.join(src, lods[0][1]))
    for _, f in lods:
        gl = Gltf(os.path.join(src, f))
        if f != lods[0][1]:
            lod_bone_names(gl, lod0)
            borrow_hood_anims(gl, lod0)         # (YSSY's LOD1 has none: LOD0's go on its canopy bones)
        if len(lods) > 1 and f == lods[1][1]:   # the next LOD only (the far LOD2 stays as it is)
            borrow_head_mesh(gl, lod0)
        if j.get('raise_m'):
            # upper-deck jetway (A113's A380 bridge): sim-wings' static is this model with the rotunda 3.52 m higher.
            # Lift Rotation_Base (RIG's child), not RIG (EDDF: a changed first bone of a skin is not carried over).
            # Raised for the measurements only; the saved model keeps the rest pose and gets the raise as an
            # animation track (MSFS does not apply changed rest positions of skinned bones - seen twice at EDDF).
            rb = gl.node('Rotation_Base')
            t = list(rb.get('translation', [0, 0, 0]))
            S = gl.world()[gl.parent('Rotation_Base')][2]     # (EDDF: RIG, scaled; FlyTampa: SOL)
            rb['translation'] = [t[0], t[1] + j['raise_m'] / S, t[2]]
            raise_track = (t, [t[0], t[1] + j['raise_m'] / S, t[2]])
        lo = tele_lo(gl, ext_max, j.get('shorten_m', 0))
        if geo is None:
            geo = geometry(gl, xmax, beh)
            S = geo['scale']
            # the telescope animations span 0..the usable maximum (FB: capped by the tunnel meshes, see geometry());
            # the module scales EXT2 / EXT3 with e2Max / e3Max, so the animation and the geometry must agree
            ext_max = {'ext2': geo['e2_max'] / S, 'ext3': geo['e3_max'] / S if ext_max['ext3'] > 0 else 0.0}
            geo['e2_lo'], geo['e3_lo'] = lo['ext2'] * S, lo['ext3'] * S
            if j.get('shorten_m'):    # the solver may use the extra retraction too
                geo['e2_min'], geo['e3_min'] = min(geo['e2_min'], geo['e2_lo']), min(geo['e3_min'], geo['e3_lo'])
        r = build_model(gl, ext_max, lo)
        hood_frame_skin(gl)
        hide_lights(gl)
        if j.get('raise_m'):
            # the rotunda's column (root mesh STATIC, not skinned): stretched up to the raised rotunda
            if 'STATIC' in gl.idx:
                col = gl.node('STATIC')
                top = 5.166 - 0.25   # the column's top in the model (its mesh ends at 4.91)
                col['scale'] = [1.0, (top + j['raise_m']) / top, 1.0]
            else:   # FlyTampa: the column 'root' (and its LOD copies) - every mesh outside Rotation_Base, on the ground
                below = set()
                stack = [gl.idx['Rotation_Base']]
                while stack:
                    i = stack.pop(); below.add(i); stack += gl.g['nodes'][i].get('children', [])
                for i, n in enumerate(gl.g['nodes']):
                    if 'mesh' in n and i not in below and 'skin' not in n:
                        acc = [gl.g['accessors'][p['attributes']['POSITION']] for p in gl.g['meshes'][n['mesh']]['primitives']]
                        top = max(a['max'][1] for a in acc)
                        assert min(a['min'][1] for a in acc) > -0.05 and n.get('translation', [0, 0, 0])[1] == 0, n.get('name')
                        n['scale'] = [1.0, (top + j['raise_m']) / top, 1.0]   # (turned about Y only: local Y = up)
            orig_t, raised_t = raise_track
            gl.node('Rotation_Base')['translation'] = orig_t          # Aerosoft's rest pose back
            an = next(a for a in gl.g['animations'] if a['name'] == 'JW2_ROT')
            an['samplers'].append({'input': an['samplers'][0]['input'],
                                   'output': gl.add_accessor([raised_t] * gl.g['accessors'][an['samplers'][0]['input']]['count'], 'VEC3'),
                                   'interpolation': 'LINEAR'})
            an['channels'].append({'sampler': len(an['samplers']) - 1, 'target': {'node': gl.idx['Rotation_Base'], 'path': 'translation'}})
        if j.get('shorten_m'):        # parked: fully in, the length of Aerosoft's short jetway
            r['EXT2'] = r['EXT3'] = 0
        if j.get('park_tilt') or j.get('park_yaw') or j.get('raise_m') or j.get('park_dist_m'):
            # parked in the static's own pose (tunnel tilt, cab turn: tools/verify_statics.py), the cab level as
            # the module keeps it, and the wheel leg on the ground
            t = j.get('park_tilt', 0.0)
            r['TILT'] = round(50 + t / TILT_RANGE * 50, 3)
            r['TILT_INV'] = round(100 - r['TILT'], 3)
            r['CAB'] = round(50 + j.get('park_yaw', 0.0) / CAB_RANGE * 50, 3)
            tr = math.radians(t)
            e2, e3 = geo['e2_rest'], geo['e3_rest']
            if j.get('park_dist_m'):   # the static's length: both telescopes in the rest proportion
                e = (j['park_dist_m'] - geo['p0'] + geo['piv_dy'] * math.sin(tr)) / math.cos(tr) - geo['piv_x']
                k = e / (e2 + e3)
                e2, e3 = min(e2 * k, geo['e2_max']), min(e3 * k, geo['e3_max'])
                r['EXT2'] = round((e2 - geo['e2_lo']) / (geo['e2_max'] - geo['e2_lo']) * 100, 3)
                r['EXT3'] = round((e3 - geo['e3_lo']) / (geo['e3_max'] - geo['e3_lo']) * 100, 3) if geo['e3_max'] > 0 else 0
            h_top = geo['h1'] + (e2 + e3 + geo['leg_x']) * math.sin(tr) + geo['leg_dy'] * math.cos(tr)
            local = (h_top - geo['leg_contact']) / geo['scale']
            r['LEG'] = round((local - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100, 3)
        rest = rest or r
        gl.save(os.path.join(model_dir, f))
    lv = j['lvar_prefix']
    driven = [  # (animation, L:var, speed in L:var units per second); the controller mirrors these
        ('JW2_ROT', 'ROT', 1.2),                                  # ~4.3 deg/s
        ('JW2_TILT', 'TILT', 4.0),                                # default; the module sets L:..TILT_SPEED / LEG_SPEED
        ('JW2_CABLEVEL', 'TILT_INV', 4.0),                        # per move so tilt and leg end with the telescopes
        ('JW2_LEGLEVEL', 'TILT_INV', 4.0),                        # (user test at KLAS E1: the leg was much faster than
                                                                  # the tilt and lifted the wheels off the ground)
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
<!-- Code-driven copy of FlyTampa {j['model']} ({j['id']}), built from the user's own install. Personal use only.
     Moved by the YSSY Jetways module through L:{lv}*; parked values: see tools/wasm/stands.h -->
<ModelInfo version="1.1" guid="{{{uuid.uuid4()}}}">
	<LODS>
{lod_xml}
	</LODS>
{decl}
</ModelInfo>

<ModelBehaviors>
	<Include Path="Asobo\\Misc\\SimObjects.xml"/>
	<Component ID="JW2_MOVE">
{chr(10).join(smooth(lv, a, v, SYNCED[v] % lv if v in SYNCED else s) for a, v, s in driven)}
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
    if oid == 0x1D and (osz < 82 or struct.unpack_from('<I', obj, 76)[0] + 82 + 3 != osz):   # FlyTampa's short 0x1D (title at +54)
        fixed = 48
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


NONE_TITLE = 'syjw_none'   # the invisible object the retargeted jetway records spawn (see record_placements)
# the same object under a title as long as FlyTampa's (16): the installer gives it, in place, to a FlyTampa jetway that
# another YSSY add-on (the BeyondATC taxi mod z-ntnv-yssy) places as a SimObject on a record jetway's spot (142, 144)
NONE_TITLE16 = 'syjw_none_jetway'


def placement_cells(b):
    """QMID cells of the vendor BGL's placement subsections (0x25) with the positions of their placements."""
    cells = []
    nsec = struct.unpack_from('<I', b, 0x14)[0]
    for s in range(nsec):
        t, _, nsub, off, _ = struct.unpack_from('<IIIII', b, 0x38 + s * 20)
        if t != 0x25:
            continue
        for k in range(nsub):
            q, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
            pts, p = [], o
            while p < o + ssz:
                rid, rsz = struct.unpack_from('<HH', b, p)
                lo, la = struct.unpack_from('<II', b, p + 4)
                pts.append((latf(la), lonf(lo)))
                p += rsz
            cells.append((q, pts))
    return cells


def static_obj(b, rec_offset, title, lat, lon, hdg):
    """The 0x19 SimObject placement of our copy of a FlyTampa static jetway: its stand's record object (FlyTampa's
    flags: on the ground, AGL 0) with our title, at the static's rotunda, heading along the static's tunnel."""
    rec = retargeted(b[rec_offset:rec_offset + struct.unpack_from('<I', b, rec_offset + 2)[0]], title)
    obj = bytearray(rec[18:18 + struct.unpack_from('<I', rec, 14)[0]])
    struct.pack_into('<II', obj, 4, round((lon + 180) * (3 * 0x10000000) / 360), latr(lat))
    struct.pack_into('<H', obj, 22, round(hdg % 360 * 65536 / 360) & 0xffff)
    return bytes(obj)


def record_placements(b, recs, statics=()):
    """A jetway the sim spawns from an airport's jetway record ignores our animations (KSFO's 0x113 record, seen live
    at G3; the same copy placed as scenery moves). YSSY's record is the older 0x56 kind (0x19 objects), done the same
    way as CYYZ / KLAS to be safe: the records point at an invisible object and each record jetway's own object (same
    position / heading, our title) is placed as plain scenery here, in the QMID cell of the vendor's nearest
    placement; so are our copies of FlyTampa's static jetways (statics: ready 0x19 objects, static_obj).
    recs: [(record offset, our title)] -> BGL bytes."""
    cells = placement_cells(b)
    per = {}
    for p, title in recs:
        osz = struct.unpack_from('<I', b, p + 14)[0]
        new = retargeted(b[p:p + struct.unpack_from('<I', b, p + 2)[0]], title)
        obj = new[18:18 + struct.unpack_from('<I', new, 14)[0]]
        assert obj[:2] in (b'\x19\x00', b'\x1d\x00'), 'record without a 0x19 / 0x1D SimObject'
        lo, la = struct.unpack_from('<II', obj, 4)
        pos = (latf(la), lonf(lo))
        q = min(cells, key=lambda c: min(dist(pos, x) for x in c[1]))[0]
        per.setdefault(q, []).append(obj)
    for obj in statics:      # our copies of FlyTampa's static jetways (static_obj)
        lo, la = struct.unpack_from('<II', obj, 4)
        pos = (latf(la), lonf(lo))
        q = min(cells, key=lambda c: min(dist(pos, x) for x in c[1]))[0]
        per.setdefault(q, []).append(obj)
    keys = sorted(per)
    hdr = bytearray(b[:0x38])
    struct.pack_into('<I', hdr, 0x14, 1)
    sub_off = 0x38 + 20
    data_off = sub_off + 16 * len(keys)
    tab = struct.pack('<5I', 0x25, 1, len(keys), sub_off, 16 * len(keys))
    sub, data = b'', b''
    for q in keys:
        d = b''.join(per[q])
        sub += struct.pack('<4I', q, len(per[q]), data_off + len(data), len(d))
        data += d
    return bytes(hdr) + tab + sub + data


def none_simobject(root):
    """SimObject 'syjw_none' (and 'syjw_none_jetway'): a model with one empty node - what the retargeted jetway records spawn."""
    d = os.path.join(root, 'SimObjects', 'Misc', 'SYJW_NONE')
    os.makedirs(os.path.join(d, 'model'))
    open(os.path.join(d, 'sim.cfg'), 'w').write('[fltsim.0]\ntitle=%s\nmodel=\ntexture=\n\n[fltsim.1]\ntitle=%s\nmodel=\ntexture=\n\n'
                                                '[General]\ncategory=StaticObject\n' % (NONE_TITLE, NONE_TITLE16))
    open(os.path.join(d, 'model', 'model.CFG'), 'w').write('[models]\nnormal=model.xml\n')
    open(os.path.join(d, 'model', 'model.xml'), 'w').write(
        '<?xml version="1.0" encoding="utf-8" ?>\n<ModelInfo version="1.1" guid="{6b0f3c52-6a0e-4f43-9d55-3e1f0a7c5a11}">\n'
        '\t<LODS>\n\t\t<LOD MinSize="0" ModelFile="none.gltf"/>\n\t</LODS>\n</ModelInfo>\n')
    json.dump({'asset': {'version': '2.0', 'generator': 'YSSY Jetways'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
               'nodes': [{'name': 'SYJW_None'}]}, open(os.path.join(d, 'model', 'none.gltf'), 'w'))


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
                if rid == 0x0B:   # (KSFO.bgl: the 92-byte layout, GUID at +72; FlyTampa KLAS: 64 bytes, +44)
                    lo, la = struct.unpack_from('<II', b, p + 4)
                    go = 72 if rsz == 92 else 44
                    out.append((p, b[p:p + rsz], latf(la), lonf(lo), str(uuid.UUID(bytes_le=b[p + go:p + go + 16]))))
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
scene, retarget, report, single_recs = [], {}, [], set()
c_stands, c_jw, geo_seen, s_objs = [], [], {}, []
for st in sel:
    first = len(c_jw)
    for j in st['jetways']:
        geo, rest, speed = build_jetway(j, build)
        c_jw.append((j, geo, rest, speed))
        report.append('  %-6s %-7s %-22s -> %s  e2/e3 max %.1f/%.1f, rotunda pivot h %.2f, cab fwd %.2f, scale %.2f, ground check %+.3f, pivot check %.3f, axis %.3f/%.3f' % (
            j['id'], j['kind'], j['model'], j['title'], geo['e2_max'], geo['e3_max'], geo['h1'], geo['cab_fwd'], geo['scale'], geo['ground_check'], geo['pivot_check'], geo['axis_x'], geo['axis_z']))
        if j['kind'] == 'record':
            retarget[j['record_offset']] = j['title']
            if not st['multi']:
                single_recs.add(j['record_offset'])
        elif j.get('static_simobject'):
            pass   # (a FlyTampa jetway placed as a SimObject would get our title in place, as at CYYZ: none at YSSY)
        elif j['kind'] == 'static':
            pass   # placed as scenery below (static_obj), from its stand's record object
    rec = next(j for j in st['jetways'] if j['kind'] == 'record')
    c_stands.append((st, first, len(c_jw) - first, rec))
    for j in st['jetways']:
        if j['kind'] == 'static':
            s_objs.append(static_obj(pb, rec['record_offset'], j['title'], j['lat'], j['lon'], j['heading']))
json.dump(scene, open(build.rstrip('/\\') + '.scene.json', 'w'), indent=1)
# for the installer (tools/release/Setup.cs): what to build and which sim jetway record each one replaces
setup_list = []
for st, first, n, rec in c_stands:
    for j, g, rest, sp in c_jw[first:first + n]:
        setup_list.append({'id': j['id'], 'title': j['title'], 'lvar_prefix': j['lvar_prefix'], 'model': j['model'],
                           'model_dir': os.path.basename(find_model(j['model'])[0]), 'model_sub': os.path.basename(find_model(j['model'])[1]), 'raise_m': j.get('raise_m', 0), 'shorten_m': j.get('shorten_m', 0),
                           'ext_max': [round(g['e2_max'] / g['scale'], 6), round(g['e3_max'] / g['scale'], 6)],
                           'park_tilt': j.get('park_tilt', 0), 'park_yaw': j.get('park_yaw', 0),
                           'kind': j['kind'], 'record': '%s%s' % (st['name'], j['suffix']) if j['kind'] == 'record' else None,
                           'stand': st['name'], 'single': not st['multi'],
                           'simobject': j.get('static_model') if j.get('static_simobject') else None,
                           'lat': j['lat'], 'lon': j['lon']})
json.dump({'jetways': setup_list}, open(build.rstrip('/\\') + '.jetways.json', 'w'), indent=1)
# for the SDK project: no jetways (every copy is in the Community package)
json.dump([], open(build.rstrip('/\\') + '.project.json', 'w'))

# Community package loaded at sim start (a change needs an MSFS restart): the airport override (records -> the
# invisible syjw_none), the record jetways placed as scenery, and every copy (they must exist when the scenery loads).
# The placed (P) jetways need FlyTampa's own placement retitled (installer only: release build). The SDK project has
# only the module and the app.
ap = os.path.join(build, 'records', 'zz-yssy-jetways-records')
os.makedirs(os.path.join(ap, 'scenery'))
open(os.path.join(ap, 'scenery', 'syjw_yssy_airport.bgl'), 'wb').write(airport_override(pb, {p: NONE_TITLE for p in retarget}))
open(os.path.join(ap, 'scenery', 'syjw_yssy_jetways.bgl'), 'wb').write(record_placements(pb, sorted(retarget.items()), s_objs))
none_simobject(ap)
# release (tools/release/make_release.py): the record jetways' placements, multi-jetway and single stands apart
# (the installer leaves the singles file out unless that option is chosen); the statics' copies go with the multi file
for name, keep, extra in (('placements_multi', lambda p: p not in single_recs, s_objs), ('placements_singles', lambda p: p in single_recs, [])):
    sub = sorted((p, t) for p, t in retarget.items() if keep(p))
    if sub:
        open(build.rstrip('/\\') + '.%s.bgl' % name, 'wb').write(record_placements(pb, sub, extra))
for jw, g, rest, sp in c_jw:
    shutil.copytree(os.path.join(build, 'SimObjects', 'Misc', 'SYJW_' + jw['id']), os.path.join(ap, 'SimObjects', 'Misc', 'SYJW_' + jw['id']))
# FlyTampa's package is CUSTOM_AIRPORT (KSFO: a CUSTOM_AIRPORT_PATCH override did not take, and the vendor's
# exclusions hid placements of an earlier-loading package). Same hint, so the name decides: zz- loads after flytampa-.
write_package(ap, 'YSSY Jetways - airport records + their jetways (dev)', 'CUSTOM_AIRPORT')

# stands.h for the controller
H = ['// Generated by tools/build_jetways.py from the user\'s FlyTampa YSSY install - do not edit by hand.',
     '// Geometry in metres / degrees, model axes: +X = tunnel at rest, Y up (see tools/build_jetways.py geometry()).',
     '#pragma once',
     'struct Geom { double h1, p0, e2Max, e3Max, pivX, pivDy, cabFwd, cabDir0, cabDy, legX, legDy, legContact,',
     '              depMaxL, depMaxR, wheelR, scale, e2Min, e3Min, e2Lo, e3Lo, axX, axZ; };   // scale: of the tunnel nodes (L:var',
     '              // ranges are in their units); e2Lo / e3Lo: telescope at EXT = 0 (0, or below the rest for a shortened jetway);',
     '              // axX / axZ: the rotunda axis in the model (m; FlyTampa YSSY: 0 / 0, see placeRotunda)',
     'struct ParkVal { const char *name; double v; };',
     'struct JwDef { const char *id, *lv, *title; int record; double lat, lon, hdg; const char *model; Geom g;',
     '               const ParkVal *park; int nPark; double spdExt2, spdExt3; };',
     'struct StandDef { const char *name; int first, n; double lat, lon; int single; double plat, plon; };   // lat/lon: its first',
     '// sim jetway; single: a single-jetway stand (installer option) - driven only when its jetway object is really in the',
     '// sim; plat/plon: its parking spot in FlyTampa\'s airport file (YSSY: 10 / D10 share the number 10)']
for i, (j, g, rest, sp) in enumerate(c_jw):
    H.append('static const ParkVal PARK_%d[] = {%s};' % (i, ', '.join('{"%s", %s}' % kv for kv in sorted(rest.items()))))
H.append('static const JwDef JWS[] = {')
for i, (j, g, rest, sp) in enumerate(c_jw):
    H.append('    {"%s", "%s", "%s", %d, %.8f, %.8f, %.4f, "%s",' % (
        j['id'], j['lvar_prefix'], j['title'], 1 if j['kind'] == 'record' else 0, j['lat'], j['lon'], j['heading'], j['model']))
    H.append('     {%s}, PARK_%d, %d, %s, %s},' % (', '.join('%.4f' % g[k] for k in (
        'h1', 'p0', 'e2_max', 'e3_max', 'piv_x', 'piv_dy', 'cab_fwd', 'cab_dir0', 'cab_dy', 'leg_x', 'leg_dy',
        'leg_contact', 'dep_max_l', 'dep_max_r', 'wheel_r', 'scale', 'e2_min', 'e3_min', 'e2_lo', 'e3_lo', 'axis_x', 'axis_z')), i, len(rest), sp['EXT2'], sp['EXT3']))
H.append('};')
H.append('static const StandDef STANDS[] = {')
for st, first, n, rec in c_stands:
    H.append('    {"%s", %d, %d, %.8f, %.8f, %d, %.8f, %.8f},' % (st['name'], first, n, rec['lat'], rec['lon'], 0 if st['multi'] else 1,
                                                       st['park']['lat'], st['park']['lon']))
H.append('};')
H.append('static const int NJWS = %d, NSTANDS = %d;' % (len(c_jw), len(c_stands)))
open(os.path.join(here, 'wasm', 'stands.h'), 'w').write('\n'.join(H) + '\n')

print('built %d jetways at %d stands into %s' % (len(c_jw), len(c_stands), build))
print('\n'.join(report))
print('Community package: %s (airport override, %d jetway records retargeted; jetway objects)' % (ap, len(retarget)))
print('scene: %d entries -> %s.scene.json; controller data -> tools/wasm/stands.h' % (len(scene), build.rstrip('/\\')))
