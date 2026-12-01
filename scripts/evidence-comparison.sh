#!/usr/bin/env bash
sleep 3
clear
echo '$ ssh rikkei-deploy "hostname; nproc; grep MemTotal /proc/meminfo; df -B1 /; ip -br link"'
ssh rikkei-deploy 'hostname; nproc; grep MemTotal /proc/meminfo; df -B1 /; ip -br link'
echo; echo '$ ssh rikkei-deploy "python3 /home/deploy/ss13-bai-03/scripts/host-compare.py"'
ssh rikkei-deploy 'python3 /home/deploy/ss13-bai-03/scripts/host-compare.py' | grep -v -E 'Root availability|Collector failures|HTTP 200'
