"""Observed item and ticket history. No keyboard or game process access."""
from collections import Counter
from math import dist
import json
from pathlib import Path
from time import time_ns

from oc2_state.order_preview import allocations, demand, plates
from kitchen_live import held, pos


def location(item, previous, chefs, boards):
    parent = item["parent"]
    x,z = pos(item)
    if parent == "Attachment":
        return next((c["name"] for c in chefs if held(c,item)), "attached")
    if parent == "AttachPoint":
        if any(dist(pos(b),(x,z)) < .25 for b in boards):
            return "board"
        if abs(z+3.6)<.05 and abs(item["position"]["y"]-.5)<.05:
            return "shared"
        return "station"
    if parent.endswith("_Rigidbody"):
        if previous and previous["parent"]==parent and dist(
            [previous["position"][k] for k in "xyz"],
            [item["position"][k] for k in "xyz"]) < .05:
            return "loose_stable"
        return "loose_moving_or_new"
    return "unknown"


class Tracker:
    def __init__(self, manual=(), log_dir=None):
        self.manual=set(manual)
        self.orders={}
        self.items={}
        self.frame=None
        self.choice=None
        directory=Path(log_dir) if log_dir else Path(__file__).resolve().parent/"session_logs"
        self.path=directory/f"tutorial-{time_ns()}.jsonl"
        self.path.parent.mkdir(exist_ok=True)

    def log(self,event,**data):
        with self.path.open("a",encoding="utf-8") as out:
            print(json.dumps(dict(sequence=self.frame,event=event,**data),ensure_ascii=False),file=out)

    def update(self,r,w):
        if (r["sequence"],r["scene"])!=(w["sequence"],w["scene"]):
            raise ValueError("Mismatched frames")
        if r["scene"]!="s_tutorial_01" or r["errors"] or not r["ordersAvailable"]:
            raise SystemExit("Tutorial order feed unavailable")
        if self.frame is not None and r["sequence"]<=self.frame:
            raise SystemExit("Stale or restarted session")
        prior=self.frame
        self.frame=r["sequence"]
        objects=w["objects"]
        chefs=[o for o in objects if o["kind"]=="ServerChefSynchroniser"]
        boards=[o for o in objects if o["kind"]=="ServerWorkstation" and "chopping_board" in o["name"]]
        items={}
        for o in objects:
            if o["kind"]!="ServerCarryableItem":
                continue
            prev=self.items.get(o["id"]) if prior==self.frame-1 else None
            items[o["id"]]=dict(o,location=location(o,prev,chefs,boards))
        self.items=items
        stock={}
        for i,o in items.items():
            if o["location"] in ("shared","Player 1","Player 2") and o["name"].startswith("Chopped"):
                stock.setdefault(o["name"][7:],[]).append(i)
        assigned=allocations(r)
        active={t["id"] for t in r["orders"]}
        for oid,record in self.orders.items():
            if oid not in active and record["status"]!="removed":
                record.update(status="removed",removed_at=self.frame,outcome="unknown")
                self.log("removed",order=record)
        self.choice=None
        chef=next((c for c in chefs if c["name"]=="Player 2"),None)
        for order in sorted(r["orders"],key=lambda t:int(t["id"])):
            oid=order["id"]
            record=self.orders.setdefault(oid,dict(first_seen=self.frame))
            d=demand(dict(r,orders=[order]),w)
            plate,parts=assigned.get(oid,(None,Counter()))
            need=Counter(d["required"])-parts
            reserved={}
            for v in list(need):
                if (oid,v) in self.manual:
                    del need[v]
                    continue
                while need[v] and stock.get(v):
                    reserved[stock[v].pop()]=v
                    need[v]-=1
            need=+need
            status="unsupported" if d["unsupported"] else (
                "needs_prep" if need else "plated" if parts==Counter(d["required"]) else "awaiting_plate")
            record.update(order,plate=plate,contents=dict(parts),reserved=reserved,
                          missing=dict(need),status=status,last_seen=self.frame)
            if self.choice or not need or not chef or d["unsupported"]:
                continue
            candidates=[o for o in items.values() if o["name"] in need and (
                o["location"]=="shared" or (o["location"]=="loose_stable" and
                12<pos(o)[0]<22 and 0<pos(o)[1]<2))]
            if candidates:
                target=min(candidates,key=lambda o:(o["location"]!="shared",dist(pos(chef),pos(o))))
                self.choice=(oid,target)
        self.log("snapshot",seconds=r["timeLeft"],orders=[self.orders[i] for i in sorted(active)],
                 plates=list(plates(r)),items=[{k:o[k] for k in ("id","name","parent","location","position")}
                                              for o in items.values()])
        return self.choice
