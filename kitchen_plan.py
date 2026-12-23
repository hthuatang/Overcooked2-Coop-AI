"""Scene-independent recipe compiler and inventory-aware task preview. No input."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import re
from oc2_state.order_preview import plates


@dataclass(frozen=True)
class Node:
    name: str
    step: str
    children: tuple
    optional: bool


def parse(recipe):
    tokens = iter(re.findall(r"[^(),]+|[(),]", recipe))
    def read(label, depth):
        if depth > 7 or not label or label in ("(",")",","):
            raise ValueError("invalid recipe tree")
        label = label.strip()
        value, sep, step = label.removeprefix("?").partition("@")
        if not value or (sep and not step):
            raise ValueError("unknown recipe node")
        children = []
        token = next(tokens,None)
        if token == "(":
            while True:
                child, token = read(next(tokens,None), depth+1)
                children.append(child)
                if token == ")":
                    break
                if token != ",":
                    raise ValueError("unclosed recipe")
            token = next(tokens,None)
        return Node(value,step,tuple(children),label.startswith("?")), token
    root, extra = read(next(tokens,None),0)
    if extra or root.optional:
        raise ValueError("invalid recipe root")
    return root


# Observed ingredient mechanics when the plugin omits preparation on leaf nodes.
CUT = {"Lettuce","Tomato","Cucumber","SushiFish","SushiPrawn"}
DIRECT = {"Seaweed"}
POT_INPUTS = {"SushiRice"}
STEPS = {"pot":"boil","chop":"chop","cut":"chop","boil":"boil","fry":"fry","steam":"steam","bake":"bake",
         "assemble":"combine","combine":"combine"}


def operation(step):
    return STEPS.get(step.lower(),"unknown:"+step)


def single_cut(recipe):
    root = parse(recipe)
    if len(root.children)!=1 or root.step:
        return None
    leaf=root.children[0]
    if leaf.children or leaf.optional or leaf.name not in CUT:
        return None
    if leaf.step and operation(leaf.step)!="chop":
        return None
    return leaf.name


def requirement(n):
    if not n.step and not n.children and n.name in CUT|DIRECT:
        return ("plain",n.name)
    if operation(n.step)=="boil" and len(n.children)==1:
        child=n.children[0]
        if child.name in POT_INPUTS and not (child.children or child.optional or child.step):
            return ("boil",child.name)
    if operation(n.step)=="chop" and not n.children:
        return ("plain",n.name)


def plated(part):
    if part["name"] in POT_INPUTS and "CookedCompositeAssembledNode:Cooked" in part.get("path","").split("/"):
        return ("boil",part["name"])
    return ("plain",part["name"])


def available_plates(r,w):
    # During delivery the ticket can disappear one frame before the dish.
    hatches=[s["position"] for s in r["stations"] if s["kind"]=="ServerPlateStation"]
    submitted={o["id"] for o in w["objects"] if o["kind"]=="ServerCarryableItem"
               and o.get("parent","").endswith("_Rigidbody")
               and any(all(abs(o["position"][k]-h[k])<.2 for k in "xz") for h in hatches)}
    return [p for p in plates(r) if p["id"] not in submitted]


def plan(r,w):
    if (r["sequence"],r["scene"])!=(w["sequence"],w["scene"]) or r["errors"] or not r["ordersAvailable"]:
        raise ValueError("unmatched or incomplete telemetry")
    stations=defaultdict(list)
    for obj in r["stations"]:
        stations[obj["kind"]].append((obj["id"],obj["position"],obj.get("state","")))
    crates={s[2] for s in stations["ServerPickupItemSpawner"]}
    stock=defaultdict(list)
    for o in w["objects"]:
        if o["kind"]=="ServerCarryableItem":
            stock[o["name"]].append(o["id"])
    dishes={p["id"]:Counter(map(plated,p["contents"])) for p in available_plates(r,w) if p["contents"]}
    handlers={s["id"]:s for s in r["stations"] if s["kind"]=="ServerCookingHandler"}
    cooking=defaultdict(list)
    for s in r["stations"]:
        if s["kind"]!="ServerIngredientContainer" or s["id"] not in handlers:
            continue
        ingredients=[p["name"] for p in s.get("contents") or []]
        if len(ingredients)!=1 or ingredients[0] not in POT_INPUTS:
            continue
        handler=handlers[s["id"]]
        if handler["state"] in ("Completed","OverDoing","Progressing"):
            cooking[("boil",ingredients[0])].append((handler["state"]!="Progressing",handler["progress"],s["id"]))
    for vessels in cooking.values():
        vessels.sort()
    tasks=[]
    issues=[]
    # Emergency tasks have no ticket. One extinguisher handles one fire at a time.
    fires=[s for s in r["stations"] if s["kind"]=="ServerFlammable" and s["state"]=="onFire"]
    tools={s[0] for s in stations["ServerFireExtinguishSpray"]}
    visible=[o for o in w["objects"] if o["kind"]=="ServerCarryableItem" and o["id"] in tools
             and o["parent"] in ("Attachment","AttachPoint")]
    if fires:
        if not visible:
            issues.append((None,"fire: no accessible extinguisher",[s["id"] for s in fires]))
        else:
            tool=min(visible,key=lambda o:o["parent"]!="Attachment")
            if tool["parent"]!="Attachment":
                tasks.append(dict(id=0,order=None,action="take_extinguisher",target=tool["id"],
                                  after=[],source=tool["id"]))
            for fire in sorted(fires,key=lambda s:-s["progress"]):
                tasks.append(dict(id=len(tasks),order=None,action="extinguish",target=fire["id"],
                                  after=[len(tasks)-1] if tasks else [],source=tool["id"],
                                  strength=fire["progress"],interaction="use"))
    else:
        for ident,handler in handlers.items():
            if handler["state"]=="Ruined":
                tasks.append(dict(id=len(tasks),order=None,action="discard_ruined",target=ident,
                                  after=[],source=ident))
    for ticket in sorted(r["orders"],key=lambda t:int(t["id"])):
        oid=ticket["id"]
        try:
            root=parse(ticket["recipe"])
        except ValueError as exc:
            issues.append((oid,str(exc),ticket["recipe"]))
            continue

        def add(action,target,deps=(),source=None):
            idx=len(tasks)
            tasks.append(dict(id=idx,order=oid,action=action,target=target,
                              after=list(deps),source=source))
            if action.startswith("unknown:"):
                issues.append((oid,action,target))
            return idx

        need=Counter(requirement(n) for n in root.children if not n.optional)
        flat=not root.step and None not in need
        fits=[i for i,c in dishes.items() if flat and not c-need]
        plate=max(fits,key=lambda i:sum(dishes[i].values()),default=None)
        used=dishes.pop(plate) if plate is not None else Counter()

        def build(n, cooking_input=False):
            if vessels:=cooking.get(requirement(n)):
                done,_,pot=vessels.pop()
                return add("remove_pot" if done else "monitor_cooking",n.name,source=pot)
            # An explicit cut wrapper supplies the preparation of its raw leaf.
            if operation(n.step)=="chop" and len(n.children)==1:
                leaf=n.children[0]
                if not (leaf.optional or leaf.children or leaf.step):
                    return build(Node(leaf.name,n.step,(),False))
            if n.children:
                deps=[build(child,bool(n.step)) for child in n.children if not child.optional]
                if not deps:
                    return add("unknown:composition",n.name)
                return add(operation(n.step) if n.step else "combine",n.name,deps)
            action=operation(n.step) if n.step else ("chop" if n.name in CUT else "unknown:prep")
            if action=="chop" and stock["Chopped"+n.name]:
                return add("collect",n.name,source=stock["Chopped"+n.name].pop())
            if stock[n.name]:
                raw=add("collect",n.name,source=stock[n.name].pop())
            elif n.name in crates:
                raw=add("fetch",n.name)
            else:
                raw=add("unknown:source",n.name)
            if not n.step and (n.name in DIRECT or (cooking_input and n.name in POT_INPUTS)):
                return raw
            return add(action,n.name,[raw])

        pending=[]
        for n in root.children if root.children and not root.step else (root,):
            if n.optional:
                continue
            key=requirement(n)
            if used[key]:
                used[key]-=1
            else:
                pending.append(build(n))
        if pending:
            pending=[add("plate",root.name,pending,plate)]
        elif plate is None:
            issues.append((oid,"empty recipe"))
            continue
        add("serve",root.name,pending,plate)
    ready=[t["id"] for t in tasks if not t["after"] and not t["action"].startswith("unknown:")
           and (not fires or t["order"] is None)
           and (t["action"]!="serve" or t["order"]==min(r["orders"],key=lambda x:int(x["id"]))["id"])]
    return dict(scene=r["scene"],sequence=r["sequence"],stations=dict(stations),emergency=bool(fires),ready=ready,
                tasks=tasks,issues=issues)
