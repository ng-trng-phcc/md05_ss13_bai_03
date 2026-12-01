#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
BEFORE_ID="$(docker inspect -f '{{.Id}}' ss13-node-exporter)"
BEFORE_STARTED="$(docker inspect -f '{{.State.StartedAt}}' ss13-node-exporter)"
echo "Exporter ID before=$BEFORE_ID; StartedAt before=$BEFORE_STARTED"
docker compose restart node-exporter
for _ in {1..20}; do
    if curl --noproxy '*' -fsS http://172.17.0.1:9100/metrics > /dev/null; then break; fi
    sleep 1
done
curl --noproxy '*' -fsS -o /dev/null -w 'Exporter HTTP after restart: %{http_code}\n' http://172.17.0.1:9100/metrics
[[ "$BEFORE_ID" == "$(docker inspect -f '{{.Id}}' ss13-node-exporter)" ]]
# Wait for the first REAL scrape timestamp later than this restart.
python3 - <<'PY'
import datetime
import json
import subprocess
import time
import urllib.request
started = subprocess.check_output(['docker', 'inspect', '-f', '{{.State.StartedAt}}', 'ss13-node-exporter']).decode().strip()
for _ in range(40):
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/targets') as response:
        targets = json.load(response)['data']['activeTargets']
    node = next(t for t in targets if t['labels']['job'] == 'node')
    if node['health'] == 'up' and node['lastError'] == '' and node['lastScrape'] > started:
        print('Successful scrape AFTER restart:', node['lastScrape'], '> StartedAt', started)
        break
    time.sleep(1)
else:
    raise RuntimeError('No successful post-restart scrape within 40 seconds')
PY
"$ROOT/scripts/verify.sh"
docker inspect ss13-node-exporter --format 'RestartPolicy={{.HostConfig.RestartPolicy.Name}} Status={{.State.Status}} StartedAt={{.State.StartedAt}}'
