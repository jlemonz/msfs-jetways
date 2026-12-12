"""List CYYZ's jetway stands from the user's FlyTampa Toronto install: every stand with its sim jetway record (0xDE)
and the second jetway FlyTampa places next to it as a SimObject (0x1D placement of ft_cyyz_jetway_A / _B).

usage: python make_stands.py <flytampa-airport-cyyz-toronto-pearson folder> <out stands.json>

Stand names are the sim's parking names with their suffix letter: GATE 141 -> "141", GATE 173 + suffix A -> "173A",
GATE_C 37 -> "C37" (GSX: [gate 141], [gate 173a], [gate c 37]).
Each jetway gets an id: <stand>R for the sim jetway record, <stand>P for the placed one next to it.
Its L:var prefix is TOJW_<id>_, its SimObject title tojw_<id> (lower case, padded with '_' to an even length; a placed
one padded to the length of FlyTampa's title, so only those bytes change in cyyz_objects.bgl).
FlyTampa Toronto 1.5.0: 102 records (100 jetways + 2 boarding stairs at H14 / H15, left alone), 7 placed jetways of
which 4 stand next to a record jetway (141, 173A, 175, 177); the other 3 serve no stand and are left as they are.
"""
import json
import math
import os
import struct
import sys

PREFIX = 'TOJW_'
JETWAY_TITLES = ('ft_cyyz_jetway_',)
STAND_RANGE_M = 15     # a placed jetway this close to a record jetway, cab on the aircraft's left: that stand's second
                       # jetway (the 4: 4.0-8.0 m; the 3 stand-less ones 24-60 m, cab on the right side of the nearest stand)
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else {1: 'P', 10: ''}.get(g, '?%d' % g)
SUF = lambda s: '' if s == 0 else chr(ord('A') + s - 12)
dist = lambda a, c: math.hypot((a['lon'] - c['lon']) * 111320 * math.cos(math.radians(a['lat'])), (a['lat'] - c['lat']) * 111320)


def airport_bgl(pkg):
    return os.path.join(pkg, 'scenery', 'cyyz_objects.bgl')


def frame(park, o):
    """o in the parking spot's aircraft frame: (metres ahead, metres to the left)."""
    dn = (o['lat'] - park['lat']) * 111132
    de = (o['lon'] - park['lon']) * 111132 * math.cos(math.radians(park['lat']))
    h = math.radians(park['hdg'])
    return de * math.sin(h) + dn * math.cos(h), -(de * math.cos(h) - dn * math.sin(h))


def obj_title(b, q):
    """(title, length, offset of the title) of the 0x1D SimObject at q. FlyTampa writes the short form (73 / 75
    bytes: length at +48, title at +54); Flightbeam the long one (+76 / +82)."""
    size = struct.unpack_from('<H', b, q + 2)[0]
    for lo_, to in ((48, 54), (76, 82)):
        L = struct.unpack_from('<I', b, q + lo_)[0]
        if 0 < L <= 128 and to + L <= size:
            t = b[q + to:q + to + L].rstrip(bytes(1))
            if t and all(32 <= c < 127 for c in t):
                return t.decode('latin1'), L, to
    raise ValueError('unknown 0x1D layout at %d' % q)


