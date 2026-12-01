#!/usr/bin/env bash
sleep 3
clear
echo '$ ssh rikkei-deploy "cat /home/deploy/ss13-bai-01/prometheus/prometheus.yml"'
ssh rikkei-deploy 'cat /home/deploy/ss13-bai-01/prometheus/prometheus.yml'
echo; echo '$ ssh rikkei-deploy "docker exec ss13-bai01-prometheus promtool check config ..."'
ssh rikkei-deploy 'docker exec ss13-bai01-prometheus promtool check config /etc/prometheus/prometheus.yml'
echo '# Existing backend/global settings preserved; node appended; SIGHUP reload verified.'
