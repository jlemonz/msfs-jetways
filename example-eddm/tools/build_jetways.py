"""Build EDDM's code-driven jetways from the user's own sim-wings Munich install (port of the EDDF Jetways builder).

usage: python build_jetways.py <simwings-airport-eddm-munich folder> <stands.json> <stands, e.g. 245 or 245,A113 or ALL> <build folder>

For every jetway of the chosen stands (stands.json from make_stands.py):
  - a copy of sim-wings' animated jetway model (all LODs) with JW2_* animations for the parts the sim
    normally moves by IK, driven by L:MUJW_<id>_<NAME> (see build_model) -> <build>/SimObjects/Misc/MUJW_<id>
  - its geometry, measured from the model's rig, for the controller -> tools/wasm/stands.h
Static jetways: placement on the static's spot (heading turned to the rig's axes) + exclusion -> <build>.scene.json
  (tools/make_project.py turns it into the SDK project's scenery XML).
Sim jetway records: an airport-only override BGL (sim-wings' airport record with those records' SimObject
  titles pointed at our copies, nothing else changed) -> <build>/records/zz-eddm-jetways-records (Community).
Nothing in sim-wings' package is changed.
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
PLACEMENTS = os.path.join(as_pkg, 'scenery', 'simwings', 'EDDM', 'EDDMAirport.bgl')   # airport record + placements
JW_DIRS = [os.path.join(as_pkg, 'SimObjects', 'Landmarks', 'EDDM_Jetway')]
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
LEG_MIN, LEG_MAX = -6.0, 14.0  # leg (Bone08 / Bone_Leg_02) translation X; sim-wings' IK allows 0.6..6, the raised
                               # upper-deck jetway needs ~7 (module: same range, LEG_MIN / LEG_MAX in mujw.cpp)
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
    for d in JW_DIRS:
        p = os.path.join(d, 'model.' + model)
        if os.path.isdir(p):
            return d, p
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

    def tmpl(name, tag):
        blk = xml.split('Name="%s"' % name)[1].split('</UseTemplate>')[0]
        return float(blk.split('<%s>' % tag)[1].split('</%s>' % tag)[0])
    return lods, xmax, {'dep_max_l': tmpl('ASOBO_Jetway_Hood_Left_Deployment', 'MAX_ANGLE'),
                        'dep_max_r': tmpl('ASOBO_Jetway_Hood_Right_Deployment', 'MAX_ANGLE'),
                        'wheel_r': tmpl('ASOBO_Jetway_Wheel_Roll', 'WHEEL_RADIUS')}


# bone names per model family: v01 / v02 (Bone01..Bone09) and v03 (Bone_bridge_A, Bone_Bridge_B/C, Bone_Leg_*)
BONES = {'tilt': ('Bone01', 'Bone_bridge_A'), 'ext2': ('Bone02', 'Bone_Bridge_B'), 'ext3': ('Bone03', 'Bone_Bridge_C'),
         'pivot': ('Pivot', 'Rotation_Head'), 'contact': ('Contact',),
         'legtop': ('Bone07', 'Bone_Leg_01'), 'legbottom': ('Bone08', 'Bone_Leg_02'), 'legcontact': ('Bone09', 'Bone_Leg_03')}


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
    for n in [x for x in ('Rotation_Base', b1n, b2n, b3n) if x]:
        r = gl.rest_r(n)
        assert abs(r[3]) > 0.9999, 'rest rotation on %s - geometry assumes none' % n
    rb, b1 = W['Rotation_Base'][0], W[b1n][0]
    S = W[b1n][2]                                  # scale of the tunnel's frame (sim-wings: 1; Aerosoft had 0.85)
    t2, t3, tp = gl.rest_t(b2n), gl.rest_t(b3n) if b3n else [0.0, 0.0, 0.0], gl.rest_t(pv)
    tele = xmax['tele']
    (m2, x2), (m3, x3) = tele[0], (tele[1] if len(tele) > 1 and b3n else (t3[0], t3[0]))
    for n in [x for x in ('Rotation_Base', b1n, b2n, b3n, pv, dc, ltn, lbn, lcn) if x]:
        assert W[n][2] is not None, 'uneven scale above %s - geometry assumes an even scale' % n
    pw, cw = W[pv][0], W[dc][0]
    cv = [c - p for c, p in zip(cw, pw)]          # pivot -> door contact, cab at rest (model space, metres)
    lt, lb, lc = gl.rest_t(ltn), gl.rest_t(lbn), gl.rest_t(lcn)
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


def build_model(gl, ext_max, lo=None):
    lo = lo or {'ext2': 0.0, 'ext3': 0.0}
    """Add our animations to one LOD. Returns the parked L:var values."""
    pv = gl.bone('pivot')
    gl.insert_parent(pv, 'JW2_CabLevel')
    gl.add_anim('JW2_ROT', 'Rotation_Base', 'rotation',
                [(v, qmul(quat(Y, (v - 50) / 50 * ROT_RANGE), gl.rest_r('Rotation_Base'))) for v in range(0, 101, 5)])
    b1n = gl.bone('tilt')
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
    gl.add_anim('JW2_WHEEL_STEER', 'Wheel_Ctrl_Orient', 'rotation',
                [(v, qmul(quat(X, (v - 50) / 50 * 90), gl.rest_r('Wheel_Ctrl_Orient'))) for v in range(0, 101, 5)])
    gl.add_anim('JW2_WHEEL_ROLL', 'Wheel_Ctrl_Rotate', 'rotation',
                [(v, qmul(gl.rest_r('Wheel_Ctrl_Rotate'), quat(Z, (v - 50) * 36.0))) for v in range(0, 101, 1)])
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


def hide_lights(gl):
    """sim-wings' warning lights (FlashLight / FloodLight) are switched by the sim's jetway wheel speed, which
    these code-driven objects never have: hidden, as the parked sim jetways show them."""
    for n in ('FlashLight', 'FloodLight'):
        if n in gl.idx:
            node = gl.node(n)
            node['scale'] = [0.0, 0.0, 0.0]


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


def build_jetway(j, out_dir):
    """One jetway SimObject. Returns (geometry, parked values, speeds)."""
    jw_dir, src = find_model(j['model'])
    lods, xmax, beh = model_xmls(jw_dir, src)
    tele = xmax['tele']
    ext_max = {'ext2': tele[0][1], 'ext3': tele[1][1] if len(tele) > 1 else 0.0}
    obj_dir = os.path.join(out_dir, 'SimObjects', 'Misc', 'MUJW_' + j['id'])
    model_dir = os.path.join(obj_dir, 'model')
    os.makedirs(model_dir)
    os.makedirs(os.path.join(obj_dir, 'texture'))
    open(os.path.join(obj_dir, 'texture', 'texture.cfg'), 'w').write(
        '[fltsim]\nfallback.1=..\\..\\..\\Landmarks\\%s\\texture\n' % os.path.basename(jw_dir))
    geo, rest = None, None
    for _, f in lods:
        gl = Gltf(os.path.join(src, f))
        if j.get('raise_m'):
            # upper-deck jetway (A113's A380 bridge): sim-wings' static is this model with the rotunda 3.52 m higher.
            # Lift Rotation_Base (RIG's child), not RIG (EDDF: a changed first bone of a skin is not carried over).
            # Raised for the measurements only; the saved model keeps the rest pose and gets the raise as an
            # animation track (MSFS does not apply changed rest positions of skinned bones - seen twice at EDDF).
            rb = gl.node('Rotation_Base')
            t = list(rb.get('translation', [0, 0, 0]))
            S = gl.world()['RIG'][2]
            rb['translation'] = [t[0], t[1] + j['raise_m'] / S, t[2]]
            raise_track = (t, [t[0], t[1] + j['raise_m'] / S, t[2]])
        lo = tele_lo(gl, ext_max, j.get('shorten_m', 0))
        if geo is None:
            geo = geometry(gl, xmax, beh)
            S = geo['scale']
            geo['e2_lo'], geo['e3_lo'] = lo['ext2'] * S, lo['ext3'] * S
            if j.get('shorten_m'):    # the solver may use the extra retraction too
                geo['e2_min'], geo['e3_min'] = min(geo['e2_min'], geo['e2_lo']), min(geo['e3_min'], geo['e3_lo'])
        r = build_model(gl, ext_max, lo)
        hide_lights(gl)
        if j.get('raise_m'):
            # the rotunda's column (root mesh STATIC, not skinned): stretched up to the raised rotunda
            if 'STATIC' in gl.idx:
                col = gl.node('STATIC')
                top = 5.166 - 0.25   # the column's top in the model (its mesh ends at 4.91)
                col['scale'] = [1.0, (top + j['raise_m']) / top, 1.0]
            orig_t, raised_t = raise_track
            gl.node('Rotation_Base')['translation'] = orig_t          # Aerosoft's rest pose back
            an = next(a for a in gl.g['animations'] if a['name'] == 'JW2_ROT')
            an['samplers'].append({'input': an['samplers'][0]['input'],
                                   'output': gl.add_accessor([raised_t] * gl.g['accessors'][an['samplers'][0]['input']]['count'], 'VEC3'),
                                   'interpolation': 'LINEAR'})
            an['channels'].append({'sampler': len(an['samplers']) - 1, 'target': {'node': gl.idx['Rotation_Base'], 'path': 'translation'}})
        if j.get('shorten_m'):        # parked: fully in, the length of Aerosoft's short jetway
            r['EXT2'] = r['EXT3'] = 0
        if j.get('park_tilt') or j.get('park_yaw') or j.get('raise_m'):
            # parked in the static's own pose (tunnel tilt, cab turn: tools/verify_statics.py), the cab level as
            # the module keeps it, and the wheel leg on the ground
            t = j.get('park_tilt', 0.0)
            r['TILT'] = round(50 + t / TILT_RANGE * 50, 3)
            r['TILT_INV'] = round(100 - r['TILT'], 3)
            r['CAB'] = round(50 + j.get('park_yaw', 0.0) / CAB_RANGE * 50, 3)
            tr = math.radians(t)
            h_top = geo['h1'] + (geo['e2_rest'] + geo['e3_rest'] + geo['leg_x']) * math.sin(tr) + geo['leg_dy'] * math.cos(tr)
            local = (h_top - geo['leg_contact']) / geo['scale']
            r['LEG'] = round((local - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100, 3)
        rest = rest or r
        gl.save(os.path.join(model_dir, f))
    lv = j['lvar_prefix']
    driven = [  # (animation, L:var, speed in L:var units per second); the controller mirrors these
        ('JW2_ROT', 'ROT', 1.2),                                  # ~4.3 deg/s
        ('JW2_TILT', 'TILT', 2.0),                                # 0.6 deg/s (mujw.cpp TILT_SPEED; the leg follows)
        ('JW2_CABLEVEL', 'TILT_INV', 2.0),
        ('JW2_LEGLEVEL', 'TILT_INV', 2.0),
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
<!-- Code-driven copy of sim-wings {j['model']} ({j['id']}), built from the user's own install. Personal use only.
     Moved by the EDDM Jetways module through L:{lv}*; parked values: see tools/wasm/stands.h -->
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
                          'heading': j['heading']})
            scene.append({'kind': 'exclusion', 'name': j['id'], 'lat': j['lat'], 'lon': j['lon'], 'half_m': 0.05})
            # anything else on exactly the same point would be hidden too: placed again 12 cm north (none at EDDM
            # as of sim-wings 2.5.1; kept from EDDF, where every static had a pillar there)
            for o in objs:
                if dist((o[2], o[3]), (j['lat'], j['lon'])) < 0.05 and o[4] != j['static_guid']:
                    scene.append({'kind': 'library', 'what': 'pillar of the static jetway at %s' % j['id'], 'guid': o[4],
                                  'lat': o[2] + 0.12 / 111320.0, 'lon': o[3],
                                  'heading': struct.unpack_from('<H', o[1], 22)[0] * 360 / 65536,
                                  'scale': struct.unpack_from('<f', o[1], 60)[0]})
    rec = next(j for j in st['jetways'] if j['kind'] == 'record')
    c_stands.append((st, first, len(c_jw) - first, rec))
# The zparking EDDM parking mod's own jetways (tools/zparking_jetways.json, from tools/make_zparking.py): one stand
# each, named like its gate, kind 'zparking'. The installer builds and places them only when the parking mod is
# installed; its records there are made invisible as on sim-wings' spots. Without that file they are left out.
ZPARKING = os.path.join(here, 'zparking_jetways.json')
if 'SINGLES' in W and os.path.isfile(ZPARKING):
    for z in json.load(open(ZPARKING)):
        jid = 'Z' + z['gate']
        t = 'mujw_' + jid.lower()
        j = {'id': jid, 'kind': 'zparking', 'model': z['model'], 'suffix': '', 'lat': z['lat'], 'lon': z['lon'],
             'heading': z['heading'], 'lvar_prefix': 'MUJW_%s_' % jid, 'title': t + '_' if len(t) % 2 else t}
        first = len(c_jw)
        geo, rest, speed = build_jetway(j, build)
        c_jw.append((j, geo, rest, speed))
        report.append('  %-6s %-8s %-22s -> %s (zparking %s)' % (j['id'], j['kind'], j['model'], j['title'], z['gate']))
        c_stands.append(({'name': z['gate'], 'multi': False, 'zparking': True, 'jetways': [j]}, first, 1, j))
json.dump(scene, open(build.rstrip('/\\') + '.scene.json', 'w'), indent=1)
# for the installer (tools/release/script/install.ps1): what to build and which sim jetway record each one replaces
setup_list = []
for st, first, n, rec in c_stands:
    for j, g, rest, sp in c_jw[first:first + n]:
        setup_list.append({'id': j['id'], 'title': j['title'], 'lvar_prefix': j['lvar_prefix'], 'model': j['model'],
                           'model_dir': os.path.basename(find_model(j['model'])[0]), 'raise_m': j.get('raise_m', 0), 'shorten_m': j.get('shorten_m', 0),
                           'park_tilt': j.get('park_tilt', 0), 'park_yaw': j.get('park_yaw', 0),
                           'kind': j['kind'], 'record': '%s%s' % (st['name'], j['suffix']) if j['kind'] == 'record' else None,
                           'stand': st['name'], 'single': not st['multi'], 'zparking': bool(st.get('zparking')),
                           'simobject': j.get('static_model') if j.get('static_simobject') else None,
                           'lat': j['lat'], 'lon': j['lon'], 'heading': j['heading'],
                           'floor_m': round(g['h1'] + j.get('raise_m', 0), 3)})   # rotunda floor (GSX passenger start)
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
ap = os.path.join(build, 'records', 'zz-eddm-jetways-records')
os.makedirs(os.path.join(ap, 'scenery'))
open(os.path.join(ap, 'scenery', 'mujw_eddm_airport.bgl'), 'wb').write(airport_override(pb, retarget))
# (and the Terminal 3 jetways Aerosoft places as SimObjects: they too must exist when the scenery loads)
for jw, g, rest, sp in c_jw:
    if jw['kind'] == 'record' or jw.get('static_simobject'):
        shutil.copytree(os.path.join(build, 'SimObjects', 'Misc', 'MUJW_' + jw['id']), os.path.join(ap, 'SimObjects', 'Misc', 'MUJW_' + jw['id']))
write_package(ap, 'EDDM Jetways - airport records + their jetways (dev)', 'CUSTOM_AIRPORT_PATCH')

# A380 at these stands: a jetway of the neighbouring stand docks the front right door (R1), as seen at the real
# airport (Lufthansa A380 at 224 with 223's jetway on R1). Checked: it reaches R1 of an A380 on the stand's spot
# (sim-wings' and zparking's), 7-13 m of its 28 m telescope.
RIGHT_DOOR_JETWAY = {'B224': 'B223R'}   # 318A (B317S) also reaches; user: only 224
COMBINED_STANDS = {'317': ['A317R', 'B317R', 'B317S'], '318': ['A318R', 'B318R', 'B318S']}

# stands.h for the controller
H = ['// Generated by tools/build_jetways.py from the user\'s sim-wings EDDM install - do not edit by hand.',
     '// Geometry in metres / degrees, model axes: +X = tunnel at rest, Y up (see tools/build_jetways.py geometry()).',
     '#pragma once',
     'struct Geom { double h1, p0, e2Max, e3Max, pivX, pivDy, cabFwd, cabDir0, cabDy, legX, legDy, legContact,',
     '              depMaxL, depMaxR, wheelR, scale, e2Min, e3Min, e2Lo, e3Lo; };   // scale: of the tunnel nodes (L:var ranges',
     '              // are in their units); e2Lo / e3Lo: telescope at EXT = 0 (0, or below the rest for a shortened jetway)',
     'struct ParkVal { const char *name; double v; };',
     'struct JwDef { const char *id, *lv, *title; int record; double lat, lon, hdg; const char *model; Geom g;',
     '               const ParkVal *park; int nPark; double spdExt2, spdExt3; };',
     'struct StandDef { const char *name; int first, n; double lat, lon; int single; int r1; };   // lat/lon: its first sim jetway; single:',
     '// a single-jetway stand (installer option; 2: one of the zparking parking mod\'s own jetways) - driven only when',
     '// its jetway object is really in the sim; r1: a jetway',
     '// of a neighbouring stand (index in JWS, -1 = none) that docks the A380 front right door (R1) here, as at the real airport']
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
jw_index = {j['id']: i for i, (j, g, rest, sp) in enumerate(c_jw)}
for st, first, n, rec in c_stands:
    H.append('    {"%s", %d, %d, %.8f, %.8f, %d, %d},' % (st['name'], first, n, rec['lat'], rec['lon'], 2 if st.get('zparking') else 0 if st['multi'] else 1,
                                                       jw_index.get(RIGHT_DOOR_JETWAY.get(st['name']), -1)))
# zparking's A380 spots "317" and "318" (no letter) lie between the A and B stands of that number: there the A
# stand's jetway and the B stand's two dock together (L1, L2, upper deck; checked: all three reach an A380 there).
# Its jetways must follow each other in JWS (first, n). Unused without zparking (no such parking spot).
extra = 0
for name, ids in COMBINED_STANDS.items():
    idx = [jw_index.get(i) for i in ids]
    if None in idx or idx != list(range(idx[0], idx[0] + len(idx))):
        continue
    first = c_jw[idx[0]][0]
    H.append('    {"%s", %d, %d, %.8f, %.8f, 1, -1},' % (name, idx[0], len(idx), first['lat'], first['lon']))
    extra += 1
H.append('};')
H.append('static const int NJWS = %d, NSTANDS = %d;' % (len(c_jw), len(c_stands) + extra))
open(os.path.join(here, 'wasm', 'stands.h'), 'w').write('\n'.join(H) + '\n')

print('built %d jetways at %d stands into %s' % (len(c_jw), len(c_stands), build))
print('\n'.join(report))
print('Community package: %s (airport override, %d jetway records retargeted; jetway objects)' % (ap, len(retarget)))
print('scene: %d entries -> %s.scene.json; controller data -> tools/wasm/stands.h' % (len(scene), build.rstrip('/\\')))
