"""Check which animated sim-wings jetway each static (library) jetway is, and measure the static's pose.

sim-wings' static jetways are separate flat models (no rig), mostly with the tunnel along +Z (the animated
rigs: +X), some posed: tunnel tilted, cab turned. For every static model this script maps the static's frame
onto the animated twin's frame and fits:
  - raise (m):  rotunda height difference (upper-deck jetway built from a raised twin),
  - tilt (deg): tunnel tilt around the twin's tilt pivot (from the HEAD node's height),
  - yaw (deg):  cab turn around Y (from the two red cab lights),
and prints how far the matched parts are apart after that fit. make_stands.py takes its STATIC_MODELS from here.

usage: python verify_statics.py <simwings-airport-eddm-munich folder>
"""
import json
import math
import mmap
import os
import struct
import sys

pkg = sys.argv[1]
LIB = os.path.join(pkg, 'scenery', 'simwings', 'EDDM', 'EDDMsw3Dassets.BGL')
JW = os.path.join(pkg, 'SimObjects', 'Landmarks', 'EDDM_Jetway')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_stands import STATIC_MODELS  # noqa: E402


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


def world(g):
    nodes, par, memo = g['nodes'], {}, {}
    for i, n in enumerate(nodes):
        for c in n.get('children', []):
            par[c] = i

    def w(i):
        if i not in memo:
            n = nodes[i]
            t, r, s = n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1]), n.get('scale', [1, 1, 1])[0]
            if i in par:
                pt, pr, ps = w(par[i])
                memo[i] = ([a + b for a, b in zip(pt, qrot(pr, [ps * x for x in t]))], qmul(pr, r), ps * s)
            else:
                memo[i] = (list(t), list(r), s)
        return memo[i]
    return {nodes[i].get('name'): w(i)[0] for i in range(len(nodes))}


def static_gltf(m, guid):
    i = m.find(('guid="{%s}"' % guid).encode())
    if i < 0:
        i = m.find(('guid="{%s}"' % guid.upper()).encode())
    j = m.find(b'glTF', i)
    clen = struct.unpack_from('<I', m, j + 12)[0]
    return json.JSONDecoder().raw_decode(m[j + 20:j + 20 + clen].decode('utf-8', 'replace'))[0]


def rot_y(v, deg):   # glTF rotation about +Y
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c]


def rot_z(v, deg, about):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    x, y = v[0] - about[0], v[1] - about[1]
    return [about[0] + x * c - y * s, about[1] + x * s + y * c, v[2]]


poses = {}
fh = open(LIB, 'rb')
m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
for guid, v in STATIC_MODELS.items():
    st = static_gltf(m, guid)
    Ws = world(st)
    twin, hoff, raise_m = v['twin'], v['hdg_offset'], v.get('raise_m', 0)
    if not twin:
        print('%-26s no animated twin' % v['static']); continue
    g = json.load(open(os.path.join(JW, 'model.' + twin, twin + '.gltf')))
    Wa = world(g)
    # static frame -> twin frame: the static's +Z is the twin's +X when hdg_offset is 90
    to_a = (lambda p: [p[2], p[1], -p[0]]) if hoff == 90 else (lambda p: list(p))
    S = {k: to_a(p) for k, p in Ws.items()}
    names = {n.get('name') for n in g['nodes']}
    tilt_node = next(n for n in ('Bone01', 'Bone_bridge_A') if n in names)
    piv_node = next(n for n in ('Pivot', 'Rotation_Head') if n in names)
    piv = Wa[tilt_node]
    piv = [piv[0], piv[1] + raise_m, piv[2]]
    A = {k: [p[0], p[1] + raise_m, p[2]] for k, p in Wa.items()}
    # tilt: from the cab lights' mean height (HEAD exists in the 001/002 rigs, not in 003)
    lights = ['FlightSimLightred', 'FlightSimLightred001']
    ma = [sum(A[l][i] for l in lights) / 2 for i in range(3)]
    ms = [sum(S[l][i] for l in lights) / 2 for i in range(3)]
    best = min((abs(rot_z(ma, t / 100, piv)[1] - ms[1]), t / 100) for t in range(-1200, 1201))
    tilt = best[1]
    # yaw of the cab: the lights' L->R vector, twin (tilted) vs static
    la = [b - a for a, b in zip(rot_z(A[lights[1]], tilt, piv), rot_z(A[lights[0]], tilt, piv))]
    ls = [b - a for a, b in zip(S[lights[1]], S[lights[0]])]
    yaw = math.degrees(math.atan2(la[0], la[2]) - math.atan2(ls[0], ls[2]))
    yaw = (yaw + 180) % 360 - 180
    # check: where the twin's cab lights end up with this pose (turn the light pair around the cab pivot)
    cp = rot_z(A[piv_node], tilt, piv)
    def fit_for(y):
        f = []
        for l in lights:
            p = rot_z(A[l], tilt, piv)
            d = rot_y([a - b for a, b in zip(p, cp)], y)
            f.append(math.dist([a + b for a, b in zip(cp, d)], S[l]))
        return f
    fit, yaw = min((fit_for(y), y) for y in (yaw, -yaw))   # the sign that puts the lights where the static has them
    common = [k for k in ('ROTATION', 'BRIDGE_A') if k in S and k in A]
    base = max((math.dist(rot_z(A[k], tilt, piv) if k != 'ROTATION' else A[k], S[k]) for k in common), default=float('nan'))
    poses[guid] = (round(tilt, 2), round(yaw, 1))
    print('%-26s -> %-20s raise %.2f  tilt %+6.2f deg  cab yaw %+6.1f deg | cab lights off by %.2f / %.2f m; rotunda/tunnel base off by %.2f m %s' % (
        v['static'], twin, raise_m, tilt, yaw, fit[0], fit[1], base, common))
json.dump(poses, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static_poses.json'), 'w'), indent=1)
print('poses -> tools/static_poses.json (read by make_stands.py)')
