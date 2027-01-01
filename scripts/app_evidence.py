"""Passive application evidence from scoped EVE HTTP metadata and DNS reply headers."""
import argparse
from collections import Counter
import csv
import ipaddress
import json
from pathlib import Path
import struct

SOC="192.168.10.10"
CLIENT="192.168.10.20"
HTTP_CASES={"HTTP_OK":200,"HTTP_MISSING":404,"ACCESS_DENIED":403,"AUTH_DENIED":401}
DNS_CASES={"DNS_OK":0,"DNS_NX":3}


def dns_rcodes(path):
    result=Counter()
    with path.open("rb") as f:
        head=f.read(24)
        endian={b"\xd4\xc3\xb2\xa1":"<",b"\xa1\xb2\xc3\xd4":">",
                b"\x4d\x3c\xb2\xa1":"<",b"\xa1\xb2\x3c\x4d":">"}.get(head[:4])
        if endian is None or len(head)!=24 or (struct.unpack_from(endian+"I",head,20)[0]&65535)!=1:
            raise ValueError("Expected classic Ethernet PCAP")
        while True:
            rec=f.read(16)
            if not rec: break
            if len(rec)!=16: raise ValueError("Truncated record")
            _,_,cap,_=struct.unpack(endian+"IIII",rec)
            pkt=f.read(cap)
            if len(pkt)!=cap: raise ValueError("Truncated frame")
            if len(pkt)<42 or pkt[12:14]!=b"\x08\x00": continue
            ip=pkt[14:]; ihl=(ip[0]&15)*4
            if ip[0]>>4!=4 or ip[9]!=17 or ihl<20 or len(ip)<ihl+20: continue
            if int.from_bytes(ip[6:8],"big")&0x3fff: continue
            if str(ipaddress.IPv4Address(ip[12:16]))!=SOC or str(ipaddress.IPv4Address(ip[16:20]))!=CLIENT: continue
            sport,_,length,_=struct.unpack_from("!HHHH",ip,ihl)
            if sport!=15353 or length<20 or len(ip)<ihl+length: continue
            flags=struct.unpack_from("!H",ip,ihl+10)[0]
            if flags&0x8000: result[flags&15]+=1
    return result


def http_statuses(path):
    counts=Counter()
    with path.open(encoding="utf-8") as f:
        for line in f:
            e=json.loads(line)
            if e.get("event_type")=="http" and e.get("src_ip")==CLIENT and e.get("dest_ip")==SOC:
                status=e.get("http",{}).get("status")
                if isinstance(status,int): counts[status]+=1
    return counts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    rows=[]
    for case,expected in {**HTTP_CASES,**DNS_CASES}.items():
        if case in HTTP_CASES:
            observed=http_statuses(a.root/"logs"/f"live_suite01_{case}"/"eve.json")
            source="Suricata HTTP EVE"
        else:
            observed=dns_rcodes(a.root/"data/live_cases"/f"{case}.pcap")
            source="DNS response header in PCAP"
        rows.append(dict(case=case,source=source,expected_code=expected,
                         observed_codes=dict(observed),matches=bool(observed) and set(observed)=={expected}))
    a.out.mkdir(parents=True,exist_ok=False)
    summary={"cases":rows,"matched":sum(r["matches"] for r in rows),"total":len(rows),
             "scope":"Protocol evidence only; no claim of attack or model detection. HTTP mock denial is an application result."}
    (a.out/"app_evidence.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
