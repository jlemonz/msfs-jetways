"""Look for jetways FlyTampa made as static models (KLAS) or baked into buildings (KBOS): models in the YSSY model
libraries whose name or node names mention jet / bridge / tunnel / rotunda / gate, and where they are placed.

usage: python find_statics.py <flytampa-airport-yssy-sydney-kingsford-smith folder> <scan.json>
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modellib import models, gltf_json   # noqa: E402

pkg, scan = sys.argv[1], json.load(open(sys.argv[2]))
WORD = re.compile(r'jet|bridge|tunnel|rotund|gate|pbb|airbridge|finger', re.I)
hits = {}
for lib in (('global', 'scenery', 'ft_yssy_modelLib.BGL'), ('libraries', 'flytampa_libraries_modelLib.BGL')):
    for name, guid, xml, glbs in models(os.path.join(pkg, 'scenery', *lib)):
        try:
            g, _ = gltf_json(glbs[0])
        except Exception as e:
            print('  ? %s: %s' % (name, e)); continue
        nodes = [n.get('name', '') for n in g.get('nodes', [])]
        hit = [n for n in nodes if WORD.search(n)]
        if WORD.search(name) or hit:
            hits[guid.lower()] = name
            print('%-40s %s nodes=%d anims=%d  %s' % (name, guid, len(nodes), len(g.get('animations', [])), hit[:8]))

recs = scan['records']
print('\nplacements of those models (nearest jetway record):')
for p in scan['placed']:
    gd = (p.get('guid') or '').lower()
    if gd in hits:
        best = min(recs, key=lambda r: (r['lat'] - p['lat']) ** 2 + ((r['lon'] - p['lon']) * math.cos(math.radians(p['lat']))) ** 2)
        d = math.hypot((best['lat'] - p['lat']) * 111320, (best['lon'] - p['lon']) * 111320 * math.cos(math.radians(p['lat'])))
        print('  %-32s %.6f,%.6f hdg %6.1f  -> %s at %.1f m' % (hits[gd], p['lat'], p['lon'], p['heading'], best['stand'], d))
