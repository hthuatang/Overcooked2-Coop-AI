"""Derive legal interaction approaches from current physics samples."""
from math import hypot
from sushi_preview import grid, accessible_plates, STEP, neighbors
from kitchen_live import held, pos
from kitchen_plan import available_plates


def floor(r, chef, others):
    mask=r.get("floorMask","")
    width=r.get("gridWidth",0)
    if not mask or width<=0 or len(mask)%width or set(mask)-set("oX."):
        return set()
    cells={(r["gridX"]+i%width,r["gridZ"]+i//width):v for i,v in enumerate(mask)}
    walk={p for p,v in cells.items() if v=="o"}
    start=grid(chef)
    if cells.get(start)=="X":
        walk.add(start)  # capsule can detect the controlled chef
    for obj in r["stations"]:
        if obj["kind"] in ("ServerAttachStation","ServerConveyorStation","ServerFlammable","ServerFireHazard"):
            walk.discard(grid(obj))
    for peer in others:
        if grid(peer)!=start:
            walk.discard(grid(peer))
    return walk


def approach(start,target,walk):
    from sushi_motion import route_to_cells
    x,z=pos(target)
    faces={}
    for p in walk:
        dx,dz=x/STEP-p[0],z/STEP-p[1]
        if .7<=hypot(dx,dz)<=1.25 and min(abs(dx),abs(dz))<=.55:
            faces[p]=(1 if dx>0 else -1,0) if abs(dx)>abs(dz) else (0,-1 if dz>0 else 1)
    path=route_to_cells(start,set(faces),walk)
    if path:
        return path,faces[path[-1]]


def unblock(r,w,chef):
    """Leave an interaction tile clear for a carrying teammate."""
    peer=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o["id"]!=chef["id"])
    if not any(o["kind"]=="ServerCarryableItem" and held(peer,o) for o in w["objects"]):
        return None
    start=grid(chef)
    stations={grid(s) for s in r["stations"] if s["kind"]=="ServerAttachStation"}
    if not stations.intersection(neighbors(start)):
        return None
    walk=floor(r,chef,[peer])
    from sushi_motion import route_to_cells
    choices={p for p in walk if not stations.intersection(neighbors(p))}
    away={p for p in choices if hypot(p[0]-grid(peer)[0],p[1]-grid(peer)[1])>=
          hypot(start[0]-grid(peer)[0],start[1]-grid(peer)[1])}
    return route_to_cells(start,away,walk) or route_to_cells(start,choices,walk)


# Allow a short overrun after completion, well below observed OverDoing progress.
COOK_SECONDS = 12.5
COOK_SLACK = 2.0


def candidates(r,w,report,player,free_hand=False):
    chefs={o["name"]:o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"}
    if len(chefs)!=2:
        return []
    chef=chefs[f"Player {player}"]
    walk=floor(r,chef,[chefs[f"Player {3-player}"]])
    items={o["id"]:o for o in w["objects"] if o["kind"]=="ServerCarryableItem"}
    hand=next((o for o in items.values() if held(chef,o)),None)
    result=[]
    boards={grid(s):s for s in r["stations"] if s["kind"]=="ServerWorkstation"}
    pots={s["id"] for s in r["stations"] if s["kind"]=="ServerCookableContainer"}
    dishes=available_plates(r,w)
    contents={d["id"]:d["contents"] for d in dishes}
    empties=accessible_plates({i:grid(items[i]) for i,v in contents.items() if not v and i in items
                              and items[i]["parent"] in ("AttachPoint","StackAttachment")},contents,items.values())
    first_order=min((o["id"] for o in r["orders"]),key=int,default=None)
    needs_empty=any(t["action"]=="plate" and t["order"]==first_order and t["source"] is None
                    for t in report["tasks"])
    def plates_for(task):
        if task["order"]!=first_order and task["source"] is None and needs_empty and len(empties)<=1:
            return []
        # Respect the planner's allocation, including a partially assembled dish.
        return [d for d in dishes if d["id"] in items
                and items[d["id"]]["parent"] in ("AttachPoint","StackAttachment")
                and (d["id"]==task["source"] if task["source"] is not None else d["id"] in empties)]
    for i in report["ready"]:
        t=report["tasks"][i]
        action=t["action"]
        targets=[]
        if action=="fetch" and not hand:
            targets=[s for s in r["stations"] if s["kind"]=="ServerPickupItemSpawner" and s["state"]==t["target"]]
        elif action in ("serve","collect","remove_pot","take_extinguisher","discard_ruined"):
            obj=items.get(t["source"])
            if obj and not hand and (obj["parent"] in ("AttachPoint","StackAttachment")
                    or action=="collect" and obj["parent"].endswith("_Rigidbody")):
                targets=[obj]
                action="pickup"
                if obj["parent"]=="AttachPoint" and grid(obj) in boards and any(i in n["after"] and n["action"]=="chop" for n in report["tasks"]):
                    targets=[boards[grid(obj)]]
                    action="chop"
            elif obj and hand==obj and action=="serve":
                targets=[s for s in r["stations"] if s["kind"]=="ServerPlateStation"]
            elif obj and hand==obj and action in ("collect","remove_pot"):
                following=next((n for n in report["tasks"] if i in n["after"]),None)
                if following and following["action"]=="plate":
                    targets=plates_for(following)
                    action="plate"
                elif following and following["action"]=="chop":
                    empty={grid(s) for s in r["stations"] if s["kind"]=="ServerAttachStation" and s["state"]=="empty"}
                    targets=[s for s in r["stations"] if s["kind"]=="ServerWorkstation" and grid(s) in empty]
                    action="place"
                elif following and following["action"]=="boil":
                    stoves={grid(s) for s in r["stations"] if s["kind"]=="ServerCookingStation"}
                    targets=[s for s in r["stations"] if s["kind"]=="ServerIngredientContainer"
                             and s["id"] in pots and s.get("contents")==[] and grid(s) in stoves]
                    action="load_pot"
        elif action=="extinguish" and hand and hand["id"]==t["source"]:
            targets=[s for s in r["stations"] if s["kind"]=="ServerFlammable" and s["id"]==t["target"]]
        for target in targets:
            route=approach(grid(chef),target,walk)
            if route:
                path,face=route
                result.append(dict(task=i,action=action,station=target["id"],path=path,face=face))
    # A teammate carrying a compatible dish can take the food from a stationary pot.
    if hand and hand["id"] in pots and not report["emergency"]:
        peer=chefs[f"Player {3-player}"]
        for dish in report["tasks"]:
            if dish["action"]!="plate" or len(dish["after"])!=1:
                continue
            plate=items.get(dish["source"])
            component=report["tasks"][dish["after"][0]]
            if not plate or not held(peer,plate) or component["source"]!=hand["id"]:
                continue
            if component["action"]!="remove_pot":
                continue
            progress=next((s["progress"] for s in r["stations"] if s["id"]==hand["id"]
                           and s["kind"]=="ServerCookingHandler"),24)
            empty={grid(s) for s in r["stations"] if s["kind"]=="ServerAttachStation" and s["state"]=="empty"}
            choices=[]
            for s in r["stations"]:
                if grid(s) not in empty:
                    continue
                stove=s["kind"]=="ServerCookingStation"
                if stove:
                    if progress>=19 or hypot(*(a-b for a,b in zip(grid(peer),grid(s))))>6:
                        continue
                elif s["kind"]!="ServerAttachStation" or not s["name"].lower().startswith("countertop_01_standard"):
                    continue
                trip=approach(grid(chef),s,walk)
                if trip:
                    choices.append(dict(task=None,action="return" if stove else "place",
                                        station=s["id"],path=trip[0],face=trip[1],handoff=True))
            if choices:
                return [min(choices,key=lambda v:len(v["path"]))]
    # A partial dish can travel to the vessel when it needs just one cooked component.
    if r["orders"] and not report["emergency"]:
        head=min(r["orders"],key=lambda order:int(order["id"]))["id"]
        for dish in report["tasks"]:
            if dish["order"]!=head or dish["action"]!="plate" or len(dish["after"])!=1:
                continue
            component=report["tasks"][dish["after"][0]]
            plate=items.get(dish["source"])
            pot=items.get(component["source"])
            if not plate or not pot or pot["parent"]!="AttachPoint":
                continue
            if component["action"] not in ("monitor_cooking","remove_pot"):
                continue
            route=approach(grid(chef),pot,walk)
            if not route:
                continue
            if hand==plate:
                action="fill_plate" if component["action"]=="remove_pot" else "approach_pot"
                if action=="approach_pot" and len(route[0])==1:
                    action="watch_pot"
                return [dict(task=component["id"],action=action,station=pot["id"],
                             path=route[0],face=route[1])]
            exposed=plate["parent"] in ("AttachPoint","StackAttachment") and not any(
                o["id"] in contents and o["parent"]=="StackAttachment" and grid(o)==grid(plate)
                and o["position"]["y"]>plate["position"]["y"] for o in items.values())
            if not hand and exposed and component["action"]=="monitor_cooking":
                pickup=approach(grid(chef),plate,walk)
                heat=next((s["progress"] for s in r["stations"] if s["kind"]=="ServerCookingHandler"
                           and s["id"]==pot["id"]),12.5)
                if pickup:
                    carry=approach(pickup[0][-1],pot,walk)
                    if carry and .32*(len(pickup[0])+len(carry[0])-2)+.5 <= COOK_SECONDS+COOK_SLACK-heat:
                        early=COOK_SECONDS-heat > .32*(len(pickup[0])+len(carry[0])-2)+1.5
                        result.append(dict(task=dish["id"],action="pickup",station=plate["id"],early_plate=early,
                                           path=pickup[0],face=pickup[1]))
            if held(chefs[f"Player {3-player}"],plate) and component["action"]=="remove_pot":
                if any(s["id"]==pot["id"] and s.get("state")=="Completed" for s in r["stations"]):
                    result=[v for v in result if v["station"]!=pot["id"]]
    sprays={s["id"] for s in r["stations"] if s["kind"]=="ServerFireExtinguishSpray"}
    if hand and (r["orders"] or report["emergency"]):

        head=min((t["id"] for t in r["orders"]),key=int,default=None)
        later_ingredient=any(t["action"]=="collect" and t["source"]==hand["id"]
                             and t["order"]!=head for t in report["tasks"])
        held_partial_plate=any(t["order"]==head and t["action"]=="plate"
                               and t["source"]==hand["id"] for t in report["tasks"])
        clear_hand=(report["emergency"] and hand["id"] not in sprays or
                    not report["emergency"] and hand["id"] in sprays)
        if later_ingredient or held_partial_plate or clear_hand or free_hand:
            for station in r["stations"]:
                if (station["kind"]=="ServerAttachStation" and station["state"]=="empty"
                        and station["name"].lower().startswith("countertop_01_standard")):
                    route=approach(grid(chef),station,walk)
                    if route:
                        result.append(dict(task=None,action="place",station=station["id"],
                                           path=route[0],face=route[1]))
    if hand and hand["id"] in pots and any(s["id"]==hand["id"] and s.get("contents")==[] for s in r["stations"]):
        # Leave the plate approach free while the teammate carries its ingredient.
        return_walk=walk
        peer=chefs[f"Player {3-player}"]
        if r["orders"]:
            head=min(r["orders"],key=lambda order:int(order["id"]))["id"]
            sources={t["id"] for t in report["tasks"] if t["action"]=="collect"
                     and t["order"]==head and t["source"] in items and held(peer,items[t["source"]])}
            dish=next((items[t["source"]] for t in report["tasks"] if t["action"]=="plate"
                       and t["source"] in items and sources.intersection(t["after"])),None)
            if dish:
                return_walk=walk.difference(neighbors(grid(dish))) | {grid(chef)}
        empty={grid(s) for s in r["stations"] if s["kind"]=="ServerAttachStation" and s["state"]=="empty"}
        for s in r["stations"]:
            if s["kind"]=="ServerCookingStation" and grid(s) in empty:
                route=approach(grid(chef),s,return_walk)
                if route and return_walk!=walk:
                    direct=approach(grid(chef),s,walk)
                    if direct and len(route[0])>len(direct[0])+3:
                        continue
                if route:
                    result.append(dict(task=None,action="return",station=s["id"],path=route[0],face=route[1]))
        if not result and r["orders"]:
            head=min(r["orders"],key=lambda order:int(order["id"]))["id"]
            dish=next((items.get(t["source"]) for t in report["tasks"]
                       if t["order"]==head and (t["action"]=="plate" or
                       t["action"]=="serve" and not t["after"]) and t["source"] in items
                       and items[t["source"]]["parent"] in ("AttachPoint","StackAttachment")),None)
            if dish and grid(chef) in neighbors(grid(dish)):
                from sushi_motion import route_to_cells
                spare={p for p in walk if p not in neighbors(grid(dish))
                       and p not in {grid(chef),grid(dish)}}
                path=route_to_cells(grid(chef),spare,walk)
                if path:
                    result.append(dict(task=None,action="yield_pot",station=dish["id"],
                                       path=path,face=None))
    return sorted(result,key=lambda v:(len(v["path"]),v["task"] or 0))
