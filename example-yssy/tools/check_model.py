"""Check a built jetway copy: every JW2_* animation evaluated at the parked L:var value must give the
model's original rest pose (world positions of all nodes equal to the vendor's model).

usage: python check_model.py <built .gltf> <vendor's original .gltf> <model.xml> [NAME=value ...]
Extra NAME=value pairs pose the model and print key node positions (metres, model axes).
"""
import json, struct, sys, re, math


def qrot(q, v):
    x, y, z, w = q; vx, vy, vz = v
    tx = 2 * (y * vz - z * vy); ty = 2 * (z * vx - x * vz); tz = 2 * (x * vy - y * vx)
    return [vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx)]


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def load(p):
    g = json.load(open(p)); b = open(p[:-5] + '.bin', 'rb').read()
    return g, b


def acc(g, b, i):
    a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
    n = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4}[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    return [struct.unpack_from('<%df' % n, b, off + k * 4 * n) for k in range(a['count'])]


def sample(g, b, anim, t):
    out = {}
    for c in anim['channels']:
        s = anim['samplers'][c['sampler']]
        ts = [x[0] for x in acc(g, b, s['input'])]; vs = acc(g, b, s['output'])
        k = max(0, min(len(ts) - 2, next((i - 1 for i, x in enumerate(ts) if x > t), len(ts) - 2)))
        f = 0 if ts[k + 1] == ts[k] else max(0, min(1, (t - ts[k]) / (ts[k + 1] - ts[k])))
        v = [a + (bb - a) * f for a, bb in zip(vs[k], vs[k + 1])]
        if c['target']['path'] == 'rotation':
            n = math.sqrt(sum(x * x for x in v)); v = [x / n for x in v]
        out[(c['target']['node'], c['target']['path'])] = v
    return out


def world(g, over):
    nodes = g['nodes']; par = {}
    for i, n in enumerate(nodes):
        for c in n.get('children', []): par[c] = i
    memo = {}
    def w(i):
        if i in memo: return memo[i]
        n = nodes[i]
        t = over.get((i, 'translation'), n.get('translation', [0, 0, 0]))
        r = over.get((i, 'rotation'), n.get('rotation', [0, 0, 0, 1]))
        sc = n.get('scale', [1, 1, 1])[0]   # uniform (sim-wings' rig root: 0.85)
        if i in par:
            pt, pr, ps = w(par[i]); res = ([a + bb for a, bb in zip(pt, qrot(pr, [ps * x for x in t]))], qmul(pr, r), ps * sc)
        else:
            res = (list(t), list(r), sc)
        memo[i] = res; return res
    return {(nodes[i].get('name') or '').replace('SYJW_', '', 1): w(i) for i in range(len(nodes))}


built, orig, xml = sys.argv[1:4]
g, b = load(built); go, _ = load(orig)
x = open(xml).read()
lv = re.search(r'L:(\w+?)ROT, number', x).group(1)
# parked values: from tools/wasm/stands.h (the module sets them; the model XML has none)
import os
H = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wasm', 'stands.h')).read()
pi = re.search(r'\{"%s", "%s".*?PARK_(\d+)' % (lv[5:-1], lv), H, re.S).group(1)
rest = {k: float(v) for k, v in re.findall(r'\{"(\w+)", ([-\d.]+)\}', re.search(r'PARK_%s\[\] = \{(.*?)\};' % pi, H).group(1))}
anim_var = dict(re.findall(r'<ANIM_NAME>(\w+)</ANIM_NAME>\s*<VAR_TARGET>L:%s(\w+), number' % lv, x))
vals = dict(rest)
for a in sys.argv[4:]:
    k, v = a.split('='); vals[k] = float(v)
    if k == 'TILT' and 'TILT_INV' not in [z.split('=')[0] for z in sys.argv[4:]]: vals['TILT_INV'] = 100 - float(v)
over = {}
for an in g['animations']:
    if an['name'] in anim_var:
        over.update(sample(g, b, an, vals[anim_var[an['name']]] / 100 * 100 / 30.0))
W = world(g, over)
if len(sys.argv) == 4:
    Wo = world(go, {})
    worst = max((max(abs(p - q) for p, q in zip(W[n][0], Wo[n][0])), n) for n in Wo if n in W)
    print('parked pose vs original: largest node offset %.6f m (%s), %d animations driven' % (worst[0], worst[1], len(anim_var)))
for n in [n for n in ('pivot', 'Bone05', 'contact', 'bone09', 'wheel_rotation', 'Pivot', 'Bone001', 'Dummy_Door', 'Dummy_Ground', 'Wheel_Rotation') if n in W]:
    print('  %-18s %s' % (n, [round(v, 3) for v in W[n][0]]))
