#!/usr/bin/env bash
sleep 3
clear
echo '# PHYSICAL HOST: openSUSE workstation -> VM external interface (NOT Docker gateway)'
echo '$ curl --noproxy "*" --connect-timeout 5 --max-time 10 http://192.168.122.187:9100/metrics'
curl --noproxy '*' --connect-timeout 5 --max-time 10 -sS -o /dev/null -w 'HTTP %{http_code}\n' http://192.168.122.187:9100/metrics
echo "curl exit=$? (no metrics response)"
echo; echo '$ ssh rikkei-deploy "ss -ltn ...; curl ... /metrics"'
ssh rikkei-deploy 'ss -ltn "( sport = :9100 )"; curl --noproxy "*" -fsS -o /dev/null -w "Private gateway /metrics HTTP %{http_code}\n" http://172.17.0.1:9100/metrics; echo "Backend health:"; curl -fsS http://127.0.0.1:8080/actuator/health; echo'
echo '$ ssh rikkei-staging "sudo ufw status"'
ssh rikkei-staging 'sudo -n ufw status | head -n 12'
echo '# External request times out. No listener on 192.168.122.187; UFW also has no external allow.'
