"""List the jetways the zparking EDDM parking mod adds itself (not on one of sim-wings' jetway spots): gate, model,
position, heading. Only these facts are kept (tools/zparking_jetways.json), none of its files. The add-on builds its
own copies of them from sim-wings' models (as for sim-wings' jetways) when the parking mod is installed.

usage: python make_zparking.py <zparking EDDM.bgl (its original)> <stands.json> <out zparking_jetways.json>
"""
import json, math, struct, sys

def main(bgl, stands_path, out):
    b = open(bgl, 'rb').read()
    U32 = lambda o: struct.unpack_from('<I', b, o)[0]
    U16 = lambda o: struct.unpack_from('<H', b, o)[0]
    ours = [j for s in json.load(open(stands_path)) for j in s['jetways']]
    res = []
    for i in range(len(b) - 30):
        if b[i] != 0xDE or b[i + 1] != 0:
            continue
        sz, osz, oid = U32(i + 2), U32(i + 14), U16(i + 18)
        if not (60 < sz < 300 and 40 < osz < sz) or oid not in (0x19, 0x1D):
            continue
        o = i + 18
        fix, gap = (48, 0) if oid == 0x19 else (76, 2)
        L = U32(o + fix)
        title = b[o + fix + 4 + gap:o + fix + 4 + gap + L].rstrip(b'\0').decode('latin1')
        lon = U32(o + 4) * 360 / (3 * 0x10000000) - 180
        lat = 90 - U32(o + 8) * 180 / (2 * 0x10000000)
        if min(math.hypot((lat - j['lat']) * 111320, (lon - j['lon']) * 111320 * math.cos(math.radians(lat))) for j in ours) < 2:
            continue   # on one of sim-wings' jetway spots: ours already
        pk, gate = U16(i + 6), U16(i + 8)
        name = (chr(ord('A') + gate - 12) if 12 <= gate < 38 else '') + str(pk)
        res.append({'gate': name, 'model': title, 'lat': lat, 'lon': lon, 'heading': U16(o + 22) * 360 / 65536})
    json.dump(res, open(out, 'w'), indent=1)
    print('%d jetways of its own: %s' % (len(res), ', '.join('%s (%s)' % (r['gate'], r['model'][-6:]) for r in res)))

if __name__ == '__main__':
    main(*sys.argv[1:4])
