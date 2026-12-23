"""Feedback controller. Recipe and geometry come from paired live telemetry."""
import time
import threading
import json
from pathlib import Path
from dataclasses import dataclass
from kitchen_deadlines import stove_plan
from kitchen_routes import approach, floor, unblock
from concurrent.futures import ThreadPoolExecutor
from kitchen_allocation import Allocation, policies
from sushi_dual import Frames, Controls, Guard, load_agent

fast_port=threading.Lock()
from kitchen_cook import selected, paired, plan, candidates, game_window, held, move, hold_key, player2_key, grid
from kitchen_cook import matches_target
from sushi_motion import walk_keys
from sushi_live import dash_time, dash, pos
from sushi_serve import approach_selected

FIELDS={"fetch":"pickup","pickup":"pickup","chop":"interact","plate":"placement",
        "place":"placement","fill_plate":"placement","load_pot":"placement","return":"placement","serve":"placement"}


@dataclass(frozen=True)
class PrepWindow:
    seconds: float

    def fits(self, route, work_seconds):
        # Approximate travel plus one telemetry cycle for each interaction.
        travel = (len(route["path"]) - 1) * .32
        return travel + work_seconds + 1 <= self.seconds


def prep_priority(task, route, tasks, window, empty_pot):
    action = route["action"]
    if task["action"] == "remove_pot":
        return -3
    if action=="plate":
        return -1
    if action in ("place", "load_pot"):
        return -1
    if action == "chop":
        return 2 if window.fits(route, 1.5) else None
    if action not in ("fetch", "pickup") or task["action"] not in ("fetch", "collect"):
        return None
    steps = {t["action"] for t in tasks if task["id"] in t["after"]}
    if "boil" in steps:
        if empty_pot and window.fits(route, 3):
            return 2
    elif "chop" in steps and window.fits(route, 4):
        return 2
    elif "plate" in steps and window.fits(route, 2 if action=="fetch" else 1):
        return 3
    return None


