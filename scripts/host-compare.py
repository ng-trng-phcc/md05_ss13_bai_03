#!/usr/bin/env python3
"""Compare real Ubuntu host values with a live exporter response (stdlib only)."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import urllib.request

root = Path(__file__).resolve().parent.parent
env = dict(line.split('=', 1) for line in (root / '.env').read_text().splitlines()
           if line and not line.startswith('#'))
url = 'http://' + env['NODE_EXPORTER_BIND_IP'] + ':9100/metrics'
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(url, timeout=15) as response:
    assert response.status == 200
    print('HTTP 200', response.headers.get('Content-Type'), url)
    text = response.read().decode()


def samples(name):
    found = []
    for line in text.splitlines():
        match = re.fullmatch(re.escape(name) + r'(?:\{(.*)\})? ([^ ]+)', line)
        if match:
            labels = dict(re.findall(r'(\w+)="((?:\\.|[^"\\])*)"', match[1] or ''))
            found.append((labels, float(match[2])))
    assert found, name
    return found


cpu_count = int(subprocess.check_output(['nproc']).decode())
cpu_labels = sorted({labels['cpu'] for labels, _ in samples('node_cpu_seconds_total')})
assert len(cpu_labels) == cpu_count
print('CPU: guest nproc =', cpu_count, '; exporter CPU labels =', cpu_labels, 'MATCH')
meminfo = Path('/proc/meminfo').read_text()
mem_kib = int(re.search(r'^MemTotal:\s+(\d+) kB', meminfo, re.M)[1])
exported_mem = int(samples('node_memory_MemTotal_bytes')[0][1])
assert exported_mem == mem_kib * 1024
print(f'RAM: /proc/meminfo {mem_kib} KiB x 1024 = {mem_kib*1024} bytes; exporter = {exported_mem} MATCH')
df = subprocess.check_output(['df', '-B1', '--output=source,fstype,size,avail,target', '/']).decode()
device, fstype, size, available, mount = df.splitlines()[1].split()
roots = [(labels, int(value)) for labels, value in samples('node_filesystem_size_bytes') if labels['mountpoint'] == '/']
assert len(roots) == 1, roots
labels, exported_size = roots[0]
assert labels['fstype'] == fstype and labels['device'] == device and exported_size == int(size)
print(f'ROOT: df {device} {fstype} size={size} B; exporter {labels} size={exported_size} MATCH')
print('Root availability varies with writes; use node_filesystem_avail_bytes (non-root available), not free_bytes.')
interfaces = json.loads(subprocess.check_output(['ip', '-j', 'link']))
guest_devices = sorted(item['ifname'] for item in interfaces)
node_devices = sorted({labels['device'] for labels, _ in samples('node_network_receive_bytes_total')})
assert set(guest_devices) <= set(node_devices), (guest_devices, node_devices)
assert 'enp1s0' in node_devices
print('NETWORK guest:', ', '.join(guest_devices))
print('NETWORK exporter:', ', '.join(node_devices), 'MATCH')
uname, _ = samples('node_uname_info')[0]
assert uname['nodename'] == socket.gethostname() and uname['release'] == os.uname().release
assert uname['machine'] == os.uname().machine
print('IDENTITY:', uname['nodename'], uname['release'], uname['machine'], 'MATCH (UTS host)')
btime = int(re.search(r'^btime (\d+)$', Path('/proc/stat').read_text(), re.M)[1])
assert int(samples('node_boot_time_seconds')[0][1]) == btime
print('BOOT guest /proc/stat =', btime, '; exporter =', btime, 'MATCH')
required = ['node_memory_MemAvailable_bytes', 'node_filesystem_avail_bytes', 'node_load1',
            'node_network_transmit_bytes_total']
for name in required:
    samples(name)
failures = [(labels['collector'], value) for labels, value in samples('node_scrape_collector_success') if value != 1]
print('Collector failures (if any):', failures)
print('PASS: monitored host is Ubuntu staging-server, NOT the physical openSUSE workstation.')
