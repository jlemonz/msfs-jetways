"""Check that each Aerosoft static jetway model is its animated twin in the rest pose: compare the world
positions of the nodes both models have (scale included). Reads the static glTF from the model library BGL.

usage: python verify_statics.py <aerosoft-airport-eddf-frankfurt folder>
"""
import json, mmap, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
as_pkg = sys.argv[1]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'make_stands.py')).read()
STATIC = eval(src.split('STATIC_MODELS = ')[1].split('\n}\n')[0] + '\n}')
bs = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_jetways.py')).read()
ns = {}
exec(bs.split('# ------------------------------------------------------------------------------------------------ model')[0].split("as_pkg, stands_path")[0], ns)
exec('import json, math, struct, os\n' + bs.split('# ------------------------------------------------------------------------------------------------ maths')[1].split('def find_model')[0], ns)
exec(bs[bs.index('class Gltf:'):bs.index('def geometry(')], ns)
Gltf = ns['Gltf']


def world(g):
    class W: pass
    o = Gltf.__new__(Gltf); o.g = g; o.bin = b''; o.idx = {n.get('name'): i for i, n in enumerate(g['nodes'])}
    return o.world()


lib = os.path.join(as_pkg, 'scenery', 'EDDF', 'scenery', 'EDDF_modelLibrary.BGL')
fh = open(lib, 'rb')
m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
for guid, v in STATIC.items():
    static, twin = v[:2]
    i = m.find(('<ModelInfo guid="{%s}"' % guid).encode())
    if i < 0:
        print('%-34s ModelInfo not found' % static); continue
    j = m.find(b'glTF', i)
    clen = struct.unpack_from('<I', m, j + 12)[0]
    gs, _ = json.JSONDecoder().raw_decode(m[j + 20:j + 20 + clen].decode('utf-8', 'replace'))
    Ws = world(gs)
    if not twin:
        root = gs['nodes'][gs['scenes'][0]['nodes'][0]]
        print('%-34s no twin; static root scale %s, nodes: %s' % (static, root.get('scale'), [n.get('name') for n in gs['nodes']][:8]))
        continue
    d = os.path.join(as_pkg, 'SimObjects', 'Misc', 'EDDF_SimObjects_Jetways', 'model.' + twin)
    f = next(x for x in os.listdir(d) if x.endswith('LOD0.gltf'))
    Wa = world(json.load(open(os.path.join(d, f))))
    common = [n for n in Ws if n in Wa and n and not n.endswith('_LOD0')]
    worst = max((max(abs(a - b) for a, b in zip(Ws[n][0], Wa[n][0])), n) for n in common) if common else (None, None)
    print('%-34s -> %-22s %d common nodes, largest difference %s m (%s)' % (static, twin, len(common),
          '%.3f' % worst[0] if worst[0] is not None else '-', worst[1]))
