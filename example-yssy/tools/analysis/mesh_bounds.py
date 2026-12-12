"""World-space (model space, rest pose) bounds of every mesh node of a glTF, with its parent node.
usage: python mesh_bounds.py <gltf> [...]"""
import json, sys, itertools
def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return [aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw, aw*bw-ax*bx-ay*by-az*bz]
def qrot(q, v):
    x, y, z, w = q; vx, vy, vz = v
    tx, ty, tz = 2*(y*vz-z*vy), 2*(z*vx-x*vz), 2*(x*vy-y*vx)
    return [vx+w*tx+(y*tz-z*ty), vy+w*ty+(z*tx-x*tz), vz+w*tz+(x*ty-y*tx)]
for path in sys.argv[1:]:
    g = json.load(open(path)); N = g['nodes']
    par = {c: i for i, n in enumerate(N) for c in n.get('children', [])}
    def xf(i, p):
        while True:
            n = N[i]
            s = n.get('scale', [1, 1, 1]); p = [a*b for a, b in zip(p, s)]
            p = qrot(n.get('rotation', [0, 0, 0, 1]), p); p = [a+b for a, b in zip(p, n.get('translation', [0, 0, 0]))]
            if i not in par: return p
            i = par[i]
    print('==', path.split('/')[-1])
    for i, n in enumerate(N):
        if 'mesh' not in n or 'skin' in n: continue
        acc = [g['accessors'][p['attributes']['POSITION']] for p in g['meshes'][n['mesh']]['primitives']]
        lo = [min(a['min'][k] for a in acc) for k in range(3)]; hi = [max(a['max'][k] for a in acc) for k in range(3)]
        pts = [xf(i, list(c)) for c in itertools.product(*zip(lo, hi))]
        print('  %-14s parent %-20s x %6.2f..%6.2f  y %6.2f..%6.2f  z %6.2f..%6.2f' % (n['name'], N[par[i]]['name'] if i in par else '-',
              min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts), min(p[2] for p in pts), max(p[2] for p in pts)))
