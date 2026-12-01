#!/usr/bin/env python3
"""Guest-only safe append and SIGHUP reload; never replace a bind-mounted inode."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request

container = 'ss13-bai01-prometheus'
root = Path(__file__).resolve().parent.parent
inspect = json.loads(subprocess.check_output(['docker', 'inspect', container]))[0]
mounts = [m for m in inspect['Mounts'] if m['Destination'] == '/etc/prometheus/prometheus.yml']
assert len(mounts) == 1 and mounts[0]['Type'] == 'bind'
active = Path(mounts[0]['Source'])
original = active.read_bytes()
assert b'scrape_configs:' in original
assert b"job_name: 'node'" not in original and b'job_name: node\n' not in original, 'Node job already exists; inspect, do not duplicate.'
assert b'host.docker.internal:8080' in original
fragment = b"\n  - job_name: 'node'\n    metrics_path: '/metrics'\n    static_configs:\n      - targets: ['host.docker.internal:9100']\n"
candidate = root / 'prometheus.yml'
candidate.write_bytes(original.rstrip(b'\n') + b'\n' + fragment)
# Validate the complete candidate with the SAME image as the running server.
subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'promtool',
                '-v', str(candidate) + ':/etc/prometheus/prometheus.yml:ro',
                inspect['Config']['Image'], 'check', 'config', '/etc/prometheus/prometheus.yml'], check=True)
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
backup = root / 'backups' / ('prometheus.before-node.' + stamp + '.yml')
backup.parent.mkdir(exist_ok=True)
backup.write_bytes(original)
print('Timestamped backup:', backup, flush=True)
inode = active.stat().st_ino


def write_in_place(contents):
    with active.open('wb') as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())
    assert active.stat().st_ino == inode
    subprocess.run(['docker', 'kill', '--signal', 'HUP', container], check=True)


try:
    write_in_place(candidate.read_bytes())
    for _ in range(20):
        with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/status/config', timeout=5) as response:
            config = json.load(response)['data']['yaml']
        if 'host.docker.internal:9100' in config and 'host.docker.internal:8080' in config:
            break
        time.sleep(1)
    else:
        raise RuntimeError('Active configuration did not update')
    assert json.loads(subprocess.check_output(['docker', 'inspect', container]))[0]['Id'] == inspect['Id']
    print('SIGHUP reload verified; bind inode and container ID preserved.\n' + config)
except Exception:
    write_in_place(original)
    # Verify old backend target after rollback, not just container state.
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/targets', timeout=10) as response:
        targets = json.load(response)['data']['activeTargets']
    assert any(t['labels'].get('job') == 'backend' and t['health'] == 'up' for t in targets)
    print('Previous config restored in place; backend target UP.')
    raise
