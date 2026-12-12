import mmap, re, sys, uuid, struct, json, collections
pl = open(sys.argv[1], 'rb').read()
lonf = lambda v: v * 360 / (3 * 0x10000000) - 180
latf = lambda v: 90 - v * 180 / (2 * 0x10000000)
res = []
for f in sys.argv[2:]:
    with open(f, 'rb') as fh:
        m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        for x in re.finditer(rb'<ModelInfo[^>]*guid="\{([0-9A-Fa-f-]{36})\}"[^>]*>.{0,1500}?</ModelInfo>', m, re.S):
            body = x.group().decode('latin1')
            files = re.findall(r'ModelFile="([^"]+)"', body)
            if not any(re.search('(?i)jet|bridge|pbb', s) for s in files): continue
            g = uuid.UUID(x.group(1).decode())
            pat = g.bytes_le
            pos = []
            i = pl.find(pat)
            while i >= 0:
                r = i - 44
                lo, la = struct.unpack_from('<II', pl, r + 4)
                hd = struct.unpack_from('<H', pl, r + 22)[0] * 360 / 65536
                pos.append((round(latf(la), 7), round(lonf(lo), 7), round(hd, 1)))
                i = pl.find(pat, i + 1)
            res.append(dict(lib=f.split('/')[-1], guid=str(g), files=files[0], anim='Animation' in body, n=len(pos), pos=pos))
            print('%-24s %s %-45s placed %d' % (f.split('/')[-1][:24], g, files[0], len(pos)))
json.dump(res, open(sys.argv[1].rsplit('/',1)[0] if False else 'libjw.json', 'w'), indent=1)
