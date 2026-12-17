#!/usr/bin/env python3
"""Compare two HCAL pedestal dumps per channel and capId: comparePeds.py <ref prefix> <new prefix>"""
import glob, sys
import numpy as np

def read(prefix, what):
    files = glob.glob('%s%s_Run*.txt' % (prefix, what))
    assert len(files) == 1, (prefix, what, files)
    unit, out = None, {}
    for line in open(files[0]):
        f = line.split()
        if line.startswith('#'):
            if line.startswith('#U'):
                unit = f[1]
            continue
        if len(f) < 8:
            continue
        key = (f[3], int(f[0]), int(f[1]), int(f[2]))
        vals = [float(x) for x in f[4:-1]]
        out[key] = np.sqrt(np.array(vals).reshape(4, 4).diagonal()) if 'Widths' in what else np.array(vals[:4])
    return unit, out

ref, new = sys.argv[1:3]
for what in ('Pedestals', 'PedestalWidths'):
    if not all(glob.glob('%s%s_Run*.txt' % (p, what)) for p in (ref, new)):
        print('\n== %s: not available in both, skipped' % what)
        continue
    ur, r = read(ref, what)
    un, n = read(new, what)
    print('\n== %s: %s [%s] vs %s [%s]; channels %d vs %d, common %d' % (what, new, un, ref, ur, len(n), len(r), len(set(r) & set(n))))
    print('%-6s %8s %9s %9s %10s %10s %10s %10s %8s' % ('subdet', 'channels', '<ref>', '<new>', '<new-ref>', 'rms', 'max|d|', 'identical', '|d|>0.1'))
    for sub in sorted(set(k[0] for k in list(r) + list(n))):
        com = sorted(k for k in r if k in n and k[0] == sub)
        nr, nn = sum(k[0] == sub for k in r), sum(k[0] == sub for k in n)
        if not com:
            print('%-6s only in one payload: ref %d new %d' % (sub, nr, nn))
            continue
        a, b = np.array([r[k] for k in com]), np.array([n[k] for k in com])
        d = b - a
        print('%-6s %8d %9.4f %9.4f %10.5f %10.5f %10.4f %9.2f%% %8d' % (sub, len(com), a.mean(), b.mean(), d.mean(), d.std(), abs(d).max(), 100. * (abs(d) < 1e-3).mean(), (abs(d) > 0.1).sum()))
        if (abs(d) > 0.1).any():
            print('       |d|>0.1 by capId:', (abs(d) > 0.1).sum(axis=0))
            for i in np.argsort(-abs(d).max(axis=1))[:4]:
                print('       ', com[i], 'ref', a[i].round(3), 'new', b[i].round(3))
