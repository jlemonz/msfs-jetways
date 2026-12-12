"""Simulate FlyTampa's canopy skinning: how far the white side frame (mesh Door*) drifts off the rubber bellows
(mesh Capote*) when the canopy bends / deploys (KLAS lesson 2026-12-09: the frame lagged at the 2nd bend joint,
a kink and a gap up to 0.2 m). Linear blend skinning with the glTF's inverse bind matrices; the vendor's own canopy
animations (or our JW2_ copies) sampled at their end.

usage: python check_hood_frame.py <gltf> [...]
prints per pose: max / mean distance change (m) of every frame vertex to the bellows vertex nearest to it at rest.
"""
import json, struct, sys, math


def mat_trs(t, r, s):
    x, y, z, w = r
    R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[R[i][0] * s[0], R[i][1] * s[1], R[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def mv(m, v):
    return [m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] + m[i][3] for i in range(3)]


class Model:
    def __init__(self, path):
        self.g = json.load(open(path))
        self.b = open(path[:-5] + '.bin', 'rb').read()
        self.N = self.g['nodes']
        self.par = {c: i for i, n in enumerate(self.N) for c in n.get('children', [])}

    def acc(self, i):
        a = self.g['accessors'][i]
        bv = self.g['bufferViews'][a['bufferView']]
        n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
        f, sz = {5126: ('f', 4), 5123: ('H', 2), 5121: ('B', 1)}[a['componentType']]
        st = bv.get('byteStride') or n * sz
        o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [struct.unpack_from('<%d%s' % (n, f), self.b, o + k * st) for k in range(a['count'])]

    def pose(self, anims, frac):
        """local TRS per node with the named animations sampled at frac (0..1) of their own time range"""
        trs = {i: [list(n.get('translation', [0, 0, 0])), list(n.get('rotation', [0, 0, 0, 1])), list(n.get('scale', [1, 1, 1]))]
               for i, n in enumerate(self.N)}
        for a in self.g.get('animations', []):
            if a['name'] not in anims:
                continue
            for c in a['channels']:
                s = a['samplers'][c['sampler']]
                ts = [x[0] for x in self.acc(s['input'])]
                vs = self.acc(s['output'])
                t = ts[0] + frac * (ts[-1] - ts[0])
                k = max(i for i in range(len(ts)) if ts[i] <= t + 1e-9)
                if k >= len(ts) - 1:
                    v = list(vs[-1])
                else:
                    u = (t - ts[k]) / (ts[k + 1] - ts[k])
                    v0, v1 = vs[k], vs[k + 1]
                    if c['target']['path'] == 'rotation' and sum(p * q for p, q in zip(v0, v1)) < 0:
                        v1 = [-x for x in v1]
                    v = [p + (q - p) * u for p, q in zip(v0, v1)]
                    if c['target']['path'] == 'rotation':
                        l = math.sqrt(sum(x * x for x in v)); v = [x / l for x in v]
                trs[c['target']['node']][{'translation': 0, 'rotation': 1, 'scale': 2}[c['target']['path']]] = v
        memo = {}

        def W(i):
            if i not in memo:
                L = mat_trs(*trs[i])
                memo[i] = mm(W(self.par[i]), L) if i in self.par else L
            return memo[i]
        return W

    def skinned(self, node, W):
        n = self.N[node]
        sk = self.g['skins'][n['skin']]
        ibm = [[list(m[c * 4 + r] for c in range(4)) for r in range(4)] for m in self.acc(sk['inverseBindMatrices'])]
        J = [mm(W(j), ibm[k]) for k, j in enumerate(sk['joints'])]
        out = []
        for pr in self.g['meshes'][n['mesh']]['primitives']:
            at = pr['attributes']
            P, Jo, Wt = self.acc(at['POSITION']), self.acc(at['JOINTS_0']), self.acc(at['WEIGHTS_0'])
            nw = 65535.0 if self.g['accessors'][at['WEIGHTS_0']]['componentType'] == 5123 else (255.0 if self.g['accessors'][at['WEIGHTS_0']]['componentType'] == 5121 else 1.0)
            for p, j, w in zip(P, Jo, Wt):
                tot = sum(w) / nw or 1
                v = [0, 0, 0]
                for k in range(4):
                    if w[k]:
                        q = mv(J[j[k]], p)
                        v = [a + q[i] * w[k] / nw / tot for i, a in enumerate(v)]
                out.append(v)
        return out


def check(path):
    m = Model(path)
    door = next((i for i, n in enumerate(m.N) if n.get('name', '').split('_')[-1].startswith('Door') and 'skin' in n), None)
    cap = next((i for i, n in enumerate(m.N) if n.get('name', '').split('_')[-1].startswith('Capote') and 'skin' in n), None)
    if door is None or cap is None:
        print(path, ': no skinned Door / Capote'); return None
    names = [a['name'] for a in m.g['animations']]
    pre = 'JW2_' if any(n.startswith('JW2_LINK_') for n in names) else ''
    nm = lambda s: (pre + s.upper()) if pre else s
    W0 = m.pose([], 0)
    d0, c0 = m.skinned(door, W0), m.skinned(cap, W0)
    near = [min(range(len(c0)), key=lambda i: sum((a - b) ** 2 for a, b in zip(c0[i], v))) for v in d0]
    base = [math.dist(v, c0[q]) for v, q in zip(d0, near)]
    worst = 0
    for label, anims in (('bend L', ['Link_Bend_L']), ('bend R', ['Link_Bend_R']), ('bend L+R', ['Link_Bend_L', 'Link_Bend_R']),
                         ('deploy+bend', ['Link_Bend_L', 'Link_Bend_R', 'Link_Deployment_L', 'Link_Deployment_R'])):
        for frac in (0.5, 1.0):
            W = m.pose([nm(a) for a in anims], frac)
            d, c = m.skinned(door, W), m.skinned(cap, W)
            ch = [abs(math.dist(v, c[q]) - b0) for v, q, b0 in zip(d, near, base)]
            worst = max(worst, max(ch))
            print('  %-12s %3.0f%%: frame drift max %.3f m, mean %.4f m' % (label, frac * 100, max(ch), sum(ch) / len(ch)))
    return worst


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('==', p)
        print('  worst drift %.3f m' % check(p))
