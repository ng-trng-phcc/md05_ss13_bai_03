#!/usr/bin/env bash
sleep 3
clear
echo '$ ssh rikkei-deploy "cd /home/deploy/ss13-bai-03; docker compose ps"'
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03; docker compose ps'
echo '$ ssh rikkei-deploy "docker exec ss13-node-exporter /bin/node_exporter --version"'
ssh rikkei-deploy 'docker exec ss13-node-exporter /bin/node_exporter --version; docker exec ss13-node-exporter id'
echo '$ ssh rikkei-deploy "ss -ltnp ...; docker inspect ..."'
ssh rikkei-deploy 'ss -ltnp "( sport = :9100 )"; docker inspect ss13-node-exporter --format "User={{.Config.User}} Network={{.HostConfig.NetworkMode}} PID={{.HostConfig.PidMode}} UTS={{.HostConfig.UTSMode}} Privileged={{.HostConfig.Privileged}} Restart={{.HostConfig.RestartPolicy.Name}}"'
echo '$ ssh rikkei-deploy "curl ... /metrics"'
ssh rikkei-deploy 'curl --noproxy "*" -fsS -o /dev/null -w "Internal /metrics HTTP %{http_code}\n" http://172.17.0.1:9100/metrics'
