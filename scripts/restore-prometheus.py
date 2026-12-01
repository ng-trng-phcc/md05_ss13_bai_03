#!/usr/bin/env python3
"""Explicit recovery only; keeps the single-file bind inode and named volume."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

root = Path(__file__).resolve().parent.parent
backup = Path(sys.argv[1]).resolve()
assert backup.parent == (root / 'backups').resolve(), 'Choose an assignment backup, not an arbitrary host file.'
container = 'ss13-bai01-prometheus'
info = json.loads(subprocess.check_output(['docker', 'inspect', container]))[0]
active = Path(next(m['Source'] for m in info['Mounts'] if m['Destination'] == '/etc/prometheus/prometheus.yml'))
subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'promtool',
                '-v', str(backup) + ':/etc/prometheus/prometheus.yml:ro', info['Config']['Image'],
                'check', 'config', '/etc/prometheus/prometheus.yml'], check=True)
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
saved = root / 'backups' / ('prometheus.before-recovery.' + stamp + '.yml')
saved.write_bytes(active.read_bytes())
inode = active.stat().st_ino
with active.open('wb') as stream:
    stream.write(backup.read_bytes())
    stream.flush()
    os.fsync(stream.fileno())
assert active.stat().st_ino == inode
subprocess.run(['docker', 'kill', '--signal', 'HUP', container], check=True)
for _ in range(30):
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/status/config') as response:
        effective = json.load(response)['data']['yaml']
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/targets') as response:
        targets = json.load(response)['data']['activeTargets']
    wants_node = b'host.docker.internal:9100' in backup.read_bytes()
    if ('host.docker.internal:9100' in effective) == wants_node and any(t['labels'].get('job') == 'backend' and t['health'] == 'up' for t in targets):
        print('Recovery verified, backend UP; previous state saved at', saved)
        break
    time.sleep(1)
else:
    raise RuntimeError('Inspect effective config/targets; recovery not confirmed.')
