"""Edit the sim's jetway records (0xDE) for chosen stands in an EHAM airport file (FlyTampa's, or another add-on's copy of it).

usage: python ft_remove_jetways.py <original bgl> <output bgl> <stands, e.g. F6 or F6,E18 or ALL> [--retarget]

Default: the stands' jetway records are cut out (no sim jetway there any more).
--retarget: the records stay, but point to our own jetway "A" SimObject (title ft_eham_jw2_<stand>a_)
instead of FlyTampa's model.
The sim and GSX then see a normal jetway; our module animates it.

The airport record size, the airport subsection size and the offsets of all later subsections are
fixed up. Nothing else changes. Keep the original: put it back to undo.
"""
import struct
import sys

G = lambda g: chr(ord('A') + g - 0x0C) if g >= 0x0C else str(g)

src, dst, want = sys.argv[1], sys.argv[2], sys.argv[3].upper()
retarget = '--retarget' in sys.argv[4:]
b = bytearray(open(src, 'rb').read())
nsec = struct.unpack_from('<I', b, 0x14)[0]
subs = []                                   # (table pos, type, data offset, size)
for s in range(nsec):
    t, flags, nsub, off, sz = struct.unpack_from('<IIIII', b, 0x38 + s * 20)
    for k in range(nsub):
        q, nrec, o, ssz = struct.unpack_from('<IIII', b, off + k * 16)
        subs.append((off + k * 16, t, o, ssz))

ap = [x for x in subs if x[1] == 0x3]
assert len(ap) == 1, 'expected one airport subsection'
A = ap[0][2]
rid, rsz = struct.unpack_from('<HI', b, A)
assert rid in (0x56, 0x113), 'not an airport record (0x%x)' % rid
end = A + rsz


def walk(h):
    p, out = A + h, []
    while p < end:
        i, s = struct.unpack_from('<HI', b, p)
        if s < 6 or p + s > end:
            return None
        out.append((i, p, s))
        p += s
    return out if p == end and any(r[0] == 0xDE for r in out) else None


# airport header length differs per record version: take the one whose subrecord walk ends exactly
recs = next(r for r in (walk(h) for h in range(0x20, 0x100, 2)) if r)


def retargeted(p, s, name):
    """The jetway record at p with its SimObject title replaced by our jetway A's title."""
    rec = bytes(b[p:p + s])
    osz = struct.unpack_from('<I', rec, 14)[0]
    obj = rec[18:18 + osz]
    oid = struct.unpack_from('<H', obj, 0)[0]
    # embedded SimObject: fixed part, title length (uint32), [0x1D: 2 more bytes], the title, then
    # 2 (0x19) / 3 (0x1D) zero bytes; the record is padded to a multiple of 4 (checked on FlyTampa's,
    # records from several airports)
    fixed, gap, after = {0x19: (48, 0, 2), 0x1D: (76, 2, 3)}[oid]
    toff = fixed + 4 + gap
    old_len = struct.unpack_from('<I', obj, fixed)[0]
    assert obj[toff:toff + old_len].isascii() and osz == toff + old_len + after, 'unexpected object layout'
    title = ('ft_eham_jw2_%sa' % name.lower())
    if len(title) % 2:
        title += '_'                        # SimObject titles are built with an even length
    new_obj = bytearray(obj[:fixed]) + struct.pack('<I', len(title)) + obj[fixed + 4:toff] + title.encode() + b'\0' * after
    struct.pack_into('<H', new_obj, 2, len(new_obj))        # object's own size field
    new = bytearray(rec[:18]) + new_obj
    new += b'\0' * (-len(new) % 4)
    struct.pack_into('<I', new, 2, len(new))                # record size
    struct.pack_into('<I', new, 14, len(new_obj))           # embedded object size
    return bytes(new), title


edits = []                                  # (pos, old size, new bytes)
for i, p, s in recs:
    if i != 0xDE:
        continue
    pk, gate = struct.unpack_from('<HH', b, p + 6)
    name = '%s%d' % (G(gate), pk)
    if want == 'ALL' or name in want.split(','):
        if retarget:
            nb, title = retargeted(p, s, name)
            edits.append((p, s, nb, '%s->%s' % (name, title)))
        else:
            edits.append((p, s, b'', name))
print('jetway records: %d, %s %d: %s' % (sum(1 for r in recs if r[0] == 0xDE), 'retargeting' if retarget else 'removing',
                                         len(edits), ' '.join(e[3] for e in edits)))
if not edits:
    sys.exit('nothing to change')

delta_total = 0
for p, s, nb, _ in sorted(edits, reverse=True):
    b[p:p + s] = nb
    delta_total += len(nb) - s
first = min(e[0] for e in edits)
struct.pack_into('<I', b, A + 2, rsz + delta_total)
for pos, t, o, ssz in subs:
    if t == 0x3:
        struct.pack_into('<I', b, pos + 12, ssz + delta_total)
    elif o > first:
        struct.pack_into('<I', b, pos + 8, o + delta_total)
open(dst, 'wb').write(b)
print('wrote %s (%d bytes, %+d)' % (dst, len(b), delta_total))
