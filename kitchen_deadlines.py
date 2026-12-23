"""Recompute stove deadlines from public observations on every decision."""
from functools import lru_cache
from itertools import product
from kitchen_routes import approach, floor, grid, held, COOK_SECONDS

# Measured for the current boiling mechanic. Reserve time for missed inputs.
BURN = 24.0
RESERVE = 2.0


def seconds(path):
    directions = [(b[0]-a[0], b[1]-a[1]) for a,b in zip(path,path[1:])]
    turns = sum(a != b for a,b in zip(directions,directions[1:]))
    return 1.0 + .32*len(directions) + .25*turns


def stove_plan(r, w, report, player, dual, delivery=None):
    stations = r["stations"]
    stoves = {grid(s) for s in stations if s["kind"]=="ServerCookingStation"}
    items = {o["id"]:o for o in w["objects"] if o["kind"]=="ServerCarryableItem"}
    filled = {s["id"] for s in stations if s["kind"]=="ServerIngredientContainer" and s.get("contents")}
    hot = [s for s in stations if s["kind"]=="ServerCookingHandler"
           and s["state"] in ("Progressing","Completed","OverDoing")
           and s["id"] in filled and s["id"] in items
           and items[s["id"]]["parent"]=="AttachPoint" and grid(s) in stoves]
    if not hot:
        return None, None
    hot.sort(key=lambda s:(-s["progress"],s["id"]))
    chefs = {i:next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"
                    and o["name"]==f"Player {i}") for i in (1,2)}
    players = (1,2) if dual else (player,)
    walks = {i:floor(r,chefs[i],[chefs[3-i]]) for i in players}
    counters = [s for s in stations if s["kind"]=="ServerAttachStation"
                and s["state"]=="empty" and s["name"].lower().startswith("countertop_01_standard")]
    targets = {s["id"]:s for s in counters+hot}
    hands = {i:next((o["id"] for o in items.values() if held(chefs[i],o)),None) for i in players}
    tasks = report["tasks"]
    plates = {tasks[t["after"][0]]["source"]:t["source"] for t in tasks
              if t["action"]=="plate" and len(t["after"])==1 and t["source"] is not None}

    @lru_cache(None)
    def route(i,start,target):
        return approach(start,targets[target],walks[i])

    def service(i,start,hand,pot,used):
        ident = pot["id"]
        direct = hand is not None and plates.get(ident)==hand
        choices = [(0,start,None)]
        if hand is not None and not direct:
            choices = []
            for counter in counters:
                cid = counter["id"]
                if cid in used:
                    continue
                drop = route(i,start,cid)
                if drop:
                    choices.append((seconds(drop[0]),drop[0][-1],cid))
        best = None
        for delay,position,cid in choices:
            trip = route(i,position,ident)
            if not trip:
                continue
            cost = delay + seconds(trip[0])
            if best and best[0]<=cost:
                continue
            action = "fill_plate" if direct else "pickup"
            if pot["state"]=="Progressing":
                action = "approach_pot" if len(trip[0])>1 else "watch_pot"
            target = cid if cid is not None else ident
            path,face = route(i,start,target)
            choice = dict(task=None,action="place" if cid is not None else action,
                          station=target,path=path,face=face)
            best = cost,trip[0][-1],cid,choice
        return best

    # Enumerate assignments in deadline order for the three-stove kitchen.
    best = None
    for owners in product(players,repeat=min(len(hot),3)):
        states = {i:(0,grid(chefs[i]),hands[i]) for i in players}
        if delivery:
            path=delivery["path"]
            states[player]=seconds(path),path[-1],None
        first,used,slacks = {},set(),[]
        for pot,i in zip(hot,owners):
            elapsed,start,hand = states[i]
            job = service(i,start,hand,pot,used)
            if not job:
                slacks.append(float("-inf"))
                continue
            cost,end,cid,choice = job
            if cid is not None:
                used.add(cid)
            finish = max(elapsed+cost,COOK_SECONDS-pot["progress"]+1)
            slacks.append(BURN-pot["progress"]-finish-RESERVE)
            states[i] = finish,end,pot["id"]
            first.setdefault(i,choice)
        reachable = [v for v in slacks if v != float("-inf")]
        score = (sum(v<0 for v in slacks),-len(reachable),-min(reachable,default=0),-sum(reachable))
        if best is None or score<best[0]:
            best = score,first,min(slacks)
    _,first,slack = best
    return first.get(player),slack