def decide(r,w,player=2,team=None,dual=False):
    report=plan(r,w)
    if report["emergency"]:
        routes=candidates(r,w,report,player)
        rescue=[v for v in routes if v["action"] in ("pickup","extinguish","place")]
        return min(rescue,key=lambda v:(v["action"]=="place",len(v["path"])),default=None)
    routes=candidates(r,w,report,player)
    handoff=next((v for v in routes if v.get("handoff")),None)
    if handoff:
        return handoff
    delivery=next((v for v in routes if v["action"]=="serve"),None)
    if delivery:
        _,margin=stove_plan(r,w,report,player,dual,delivery)
        if margin is None or margin>=0:
            return delivery
    rescue,slack=stove_plan(r,w,report,player,dual)
    if dual and slack is not None:
        heat=[(s["id"],s["state"],round(s["progress"],2)) for s in r["stations"]
              if s["kind"]=="ServerCookingHandler" and s["progress"]>0]
        print("Stoves",r["sequence"],player,heat,"slack",round(slack,2),
              "intervene",bool(rescue and slack<=1.5),flush=True)
    if rescue and slack<=1.5:
        return rescue
    if not r["orders"]:
        return None
    head=min(r["orders"],key=lambda t:int(t["id"]))["id"]
    if any(issue[0]==head for issue in report["issues"]):
        return None
    options=[]
    orders=sorted(r["orders"],key=lambda t:int(t["id"]))
    following=orders[1]["id"] if len(orders)>1 else None
    stoves={grid(s) for s in r["stations"] if s["kind"]=="ServerCookingStation"}
    pots={s["id"] for s in r["stations"] if s["kind"]=="ServerCookableContainer"}
    empty_pot=any(s["id"] in pots and s["kind"]=="ServerIngredientContainer" and
                  s.get("contents")==[] and grid(s) in stoves for s in r["stations"])
    budget=min(r.get("timeLeft",150),orders[0].get("remaining",150),
               slack if slack is not None else 5)
    window=PrepWindow(budget)
    if slack is not None and slack<5:
        empty_pot=False
    for v in routes:
        if slack is not None and slack<5 and v["action"]=="load_pot":
            continue
        task=report["tasks"][v["task"]] if v["task"] is not None else None
        if (dual and task and task["action"]=="remove_pot" and v["action"]=="pickup"
                and rescue and rescue["action"]=="pickup" and rescue["station"]!=v["station"]):
            continue
        if task and task["order"]!=head:
            if task["order"]==following:
                rank=prep_priority(task,v,report["tasks"],window,empty_pot)
                if rank is not None:
                    options.append(((rank,len(v["path"]),v["station"]),v,task))
            continue
        if v["action"] not in FIELDS and v["action"] not in ("yield_pot","approach_pot","watch_pot"):continue
        # Prioritise cooked vessels and work in progress, then minimise travel.
        priority=0 if not task or task["action"] in ("remove_pot","serve") else 1
        if task and task["action"]=="remove_pot":priority=-4
        if task and task["action"]=="serve":priority=-2
        if task and task["action"]=="plate" and v["action"]=="pickup":
            priority=3 if v.get("early_plate") else -2
        options.append(((priority,len(v["path"]),v["station"]),v,task))
    if not any(task or v["action"]=="return" for _,v,task in options):
        cooking=next((t for t in report["tasks"] if t["order"]==head
                      and t["action"]=="monitor_cooking"),None)
        if cooking:
            chefs=sorted((o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser"),
                         key=lambda o:o["name"])
            pot=next((o for o in w["objects"] if o["id"]==cooking["source"]),None)
            approaches=[]
            plate_ids={t["source"] for t in report["tasks"] if t["action"]=="plate"
                       and t["after"]==[cooking["id"]]}
            carrying_plate=any(o["id"] in plate_ids and o.get("parent")=="Attachment"
                               for o in w["objects"])
            for index,chef in enumerate(chefs):
                if carrying_plate or not pot or any(o["kind"]=="ServerCarryableItem" and held(chef,o) for o in w["objects"]):
                    continue
                route=approach(grid(chef),pot,floor(r,chef,[chefs[1-index]]))
                if route:
                    approaches.append((len(route[0]),index+1,route))
            if approaches:
                length,watcher,(path,face)=min(approaches)
                if watcher==player:
                    choice=dict(task=cooking["id"],action="approach_pot" if length>1 else "watch_pot",station=pot["id"],path=path,face=face)
                    options.append(((2,length,pot["id"]),choice,cooking))
    if team is not None:
        return team.select(r,w,player,options)
    return min(options,key=lambda x:x[0])[1] if options else None


def targets(r,w,choice):
    station=choice["station"]
    obj=next(o for o in r["stations"]+w["objects"] if o["id"]==station)
    return {station}|{s["id"] for s in r["stations"] if s["kind"] in
            ("ServerAttachStation","ServerWorkstation","ServerCookingStation") and grid(s)==grid(obj)}


def retry_along_route(path,step):
    x,z=path[0]
    dx,dz=path[1][0]-x,z-path[1][1]
    key,_=step
    if not dx*dz and key[0]*dx+key[1]*dz==0:
        return (dx,dz),.15
    return step


def run(u,window,deliver=False,player=2,team=None,read=paired,dual=False):
    last_dash=-100
    first=None
    previous=None
    repeated=0
    last_position=None
    handoff_pending=False
    captured=None
    idle=0
    while True:
        r,w=read()
        if u.GetForegroundWindow()!=window or r["timeLeft"]<=0 or r["errors"] or not r["ordersAvailable"]:
            raise SystemExit("Inactive")
        if first is None:
            if not r["orders"]:return
            first=(r["scene"],min(r["orders"],key=lambda t:int(t["id"]))["id"])
        if first[0]!=r["scene"]:return
        if not any(t["id"]==first[1] for t in r["orders"]):
            print("Ticket left queue",first)
            if not deliver:return
            if not r["orders"]:continue
            first=(r["scene"],min(r["orders"],key=lambda t:int(t["id"]))["id"])
            idle=0
            previous=None
        chef=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o["name"]==f"Player {player}")
        hand=next((o for o in w["objects"] if o["kind"]=="ServerCarryableItem" and held(chef,o)),None)
        if handoff_pending:
            handoff_pending=False
            if not hand and not any(s.get("state")=="onFire" for s in r["stations"]):
                route=unblock(r,w,chef)
                if route:
                    walk_keys(u,window,*move(chef,route))
                    continue
        choice=decide(r,w,player,team,dual)
        if choice is None and hand and idle>=2:
            report=plan(r,w)
            if not report["emergency"]:
                places=[v for v in candidates(r,w,report,player,free_hand=True)
                        if v["action"]=="place" and v["task"] is None]
                choice=min(places,key=lambda v:len(v["path"]),default=None)
        print(f"P{player} {r['sequence']} {grid(chef)} {hand and hand['name']} {choice}",flush=True)
        if not choice:
            idle+=1
            if idle==3:
                folder=Path("session_logs")
                folder.mkdir(exist_ok=True)
                (folder/f"blocked-p{player}.json").write_text(json.dumps([r,w]),encoding="utf8")
            if not hand and idle>=2:
                route=unblock(r,w,chef)
                if route:
                    walk_keys(u,window,*move(chef,route))
                    continue
            if idle==2 and hand and grid(hand)!=grid(chef):
                x,z=grid(chef)
                for s in r["stations"]:
                    i,j=grid(s)
                    if s["kind"]=="ServerAttachStation" and abs(i-x)+abs(j-z)==1:
                        hold_key(u,window,*player2_key((i-x,z-j)),.07)
                        break
            if not dual and idle>30 and (not deliver or hand):
                raise SystemExit("No available work")
            continue
        idle=0
        action=choice["action"]
        if not deliver and (action=="serve" or (action=="pickup" and
                any(t["action"]=="serve" and t["source"]==choice["station"] for t in plan(r,w)["tasks"]))):
            print("Ready to serve",first)
            return
        step=move(chef,choice["path"])
        if action=="watch_pot":continue
        signature=(action,choice["station"],grid(chef),hand and hand["id"])
        repeated=repeated+1 if previous==signature else 0
        previous=signature
        # A wall can prevent centering even when the next route cell is clear.
        stationary=last_position is not None and sum((a-b)**2 for a,b in zip(pos(chef),last_position))<.01
        last_position=pos(chef)
        if step and repeated>=1 and stationary:
            step=retry_along_route(choice["path"],step)
        if repeated>6 and action!="extinguish":
            if not dual:raise SystemExit("No progress")
            peer=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o!=chef)
            cells=floor(r,chef,[peer])
            x,z=grid(chef)
            steps=sorted(p for p in cells if abs(x-p[0])+abs(z-p[1])==1)
            if steps:
                walk_keys(u,window,*move(chef,[grid(chef),steps[(repeated//7-1)%len(steps)]]))
                continue
        if action=="extinguish":
            if step:
                walk_keys(u,window,*step)
            else:
                hold_key(u,window,*player2_key(choice["face"]),.075)
                hold_key(u,window,*player2_key("interact",interaction="chop"),.4)
            continue
        if action in ("approach_pot","yield_pot"):
            if step:walk_keys(u,window,*step)
            continue
        ids=targets(r,w,choice)
        field=FIELDS[action]
        acquired=False
        interaction=(action,choice["station"],hand and hand["id"])
        recent_capture=captured in ((interaction,r["sequence"]),(interaction,r["sequence"]-1))
        near_hatch=False
        if action=="serve":
            hatch=next(s for s in r["stations"] if s["id"]==choice["station"])
            near_hatch=sum((chef["position"][axis]-hatch["position"][axis])**2
                           for axis in ("x","z"))<=1.95**2
        if len(choice["path"])<=2 or recent_capture or near_hatch:
            if not fast_port.acquire(timeout=.18 if action=="serve" else .06):continue
            try:
                acquired=selected(r,chef,ids,field,trace=action=='fetch')
                if near_hatch and not acquired:
                    acquired=selected(r,chef,ids,field)
            finally:
                fast_port.release()
        if acquired:
            mode="chop" if action=="chop" else "pickup_or_drop"
            hold_key(u,window,*player2_key("interact",interaction=mode),.15)
            handoff_pending=choice.get("handoff",False)
            if action=="fetch":print("Fetch key sent",player,r["sequence"],choice["station"],flush=True)
        elif step:
            key,duration=step
            peer=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o["id"]!=chef["id"])
            pulse=dash_time(chef,choice["path"],key,duration,pos(peer),time.monotonic()-last_dash)
            if pulse:
                dash(u,window,key,pulse)
                last_dash=time.monotonic()
            elif not key[0]*key[1] and fast_port.acquire(False):
                try:
                    if approach_selected(u,window,key,duration,lambda p:matches_target(p,r,chef,ids,field)):
                        captured=(interaction,r["sequence"])
                finally:
                    fast_port.release()
            else:
                walk_keys(u,window,key,duration)
        else:
            hold_key(u,window,*player2_key(choice["face"]),.075)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--deliver",action="store_true")
    parser.add_argument("--dual",action="store_true")
    parser.add_argument("--mode",choices=("independent","implicit","explicit"),default="implicit")
    args=parser.parse_args()
    players=(1,2) if args.dual else (2,)
    teams=policies(players,args.mode,load_agent)
    print("Mode",args.mode,"players",players,flush=True)
    frames=Frames()
    guard=Guard()
    for _ in range(90):
        try:
            controls=game_window(delay=0)
        except SystemExit:
            time.sleep(.5)
            continue
        guard.real,window=controls
        guard.active=guard.epoch
        def worker(player):
            try:
                run(Controls(guard,window,player),window,args.deliver,player,teams[player],
                    lambda:frames.raw(player),dual=args.dual)
            finally:
                guard.stop=True
        with ThreadPoolExecutor(max_workers=len(players)) as pool:
            list(pool.map(worker,players))
        break
