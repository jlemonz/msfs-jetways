"""Compare the jetway .bin files the installer built with the ones tools/build_jetways.py built.

usage: python compare_bins.py <python build SimObjects\\Misc> <installer's package SimObjects\\Misc>
"""
import glob
import os
import struct
import sys

a_root, b_root = sys.argv[1], sys.argv[2]
worst, nfiles, nfloats, total = (0.0, None), 0, 0, 0
for f in glob.glob(os.path.join(a_root, '*', 'model', '*.bin')):
    rel = os.path.relpath(f, a_root)
    if not os.path.exists(os.path.join(b_root, rel)):
        continue   # e.g. single-stand jetways when the installer ran without that option
    a, b = open(f, 'rb').read(), open(os.path.join(b_root, rel), 'rb').read()
    total += 1
    if a == b:
        continue
    nfiles += 1
    assert len(a) == len(b), rel
    for i in range(0, len(a) - 3, 4):
        if a[i:i + 4] != b[i:i + 4]:
            nfloats += 1
            x, y = struct.unpack_from('<f', a, i)[0], struct.unpack_from('<f', b, i)[0]
            if abs(x - y) > worst[0]:
                worst = (abs(x - y), (rel, i, x, y))
print('bin files: %d, differing: %d, differing floats: %d, largest difference %.3g %s' % (total, nfiles, nfloats, worst[0], worst[1]))
