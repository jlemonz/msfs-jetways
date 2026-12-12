"""Compare the jetway models the installer built with the ones tools/build_jetways.py built, by content: every
animation (by name: its keyframe times and values per channel) and every node's transform. Buffer order may
differ between the two builders (compare_bins.py compares bytes by position, so it flags that too).

usage: python compare_models.py <python build SimObjects\\Misc> <installer's package SimObjects\\Misc>
"""
import glob
import json
import os
import struct
import sys

a_root, b_root = sys.argv[1], sys.argv[2]


def load(path):
    g = json.load(open(path))
    b = open(os.path.join(os.path.dirname(path), g['buffers'][0]['uri']), 'rb').read()

    def acc(i):
        a = g['accessors'][i]
        bv = g['bufferViews'][a['bufferView']]
        n = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4}[a['type']]
        st = bv.get('byteStride', 4 * n)
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return [struct.unpack_from('<%df' % n, b, off + k * st) for k in range(a['count'])]
    anims = {}
    for an in g['animations']:
        anims[an['name']] = [(g['nodes'][c['target']['node']].get('name'), c['target']['path'],
                              acc(an['samplers'][c['sampler']]['input']), acc(an['samplers'][c['sampler']]['output']))
                             for c in an['channels']]
    nodes = [(n.get('name'), n.get('translation'), n.get('rotation'), n.get('scale'), n.get('children')) for n in g['nodes']]
    return anims, nodes


worst, files, bad = 0.0, 0, []
for f in glob.glob(os.path.join(a_root, '*', 'model', '*.gltf')):
    rel = os.path.relpath(f, a_root)
    other = os.path.join(b_root, rel)
    if not os.path.exists(other):
        continue
    files += 1
    (aa, na), (ab, nb) = load(f), load(other)
    if set(aa) != set(ab):
        bad.append('%s: animations differ %s' % (rel, set(aa) ^ set(ab)))
        continue
    for name in aa:
        for ca, cb in zip(aa[name], ab[name]):
            if ca[:2] != cb[:2] or len(ca[2]) != len(cb[2]):
                bad.append('%s %s: channel differs' % (rel, name)); continue
            for va, vb in zip(ca[2] + ca[3], cb[2] + cb[3]):
                d = max(abs(x - y) for x, y in zip(va, vb))
                # a quaternion and its negative are the same rotation
                if ca[1] == 'rotation' and len(va) == 4:
                    d = min(d, max(abs(x + y) for x, y in zip(va, vb)))
                worst = max(worst, d)
                if d > 1e-4:
                    bad.append('%s %s %s: %.5f' % (rel, name, ca[0], d)); break
    for x, y in zip(na, nb):
        def close(p, q):
            if p is None or q is None:
                return p == q
            return max(abs(u - v) for u, v in zip(p, q)) < 1e-6
        if x[0] != y[0] or not close(x[1], y[1]) or not close(x[2], y[2]) or not close(x[3], y[3]) or x[4] != y[4]:
            bad.append('%s node %s differs: %s / %s' % (rel, x[0], x[1:4], y[1:4]))
print('%d models compared, largest keyframe difference %.2g, %d problems' % (files, worst, len(bad)))
for b in bad[:20]:
    print('  ' + b)
sys.exit(1 if bad else 0)
