"""Audit a small, controlled Ethernet/IPv4 TCP or UDP PCAP against Suricata EVE.

One conversation per 5-tuple; this is not a general NetFlow exporter.
No network access, model modification, or traffic generation.
"""
import argparse
from collections import Counter
import ipaddress
import json
import struct


def read_pcap(path):
    formats = {
        b"\xd4\xc3\xb2\xa1": ("<", 1_000_000),
        b"\xa1\xb2\xc3\xd4": (">", 1_000_000),
        b"\x4d\x3c\xb2\xa1": ("<", 1_000_000_000),
        b"\xa1\xb2\x3c\x4d": (">", 1_000_000_000),
    }
    flows = {}
    with open(path, "rb") as f:
        header = f.read(24)
        if len(header) != 24 or header[:4] not in formats:
            raise ValueError("Expected classic PCAP")
        endian, scale = formats[header[:4]]
        if struct.unpack_from(endian + "I", header, 20)[0] & 0xffff != 1:
            raise ValueError("Expected Ethernet capture")
        while True:
            hdr = f.read(16)
            if not hdr:
                break
            if len(hdr) != 16:
                raise ValueError("Truncated PCAP header")
            sec, sub, captured, wirelen = struct.unpack(endian + "IIII", hdr)
            frame = f.read(captured)
            if len(frame) != captured or captured != wirelen or captured < 34:
                raise ValueError("Truncated or unsupported frame")
            if frame[12:14] != b"\x08\x00":
                raise ValueError("Expected untagged IPv4 Ethernet")
            ip = frame[14:]
            ihl = (ip[0] & 15) * 4
            length = int.from_bytes(ip[2:4], "big")
            proto = ip[9]
            if (ip[0] >> 4 != 4 or ihl < 20 or length > len(ip)
                    or length < ihl + 4 or proto not in (6, 17)
                    or int.from_bytes(ip[6:8], "big") & 0x3fff):
                raise ValueError("Unsupported IPv4 packet")
            src = str(ipaddress.IPv4Address(ip[12:16]))
            dst = str(ipaddress.IPv4Address(ip[16:20]))
            sport, dport = struct.unpack_from("!HH", ip, ihl)
            key = (src, sport, dst, dport, proto)
            reverse = (dst, dport, src, sport, proto)
            direction = 0
            if reverse in flows:
                key, direction = reverse, 1
            ts = sec * scale + sub
            row = flows.setdefault(key, {"pkts": [0, 0], "frame": [0, 0],
                                         "ip": [0, 0], "first": ts, "last": ts})
            row["pkts"][direction] += 1
            row["frame"][direction] += wirelen
            row["ip"][direction] += length
            row["first"] = min(row["first"], ts)
            row["last"] = max(row["last"], ts)
    return flows, scale


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pcap")
    p.add_argument("eve")
    a = p.parse_args()
    flows, scale = read_pcap(a.pcap)
    counts = Counter()
    seen = set()
    rows = []
    with open(a.eve, encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("event_type") != "flow":
                continue
            key = (e["src_ip"], e["src_port"], e["dest_ip"], e["dest_port"],
                   {"TCP": 6, "UDP": 17}.get(e["proto"].upper()))
            reverse = (key[2], key[3], key[0], key[1], key[4])
            if key in flows:
                match, order = key, [0, 1]
            elif reverse in flows:
                match, order = reverse, [1, 0]
            else:
                counts["unmatched_eve"] += 1
                continue
            if match in seen:
                counts["duplicate_eve_tuple"] += 1
                continue
            seen.add(match)
            pc = flows[match]
            ev = e["flow"]
            pkts = [ev["pkts_toserver"], ev["pkts_toclient"]]
            octets = [ev["bytes_toserver"], ev["bytes_toclient"]]
            pairs = {k: [pc[k][i] for i in order] for k in ("pkts", "frame", "ip")}
            counts["matched"] += 1
            counts["packet_count_match"] += pkts == pairs["pkts"]
            counts["ethernet_bytes_match"] += octets == pairs["frame"]
            counts["ip_bytes_match"] += octets == pairs["ip"]
            from datetime import datetime
            duration = (datetime.fromisoformat(ev["end"]) -
                        datetime.fromisoformat(ev["start"])).total_seconds() * 1000
            pcap_duration = (pc["last"] - pc["first"]) * 1000 / scale
            counts["duration_match_1us"] += abs(duration - pcap_duration) <= 0.001
            rows.append({"source_port": key[1], "destination_port": key[3],
                         "pcap_pkts": pairs["pkts"], "eve_pkts": pkts,
                         "pcap_frame_bytes": pairs["frame"], "pcap_ip_bytes": pairs["ip"],
                         "eve_bytes": octets, "pcap_duration_ms": round(pcap_duration, 6),
                         "eve_duration_ms": round(duration, 6)})
    print(json.dumps({"pcap_flows": len(flows), "pcap_packets": sum(
        sum(row["pkts"]) for row in flows.values()), "unmatched_pcap": len(flows) - len(seen),
        "checks": dict(counts), "examples": rows[:3],
        "limitation": "Checks EVE vs PCAP only, not equivalence to historical NetFlow."}, indent=2))


if __name__ == "__main__":
    main()
