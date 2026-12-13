import struct, sys, glob, os, collections, json
G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else str(g)
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
out = {}
for f in sys.argv[1:]:
    b = open(f, 'rb').read()
    if len(b) < 0x40: continue
    nsec = struct.unpack_from('<I', b, 0x14)[0]
    types = collections.Counter()
    subs = []
    for s in range(nsec):
        t, flags, nsub, off, sz = struct.unpack_from('<IIIII', b, 0x38 + s * 20)
        types[hex(t)] += nsub
        for k in range(nsub):
            q, nrec, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
            subs.append((t, o, ssz, nrec))
    print('==', os.path.basename(f), len(b), dict(types), 'EDDF_Jetways occurrences:', b.count(b'EDDF_Jetways'))
    for t, o, ssz, nrec in subs:
        if t != 0x3: continue
        rid, rsz = struct.unpack_from('<HI', b, o)
        print(' airport rec 0x%x size %d nrec %d' % (rid, rsz, nrec))
        A, end = o, o + rsz
        def walk(h):
            p, r = A + h, []
            while p < end:
                i, s = struct.unpack_from('<HI', b, p)
                if s < 6 or p + s > end: return None
                r.append((i, p, s)); p += s
            return r if p == end else None
        recs = next(r for r in (walk(h) for h in range(0x20, 0x100, 2)) if r)
        print('  subrecords:', dict(collections.Counter(hex(i) for i, p, s in recs)))
        jw = []
        for i, p, s in recs:
            if i != 0xDE: continue
            pk, gate, suf, osz = struct.unpack_from('<HHII', b, p + 6)
            q = p + 18
            oid = struct.unpack_from('<H', b, q)[0]
            lo, la = struct.unpack_from('<II', b, q + 4)
            hd = struct.unpack_from('<H', b, q + 22)[0] * 360 / 65536
            fixed = {0x19: 48, 0x1D: 76}.get(oid)
            title = '?'
            if fixed:
                L = struct.unpack_from('<I', b, q + fixed)[0]
                toff = fixed + 4 + (2 if oid == 0x1D else 0)
                title = b[q + toff:q + toff + L].rstrip(b'\0').decode('latin1')
            jw.append(dict(stand='%s%d' % (G(gate), pk), gate=gate, num=pk, suffix=suf, oid=hex(oid), lat=latf(la), lon=lonf(lo), hdg=round(hd, 2), title=title, size=s))
        out[f] = jw
        print('  jetway records:', len(jw))
json.dump(out, open(os.environ['OUTJ'], 'w'), indent=1)
