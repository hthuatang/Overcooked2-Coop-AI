"""Read-only salad demand. Includes matched plate contents."""
from collections import Counter
import json
import socket
import time
if __package__:
    from .read_telemetry import receive
else:
    from read_telemetry import receive

VEG = {"Lettuce", "Tomato", "Cucumber"}


def plates(report):
    for obj in report["stations"]:
        if obj["kind"]!="ServerIngredientContainer" or "plate" not in obj["name"].lower():
            continue
        if "contents" not in obj:
            raise ValueError("Plate contents unavailable")
        yield obj


def allocations(report):
    """Prefer earlier compatible tickets. Preserve ready meals in the last 15 seconds."""
    available = {}
    for plate in plates(report):
        names = [part["name"] for part in plate["contents"]]
        if names and set(names)<=VEG:
            available[plate["id"]] = Counter(names)
    assigned = {}
    tickets = sorted(report["orders"],key=lambda t:int(t["id"]))
    closing = 0 < report.get("timeLeft", 0) <= 15
    for exact in ((True,False) if closing else (False,)):
        for t in tickets:
            if t["id"] in assigned:
                continue
            name,_,body=t["recipe"].partition("(")
            need=Counter(body[:-1].split(","))
            if not name.startswith("Salad") or not set(need)<=VEG:
                continue
            fits=[i for i,c in available.items() if not c-need and (not exact or c==need)]
            if fits:
                i=max(fits,key=lambda k:sum(available[k].values()))
                assigned[t["id"]]=(i,available.pop(i))
    return assigned


def demand(report, world):
    if (report["scene"], report["sequence"]) != (world["scene"], world["sequence"]):
        raise ValueError("Mismatched frames")
    if not report["ordersAvailable"] or report["errors"]:
        raise ValueError("Order feed unavailable or incomplete")
    need = Counter()
    unsupported = []
    for ticket in sorted(report["orders"], key=lambda t: t["remaining"]):
        name, _, body = ticket["recipe"].partition("(")
        ingredients = body[:-1].split(",")
        if not (name.startswith("Salad") and body.endswith(")") and set(ingredients)<=VEG):
            unsupported.append(ticket["recipe"])
            continue
        need.update(ingredients)
    plated = sum((parts for _,parts in allocations(report).values()),Counter())
    floor = Counter()
    stock = Counter()
    for item in world["objects"]:
        if item["kind"]=="ServerCarryableItem":
            name=item["name"]
            if name in VEG or name in {"Chopped"+v for v in VEG}:
                if item.get("parent","").endswith("_Rigidbody"):
                    floor[name]+=1
                else:
                    stock[name]+=1
    return dict(loose=dict(floor),plated=dict(plated),required=dict(need),visible=dict(stock),unsupported=unsupported,
                missing_visible={v:max(0,n-plated[v]-stock[v]-stock["Chopped"+v]) for v,n in need.items()})


def paired():
    with socket.socket(2,2) as ext, socket.socket(2,2) as base:
        ext.bind(("127.0.0.1",38193))
        base.bind(("127.0.0.1",38192))
        base.settimeout(3)
        return read_pair(ext,base)


def read_pair(ext,base):
    end=time.monotonic()+8
    r=receive(ext,3)
    w=json.loads(base.recv(65535))
    while time.monotonic()<end:
        if r["sequence"]==w["sequence"] and r["scene"]==w["scene"]:
            return r,w
        if r["sequence"]<w["sequence"]:
            r=receive(ext,3)
        else:
            w=json.loads(base.recv(65535))
    raise TimeoutError("No matched frames")


if __name__=="__main__":
    r,w=paired()
    print(r["scene"],r["sequence"],r["orders"])
    print(list(plates(r)))
    print(demand(r,w))
