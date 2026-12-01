#!/usr/bin/env bash
# Run on the GUEST as root; no change to SS10_UFW_DOCKER or global policies.
set -euo pipefail
[[ "$EUID" -eq 0 ]] || { echo "Run with sudo on the Ubuntu guest" >&2; exit 1; }
ACTION="${1:-apply}"
[[ "$ACTION" == apply || "$ACTION" == remove ]] || exit 2
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
set -a
source "$ROOT/.env"
set +a
NETWORK=ss13-bai-01_default
ID="$(docker network inspect "$NETWORK" --format '{{.Id}}')"
SUBNET="$(docker network inspect "$NETWORK" --format '{{(index .IPAM.Config 0).Subnet}}')"
BRIDGE="$(docker network inspect "$NETWORK" --format '{{index .Options "com.docker.network.bridge.name"}}')"
if [[ -z "$BRIDGE" || "$BRIDGE" == '<no value>' ]]; then BRIDGE="br-${ID:0:12}"; fi
ip link show "$BRIDGE" >/dev/null
ip -4 addr show docker0 | grep -Fq "inet $NODE_EXPORTER_BIND_IP/"
HOSTS="$(docker exec ss13-bai01-prometheus cat /etc/hosts)"
grep -Eq "^${NODE_EXPORTER_BIND_IP//./\.}[[:space:]]+host\.docker\.internal$" <<< "$HOSTS"
echo "Action=$ACTION; source=$SUBNET; interface=$BRIDGE; destination=$NODE_EXPORTER_BIND_IP:9100/tcp"
if [[ "$ACTION" == apply ]]; then
    ufw allow in on "$BRIDGE" from "$SUBNET" to "$NODE_EXPORTER_BIND_IP" port 9100 proto tcp comment 'ss13-bai03-node-scrape'
else
    ufw --force delete allow in on "$BRIDGE" from "$SUBNET" to "$NODE_EXPORTER_BIND_IP" port 9100 proto tcp
fi
ufw status numbered
