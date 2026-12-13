"""Check that nothing is about to be shared that shouldn't be: scenery files, generated data, personal paths.

usage: python -I tools/check_repo.py        (looks at every file git would commit)
"""
import os
import re
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD_EXT = {'.bgl', '.gltf', '.glb', '.bin', '.ktx2', '.dds', '.orig', '.wasm', '.exe', '.zip', '.o'}
BAD_NAME = {'stands.json', 'statics.json', 'static_poses.json', 'zparking_jetways.json', 'singles.json', 'doubles.json', 'scan.json', 'stands.h'}
PERSONAL = re.compile(r'[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)(?!<)\w|[\w.+-]+@[\w-]+\.(?:com|net|org|nl|de|io)\b')
MAX_KB = 300

r = subprocess.run(['git', '-C', root, 'ls-files', '-co', '--exclude-standard', '-z'], capture_output=True, check=True)
files = [f for f in r.stdout.decode('utf-8').split('\0') if f and os.path.isfile(os.path.join(root, f))]
bad = []
for f in files:
    p = os.path.join(root, f)
    if os.path.splitext(f)[1].lower() in BAD_EXT or os.path.basename(f) in BAD_NAME:
        bad.append((f, 'scenery file, generated data or build output'))
        continue
    if os.path.getsize(p) > MAX_KB * 1024:
        bad.append((f, 'larger than %d KB' % MAX_KB))
    text = open(p, 'rb').read().decode('utf-8', 'replace')
    for n, line in enumerate(text.splitlines(), 1):
        m = PERSONAL.search(line)
        if m:
            bad.append(('%s:%d' % (f, n), 'personal path or e-mail address: ' + m.group()))
for f, why in bad:
    print('STOP', f, '-', why)
print('%d files checked, %d problem(s)' % (len(files), len(bad)))
sys.exit(1 if bad else 0)
