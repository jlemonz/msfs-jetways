"""List EDDM's jetway stands from the user's sim-wings Munich install: every stand with its sim jetway record
(0xDE) and the static jetways standing next to it.

usage: python make_stands.py <simwings-airport-eddm-munich folder> <out stands.json>

Stand names are the sim's parking names: GATE 203 -> "203", GATE_A 217 -> "A217".
Each jetway gets an id: <stand>R for the sim jetway record (203R, A217R), <stand>S / S2 for a static one.
Its L:var prefix is MUJW_<id>_, its SimObject title mujw_<id> (lower case, padded to an even length).
"""
import json
import math
import os
import struct
import sys
import uuid

# sim-wings' static jetway library models (EDDMsw3Dassets.BGL) -> the animated model they show
# (checked by tools/verify_statics.py; the statics are separate flat models, not the rig in rest pose):
#   hdg_offset: the static's tunnel runs along its +Z (90: our copy gets heading + 90) or +X like the rigs (0)
#   raise_m:    upper-deck jetway = the twin raised by this much
#   tilt/yaw:   the static's pose (tunnel tilt, cab turn, degrees) - our copy parks in that same pose
STATIC_MODELS = {
    '99771a13-d654-467e-a74d-cd12cbb3a065': {'static': 'EDDM_jetway_v01_001_static', 'twin': 'EDDM_Jetway_v01_001', 'hdg_offset': 90},
    'b8218ce8-09fd-43d8-8795-e2952d97d4ec': {'static': 'EDDM_jetway_v02_001_static', 'twin': 'EDDM_Jetway_v02_001', 'hdg_offset': 90},
    '33acc857-936e-4f38-a4f2-4c0fc7244eee': {'static': 'EDDM_jetway_v02_002_static', 'twin': 'EDDM_Jetway_v02_002', 'hdg_offset': 90},
    # v02_003: no animated model of that name; it is the v02 jetway at rest height (checked: cab lights within cm)
    'cc5940a1-28cc-4617-bf2e-a7058c1a3969': {'static': 'EDDM_jetway_v02_003_static', 'twin': 'EDDM_Jetway_v02_002', 'hdg_offset': 90},
    '488e74ad-2914-41e2-b880-43129006ff97': {'static': 'EDDM_jetway_v03_001_static', 'twin': 'EDDM_Jetway_v03_001', 'hdg_offset': 0},
    # A380 upper-deck jetway at A113: v01_004 (same length) with the rotunda 3.52 m higher (9.52 vs 6.00)
    'a6080660-e6ef-477b-a893-4bb9e5a986f6': {'static': 'EDDM_jetway_A380_static', 'twin': 'EDDM_Jetway_v01_004', 'hdg_offset': 90, 'raise_m': 3.52},
}
POSES = {}   # filled from tools/verify_statics.py output (see below), per static GUID: (tilt, yaw)
try:
    POSES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static_poses.json')))
except OSError:
    pass