def main(pkg, out):
    b = open(airport_bgl(pkg), 'rb').read()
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

    records, parks, skipped = [], {}, []
    for i, p, s in recs:
        if i == 0xDE:
            pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
            q = p + 18
            assert struct.unpack_from('<H', b, q)[0] == 0x1D, 'unexpected jetway record at %d' % p
            lo, la = struct.unpack_from('<II', b, q + 4)
            name = '%s%d%s' % (G(gate), pk, SUF(suf))
            title = obj_title(b, q)[0]
            if not title.startswith(JETWAY_TITLES):      # H14 / H15: records pointing at ASO_Boarding_Stairs - left alone
                skipped.append('%s (%s)' % (name, title))
                continue
            records.append({'stand': name, 'suffix': SUF(suf), 'lat': latf(la), 'lon': lonf(lo),
                            'heading': struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536, 'model': title, 'offset': p})
        elif i == 0xE7:                                  # parking spots (aircraft position + heading)
            n = struct.unpack_from('<H', b, p + 6)[0]
            q = p + 8
            for _ in range(n):
                f, r, h = struct.unpack_from('<Iff', b, q)
                name = '%s%d%s' % (G(f & 0x3f), (f >> 12) & 0xfff, SUF(b[q + 37]))
                parks[name] = {'lat': latf(struct.unpack_from('<I', b, q + 32)[0]), 'lon': lonf(struct.unpack_from('<I', b, q + 28)[0]),
                               'hdg': h, 'radius': r}
                q += 56 + 4 * (f >> 24)
            assert q == p + s

    placed = []
    for t, _, nsub, off, _ in secs:
        if t != 0x25:
            continue
        for k in range(nsub):
            _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
            p = o
            while p < o + ssz:
                r, rs = struct.unpack_from('<HH', b, p)
                if r == 0x1D:
                    title, L, to = obj_title(b, p)
                    if title.startswith(JETWAY_TITLES):
                        lo, la = struct.unpack_from('<II', b, p + 4)
                        placed.append({'model': title, 'title_len': L, 'title_at': to, 'lat': latf(la), 'lon': lonf(lo),
                                       'heading': struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536, 'offset': p})
                if rs == 0:
                    break
                p += rs

    stands = {}
    for r in records:
        assert r['stand'] not in stands, 'two records at %s' % r['stand']
        stands[r['stand']] = {'name': r['stand'], 'park': parks.get(r['stand']), 'jetways': [
            {'id': r['stand'] + 'R', 'kind': 'record', 'suffix': '', 'model': r['model'], 'lat': r['lat'], 'lon': r['lon'],
             'heading': r['heading'], 'record_offset': r['offset']}]}
    unplaced = []
    for x in placed:
        best = None
        for st in stands.values():
            rj = st['jetways'][0]
            d = dist(x, rj)
            a, s = frame(st['park'], x)
            if d < STAND_RANGE_M and s > 0 and (best is None or d < best[0]):
                best = (d, st)
        if best is None:
            unplaced.append(x)
            continue
        st = best[1]
        n = sum(1 for j in st['jetways'] if j['kind'] == 'placed')
        st['jetways'].append({'id': '%sP%s' % (st['name'], n + 1 if n else ''), 'kind': 'placed', 'model': x['model'],
                              'static_model': x['model'], 'static_simobject': True, 'title_len': x['title_len'],
                              'lat': x['lat'], 'lon': x['lon'], 'heading': x['heading'], 'static_offset': x['offset'],
                              'dist_to_record_m': round(best[0], 2)})
    for st in stands.values():
        for j in st['jetways']:
            j['lvar_prefix'] = '%s%s_' % (PREFIX, j['id'])
            t = PREFIX.lower() + j['id'].lower()
            j['title'] = t + '_' if len(t) % 2 else t
            if j.get('static_simobject'):   # same length as FlyTampa's title: only those bytes change in cyyz_objects.bgl
                assert len(t) <= j['title_len']
                j['title'] = t + '_' * (j['title_len'] - len(t))
        st['multi'] = len(st['jetways']) > 1
        st['buildable'] = True
    key = lambda n: (n.rstrip('0123456789A') and n[0] if n[0].isalpha() else '', int(''.join(c for c in n if c.isdigit()) or 0), n)
    res = [stands[k] for k in sorted(stands, key=key)]
    json.dump(res, open(out, 'w'), indent=1)
    multi = [s for s in res if s['multi']]
    print('%d stands with jetways, %d with more than one; %d single' % (len(res), len(multi), len(res) - len(multi)))
    for s in multi:
        print('  %-5s %s' % (s['name'], ' '.join('%s(%s, %.1f m)' % (j['id'], j['model'][-1], j.get('dist_to_record_m', 0))
                                                for j in s['jetways'])))
    if skipped:
        print('records left alone (no jetway):', ', '.join(skipped))
    if unplaced:
        print('placed jetways not at a stand (left as they are):', ', '.join('%s %.6f %.6f hdg %.1f' % (x['model'], x['lat'], x['lon'], x['heading']) for x in unplaced))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
