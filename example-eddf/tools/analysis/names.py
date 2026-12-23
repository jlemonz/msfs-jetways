import mmap, re, sys, collections
for f in sys.argv[1:]:
    with open(f, 'rb') as fh:
        m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        c = collections.Counter()
        for x in re.finditer(rb'[\x20-\x7e]{0,60}(?i:jetway|bridge|pbb|gangway|finger)[\x20-\x7e]{0,60}', m):
            s = x.group().decode()
            for t in re.findall(r'"name"\s*:\s*"([^"]*)"', s) or [s[:100]]:
                if re.search('(?i)jetway|bridge|pbb|gangway|finger', t): c[t] += 1
        print('==', f.split('/')[-1], sum(c.values()))
        for k, v in c.most_common(60): print('  %4d %s' % (v, k))
