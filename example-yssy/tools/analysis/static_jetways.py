"""FlyTampa YSSY's second / third jetways: static jetways merged into two library models of
scenery/global/scenery/ft_yssy_modelLib.BGL (IntlTerm_static_jetways: 3 LODs, DomlTerm_static_jetways: 1 LOD), each a
single mesh. This finds every static jetway in them, its rotunda (position, heading for our copy) and stand, and the
triangles of each LOD that draw it (the installer makes those triangles degenerate in place: same bytes count, so
nothing else in the 535 MB file moves).

usage: python static_jetways.py <flytampa-airport-yssy-sydney-kingsford-smith folder> <scan.json> <out statics.json>

How a static is found (see docs/2-add-an-airport.md step 2):
  - the mesh is split into groups of triangles whose boxes touch (16 + 5 groups); groups smaller than 12 m are not
    jetways (stair towers / bridges without a rotunda: 4 + 4 of them);
  - the rotunda's pillar base ('wheels' in the code): a cluster of ground points (0.3 .. 3.2 m) 1.8 .. 2.6 m wide;
  - FlyTampa's static model has round plates (one mesh part each: 18 vertices, 2.78 m across, < 0.3 m thick) in
    pairs, at the bottom and top of the rotunda housing and of the cab's rotating head. The pair nearest the
    pillar is the rotunda (user test 2026-12-10: the far pair made every copy stand end to end): the mean of its vertices is the rotunda axis (the two plates agree within 0.2 m); the
    other pair is the cab axis;
  - the tunnel runs from the rotunda axis to the cab axis: our copy's heading = that bearing + 90 (model +X =
    tunnel, X left);
  - stand: the stand whose record jetway rotunda is nearest (< 40 m), the static on its aircraft's left.
FlyTampa's statics are a different (static) model from its animated jetway: positions are fitted, not copied.
"""
import hashlib
import json
import math
import os
import struct
import sys

import numpy as np

pkg, scan_path, out_path = sys.argv[1:4]
LIB = os.path.join('scenery', 'global', 'scenery', 'ft_yssy_modelLib.BGL')
MODELS = {'IntlTerm_static_jetways': 'Intl', 'DomlTerm_static_jetways': 'Doml'}
sc = json.load(open(scan_path))
LAT0, LON0 = -33.936, 151.172
K = math.cos(math.radians(LAT0))
en = lambda lat, lon: np.array(((lon - LON0) * 111320 * K, (lat - LAT0) * 111320))
ll = lambda e, n: (LAT0 + n / 111320, LON0 + e / (111320 * K))
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)


def glb_entries(m):
    """(name, guid, [(absolute offset of each GLB, its bytes)]) of every model in a model library BGL (plain GLB only)."""
    i = m.find(b'RIFF')
    while i >= 0:
        size = struct.unpack_from('<I', m, i + 4)[0]
        if m[i + 8:i + 12] != b'GLTF':
            i = m.find(b'RIFF', i + 4)
            continue
        p, end, xml, glbs = i + 12, i + 8 + size, '', []
        while p + 8 <= end:
            tag, ln = m[p:p + 4], struct.unpack_from('<I', m, p + 4)[0]
            if tag == b'GXML':
                xml = m[p + 8:p + 8 + ln].rstrip(b'\0').decode('latin1')
            elif tag == b'GLBD':
                q = p + 8
                while q + 8 <= p + 8 + ln:
                    t2, l2 = m[q:q + 4], struct.unpack_from('<I', m, q + 4)[0]
                    assert t2 != b'GLBZ', 'compressed model library: not supported'
                    if t2[:3] == b'GLB':
                        glbs.append((q + 8, m[q + 8:q + 8 + l2]))
                    q += 8 + l2
            p += 8 + ln
        name = xml.split('name="')[1].split('"')[0] if 'name="' in xml else '?'
        guid = xml.split('guid="{')[1].split('}')[0].lower() if 'guid="{' in xml else '?'
        yield name, guid, glbs
        i = m.find(b'RIFF', i + 8 + size)


def parse_glb(off, glb):
    j = glb.find(b'glTF')
    cl = struct.unpack_from('<I', glb, j + 12)[0]
    g = json.JSONDecoder().raw_decode(glb[j + 20:j + 20 + cl].decode('utf-8', 'replace'))[0]
    k = j + 20 + cl
    bl = struct.unpack_from('<I', glb, k)[0]
    return g, glb[k + 8:k + 8 + bl], off + k + 8          # glTF, BIN chunk, BIN's offset in the BGL


