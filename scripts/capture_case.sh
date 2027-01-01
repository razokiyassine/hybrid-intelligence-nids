#!/usr/bin/env bash
# Capture only the selected, authorized test. No network traffic generation.
set -euo pipefail
cd "$HOME/aegis-ai-soc-v2"
case "${1:-}" in
  HTTP_OK|HTTP_MISSING|ACCESS_DENIED|AUTH_DENIED) filter='tcp port 18082';;
  DNS_OK|DNS_NX) filter='udp port 15353';;
  TCP_CLOSED) filter='tcp port 18081';;
  TCP_RECON) filter='tcp portrange 18080-18100';;
  *) echo 'Unknown case'; exit 2;;
esac
mkdir -p data/live_cases
test ! -e "data/live_cases/$1.pcap" || { echo 'Capture already exists; not overwritten'; exit 1; }
sudo timeout 25 tcpdump -i ens33 -nn -s 0 -w "data/live_cases/$1.pcap" \
  "host 192.168.10.20 and host 192.168.10.10 and ($filter)" || status=$?
if [[ "${status:-0}" != 0 && "${status:-0}" != 124 && "${status:-0}" != 130 ]]; then exit "$status"; fi
