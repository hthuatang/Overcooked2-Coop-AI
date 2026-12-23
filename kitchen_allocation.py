"""Shared claims for a pair of agents. Each chef has a separate role estimator."""
import threading
from math import dist
from kitchen_live import held,pos


class Allocation:
    def __init__(self,agents,mode="explicit"):
        if mode not in ("independent","implicit","explicit"):
            raise ValueError(mode)
        self.mode=mode
        self.agents=agents
        self.last={}
        self.claims={}
        self.lock=threading.Lock()

    def belief(self,r,w,player):
        peer=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"
                  and o["name"]==f"Player {3-player}")
        hand=next((o for o in w["objects"] if o["kind"]=="ServerCarryableItem" and held(peer,o)),None)
        name=hand["name"] if hand else ""
        agent=self.agents[player]
        previous=self.last.get(player)
        if previous and previous[0]!=r["sequence"]:
            events=[]
            if name!=previous[1]:
                if any(s["kind"]=="ServerPickupItemSpawner" and s["state"]==name for s in r["stations"]):
                    events=["pickup_onion"]
                elif "plate" in name.lower() or name.startswith("Chopped"):
                    events=["pickup_dish"]
            agent.estimator.observe(events,dist(previous[2],pos(peer))>.2)
        self.last[player]=(r["sequence"],name,pos(peer))
        return agent.belief()

    def select(self,r,w,player,options):
        with self.lock:
            belief=None if self.mode=="independent" else self.belief(r,w,player)
            other=self.claims.get(3-player) if self.mode=="explicit" else None
            previous=self.claims.get(player)
            ranked=[]
            for score,v,t in options:
                # A task index can change when an earlier ingredient is plated.
                key=(t["order"],t["target"],t["source"]) if t else ("return",v["station"])
                plating=t["order"] if t and v["action"]=="plate" else None
                if other and (other[0]==key or other[1]==v["station"]
                              or plating is not None and plating==other[2]):
                    continue
                priority,length,station=score
                cost=.13*length
                if belief is not None:
                    supplier,plater=map(float,belief[:2])
                    if v["action"]=="fetch":cost+=supplier-plater
                    if v["action"] in ("plate","serve"):cost+=plater-supplier
                    # A role distribution alone cannot distinguish two crates.
                    # Estimate competition from the observed peer's proximity.
                    if player in self.last and v["action"] in ("fetch","pickup"):
                        peer=self.last[player][2]
                        obj=next((o for o in r["stations"]+w["objects"] if o["id"]==station),None)
                        if obj:
                            chance=supplier if v["action"]=="fetch" else plater
                            cost+=chance*max(0,2.4-dist(peer,pos(obj))*.4)
                if v["action"]=="chop":cost-=.8
                if previous and previous[0]==key:cost-=1.8
                ranked.append(((priority,cost,station),v,key))
            if not ranked:
                self.claims.pop(player,None)
                return None
            _,choice,key=min(ranked,key=lambda row:row[0])
            self.claims[player]=(key,choice["station"],key[0] if choice["action"]=="plate" else None)
            return choice


def policies(players,mode,load):
    if mode=="explicit":
        shared=Allocation({p:load() for p in players},mode)
        return {p:shared for p in players}
    # No shared task memory or estimator in either observation-only condition.
    return {p:Allocation({} if mode=="independent" else {p:load()},mode) for p in players}
