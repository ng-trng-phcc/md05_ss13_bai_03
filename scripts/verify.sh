#!/usr/bin/env bash
# Execute inside Ubuntu. Nonzero on failed runtime/host/scrape verification.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python3 "$ROOT/scripts/host-compare.py"
python3 - <<'PY'
import json
import urllib.parse
import urllib.request
base = 'http://127.0.0.1:9090'
with urllib.request.urlopen(base + '/api/v1/targets') as response:
    targets = json.load(response)['data']['activeTargets']
for job in ('backend', 'node'):
    found = [t for t in targets if t['labels'].get('job') == job]
    assert len(found) == 1 and found[0]['health'] == 'up' and found[0]['lastError'] == '', found
    print(job, found[0]['health'], found[0]['scrapeUrl'], 'lastError=', repr(found[0]['lastError']))
    expression = 'up{job="' + job + '"}'
    with urllib.request.urlopen(base + '/api/v1/query?' + urllib.parse.urlencode({'query': expression})) as response:
        series = json.load(response)['data']['result']
    assert len(series) == 1 and float(series[0]['value'][1]) == 1, series
    print(expression, '= 1')
with urllib.request.urlopen(base + '/api/v1/query?' + urllib.parse.urlencode({'query': 'scrape_samples_scraped{job="node"}'})) as response:
    series = json.load(response)['data']['result']
assert len(series) == 1 and float(series[0]['value'][1]) > 0, series
print('scrape_samples_scraped{job="node"} =', series[0]['value'][1])
PY