def accessor(g, b, i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    n = {'SCALAR': 1, 'VEC3': 3}[a['type']]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}[a['componentType']]
    st = bv.get('byteStride') or n * np.dtype(dt).itemsize
    o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    if st == n * np.dtype(dt).itemsize:
        return np.frombuffer(b, dt, a['count'] * n, o).reshape(a['count'], n), o, np.dtype(dt).itemsize
    raw = np.frombuffer(b, np.uint8, a['count'] * st, o).reshape(a['count'], st)[:, :n * np.dtype(dt).itemsize]
    return raw.copy().view(dt).reshape(a['count'], n), o, np.dtype(dt).itemsize


def placement(guid):
    """Where the model is placed (lat, lon, heading) in FlyTampa's airport file (scan.json)."""
    ps = [p for p in sc['placed'] if p.get('guid') == guid]
    assert len(ps) == 1, 'expected one placement of %s, found %d' % (guid, len(ps))
    return ps[0]


def to_world(P, pl):
    """model space (X left, Y up, Z forward) -> local east / north metres (and height)."""
    h = math.radians(pl['heading'])
    x, z = -P[:, 0], P[:, 2]
    o = en(pl['lat'], pl['lon'])
    return np.stack([x * math.cos(h) + z * math.sin(h) + o[0], -x * math.sin(h) + z * math.cos(h) + o[1], P[:, 1]], 1)


def groups(P, tris):
    """LOD0 -> groups of parts whose boxes touch (gap < 0.3 m); returns [(lo, hi)] in model space. A part: triangles
    sharing vertices (the mesh is mostly loose small parts)."""
    par = np.arange(len(P))

    def f(x):
        r = x
        while par[r] != r:
            r = par[r]
        while par[x] != r:
            par[x], x = r, par[x]
        return r
    for a, b, c in tris:
        ra = f(a)
        par[f(b)] = ra
        par[f(c)] = ra
    roots = np.array([f(i) for i in range(len(P))])
    used = np.unique(tris)
    boxes = {}
    for v in used:
        r = roots[v]
        if r in boxes:
            boxes[r][0] = np.minimum(boxes[r][0], P[v]); boxes[r][1] = np.maximum(boxes[r][1], P[v])
        else:
            boxes[r] = [P[v].copy(), P[v].copy()]
    boxes = list(boxes.values())
    lo = np.array([b[0] for b in boxes]); hi = np.array([b[1] for b in boxes])
    cl = list(range(len(boxes)))

    def g(x):
        while cl[x] != x:
            cl[x] = cl[cl[x]]
            x = cl[x]
        return x
    for i in range(len(boxes)):
        gap = np.maximum.reduce([np.zeros(i), lo[i, 0] - hi[:i, 0], lo[:i, 0] - hi[i, 0], lo[i, 2] - hi[:i, 2], lo[:i, 2] - hi[i, 2]])
        for j in np.nonzero(gap < 0.3)[0]:
            cl[g(i)] = g(int(j))
    res = {}
    for i in range(len(boxes)):
        r = res.setdefault(g(i), [lo[i].copy(), hi[i].copy()])
        r[0], r[1] = np.minimum(r[0], lo[i]), np.maximum(r[1], hi[i])
    return sorted(([a, b] for a, b in res.values()), key=lambda b: (round(float(b[0][0]), 1), round(float(b[0][2]), 1)))


def clusters(pts, cellsize=0.6):
    cell = {}
    for i, c in enumerate(np.floor(pts[:, :2] / cellsize).astype(int)):
        cell.setdefault(tuple(c), []).append(i)
    seen, out = set(), []
    for c0 in cell:
        if c0 in seen:
            continue
        stack, mem = [c0], []
        seen.add(c0)
        while stack:
            c = stack.pop()
            mem += cell[c]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (c[0] + dx, c[1] + dy)
                    if nb in cell and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        out.append(pts[mem])
    return out


def frame(park, p):
    """p (east / north) in the parking spot's aircraft frame: (metres ahead, metres to the left)."""
    d = p - en(park['lat'], park['lon'])
    h = math.radians(park['hdg'])
    return d[0] * math.sin(h) + d[1] * math.cos(h), -(d[0] * math.cos(h) - d[1] * math.sin(h))


