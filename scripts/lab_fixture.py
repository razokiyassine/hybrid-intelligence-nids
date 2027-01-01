"""Isolated HTTP/DNS validation fixture, with deliberately non-sensitive mock responses."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import socketserver
import struct
from threading import Thread

BIND="192.168.10.10"
PEER="192.168.10.20"
HTTP_PORT=18082
DNS_PORT=15353


class HTTP(BaseHTTPRequestHandler):
    def reply(self,status,text):
        body=text.encode("ascii")
        self.send_response(status)
        self.send_header("Content-Type","text/plain")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def do_GET(self):
        if self.client_address[0]!=PEER:
            return self.reply(403,"lab scope only\n")
        if self.path=="/health.txt":
            return self.reply(200,"AEGIS lab healthy\n")
        if self.path=="/restricted":
            return self.reply(403,"Mock access denied\n")
        return self.reply(404,"Mock resource missing\n")

    def do_POST(self):
        if self.client_address[0]!=PEER:
            return self.reply(403,"lab scope only\n")
        if self.path!="/login":
            return self.reply(404,"Mock resource missing\n")
        # No real account or credential store. No submitted credentials logged.
        return self.reply(401,"Mock authentication denied\n")


def dns_response(data):
    if len(data)<17:
        return None
    ident,flags,qd,an,ns,ar=struct.unpack_from("!6H",data)
    if flags&0xF800 or qd!=1:
        return None
    pos=12
    labels=[]
    while pos<len(data):
        n=data[pos];pos+=1
        if n==0:
            break
        if n>63 or pos+n>len(data):
            return None
        labels.append(data[pos:pos+n]);pos+=n
    if pos+4>len(data):
        return None
    qtype,qclass=struct.unpack_from("!HH",data,pos)
    question=data[12:pos+4]
    if qclass!=1 or qtype!=1:
        return None
    name=b".".join(labels).lower()
    exists=name==b"health.aegis.test"
    rflags=0x8400|(flags&0x0100)|(0 if exists else 3)
    header=struct.pack("!6H",ident,rflags,1,int(exists),0,0)
    answer=(b"\xc0\x0c"+struct.pack("!HHIH",1,1,30,4)+ipaddress.IPv4Address(BIND).packed) if exists else b""
    return header+question+answer


class DNS(socketserver.BaseRequestHandler):
    def handle(self):
        data,sock=self.request
        if self.client_address[0]!=PEER:
            return
        answer=dns_response(data)
        if answer:
            sock.sendto(answer,self.client_address)
            print("DNS mock response to authorized client",flush=True)


if __name__=="__main__":
    with ThreadingHTTPServer((BIND,HTTP_PORT),HTTP) as http, socketserver.UDPServer((BIND,DNS_PORT),DNS) as dns:
        Thread(target=dns.serve_forever,daemon=True).start()
        print(f"Mock HTTP {BIND}:{HTTP_PORT}, DNS {BIND}:{DNS_PORT}, client {PEER}",flush=True)
        http.serve_forever()