STAND_RANGE_M = 35     # a static jetway this close to a jetway record belongs to that record's stand
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
NAME = lambda g: '' if g == 10 else (chr(ord('A') + g - 0x0C) if g >= 0x0C else '?%d' % g)   # 10 = GATE, 12 = GATE_A
dist = lambda a, c: math.hypot((a[1] - c[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - c[0]) * 111320)


def airport_bgl(pkg):
    return os.path.join(pkg, 'scenery', 'simwings', 'EDDM', 'EDDMAirport.bgl')


def main(pkg, out):
    b = open(airport_bgl(pkg), 'rb').read()
    nsec = struct.unpack_from('<I', b, 0x14)[0]
    secs = [struct.unpack_from('<IIIII', b, 0x38 + s * 20) for s in range(nsec)]
    A = next(struct.unpack_from('<IIII', b, off)[2] for t, _, _, off, _ in secs if t == 0x3)
    rid, rsz = struct.unpack_from('<HI', b, A)
    p, end = A + 0x5c, A + rsz
    records = []
    while p < end:
        i, s = struct.unpack_from('<HI', b, p)
        if i == 0xDE:
            pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
            q = p + 18
            oid = struct.unpack_from('<H', b, q)[0]
            assert oid == 0x19 and suf == 0, 'unexpected jetway record at %d' % p
            lo, la = struct.unpack_from('<II', b, q + 4)
            L = struct.unpack_from('<I', b, q + 48)[0]
            records.append({'stand': '%s%d' % (NAME(gate), pk), 'suffix': '', 'lat': latf(la), 'lon': lonf(lo),
                            'heading': struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536,
                            'model': b[q + 52:q + 52 + L].rstrip(b'\0').decode('latin1'), 'offset': p})
        p += s
    assert p == end

    statics, far = [], []
    for t, _, nsub, off, _ in secs:
        if t != 0x25:
            continue
        for k in range(nsub):
            _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
            p = o
            while p < o + ssz:
                r, rs = struct.unpack_from('<HH', b, p)
                if r == 0x0B:
                    g = str(uuid.UUID(bytes_le=b[p + 44:p + 60]))
                    if g in STATIC_MODELS:
                        lo, la = struct.unpack_from('<II', b, p + 4)
                        statics.append({'guid': g, 'lat': latf(la), 'lon': lonf(lo),
                                        'heading': struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536, 'offset': p})
                p += rs

    stands = {}
    for r in records:
        st = stands.setdefault(r['stand'], {'name': r['stand'], 'jetways': []})
        st['jetways'].append({'id': r['stand'] + 'R', 'kind': 'record', 'suffix': '', 'model': r['model'], 'lat': r['lat'],
                              'lon': r['lon'], 'heading': r['heading'], 'record_offset': r['offset']})
    for s in statics:
        near = min(records, key=lambda r: dist((s['lat'], s['lon']), (r['lat'], r['lon'])))
        d = dist((s['lat'], s['lon']), (near['lat'], near['lon']))
        sm = STATIC_MODELS[s['guid']]
        if d > STAND_RANGE_M:      # not at a stand with a sim jetway (apron decoration): left as it is
            far.append('%s %.0f m from %s' % (sm['static'], d, near['stand']))
            continue
        st = stands[near['stand']]
        n = sum(1 for j in st['jetways'] if j['kind'] == 'static')
        tilt, yaw = POSES.get(s['guid'], (0.0, 0.0))
        st['jetways'].append({'id': '%sS%s' % (st['name'], n + 1 if n else ''), 'kind': 'static', 'model': sm['twin'],
                              'raise_m': sm.get('raise_m', 0), 'shorten_m': 0, 'static_model': sm['static'],
                              'static_guid': s['guid'], 'lat': s['lat'], 'lon': s['lon'],
                              'heading': (s['heading'] + sm['hdg_offset']) % 360, 'static_heading': s['heading'],
                              'park_tilt': tilt, 'park_yaw': yaw, 'static_offset': s['offset'],
                              'dist_to_record_m': round(d, 2)})
    for st in stands.values():
        for j in st['jetways']:
            j['lvar_prefix'] = 'MUJW_%s_' % j['id']
            t = 'mujw_' + j['id'].lower()
            j['title'] = t + '_' if len(t) % 2 else t
        st['multi'] = len(st['jetways']) > 1
        st['buildable'] = all(j['model'] for j in st['jetways'])
    key = lambda n: (int(''.join(c for c in n if c.isdigit())), n)
    res = [stands[k] for k in sorted(stands, key=key)]
    json.dump(res, open(out, 'w'), indent=1)
    multi = [s for s in res if s['multi']]
    print('%d stands with jetways, %d with more than one (%d with three); %d single' % (
        len(res), len(multi), sum(len(s['jetways']) == 3 for s in multi), len(res) - len(multi)))
    for s in multi:
        print('  %-5s %s' % (s['name'], ' '.join('%s(%s%s)' % (j['id'], j['model'].replace('EDDM_Jetway_', ''),
                                                               ' +%.2fm' % j['raise_m'] if j.get('raise_m') else '')
                                                for j in s['jetways'])))
    if far:
        print('static jetways not at a jetway stand (left as they are):', '; '.join(far))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
