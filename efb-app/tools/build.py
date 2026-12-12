"""Build the shared Jetways EFB package: dist/jetways-efb (ready for a Community folder, with layout.json).

usage: python -I tools/build.py
The version is VERSION in the app's JetwaysApp.js; it is also written to manifest.json "package_version",
which is what the airport installers compare (see docs/5-release.md).
"""
import json
import os
import re
import shutil
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
src = os.path.join(root, 'src')
PKG = 'jetways-efb'
dst = os.path.join(root, 'dist', PKG)
APP = os.path.join(src, 'html_ui', 'efb_ui', 'efb_apps', 'JetwaysApp', 'JetwaysApp.js')

js = open(APP, encoding='utf-8').read()
m = re.search(r"const VERSION = '(\d+\.\d+\.\d+)'", js)
if not m:
    sys.exit('VERSION not found in JetwaysApp.js')
version = m.group(1)

if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(os.path.join(src, 'html_ui'), os.path.join(dst, 'html_ui'))

items, total = [], 0
for d, _, files in os.walk(dst):
    for f in files:
        p = os.path.join(d, f)
        st = os.stat(p)
        total += st.st_size
        items.append({'path': os.path.relpath(p, dst).replace('\\', '/'), 'size': st.st_size,
                      'date': int(st.st_mtime * 10 ** 7) + 116444736000000000})
items.sort(key=lambda i: i['path'])
json.dump({'content': items}, open(os.path.join(dst, 'layout.json'), 'w'), indent=2)
json.dump({'dependencies': [], 'content_type': 'MISC', 'title': 'Jetways EFB app (for the Jetways airport add-ons)',
           'manufacturer': '', 'creator': 'Jetways', 'package_version': version, 'minimum_game_version': '1.39.12',
           'total_package_size': str(total).zfill(20),
           'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}}},
          open(os.path.join(dst, 'manifest.json'), 'w'), indent=4)
print('built %s %s: %d files, %d bytes' % (dst, version, len(items), total))
