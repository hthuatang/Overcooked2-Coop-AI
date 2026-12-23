"""Read-only 1-1 observations and tentative paths to adjacent interaction cells."""
import heapq
from math import dist
from oc2_state.order_preview import paired, plates
from kitchen_plan import single_cut, available_plates

STEP = 1.2


def accessible_plates(cells,contents,objects):
    # One interaction per stack. A filled plate covers every empty plate below.
    covered=set()
    top={}
    for o in objects:
        if o["kind"]!="ServerCarryableItem" or o["parent"] not in ("AttachPoint","StackAttachment"):
            continue
        i=o["id"]
        if contents.get(i):
            covered.add(grid(o))
        if i in cells:
            g=cells[i]
            top[g]=max(top.get(g,(-float("inf"),None)),(o["position"]["y"],i))
    return {i:g for g,(_,i) in top.items() if g not in covered}

SCENE = "s_sushi_1_1"


def grid(obj):
    return tuple(round(obj["position"][k]/STEP) for k in "xz")


def neighbors(p):
    x,z=p
    return [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]


def path(start, destination, walkable):
    goals=set(neighbors(destination)) & walkable
    if not goals or start not in walkable:
        return None
    queue=[(0,0,start)]
    cost={start:0}
    parent={start:None}
    while queue:
        _,g,p=heapq.heappop(queue)
        if g!=cost[p]:
            continue
        if p in goals:
            route=[]
            while p is not None:
                route.append(p)
                p=parent[p]
            return route[::-1]
        for q in neighbors(p):
            if q in walkable and g+1<cost.get(q,float("inf")):
                cost[q]=g+1
                parent[q]=p
                heapq.heappush(queue,(g+1+min(dist(q,t) for t in goals),g+1,q))
    return None


def analyze(r,w,player=2):
    if r["scene"]!=SCENE or w["scene"]!=SCENE or r["sequence"]!=w["sequence"]:
        raise ValueError("Expected matched 1-1 frames")
    if r["errors"] or not r["ordersAvailable"]:
        raise ValueError("Incomplete telemetry")
    stations=r["stations"]
    chefs={o["name"]:grid(o) for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"}
    blocked={grid(o) for o in stations if o["kind"]=="ServerAttachStation"}
    xs,zs=zip(*blocked)
    cells={(x,z) for x in range(min(xs)+1,max(xs)) for z in range(min(zs)+1,max(zs))}
    # Two distinct world poses can round to one tile. Keep the exit from it.
    start=chefs[f"Player {player}"]
    partner=chefs[f"Player {3-player}"]
    walk=cells-blocked-({partner} if partner!=start else set())
    boards={grid(o) for o in stations if o["kind"]=="ServerWorkstation"}
    crates={o["state"]:grid(o) for o in stations if o["kind"]=="ServerPickupItemSpawner"}
    empty={grid(o) for o in stations if o["kind"]=="ServerAttachStation" and o["state"]=="empty"}
    inventory=[]
    for p in available_plates(r,w):
        if len(p["contents"])==1:
            inventory.append((p["contents"][0]["name"],"plated",p["id"]))
    for o in w["objects"]:
        if o["kind"]!="ServerCarryableItem":
            continue
        name=o["name"]
        if name.startswith("Chopped"):
            inventory.append((name[7:],"cut",o["id"]))
        elif name in crates:
            stage="on_board" if grid(o) in boards and o["parent"]=="AttachPoint" else "raw_visible"
            inventory.append((name,stage,o["id"]))
    orders=[]
    for ticket in sorted(r["orders"],key=lambda t:int(t["id"])):
        recipe=ticket["recipe"]
        veg=single_cut(recipe)
        if veg not in crates:
            veg=None
        item=next((i for i in inventory if i[0]==veg),None)
        if item:
            inventory.remove(item)
        orders.append((ticket["id"],recipe,item or ("fetch" if veg else "unsupported")))
    plate_cells={p["id"]:grid(p) for p in plates(r) if not p["contents"] and grid(p) in blocked
                 and any(o["id"]==p["id"] and o["kind"]=="ServerCarryableItem" and o["parent"] in ("AttachPoint","StackAttachment") for o in w["objects"])}
    plate_cells=accessible_plates(plate_cells,{p["id"]:p["contents"] for p in plates(r)},w["objects"])
    serving=next((grid(o) for o in stations if o["kind"]=="ServerPlateStation"),None)
    counters={grid(o) for o in w["objects"] if o["kind"]=="ServerCarryableItem" and o["parent"] in ("AttachPoint","StackAttachment") and grid(o) in blocked}
    routes={str(p):path(chefs[f"Player {player}"],p,walk) for p in sorted(boards|set(crates.values())|set(plate_cells.values())|counters|({serving} if serving else set()))}
    return dict(walkable=sorted(walk),blocked=sorted(blocked),serving=serving,empty_plates=plate_cells,contents={p["id"]:[v["name"] for v in p["contents"]] for p in plates(r)},boards=sorted(boards),seconds=r["timeLeft"],orders=orders,crates=crates,empty_boards=sorted(boards & empty),routes=routes)


if __name__=="__main__":
    import json
    print(json.dumps(analyze(*paired()),indent=2))

