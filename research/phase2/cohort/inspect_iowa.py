"""Summarize exposed development observations without scoring."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

raw = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest() != 'b471cb00f6e15301502ab2073513d369067525b2570b7cbc2753ee479e0d21f2':
    raise ValueError('Changed source requires review')
rows = list(csv.DictReader(raw.decode().splitlines()))
assert len(set((r['station'], r['obtime']) for r in rows)) == len(rows)
summary = {}
for station in sorted({r['station'] for r in rows}):
    subset = [r for r in rows if r['station'] == station]
    channels = {}
    for i in range(4):
        key = f'tfs{i}'
        valid = [r for r in subset if r[key] not in ('', 'M', 'NA')]
        channels[key] = dict(observed=len(valid), missing=len(subset)-len(valid),
                             conditions=dict(Counter(r[key+'_text'] for r in valid)))
    summary[station] = dict(rows=len(subset), channels=channels)
print(json.dumps(dict(rows=len(rows), sites=summary), indent=2))
