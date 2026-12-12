"""Assemble the shareable release: dist/YSSY-Jetways (+ .zip). Port of the CYYZ / KLAS release script.

Only our own files go in: the WASM module (release build), the EFB app, the scenery placements of our record
jetways, the invisible object the sim's jetway records are pointed at, per jetway our own files (sim.cfg, model.xml,
...) and one model patch per LOD, the list of FlyTampa's static-jetway triangles to hide (setup/statics.json: file
offsets and checksums only), and the installer (Setup.cs). No FlyTampa files: a model patch holds only our
changes (the added animations and nodes, the renamed nodes, the re-skinned canopy frame, LOD1's cab mesh from LOD0)
as edits of FlyTampa's glTF plus the bytes we append to its .bin; the installer applies it to the user's own FlyTampa
model and checks first that it is the same file.

usage: python tools/release/make_release.py <ORIGINAL flytampa-airport-yssy-sydney-kingsford-smith folder> [version]
  (FlyTampa's unchanged package; a copy of it while the release is installed, which patches its airport file
   scenery/world/scenery/Syd_build.bgl and its model library scenery/global/scenery/ft_yssy_modelLib.BGL; builds
   everything first: make_stands, build_jetways ALL+SINGLES, the module in release mode)
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
tools = os.path.dirname(here)
root = os.path.dirname(tools)
vendor = sys.argv[1]
version = sys.argv[2] if len(sys.argv) > 2 else '1.0.0'
NAME = 'yssy-jetways'
SHARED = os.path.join(os.path.dirname(root), 'efb-app')   # the shared EFB app project
py = sys.executable


def run(*a):
    subprocess.run(list(a), check=True)


# ---- build: stand list, every jetway, the module in release mode
run(py, '-I', os.path.join(tools, 'make_stands.py'), vendor, os.path.join(tools, 'stands.json'))
rel = os.path.join(root, 'build', 'release')
run(py, '-I', os.path.join(tools, 'build_jetways.py'), vendor, os.path.join(tools, 'stands.json'), 'ALL+SINGLES', rel)
run('sh', os.path.join(tools, 'wasm', 'build.sh'), 'release')

dist = os.path.join(root, 'dist', 'YSSY-Jetways')
if os.path.isdir(dist):
    shutil.rmtree(dist)
pkg = os.path.join(dist, 'package', NAME)
setup = os.path.join(dist, 'setup')
for d in ('modules', 'scenery', os.path.join('SimObjects', 'Misc'), os.path.join(setup, 'objects'), os.path.join(setup, 'patches')):
    os.makedirs(os.path.join(pkg, d) if not d.startswith(setup) else d)

# ---- package: module, EFB app, the placements of the record jetways, the invisible object
shutil.copyfile(os.path.join(tools, 'wasm', 'syjw.wasm'), os.path.join(pkg, 'modules', 'yssy_jetways.wasm'))
# the EFB app is the shared "Jetways" app (../efb-app, built there with tools/build.py),
# shipped as its own package next to ours; the installer adds it unless a newer one is installed
shared_pkg = os.path.join(SHARED, 'dist', 'jetways-efb')
assert os.path.isfile(os.path.join(shared_pkg, 'manifest.json')), 'build the shared EFB app first: ' + SHARED
shutil.copytree(shared_pkg, os.path.join(dist, 'package', 'jetways-efb'))
shutil.copyfile(rel + '.placements_multi.bgl', os.path.join(pkg, 'scenery', 'syjw_yssy_jetways.bgl'))
shutil.copyfile(rel + '.placements_singles.bgl', os.path.join(pkg, 'scenery', 'syjw_yssy_singles.bgl'))
shutil.copytree(os.path.join(rel, 'records', 'zz-yssy-jetways-records', 'SimObjects', 'Misc', 'SYJW_NONE'),
                os.path.join(pkg, 'SimObjects', 'Misc', 'SYJW_NONE'))
json.dump({
    'dependencies': [], 'content_type': 'SCENERY',
    'title': 'YSSY Jetways (for FlyTampa Sydney)',
    'manufacturer': '', 'creator': 'YSSY Jetways', 'package_version': version,
    'minimum_game_version': '1.39.12',
    # loaded after FlyTampa's package (same hint, then by name: c < f!) - see HOW-IT-WORKS: FlyTampa's YSSY file has
    # no exclusion over the stands, so the order between the two does not matter here (KSFO: a vendor exclusion hid
    # placed objects of packages loaded before it)
    'package_order_hint': 'CUSTOM_AIRPORT',
    'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=4)


# ---- model patches: our edits of FlyTampa's glTF (JSON) + the bytes we append to its .bin
def diff(a, b, path, ops):
    if type(a) is not type(b):
        ops.append({'p': path, 'o': 'set', 'v': b})
    elif isinstance(a, dict):
        for k in a:
            if k not in b:
                ops.append({'p': path + [k], 'o': 'del'})
        for k in b:
            if k in a:
                diff(a[k], b[k], path + [k], ops)
            else:
                ops.append({'p': path + [k], 'o': 'set', 'v': b[k]})
    elif isinstance(a, list):
        for i in range(min(len(a), len(b))):
            diff(a[i], b[i], path + [i], ops)
        for x in b[len(a):]:
            ops.append({'p': path, 'o': 'add', 'v': x})
        if len(b) < len(a):
            ops.append({'p': path, 'o': 'cut', 'v': len(b)})
    elif a != b:
        ops.append({'p': path, 'o': 'set', 'v': b})


def apply(doc, ops):   # the installer's Patch.Apply, for the self-check
    for op in ops:
        cur = doc
        for k in op['p'][:-1] if op['o'] in ('set', 'del') else op['p']:
            cur = cur[k]
        if op['o'] == 'set':
            if op['p']:
                cur[op['p'][-1]] = copy.deepcopy(op['v'])
            else:
                doc = copy.deepcopy(op['v'])
        elif op['o'] == 'del':
            del cur[op['p'][-1]]
        elif op['o'] == 'add':
            cur.append(copy.deepcopy(op['v']))
        else:
            del cur[op['v']:]
    return doc


sha = lambda data: hashlib.sha256(data).hexdigest()
patches = {}


def patch(j, obj, f):
    """One LOD of jetway j: our edits of FlyTampa's glTF f + the bytes we append to its .bin -> patch key."""
    src_rel = os.path.join('SimObjects', 'Landmarks', j['model_dir'], j['model_sub'], f)
    vg_raw = open(os.path.join(vendor, src_rel), 'rb').read()
    vb = open(os.path.join(vendor, src_rel[:-5] + '.bin'), 'rb').read()
    built_g = json.load(open(os.path.join(obj, 'model', f)))
    built_b = open(os.path.join(obj, 'model', f[:-5] + '.bin'), 'rb').read()
    assert built_b[:len(vb)] == vb, '%s %s: the built .bin does not start with FlyTampa\'s' % (j['id'], f)
    ops = []
    diff(json.loads(vg_raw), built_g, [], ops)
    assert apply(json.loads(vg_raw), ops) == built_g, '%s %s: patch self-check failed' % (j['id'], f)
    tail = built_b[len(vb):]
    head = {'src': src_rel.replace(os.sep, '\\'), 'out': f, 'gltf_sha256': sha(vg_raw), 'bin_sha256': sha(vb), 'ops': ops}
    # Bytes we take from FlyTampa's own .bin files are not shipped: the patch names their place in the user's own
    # files (refs: [tail offset, source offset, length, source: 0 = the model's LOD0 .bin, 1 = this LOD's own .bin]);
    # the installer copies them. LOD1's borrowed cab mesh (borrow_head_mesh) is a verbatim copy of LOD0's; the
    # re-skinned canopy frame (hood_frame_skin) is a copy of the LOD's own frame vertices with new joints / weights:
    # of that only the changed bytes are shipped (fixes: [tail offset, hex], written over the copied bytes).
    r_rel = os.path.join('SimObjects', 'Landmarks', j['model_dir'], j['model_sub'], gltfs0[0][:-5] + '.bin')
    r_bin = open(os.path.join(vendor, r_rel), 'rb').read()
    srcs = (r_bin, vb)
    nview = len(json.loads(vg_raw)['bufferViews'])
    refs, fixes = [], []
    for bv in built_g['bufferViews'][nview:]:
        o, n = bv.get('byteOffset', 0), bv['byteLength']
        if o < len(vb) or n < 64:
            continue
        blk = built_b[o:o + n]
        hit = next(([o - len(vb), at, n, k] for k, sb in enumerate(srcs) for at in [sb.find(blk)] if at >= 0), None)
        if hit:
            refs.append(hit)
            continue
        best, k = None, vb.find(blk[:16])          # a near copy: same first 16 bytes (vertex 0's position), most bytes equal
        while 0 <= k and k + n <= len(vb):
            eq = sum(x == y for x, y in zip(vb[k:k + n], blk))
            if best is None or eq > best[1]:
                best = (k, eq)
            k = vb.find(blk[:16], k + 1)
        if best and best[1] >= 0.6 * n:
            refs.append([o - len(vb), best[0], n, 1])
            src, i = vb[best[0]:best[0] + n], 0
            while i < n:
                if src[i] == blk[i]:
                    i += 1
                    continue
                e = i
                while e < n and src[e] != blk[e]:
                    e += 1
                fixes.append([o - len(vb) + i, blk[i:e].hex()])
                i = e
    if refs:
        refs.sort()
        lit, pos = bytearray(), 0
        for t, a, n, k in refs:
            assert t >= pos
            lit += tail[pos:t]; pos = t + n
        lit += tail[pos:]
        out, li, pos = bytearray(), 0, 0          # self-check: rebuild the tail as Setup.cs does
        for t, a, n, k in refs:
            out += lit[li:li + t - pos]; li += t - pos; out += srcs[k][a:a + n]; pos = t + n
        out += lit[li:]
        for t, h in fixes:
            out[t:t + len(h) // 2] = bytes.fromhex(h)
        assert bytes(out) == tail, '%s %s: ref rebuild failed' % (j['id'], f)
        head.update({'tail_length': len(tail), 'ref_src': r_rel.replace(os.sep, '\\'),'ref_sha256': sha(r_bin), 'refs': refs,
                     'fixes': fixes})
        tail = bytes(lit)
    body = json.dumps(head, separators=(',', ':'))
    key = sha(body.encode() + tail)[:16]
    if key not in patches:
        open(os.path.join(setup, 'patches', key + '.json'), 'w').write(body)
        open(os.path.join(setup, 'patches', key + '.bin'), 'wb').write(tail)
        patches[key] = ('%s %s' % (j['model'], f[-9:-5]), len(ops), len(tail))
    return key


jl = json.load(open(rel + '.jetways.json'))
for j in jl['jetways']:
    obj = os.path.join(rel, 'SimObjects', 'Misc', 'SYJW_' + j['id'])
    dst = os.path.join(setup, 'objects', 'SYJW_' + j['id'])
    shutil.copytree(obj, dst, ignore=shutil.ignore_patterns('*.gltf', '*.bin'))
    xml = open(os.path.join(obj, 'model', 'model.xml'), encoding='utf-8').read()
    gltfs = [l.split('ModelFile="')[1].split('"')[0] for l in xml.split('<LOD ')[1:]]   # LOD0 first
    assert sorted(gltfs) == sorted(f for f in os.listdir(os.path.join(obj, 'model')) if f.endswith('.gltf')), j['id']
    assert len(gltfs) in (1, 3), 'one or three LODs expected at %s' % j['id']   # (short / shortandlow: one)
    gltfs0 = gltfs
    j['patches'] = [patch(j, obj, f) for f in gltfs]      # every LOD of the model (FlyTampa YSSY: LOD0 / 1 / 2)
json.dump(jl, open(os.path.join(setup, 'jetways.json'), 'w'), indent=1)

# ---- FlyTampa's static jetways: where their triangles are in the model library and the checksums (no FlyTampa bytes)
sj = json.load(open(os.path.join(tools, 'statics.json')))
built = {j['id'] for j in jl['jetways']}
assert all(s['id'] in built for s in sj['jetways']), 'a static jetway without its copy in this release'
json.dump({'library': sj['library'], 'library_size': sj['library_size'], 'orig_sha256': sj['orig_sha256'],
           'hidden_sha256': sj['hidden_sha256'], 'changed_bytes': sj['changed_bytes'],
           'models': [{'name': m['name'], 'lods': [{'runs': l['runs']} for l in m['lods']]} for m in sj['models']],
           'jetways': [{'id': s['id'], 'stand': s['stand']} for s in sj['jetways']]},
          open(os.path.join(setup, 'statics.json'), 'w'), indent=1)

# ---- the installer: Setup.cs compiled with the C# compiler that comes with Windows
src = open(os.path.join(here, 'Setup.cs'), encoding='utf-8').read().replace('@VERSION@', version)
gen = os.path.join(root, 'build', 'Setup.gen.cs')
open(gen, 'w', encoding='utf-8').write(src)
csc = os.path.join(os.environ['WINDIR'], 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
run(csc, '/nologo', '/target:winexe', '/optimize+', '/platform:anycpu', '/win32manifest:' + os.path.join(here, 'Setup.manifest'),
    '/win32icon:' + os.path.join(here, 'Setup.ico'),
    '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', '/out:' + os.path.join(dist, 'YSSY-Jetways-Setup.exe'), gen, os.path.join(SHARED, 'installer', 'SharedEfb.cs'))
for doc in ('README.md', 'HOW-IT-WORKS.md', 'CHANGELOG.md'):
    shutil.copyfile(os.path.join(here, doc), os.path.join(dist, doc))

zip_base = os.path.join(root, 'dist', 'YSSY-Jetways-%s' % version)
shutil.make_archive(zip_base, 'zip', os.path.join(root, 'dist'), 'YSSY-Jetways')
print('release in', dist)
print('%d jetways, %d model patches:' % (len(jl['jetways']), len(patches)))
for k, (m, n, t) in patches.items():
    print('  %s %-32s %d edits, %d bytes appended' % (k, m, n, t))
print('zip:', zip_base + '.zip')
