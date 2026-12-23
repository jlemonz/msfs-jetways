"""List EDDF's jetway stands from the user's Aerosoft install: every stand with its sim jetway records
(0xDE, incl. the MARS sub-spot suffix) and the static jetways standing next to them.

usage: python make_stands.py <aerosoft-airport-eddf-frankfurt folder> <out stands.json>

Each jetway gets an id: <stand><suffix>R for a sim jetway record (B45R, D4AR), <stand>S / S2 for a static
one. Its L:var prefix is ASJW_<id>_, its SimObject title asjw_<id> (lower case, padded to an even length).
"""
import json
import math
import os
import struct
import sys
import uuid

as_pkg, out = sys.argv[1], sys.argv[2]
PL = os.path.join(as_pkg, 'scenery', 'EDDF', 'scenery', 'EDDF_Placements.bgl')
b = open(PL, 'rb').read()
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else str(g)
SUF = lambda s: '' if s == 0 else chr(ord('A') + s - 12)      # 12 = A, 13 = B, 30 = S (GSX: d 4a, c 16s)
dist = lambda a, c: math.hypot((a[1] - c[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - c[0]) * 111320)

# Aerosoft's static jetway library models -> the animated model they are a frozen copy of
# (checked for 001_v02: the static model is the animated model in its rest pose, same origin)
STATIC_MODELS = {
    '9f2b8f0c-8e02-4e2e-acab-103c5edc4137': ('EDDF_Jetway_001_v02_Static', 'EDDF_Jetways_001_v02'),
    'f171929b-8619-408e-9d30-982e3071d148': ('EDDF_Jetway_001_v01_Static', 'EDDF_Jetways_001_v01'),
    '38b35742-d996-4179-875a-6a031a2ee406': ('EDDF_Jetway_001_v03_Static', 'EDDF_Jetways_001_v03'),
    'ec1b72ed-301f-4940-ad3a-0ae9487eb555': ('EDDF_Jetway_001_v04_Static', 'EDDF_Jetways_001_v04'),
    '33ec2d49-a703-43b5-9120-4b5dd42927f9': ('EDDF_Jetway_003_v04_Static', 'EDDF_Jetways_003_v04'),
    '3e7d7d1d-1af5-4961-ab9a-0a7fda911021': ('EDDF_Jetway_004_v02_Static', 'EDDF_Jetways_004_v02'),
    '6fb5f5da-651b-4fa2-b98d-feb1c3592b19': ('EDDF_Jetway_002_v2_Static', 'EDDF_Jetways_002_v02'),
    # upper-deck jetway: the static model is 001_v02 raised by 3.53 model units (x 0.85 = 3.0 m; checked:
    # rotunda 10.761 vs 7.231, cab lights at the same X) -> built from 001_v02 with its rig raised
    'c04b56a3-a263-4958-a7c3-95f2662e91c7': ('EDDF_Jetway_001_v02_Tall_Static', 'EDDF_Jetways_001_v02', 3.0005),
    # short jetway: the static model is 002_v02 with the tunnel 3.676 m shorter (cab lights and tunnel moved
    # 3.676 m towards the rotunda, same height and side) -> built from 002_v02, telescoped in 3.676 m further
    '50ba31d7-dfd9-4a7f-b049-3ee2f8f114ae': ('EDDF_Jetway_002_short_Static', 'EDDF_Jetways_002_v02', 0, 3.676),
    # 002_Tall (A54-A66: a high upper-deck walkway, one solid mesh, no parts or bones): no animated twin. 1.0.2
    # tried the B46 upper-deck jetway there (it did not reach the walkway's height - user test). Since 1.1 its own
    # mesh is cut into moving parts (tools/build_jetways.py, TALL; the installer does the same).
    # 2.0.0-2.0.13 cut that mesh into moving parts; its cab never matched the others ("try using the first jetway
    # but with the wheel base of the third" - user 2026-12-16). Since 2.0.14: 002_v02 (as the stand's first jetway)
    # raised to the walkway's floor (9.55 m; 002_v02's is 5.2647), on the walkway's own column and entry box
    # (a still SimObject cut from it: build_column, TALL parts FIXED and BOX)
    '4c778a72-9731-4fe9-a09b-f7b834837135': ('EDDF_Jetway_002_Tall_Static', 'EDDF_Jetways_002_v02', 4.2853),
}
# the cut Tall walkway has its tunnel along +X like Aerosoft's animated jetways; the static has it along +Z
HEADING_OFFSET = {'4c778a72-9731-4fe9-a09b-f7b834837135': 90.0}

# ---- airport record: sim jetway records
nsec = struct.unpack_from('<I', b, 0x14)[0]
secs = [struct.unpack_from('<IIIII', b, 0x38 + s * 20) for s in range(nsec)]
A = None
for t, _, nsub, off, _ in secs:
    if t == 0x3:
        A = struct.unpack_from('<IIII', b, off)[2]
rid, rsz = struct.unpack_from('<HI', b, A)
end = A + rsz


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
records = []
for i, p, s in recs:
    if i != 0xDE:
        continue
    pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
    q = p + 18
    oid = struct.unpack_from('<H', b, q)[0]
    lo, la = struct.unpack_from('<II', b, q + 4)
    hd = struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536
    fixed = {0x19: 48, 0x1D: 76}[oid]
    L = struct.unpack_from('<I', b, q + fixed)[0]
    toff = fixed + 4 + (2 if oid == 0x1D else 0)
    title = b[q + toff:q + toff + L].rstrip(b'\0').decode('latin1')
    records.append({'stand': '%s%d' % (G(gate), pk), 'suffix': SUF(suf), 'lat': latf(la), 'lon': lonf(lo),
                    'heading': hd, 'model': title, 'offset': p})

# ---- placements: static jetways
statics = []
for t, _, nsub, off, _ in secs:
    if t != 0x25:
        continue
    for k in range(nsub):
        _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
        p = o
        while p < o + ssz:
            r, rs = struct.unpack_from('<HH', b, p)
            if r == 0x19:
                # Terminal 3: a second jetway placed as a SimObject (Aerosoft's animated P3 model, but no jetway record
                # points at it, so nothing moves it) - seen at H1, H3-H6, J1-J13, J17
                L = struct.unpack_from('<I', b, p + 48)[0]
                title = b[p + 52:p + 52 + L].rstrip(bytes(1)).decode('latin1')
                if title.startswith('EDDF_Jetway_P3_') and 'Pillar' not in title:
                    lo, la = struct.unpack_from('<II', b, p + 4)
                    statics.append({'simobject': title, 'title_len': L, 'lat': latf(la), 'lon': lonf(lo),
                                    'heading': struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536, 'offset': p})
            if r == 0x0B:
                g = str(uuid.UUID(bytes_le=b[p + 44:p + 60]))
                if g in STATIC_MODELS:
                    lo, la = struct.unpack_from('<II', b, p + 4)
                    statics.append({'guid': g, 'lat': latf(la), 'lon': lonf(lo),
                                    'heading': struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536, 'offset': p})
            p += rs

# ---- stands: records grouped by stand; each static joins the stand of the nearest record
stands = {}
for r in records:
    st = stands.setdefault(r['stand'], {'name': r['stand'], 'jetways': []})
    jid = '%s%sR' % (r['stand'], r['suffix'])
    st['jetways'].append({'id': jid, 'kind': 'record', 'suffix': r['suffix'], 'model': r['model'], 'lat': r['lat'],
                          'lon': r['lon'], 'heading': r['heading'], 'record_offset': r['offset']})
# (the Tall walkways last: the ids of the jetways that were there before it moved - A62S, A66S - stay the same)
for s in sorted(statics, key=lambda s: s.get('guid') in HEADING_OFFSET):
    near = min(records, key=lambda r: dist((s['lat'], s['lon']), (r['lat'], r['lon'])))
    st = stands[near['stand']]
    n = sum(1 for j in st['jetways'] if j['kind'] == 'static')
    if 'simobject' in s:   # Terminal 3 SimObject placement: its own model; its title is replaced in Aerosoft's file
        st['jetways'].append({'id': '%sS%s' % (st['name'], n + 1 if n else ''), 'kind': 'static', 'model': s['simobject'],
                              'raise_m': 0, 'shorten_m': 0, 'static_model': s['simobject'], 'static_simobject': True,
                              'title_len': s['title_len'], 'lat': s['lat'], 'lon': s['lon'], 'heading': s['heading'],
                              'static_offset': s['offset'],
                              'dist_to_record_m': round(dist((s['lat'], s['lon']), (near['lat'], near['lon'])), 2)})
        continue
    static_name, model = STATIC_MODELS[s['guid']][:2]
    raise_m = STATIC_MODELS[s['guid']][2] if len(STATIC_MODELS[s['guid']]) > 2 else 0
    shorten_m = STATIC_MODELS[s['guid']][3] if len(STATIC_MODELS[s['guid']]) > 3 else 0
    st['jetways'].append({'id': '%sS%s' % (st['name'], n + 1 if n else ''), 'kind': 'static', 'model': model, 'raise_m': raise_m, 'shorten_m': shorten_m,
                          'static_model': static_name, 'static_guid': s['guid'], 'lat': s['lat'], 'lon': s['lon'],
                          'heading': s['heading'], 'static_offset': s['offset'],
                          'dist_to_record_m': round(dist((s['lat'], s['lon']), (near['lat'], near['lon'])), 2)})
    if s['guid'] in HEADING_OFFSET:
        st['jetways'][-1]['heading'] = (s['heading'] + HEADING_OFFSET[s['guid']]) % 360
        st['jetways'][-1]['column'] = {'tall': True}   # the walkway's column and entry box under the raised copy
for st in stands.values():
    for j in st['jetways']:
        j['lvar_prefix'] = 'ASJW_%s_' % j['id']
        t = 'asjw_' + j['id'].lower()
        j['title'] = t + '_' if len(t) % 2 else t
        if j.get('static_simobject'):   # same length as Aerosoft's title: only those bytes change in its file
            j['title'] = t + '_' * (j['title_len'] - len(t))
    st['multi'] = len(st['jetways']) > 1
    st['buildable'] = all(j['model'] for j in st['jetways'])
key = lambda n: (n[0], int(''.join(c for c in n if c.isdigit())))
res = [stands[k] for k in sorted(stands, key=key)]
json.dump(res, open(out, 'w'), indent=1)
multi = [s for s in res if s['multi']]
print('%d stands with jetways, %d with more than one (%d buildable now: every static has an animated twin)' % (
    len(res), len(multi), sum(s['buildable'] for s in multi)))
for s in multi:
    print('  %-4s %s%s' % (s['name'], ' '.join('%s(%s)' % (j['id'], (j['model'] or '?').replace('EDDF_Jetways_', ''))
                                              for j in s['jetways']), '' if s['buildable'] else '   <- static without twin'))
