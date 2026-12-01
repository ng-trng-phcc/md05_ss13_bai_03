#!/usr/bin/env python3
"""Run the assignment's exact PromQL queries against the existing server."""
import json
import urllib.parse
import urllib.request

QUERIES = {
    'CPU utilization (%)': '100 * (1 - avg by (instance) (rate(node_cpu_seconds_total{job="node",mode="idle"}[5m])))',
    'RAM utilization (%)': '100 * (1 - node_memory_MemAvailable_bytes{job="node"} / node_memory_MemTotal_bytes{job="node"})',
    'Root filesystem utilization (%)': '100 * (1 - node_filesystem_avail_bytes{job="node",mountpoint="/"} / node_filesystem_size_bytes{job="node",mountpoint="/"})',
    'System load (1m)': 'node_load1{job="node"}',
    'Network RX (bytes/second)': 'rate(node_network_receive_bytes_total{job="node",device!="lo"}[5m])',
    'Network TX (bytes/second)': 'rate(node_network_transmit_bytes_total{job="node",device!="lo"}[5m])',
}


def query(expression):
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/query?' + urllib.parse.urlencode({'query': expression}), timeout=15) as response:
        data = json.load(response)
    assert data['status'] == 'success' and data['data']['result'], data
    return data['data']['result']


if __name__ == '__main__':
    for title, expression in QUERIES.items():
        print('\n' + title + '\n' + expression)
        print(json.dumps(query(expression), ensure_ascii=False))
    print('\nActual sample count in the 5-minute idle-CPU rate window:')
    print(json.dumps(query('count_over_time(node_cpu_seconds_total{job="node",mode="idle"}[5m])')))
