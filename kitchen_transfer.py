"""Plate a held cooked ingredient and return its pot to an empty stove."""
import time
from sushi_motion import walk_keys
from kitchen_cook import selected, paired, plan, held, move, hold_key, game_window, player2_key, grid
from kitchen_plan import available_plates, plated
from kitchen_routes import floor, approach


def transfer(u,window):
    phase="pour"
    turned=False
    pot=plate=stove=None
    for _ in range(50):
        r,w=paired()
        if u.GetForegroundWindow()!=window or r["timeLeft"]<=0:
            raise SystemExit("Inactive")
        report=plan(r,w)
        if report["emergency"]:
            raise SystemExit("Fire")
        p,q=sorted([o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"],key=lambda o:o["name"])
        items=[o for o in w["objects"] if o["kind"]=="ServerCarryableItem"]
        hand=next((o for o in items if held(q,o)),None)
        stations=r["stations"]
        if not pot:
            if not hand:raise SystemExit("No held pot")
            pot=hand["id"]
        vessel=next(s for s in stations if s["id"]==pot and s["kind"]=="ServerIngredientContainer")
        if phase=="pour" and vessel.get("contents")==[] and any(
                s["kind"]=="ServerCookableContainer" and s["id"]==pot for s in stations):
            phase="return"
        dishes=available_plates(r,w)
        if phase=="check":
            if not hand and grid(vessel)==grid(stove) and any(o["id"]==pot and o["parent"]=="AttachPoint" for o in items):
                print("Confirmed return",pot,stove["id"])
                return
            raise SystemExit("Return unconfirmed")
        if not hand or hand["id"]!=pot:
            raise SystemExit("Lost pot")
        if phase=="verify":
            if vessel.get("contents")!=[] or not any(d["id"]==plate and list(map(plated,d["contents"]))==[("boil","SushiRice")] for d in dishes):
                raise SystemExit("Transfer unconfirmed")
            print("Confirmed cooked rice",plate)
            phase="return"
        if phase=="pour":
            if not any(t["action"]=="remove_pot" and t["source"]==pot for t in report["tasks"]):
                raise SystemExit("No matching completed pot")
            targets=[d for d in dishes if not d["contents"] and any(o["id"]==d["id"] and o["parent"]=="AttachPoint" for o in items)]
        else:
            empty={grid(s) for s in stations if s["kind"]=="ServerAttachStation" and s["state"]=="empty"}
            targets=[s for s in stations if s["kind"]=="ServerCookingStation" and grid(s) in empty]
        walk=floor(r,q,[p])
        choices=[(len(path),s["id"],s,path,face) for s in targets if (route:=approach(grid(q),s,walk)) for path,face in [route]]
        if not choices and not turned and grid(vessel)!=grid(q):
            # A held pot can occupy the next physics sample. Turn into an
            # adjacent counter, then resample without overriding collision data.
            x,z=grid(q)
            for s in stations:
                i,j=grid(s)
                if s["kind"]=="ServerAttachStation" and abs(i-x)+abs(j-z)==1:
                    hold_key(u,window,*player2_key((i-x,z-j)),.07)
                    turned=True
                    break
            if turned:continue
        if not choices:raise SystemExit("No reachable target")
        _,ident,target,path,face=min(choices)
        step=move(q,path)
        if step:
            key,duration=step
            walk_keys(u,window,key,duration)
            continue
        ids={ident}|{s["id"] for s in stations if s["kind"]=="ServerAttachStation" and grid(s)==grid(target)}
        if not selected(r,q,ids,"placement"):
            hold_key(u,window,*player2_key(face),.06)
            continue
        if phase=="pour":
            plate=ident
            phase="verify"
        else:
            stove=target
            phase="check"
        hold_key(u,window,*player2_key("interact",interaction="pickup_or_drop"),.14)
    raise SystemExit("Movement limit")


if __name__=="__main__":
    for _ in range(60):
        try:
            controls=game_window(delay=0)
        except SystemExit:
            time.sleep(.6)
            continue
        transfer(*controls)
        break
    else:
        raise SystemExit("Focus timeout")
