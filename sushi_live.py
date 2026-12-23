"""1-1 single-station navigation with feedback and explicit interaction modes."""
import argparse
import time
from sushi_dash import dash
from math import hypot
from sushi_preview import analyze,paired,grid,STEP
from kitchen_live import pos,held,hold_key,player2_key,game_window,stride


def sample():
    return perspective(*paired())


def perspective(r,w,player=2):
    a=analyze(r,w,player)
    chefs={o["name"]:o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"}
    if len(chefs)!=2 or a["seconds"]<=0:
        raise SystemExit("Inactive kitchen")
    station=next(o for o in r["stations"] if o["kind"]=="ServerPlateStation")
    a["serve_id"]=station["id"]
    a["serve_pos"]=pos(station)
    a["sequence"]=r["sequence"]
    a["spare"]={grid(o) for o in r["stations"] if o["kind"]=="ServerAttachStation"
                and o["state"]=="empty" and o["name"].startswith("countertop_01_standard")}
    a["targets"]={o["id"]:grid(o) for o in r["stations"] if o["kind"]=="ServerAttachStation"}
    a["p1"]=chefs[f"Player {3-player}"]
    a["partner"]=pos(a["p1"])
    c=chefs[f"Player {player}"]
    items=[o for o in w["objects"] if o["kind"]=="ServerCarryableItem"]
    print(f"P{player}",*[round(v,2) for v in pos(c)],"held",[o["name"] for o in items if held(c,o)],flush=True)
    return a,c,items


def motion(c,route,goal):
    x,z=pos(c)
    gx,gz=goal
    i,j=route[0]
    if len(route)>1:
        di,dj=route[1][0]-i,route[1][1]-j
        end=route[1]
        for p in route[2:]:
            if p!=(end[0]+di,end[1]+dj): break
            end=p
        if di and abs(j*STEP-z)>.24:
            return (0,-1 if j*STEP>z else 1),stride(abs(j*STEP-z))
        if dj and abs(i*STEP-x)>.24:
            return (1 if i*STEP>x else -1,0),stride(abs(i*STEP-x))
        distance=abs(end[0]*STEP-x) if di else abs(end[1]*STEP-z)
        # Continue into the interaction radius only on a head-on approach.
        if end==route[-1] and (end[0]+di,end[1]+dj)==goal:
            distance+=.32
        return (di,-dj),stride(distance)
    dx,dz=gx*STEP-x,gz*STEP-z
    if gx==i and abs(dx)>.23:
        return (1 if dx>0 else -1,0),stride(abs(dx))
    if gz==j and abs(dz)>.23:
        return (0,-1 if dz>0 else 1),stride(abs(dz))
    if hypot(dx,dz)>1.22 or c["forward"]["x"]*(gx-i)+c["forward"]["z"]*(gz-j)<.85:
        return (gx-i,j-gz),.13
    return None


def dash_time(c,route,key,duration,partner,elapsed):
    # Require a straight unobstructed run and leave room to brake.
    if elapsed<3 or len(route)<6 or sum(map(abs,key))!=1 or duration<.91:
        return None
    x,z=pos(c)
    i,j=route[0]
    dx,dz=key[0],-key[1]
    if abs((z-j*STEP)*dx-(x-i*STEP)*dz)>.24:
        return None
    if any(route[k]!=(i+k*dx,j+k*dz) for k in range(1,6)):
        return None
    px,pz=partner
    if abs((pz-z)*dx-(px-x)*dz)<1.8 and -1.3<(px-x)*dx+(pz-z)*dz<duration*6.1+1.8:
        return None
    return duration-(1.93+.25)/6.1


def visit(mode,ingredient,side=None):
    u,w=game_window(6)
    a,c,items=sample()
    if mode=="carry":
        if not a["empty_boards"]: raise SystemExit("No free board")
        center=sum(x for x,z in a["crates"].values())/len(a["crates"])
        goal=min((b for b in a["empty_boards"] if a["routes"][str(b)] and (not side or (b[0]<center)==(side=="left"))),key=lambda b:len(a["routes"][str(b)]),default=None)
    elif mode=="fetch":
        goal=a["crates"][ingredient]
    else:
        goal=next((grid(o) for o in items if o["name"]==ingredient and o["parent"]=="AttachPoint"
                   and grid(o) in a["boards"]),None)
    if goal is None: raise SystemExit("No ingredient on board")
    last_dash=float("-inf")
    for _ in range(18):
        if mode=="carry":
            if goal not in a["empty_boards"] or not any(held(c,o) and o["name"]==ingredient for o in items):
                raise SystemExit("Board or held item changed")
        elif any(held(c,o) for o in items): raise SystemExit("Need empty hands")
        route=a["routes"].get(str(goal))
        if not route: raise SystemExit("No route")
        move=motion(c,route,goal)
        if move is None: break
        key,duration=move
        print("move",key,round(duration,2),flush=True)
        pulse=dash_time(c,route,key,duration,a["partner"],time.monotonic()-last_dash)
        if pulse is None:
            hold_key(u,w,*player2_key(key),duration)
        else:
            print("dash",key,round(pulse,2),flush=True)
            dash(u,w,key,pulse)
            last_dash=time.monotonic()
        a,c,items=sample()
    else: raise SystemExit("Movement limit")
    print("Facing",goal,flush=True)
    if mode in ("approach","carry"): return
    if mode=="chop" and not any(o["name"]==ingredient and grid(o)==goal and o["parent"]=="AttachPoint" for o in items):
        raise SystemExit("Board changed")
    hold_key(u,w,*player2_key("interact",interaction="chop" if mode=="chop" else "pickup_or_drop"),.15)
    for _ in range(7):
        a,c,items=sample()
        for o in items:
            if (mode=="fetch" and o["name"]==ingredient and held(c,o)) or (mode=="chop" and o["name"]=="Chopped"+ingredient and grid(o)==goal and o["parent"]=="AttachPoint"):
                print("Confirmed",o["name"],o["id"])
                return
    raise SystemExit("Interaction unconfirmed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["approach","chop","fetch","carry"])
    parser.add_argument("--ingredient",choices=["SushiFish","SushiPrawn"],default="SushiFish")
    parser.add_argument("--side",choices=["left","right"])
    args=parser.parse_args()
    visit(args.mode,args.ingredient,args.side)

