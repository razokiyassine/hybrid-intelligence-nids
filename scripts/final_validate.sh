#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/aegis-ai-soc-v2"
ROOT="$PWD"
RUN=final_lab_validation01
for s in normal recon; do
  test -s "data/final_${s}.pcap" || { echo "Missing PCAP: $s"; exit 1; }
done
mkdir "artifacts/$RUN"
for s in normal recon; do
  mkdir "logs/${RUN}_$s" "artifacts/$RUN/$s"
  sudo docker run --rm --network none \
    -v "$ROOT/config/suricata:/etc/suricata" \
    -v "$ROOT/data/suricata:/var/lib/suricata" \
    -v "$ROOT/data:/pcaps:ro" \
    -v "$ROOT/logs/${RUN}_$s:/var/log/suricata" \
    jasonish/suricata:8.0 -c /etc/suricata/suricata.yaml -k none \
    -r "/pcaps/final_${s}.pcap" -l /var/log/suricata
  sudo chmod a+r "logs/${RUN}_$s/eve.json"
  sudo docker run --rm --network none --cap-drop ALL --user "$(id -u):$(id -g)" \
    -v "$ROOT/logs/${RUN}_$s:/input:ro" -v "$ROOT/artifacts:/output" aegis-nids-dual:1 \
    --eve /input/eve.json --out "/output/$RUN/$s/dual" --lab-cidr 192.168.10.0/24
  sudo docker run --rm --network none --cap-drop ALL --user "$(id -u):$(id -g)" \
    --entrypoint python -v "$ROOT/context_deployment:/ctx:ro" \
    -v "$ROOT/logs:/logs:ro" -v "$ROOT/artifacts:/artifacts" aegis-nids-dual:1 \
    /ctx/context_apply_v2.py --eve "/logs/${RUN}_$s/eve.json" \
    --dual "/artifacts/$RUN/$s/dual/predictions.jsonl" --out "/artifacts/$RUN/$s/context"
done
python3 scripts/final_session_report.py "artifacts/$RUN"
