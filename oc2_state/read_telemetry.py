"""Read extended telemetry without touching the keyboard or control socket."""
import json
import socket
import time
from collections import Counter


def receive(sock, timeout=30):
    end = time.monotonic() + timeout
    groups = {}
    while time.monotonic() < end:
        sock.settimeout(max(.001, end-time.monotonic()))
        data, addr = sock.recvfrom(65535)
        if addr[0] != "127.0.0.1":
            continue
        msg = json.loads(data)
        key = (addr, msg["scene"], msg["sequence"])
        pages = groups.setdefault(key, {})
        pages[msg["page"]] = msg["stations"]
        if len(pages) == msg["pages"]:
            msg["stations"] = [s for i in range(msg["pages"]) for s in pages[i]]
            return msg
        if len(groups) > 5:
            del groups[next(iter(groups))]
    raise TimeoutError("No complete report")


def summary(r):
    print({k:v for k,v in r.items() if k!="stations"}, flush=True)
    print(Counter(s["kind"] for s in r["stations"]), flush=True)
    print(sorted(set((s["kind"],s.get("state",""),s["progress"]) for s in r["stations"]
                     if s["kind"] not in ("ServerAttachStation","ServerWorkstation")))[:25], flush=True)


if __name__=="__main__":
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1",38193))
        summary(receive(sock))
