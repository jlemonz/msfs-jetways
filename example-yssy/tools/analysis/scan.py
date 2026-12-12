"""Scan FlyTampa YSSY's airport BGL (scenery/world/scenery/Syd_build.bgl, or any airport BGL given as a file): jetway records (0xDE), parking spots (0xE7) and every 0x25 placement
(0x1D SimObjects with title, 0x0B library objects with GUID).

usage: python scan.py <flytampa-airport-yssy-sydney-kingsford-smith folder | bgl> <out.json>
"""
import collections
import json
import os
import struct
import sys
import uuid

lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
def title1d(b, q, size):
    """Title of a 0x1D / 0x19 SimObject entry at q: 0x19 (MSFS 2020 kind, FlyTampa YSSY) has the length at +48 and the
    title at +52; 0x1D: FlyTampa's short form (length at +48, title at +54), Flightbeam KSFO the long one (+76 / +82)."""
    forms = ((48, 52),) if struct.unpack_from('<H', b, q)[0] == 0x19 else ((48, 54), (76, 82))
    for lo_, to in forms:
        if q + lo_ + 4 > q + size:
            continue
        L = struct.unpack_from('<I', b, q + lo_)[0]
        if 0 < L <= 128 and q + to + L <= q + size:
            t = b[q + to:q + to + L].rstrip(bytes(1))
            if t and all(32 <= c < 127 for c in t):
                return t.decode('latin1'), L, lo_
    return '?', 0, 0


G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else {1: 'P', 10: ''}.get(g, '?%d' % g)
SUF = lambda s: '' if s == 0 else chr(ord('A') + s - 12)

pkg, out = sys.argv[1], sys.argv[2]
f = os.path.join(pkg, 'scenery', 'world', 'scenery', 'Syd_build.bgl') if os.path.isdir(pkg) else pkg
b = open(f, 'rb').read()
nsec = struct.unpack_from('<I', b, 0x14)[0]
secs = [struct.unpack_from('<IIIII', b, 0x38 + s * 20) for s in range(nsec)]
A = next(struct.unpack_from('<IIII', b, off)[2] for t, _, _, off, _ in secs if t == 0x3)
end = A + struct.unpack_from('<I', b, A + 2)[0]


def walk(h):
    p, r = A + h, []
    while p < end:
        i, s = struct.unpack_from('<HI', b, p)
        if s < 6 or p + s > end:
            return None
        r.append((i, p, s))
        p += s
    return r if p == end and any(x[0] == 0xDE for x in r) else None


recs = next(r for r in (walk(h) for h in range(0x20, 0x100, 2)) if r)
records, parks = [], {}
for i, p, s in recs:
    if i == 0xDE:
        pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
        q = p + 18
        oid = struct.unpack_from('<H', b, q)[0]
        lo, la = struct.unpack_from('<II', b, q + 4)
        title, L, tlo = title1d(b, q, struct.unpack_from('<H', b, q + 2)[0]) if oid in (0x1D, 0x19) else ('?', 0, 0)
        records.append({'stand': '%s%d%s' % (G(gate), pk, SUF(suf)), 'gate': gate, 'num': pk, 'suffix': suf, 'oid': hex(oid),
                        'lat': latf(la), 'lon': lonf(lo), 'heading': struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536,
                        'model': title, 'title_len': L, 'title_len_at': tlo, 'offset': p, 'size': s})
    elif i == 0xE7:
        n = struct.unpack_from('<H', b, p + 6)[0]
        q = p + 8
        for _ in range(n):
            fl, r, h = struct.unpack_from('<Iff', b, q)
            name = '%s%d%s' % (G(fl & 0x3f), (fl >> 12) & 0xfff, SUF(b[q + 37]))
            parks[name] = {'lat': latf(struct.unpack_from('<I', b, q + 32)[0]), 'lon': lonf(struct.unpack_from('<I', b, q + 28)[0]),
                           'hdg': h, 'radius': r, 'type': (fl >> 8) & 0xf}
            q += 56 + 4 * (fl >> 24)
        assert q == p + s, 'parking walk'

placed = []
for t, _, nsub, off, _ in secs:
    if t != 0x25:
        continue
    for k in range(nsub):
        _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
        p = o
        while p < o + ssz:
            r, rs = struct.unpack_from('<HH', b, p)
            lo, la = struct.unpack_from('<II', b, p + 4)
            e = {'rec': hex(r), 'offset': p, 'size': rs, 'lat': latf(la), 'lon': lonf(lo),
                 'heading': struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536}
            if r in (0x1D, 0x19):
                e['title'], e['title_len'], e['title_len_at'] = title1d(b, p, rs)
            elif r == 0x0B:
                e['guid'] = str(uuid.UUID(bytes_le=b[p + 44:p + 60]))
                e['scale'] = struct.unpack_from('<f', b, p + 60)[0]
            placed.append(e)
            if rs == 0:
                break
            p += rs

json.dump({'records': records, 'parks': parks, 'placed': placed}, open(out, 'w'), indent=0)
print(len(records), 'jetway records;', collections.Counter(r['model'] for r in records), collections.Counter(r['oid'] for r in records))
print('suffixes', collections.Counter(r['suffix'] for r in records))
c = collections.Counter(r['stand'] for r in records)
print('stands with >1 record:', sorted(k for k, v in c.items() if v > 1))
print(len(parks), 'parking spots')
print('placements', collections.Counter(e['rec'] for e in placed))
print('SimObject titles', collections.Counter(e.get('title') for e in placed if e['rec'] in ('0x1d', '0x19')))
print(len(set(e.get('guid') for e in placed if e['rec'] == '0xb')), 'distinct library GUIDs')
