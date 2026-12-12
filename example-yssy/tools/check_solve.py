"""Offline check of the controller's solve(): for test doors, compute the L:var values like syjw.cpp does,
pose the built model with them (glTF animations sampled as the sim plays them) and compare where the cab's
door contact point and the wheel end up with where they should be.

usage: python check_solve.py <built LOD0 .gltf> <model.xml> <stands.h jetway geometry as 15 numbers, comma separated>
"""
import math, re, sys
src = open(__file__.replace('check_solve.py', 'check_model.py')).read().split('\nbuilt, orig, xml')[0]
ns = {}; exec(src, ns)
gltf, xml, geo = sys.argv[1], sys.argv[2], [float(x) for x in sys.argv[3].split(',')]
h1, p0, e2M, e3M, pivX, pivDy, cabFwd, cabDir0, cabDy, legX, legDy, legC = geo[:12]
SC = geo[15] if len(geo) > 15 else 1.0
AXX, AXZ = (geo[20], geo[21]) if len(geo) > 21 else (0.0, 0.0)   # rotunda axis in the model (CYYZ: SOL offset; YSSY: 0)
g, b = ns['load'](gltf)
x = open(xml).read()
lv = re.search(r'L:(\w+?)ROT, number', x).group(1)
anim_var = dict(re.findall(r'<ANIM_NAME>(\w+)</ANIM_NAME>\s*<VAR_TARGET>L:%s(\w+), number' % lv, x))
D2R = math.pi / 180
HDG, ROT_OFF = 0.0, -90.0          # jetway placed at heading 0: tunnel at rest points to bearing 270 (west)

def bearing(e, n):
    v = math.degrees(math.atan2(e, n)); return v + 360 if v < 0 else v
def wrap(a):
    return (a + 180) % 360 - 180
def solve(e, n, h, ac):
    face = (ac + 90) % 360
    pe, pn = e - math.sin(face * D2R) * cabFwd, n - math.cos(face * D2R) * cabFwd
    ph = h - cabDy
    tun = bearing(pe, pn)
    u, w = math.hypot(pe, pn) - p0, ph - h1
    L = math.sqrt(u * u + w * w - pivDy * pivDy)
    tilt = (math.atan2(w, u) - math.atan2(pivDy, L)) / D2R
    ext = L - pivX
    e2 = ext * e2M / (e2M + e3M); e3 = ext - e2
    cab = wrap(tun + cabDir0 - face)
    t = tilt * D2R
    hTop = h1 + (e2 + e3 + legX) * math.sin(t) + legDy * math.cos(t)
    leg = ((hTop - legC) / SC + 6) / 20 * 100   # LEG range -6..14 (build_jetways LEG_MIN / LEG_MAX)
    rot = 50 + wrap(HDG + ROT_OFF - tun) / 3.6
    return {'ROT': rot, 'TILT': 50 + tilt / 15 * 50, 'TILT_INV': 50 - tilt / 15 * 50, 'EXT2': e2 / e2M * 100,
            'EXT3': e3 / e3M * 100, 'CAB': 50 + cab / 3.6, 'LEG': leg, 'HOOD_TOP_H': 50, 'HOOD_TOP_V': 50}, ext, tilt

# model frame -> world: model +X = bearing HDG-90 (west), +Z = bearing HDG (north), Y up
def to_en(p):
    return (-p[0], p[2], p[1])     # east, north, up
for door in [(-25.0, 8.0, 4.8, 0.0), (-22.0, -6.0, 5.2, 10.0), (-30.0, 2.0, 7.9, 350.0), (-18.0, 0.0, 3.0, 0.0),
             (-35.0, 6.0, 5.0, 0.0), (-37.0, 0.0, 4.9, 350.0)]:   # far doors: jetway A out to its 22.3 m (CYYZ 173A, 2026-12-09)
    e, n, h, ac = door
    vals, ext, tilt = solve(e + AXX, n - AXZ, h, ac)   # the module solves from the true rotunda (placeRotunda): east -x, north z
    over = {}
    for an in g['animations']:
        if an['name'] in anim_var and anim_var[an['name']] in vals:
            over.update(ns['sample'](g, b, an, vals[anim_var[an['name']]] / 30.0))
    W = ns['world'](g, over)
    dc = to_en(W[next(n for n in ('contact', 'Dummy_Door', 'Door_Control', 'DoorContact', 'Contact') if n in W)][0]); lc = to_en(W[next(n for n in ('IK_Wheels_Ctrl_03', 'bone09', 'Dummy_Ground', 'Ground_Control', 'LegsContact', 'Bone09') if n in W)][0])
    # cab facing: direction pivot -> door contact
    pv = to_en(W['pivot' if 'pivot' in W else 'Pivot'][0])
    face = bearing(dc[0] - pv[0], dc[1] - pv[1])
    print('door E%.1f N%.1f h%.1f ac %.0f: ext %.1f tilt %.1f | contact E%.2f N%.2f h%.2f (miss %.3f m) faces %.1f (want %.1f) | wheel h %.3f' % (
        e, n, h, ac, ext, tilt, dc[0], dc[1], dc[2], math.dist((e, n, h), dc), face, (ac + 90) % 360, lc[2]))
