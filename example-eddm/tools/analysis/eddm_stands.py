"""EDDM: parking spots, jetway records and static jetways side by side (analysis table).
usage: python eddm_stands.py <simwings-airport-eddm-munich folder> <placements.json>"""
import struct, sys, os, json, math, uuid
pkg = sys.argv[1]
b = open(os.path.join(pkg, 'scenery', 'simwings', 'EDDM', 'EDDMAirport.bgl'), 'rb').read()
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
NM = lambda g: {0: '', 1: 'P', 2: 'NP', 3: 'NEP', 4: 'EP', 5: 'SP', 6: 'SEP', 7: 'WP', 8: 'NWP', 9: 'SWP', 10: 'GATE', 11: 'DOCK'}.get(g, chr(ord('A') + g - 0x0C) if g >= 0x0C else '?%d' % g)
dist = lambda a, c: math.hypot((a[1] - c[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - c[0]) * 111320)
ns = struct.unpack_from('<I', b, 0x14)[0]
secs = [struct.unpack_from('<5I', b, 0x38 + i * 20) for i in range(ns)]
sub = next(s for s in secs if s[0] == 0x3)[3]
A, _ = struct.unpack_from('<II', b, sub + 8)
rid, rsz = struct.unpack_from('<HI', b, A)
p, end = A + 0x5c, A + rsz
parks, recs = [], []
while p < end:
    cid, csz = struct.unpack_from('<HI', b, p)
    if cid == 0xe7:
        n = struct.unpack_from('<H', b, p + 6)[0]; q = p + 8
        for _ in range(n):
            f, r, h = struct.unpack_from('<Iff', b, q)
            parks.append(dict(name=NM(f & 0x3f), num=(f >> 12) & 0xfff, type=(f >> 8) & 0xf, push=(f >> 6) & 3, radius=round(r, 1), hdg=round(h, 1),
                              lon=lonf(struct.unpack_from('<I', b, q + 28)[0]), lat=latf(struct.unpack_from('<I', b, q + 32)[0]),
                              raw=b[q + 36:q + 56].hex()))
            q += 56 + 4 * (f >> 24)
    if cid == 0xde:
        pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
        q = p + 18
        lo, la = struct.unpack_from('<II', b, q + 4)
        L = struct.unpack_from('<I', b, q + 48)[0]
        recs.append(dict(name=NM(gate), num=pk, suffix=suf, lat=latf(la), lon=lonf(lo), hdg=round(struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536, 1),
                         title=b[q + 52:q + 52 + L].rstrip(b'\0').decode()))
    p += csz
assert p == end
print(len(parks), 'parking spots', len(recs), 'jetway records')
STAT = {'99771a13-d654-467e-a74d-cd12cbb3a065': 'v01_001', '33acc857-936e-4f38-a4f2-4c0fc7244eee': 'v02_002', 'a6080660-e6ef-477b-a893-4bb9e5a986f6': 'A380',
        'cc5940a1-28cc-4617-bf2e-a7058c1a3969': 'v02_003', '488e74ad-2914-41e2-b880-43129006ff97': 'v03_001', 'b8218ce8-09fd-43d8-8795-e2952d97d4ec': 'v02_001',
        'e1cc2d1f-31b7-4562-bc42-f37e700e170a': 'v01_002', 'a93738fb-349f-4580-8bb1-819508217532': 'v01_004', '242a1fbd-1299-4f56-a5ad-c791ff485379': 'dummy'}
pl = json.load(open(sys.argv[2]))
stat = [dict(e, model=STAT[e['guid']]) for e in pl if e.get('guid') in STAT]
print(len(stat), 'static jetways')
# parking spots that have a jetway record or a static within 60 m
for k in parks: k['recs'] = [r for r in recs if r['num'] == k['num'] and r['name'] == k['name'] and r['suffix'] == 0]
rows = []
for k in sorted(parks, key=lambda k: (k['num'], k['name'])):
    near = [r for r in recs if dist((r['lat'], r['lon']), (k['lat'], k['lon'])) < 45]
    st = [s for s in stat if dist((s['lat'], s['lon']), (k['lat'], k['lon'])) < 45]
    if not near and not st: continue
    print('%-4s%-4d t%-2d r%-5s h%-6s | rec %s | near-recs %s | statics %s' % (k['name'], k['num'], k['type'], k['radius'], k['hdg'],
          ','.join(r['title'][13:] for r in k['recs']) or '-',
          ' '.join('%s%d(%.0fm)' % (r['name'], r['num'], dist((r['lat'], r['lon']), (k['lat'], k['lon']))) for r in near if r not in k['recs']),
          ' '.join('%s(%.0fm)' % (s['model'], dist((s['lat'], s['lon']), (k['lat'], k['lon']))) for s in st)))
json.dump(dict(parks=parks, recs=recs, statics=stat), open(os.path.join(os.path.dirname(sys.argv[2]), 'eddm_raw.json'), 'w'), indent=0)
