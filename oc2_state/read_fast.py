"""Observe local player targets and global highlights without sending input."""
import json
import socket
import time


def monitor(timeout=120):
    with socket.socket(2,2) as sock:
        sock.bind(("127.0.0.1",38194))
        end=time.monotonic()+timeout
        last=None
        start=None
        count=0
        while time.monotonic()<end:
            sock.settimeout(max(.01,end-time.monotonic()))
            try:
                data,addr=sock.recvfrom(65535)
            except TimeoutError:
                break
            if addr[0]!="127.0.0.1":
                continue
            r=json.loads(data)
            sig=(r["scene"],r["errors"],[(p["name"],p["id"],p["available"],p["pickup"],p["original"],p["placement"],p["interact"],p["grid"]) for p in r["players"]],
                 [(h["name"],h["id"],h["count"]) for h in r["highlights"]])
            if sig!=last:
                print(r["version"],r["tick"],sig,flush=True)
                last=sig
            if len(r["players"])==2:
                if start is None:
                    start=time.monotonic()
                count+=1
                if count%100==0:
                    print("Hz",round((count-1)/(time.monotonic()-start),2),flush=True)
            else:
                count=0
                start=None


if __name__=="__main__":
    monitor()


def matches(r,a,chef,task):
    """Return None for stale or unsupported telemetry, False for a target mismatch."""
    action,goal,_,_=task
    field={"fetch":"pickup","pickup":"pickup","place":"placement","plate":"placement","chop":"interact","serve":"placement"}.get(action)
    if (not field or r.get("scene")!="s_sushi_1_1" or r["errors"] or
            r["sequence"]-a["sequence"] not in (0,1)):
        return None
    p=next((v for v in r["players"] if v["id"]==chef["id"] and v["name"]==chef.get("name","Player 2")),None)
    if not p or not p["available"]:
        return None
    if any(abs(p["position"][k]-chef["position"][k])>.15 for k in "xz"):
        return False
    target=p[field]
    if action=="serve" and target!=a.get("serve_id"):
        return False
    return (target!=0 and a["targets"].get(target)==goal and
            any(h["id"]==target for h in r["highlights"]))


def selected_now(a,chef,task):
    if task[0] not in ("fetch","pickup","place","plate","chop","serve"):
        return None
    try:
        with socket.socket(2,2) as s:
            s.bind(("127.0.0.1",38194))
            s.settimeout(.085)
            data,addr=s.recvfrom(65535)
            if addr[0]=="127.0.0.1":
                return matches(json.loads(data),a,chef,task)
    except (OSError,ValueError,KeyError,TypeError):
        return None
