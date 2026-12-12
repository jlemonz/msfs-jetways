"""List FlyTampa EHAM static jetways and pair each with the nearest moving jetway (its stand).

usage: python find_doubles.py <flytampa ft_eham_airport.bgl> <airport bgl with jetway records (e.g. ntnv Project_EHAM.bgl)> [out.json]
"""
import json
import math
import struct
import sys
import uuid

STATIC = {
    '50872834-8a66-4c08-ac47-e8dc19af9b81': 'turn_leaders', '5d8f6b59-5c9e-4b6f-8e0d-3681f5acfc52': 'off_innov',
    'b10aac65-b68d-442d-abda-d0f3e8c2668b': 'off_granny', '8a228270-5165-43ed-91d8-5021680b2cbc': 'turn_voyag',
    '69d4b688-364a-4898-befd-4e9f02357f78': 'turn_masterminds', 'f52a4797-410d-4835-b889-e7241e32a5a0': 'turn_friends',
    '84d8bab9-1bc4-4a18-b4f3-f5a5337e9357': 'turn_granny', 'b91affc0-6882-4c38-bb66-8fa42e947e3e': 'turn_flovers',
}
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else str(g)


def dist(a, b):
    return math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - b[0]) * 111320)


ft = open(sys.argv[1], 'rb').read()
statics = []
for g, name in STATIC.items():
    pat = uuid.UUID(g).bytes_le
    i = ft.find(pat)
    while i >= 0:
        r = i - 44
        lo, la = struct.unpack_from('<II', ft, r + 4)
        hd = struct.unpack_from('<H', ft, r + 22)[0] * 360 / 65536
        statics.append({'model': name, 'lat': latf(la), 'lon': lonf(lo), 'heading': round(hd, 2)})
        i = ft.find(pat, i + 1)

ap = open(sys.argv[2], 'rb').read()
jetways = []
for rid_pos in range(len(ap) - 30):
    if ap[rid_pos:rid_pos + 2] != b'\xde\x00':
        continue
    sz, pk, gate, suf, osz = struct.unpack_from('<IHHII', ap, rid_pos + 2)
    if not (60 < sz < 200) or not (40 < osz < sz):
        continue
    q = rid_pos + 18
    if struct.unpack_from('<H', ap, q)[0] not in (0x19, 0x1D):
        continue
    lo, la = struct.unpack_from('<II', ap, q + 4)
    hd = struct.unpack_from('<H', ap, q + 22)[0] * 360 / 65536
    t = ap[q:q + osz].split(b'ft_eham')[1].split(b'\0')[0].decode() if b'ft_eham' in ap[q:q + osz] else '?'
    jetways.append({'stand': '%s%d' % (G(gate), pk), 'lat': latf(la), 'lon': lonf(lo), 'heading': round(hd, 2), 'title': 'ft_eham' + t})

pairs = []
for s in statics:
    near = min(jetways, key=lambda j: dist((s['lat'], s['lon']), (j['lat'], j['lon'])))
    d = dist((s['lat'], s['lon']), (near['lat'], near['lon']))
    pairs.append(dict(s, stand=near['stand'], native=near, dist_m=round(d, 1)))
pairs.sort(key=lambda p: (p['stand'][0], int(''.join(c for c in p['stand'][1:] if c.isdigit()) or 0)))
print('%d static jetways, %d moving jetways' % (len(statics), len(jetways)))
for p in pairs:
    print('%-5s %-18s static at %.7f %.7f hdg %6.1f | moving %-26s %.1f m away' % (
        p['stand'], p['model'], p['lat'], p['lon'], p['heading'], p['native']['title'], p['dist_m']))
if len(sys.argv) > 3:
    json.dump(pairs, open(sys.argv[3], 'w'), indent=1)
