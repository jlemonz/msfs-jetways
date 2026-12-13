"""List every 0x25 scenery placement in an EDDM BGL: SimObjects (0x19, with title) and library objects (0x0B, GUID).
usage: python eddm_placements.py <bgl> <out.json>"""
import struct, sys, uuid, json, collections
b = open(sys.argv[1], 'rb').read()
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
nsec = struct.unpack_from('<I', b, 0x14)[0]
out = []
for s in range(nsec):
    t, _, nsub, off, _ = struct.unpack_from('<IIIII', b, 0x38 + s * 20)
    if t != 0x25: continue
    for k in range(nsub):
        _, _, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
        p = o
        while p < o + ssz:
            r, rs = struct.unpack_from('<HH', b, p)
            lo, la = struct.unpack_from('<II', b, p + 4)
            hd = struct.unpack_from('<H', b, p + 22)[0] * 360 / 65536
            e = dict(rec=hex(r), offset=p, size=rs, lat=latf(la), lon=lonf(lo), heading=round(hd, 3))
            if r == 0x19:
                L = struct.unpack_from('<I', b, p + 48)[0]
                e['title'] = b[p + 52:p + 52 + L].rstrip(bytes(1)).decode('latin1'); e['title_len'] = L
            elif r == 0x0B:
                e['guid'] = str(uuid.UUID(bytes_le=b[p + 44:p + 60]))
                e['scale'] = struct.unpack_from('<f', b, p + 60)[0]
            out.append(e)
            if rs == 0: break
            p += rs
json.dump(out, open(sys.argv[2], 'w'), indent=0)
c = collections.Counter(e['rec'] for e in out); print(c)
print(collections.Counter(e.get('title') for e in out if e['rec'] == '0x19'))
print(len(set(e.get('guid') for e in out if e['rec'] == '0x0b')), 'distinct library GUIDs')
