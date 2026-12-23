import json, sys
for f in sys.argv[1:]:
    g = json.load(open(f))
    nodes = g['nodes']
    par = {}
    for i, n in enumerate(nodes):
        for c in n.get('children', []): par[c] = i
    def path(i):
        p = []
        while i in par: i = par[i]; p.append(nodes[i].get('name',''))
        return len(p)
    print('==', f.split('/')[-1], 'nodes', len(nodes), 'skins', len(g.get('skins', [])), 'anims', [a.get('name') for a in g.get('animations', [])], 'ext', g.get('extensionsUsed'))
    for i, n in enumerate(nodes):
        if 'mesh' in n and not n.get('children'): continue
        t = n.get('translation'); r = n.get('rotation')
        print('  ' + '  ' * path(i) + '%s t=%s r=%s%s' % (n.get('name'), [round(x, 3) for x in t] if t else '', [round(x, 3) for x in r] if r else '', ' mesh' if 'mesh' in n else ''))