lib = open(os.path.join(pkg, LIB), 'rb').read()
recs = [r for r in sc['records'] if r['model'].startswith('ft_yssy_jetway')]
models, jetways, not_jw = [], [], []
for name, guid, glbs in glb_entries(lib):
    if name not in MODELS:
        continue
    pl = placement(guid)
    lods = []
    for off, glb in glbs:
        g, b, bin_off = parse_glb(off, glb)
        node = next(n for n in g['nodes'] if 'mesh' in n)
        T = np.array(node.get('translation', [0, 0, 0]))
        assert 'rotation' not in node and 'scale' not in node, 'static mesh node with rotation / scale'
        prims = []
        for p in g['meshes'][node['mesh']]['primitives']:
            P, _, _ = accessor(g, b, p['attributes']['POSITION'])
            I, io, isz = accessor(g, b, p['indices'])
            prims.append((P.astype(float) + T, I[:, 0].reshape(-1, 3), bin_off + io, isz))
        lods.append(prims)
    # groups and statics from LOD0
    P0 = lods[0][0][0]
    grp = groups(P0, np.concatenate([I for _, I, _, _ in lods[0]]))
    W = to_world(P0, pl)
    I0 = np.concatenate([I for _, I, _, _ in lods[0]])
    par = np.arange(len(P0))

    def root(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for a, b_, c_ in I0:
        ra = root(a)
        par[root(b_)] = ra
        par[root(c_)] = ra
    roots = np.array([root(i) for i in range(len(P0))])
    used = np.zeros(len(P0), bool)
    used[I0.ravel()] = True
    found = []
    for gi, (lo, hi) in enumerate(grp):
        m = np.all((P0 >= lo - 0.35) & (P0 <= hi + 0.35), 1)
        G = W[m]
        ext = float(max(np.ptp(G[:, 0]), np.ptp(G[:, 1])))
        tag = '%s%d' % (MODELS[name], gi)
        if ext < 12:
            not_jw.append('%s (%.1f m)' % (tag, ext))
            continue
        low = G[(G[:, 2] > 0.3) & (G[:, 2] < 3.2)]
        wid = lambda cl: float(max(np.ptp(cl[:, 0]), np.ptp(cl[:, 1])))
        whs = [cl for cl in clusters(low) if len(cl) >= 20 and 1.8 <= wid(cl) <= 2.6 and np.ptp(cl[:, 2]) < 2.3]
        if not whs:
            not_jw.append('%s (no wheels)' % tag)
            continue
        wh = max(whs, key=len)
        whc = (wh[:, :2].min(0) + wh[:, :2].max(0)) / 2
        # the rotunda: FlyTampa's static model has two round plates (18 vertices, 2.78 m across, ~0.15 m thick) at
        # the bottom and the top of the rotunda housing; their vertex mean is the rotunda axis
        plates = []
        for r_ in np.unique(roots[np.nonzero(m & used)[0]]):
            vv = np.nonzero(roots == r_)[0]
            if len(vv) != 18:
                continue
            Wv = W[vv]
            size = np.ptp(Wv, 0)
            if 2.6 < size[0] < 2.95 and 2.6 < size[1] < 2.95 and size[2] < 0.3:
                plates.append(Wv)
        if os.environ.get('SJ_DEBUG'):
            print(tag, 'ext', round(ext, 1), 'whc', whc, 'plates', [(p_.mean(0).round(2)) for p_ in plates])
        # the cab's rotating head has the same pair of plates. The ground cluster found above ('wheels') is the
        # rotunda's PILLAR base (user test 2026-12-10: with the far pair taken as the rotunda every copy stood end to
        # end, its cab at the pillar): the pair nearest it is the rotunda, the far pair the cab (tunnel direction)
        if len(plates) != 4:
            not_jw.append('%s (%.1f m, %d plates)' % (tag, ext, len(plates)))
            continue
        plates = sorted(plates, key=lambda p_: np.hypot(*(p_[:, :2].mean(0) - whc)))
        cab = np.concatenate(plates[2:4])[:, :2].mean(0)
        cab_z = sorted(round(float(p_[:, 2].mean()), 2) for p_ in plates[2:4])   # the cab head's plates: its height
        plates = plates[:2]
        if np.hypot(*(plates[0][:, :2].mean(0) - plates[1][:, :2].mean(0))) > 0.5:
            not_jw.append('%s (%.1f m, %d rotunda plates)' % (tag, ext, len(plates)))  # noqa
            continue
        c = np.concatenate(plates)[:, :2].mean(0)
        spread = float(np.hypot(*(plates[0][:, :2].mean(0) - plates[1][:, :2].mean(0))))
        ring = [round(float(p_[:, 2].mean()), 2) for p_ in sorted(plates, key=lambda p_: p_[:, 2].mean())]
        bearing = math.degrees(math.atan2(*(cab - c))) % 360
        lat, lon = ll(*c)
        best = None
        for r in recs:
            d = float(np.hypot(*(en(r['lat'], r['lon']) - c)))
            park = sc['parks'][r['stand']]
            a, left = frame(park, c)
            if d < 40 and left > 0 and (best is None or d < best[0]):
                best = (d, r['stand'], round(a, 1), round(left, 1))
        assert best, '%s: no stand' % tag
        found.append({'group': tag, 'lat': round(lat, 8), 'lon': round(lon, 8), 'heading': round((bearing + 90) % 360, 2),
                      'wheel_dist_m': round(float(np.hypot(*(whc - c))), 2), 'cab_axis_dist_m': round(float(np.hypot(*(cab - c))), 2), 'rotunda_plates_z': ring, 'cab_plates_z': cab_z, 'plate_axis_spread_m': round(spread, 3), 'stand': best[1],
                      'dist_to_record_m': round(best[0], 1), 'ahead_left_m': [best[2], best[3]],
                      'box_lo': [round(float(x), 3) for x in lo], 'box_hi': [round(float(x), 3) for x in hi]})
    # triangles to hide, per LOD: centroid inside a static jetway's box (model space, +0.3 m)
    out_lods = []
    for prims in lods:
        runs, seen = [], set()
        for P, I, io, isz in prims:
            if io in seen:  # the primitives of one mesh share one index accessor (they differ only in material)
                continue
            seen.add(io)
            cen = P[I].mean(1)
            hide = np.zeros(len(I), bool)
            for s in found:
                hide |= np.all((cen >= np.array(s['box_lo']) - 0.3) & (cen <= np.array(s['box_hi']) + 0.3), 1)
            t = 0
            while t < len(I):
                if not hide[t]:
                    t += 1
                    continue
                u = t
                while u < len(I) and hide[u]:
                    u += 1
                runs.append([io + t * 3 * isz, u - t, isz])
                t = u
        out_lods.append({'runs': runs, 'triangles': sum(r[1] for r in runs), 'of': sum(len(I) for _, I, _, _ in {p[2]: p for p in prims}.values())})
    models.append({'name': name, 'guid': guid, 'lods': out_lods})
    for s in found:
        s['model_name'] = name
    jetways += found

if not jetways:
    sys.exit("no static jetway found - is ft_yssy_modelLib.BGL patched (YSSY Jetways installed)? Run on FlyTampa's original file.")
# the bytes the installer changes, before and after (it checks both: unchanged FlyTampa file, or already hidden)
orig, new = bytearray(), bytearray()
for m in models:
    for lod in m['lods']:
        for o, n, isz in lod['runs']:
            seg = lib[o:o + n * 3 * isz]
            orig += seg
            idx = np.frombuffer(seg, {2: np.uint16, 4: np.uint32}[isz]).reshape(-1, 3).copy()
            idx[:, 1] = idx[:, 0]
            idx[:, 2] = idx[:, 0]
            new += idx.tobytes()
# ids per stand: <stand>S, <stand>S2 (sorted by distance to the record jetway)
by = {}
for s in sorted(jetways, key=lambda s: s['dist_to_record_m']):
    n = by.setdefault(s['stand'], 0) + 1
    by[s['stand']] = n
    s['id'] = '%sS%s' % (s['stand'], n if n > 1 else '')
res = {'library': LIB.replace(os.sep, '\\'), 'library_size': len(lib), 'orig_sha256': hashlib.sha256(orig).hexdigest(),
       'hidden_sha256': hashlib.sha256(new).hexdigest(), 'changed_bytes': len(orig), 'models': models,
       'jetways': sorted(jetways, key=lambda s: s['id']), 'not_jetways': not_jw}
json.dump(res, open(out_path, 'w'), indent=1)
for s in res['jetways']:
    print('%-5s %s  %.6f,%.6f hdg %6.1f  wheels %.1f m  plates %s  record %.1f m  ahead/left %s' % (
        s['id'], s['group'], s['lat'], s['lon'], s['heading'], s['wheel_dist_m'], s['rotunda_plates_z'], s['dist_to_record_m'], s['ahead_left_m']))
for m in models:
    print(m['name'], ['LOD%d: %d of %d triangles, %d runs' % (k, l['triangles'], l['of'], len(l['runs'])) for k, l in enumerate(m['lods'])])
print('not jetways:', ', '.join(not_jw))
print('changed bytes:', len(orig))
