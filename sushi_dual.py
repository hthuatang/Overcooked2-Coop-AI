"""Two AI chefs for local 1-1. F8 pause, F9 exit."""
import threading
import time
import logging
import json
from pathlib import Path
from kitchen_plan import plan
from kitchen_routes import candidates
from math import dist
from sushi_live import grid
from sushi_motion import route_to
from concurrent.futures import ThreadPoolExecutor

from sushi_coop import Guard, Partner, load_agent, play, paired
from sushi_live import perspective, game_window

log = logging.getLogger("dual")

P1 = {0x48:0x11, 0x50:0x1F, 0x4B:0x1E, 0x4D:0x20,
      0x36:0x2A, 0x1D:0x1D, 0x38:0x38}


class Controls:
    def __init__(self, guard, window, player):
        self.guard, self.window, self.player = guard, window, player
        self.epoch = guard.epoch

    def GetForegroundWindow(self):
        if self.epoch == self.guard.epoch:
            return self.guard.GetForegroundWindow()

    def translate_key(self, code, flags):
        if not flags & 2 and self.GetForegroundWindow() != self.window:
            raise SystemExit("Focus lost")
        return (P1[code], flags & ~1) if self.player == 1 else (code, flags)

    def SendInput(self, *args):
        return self.guard.SendInput(*args)


class Team:
    def __init__(self):
        self.lock = threading.Lock()
        self.claims = {}
        self.close = None

    def sidestep(self, player, a, c, task, other):
        here, peer = grid(c), grid(a["p1"])
        pair = (here,peer) if player==1 else (peer,here)
        if dist(here,peer)>1.5:
            self.close=None
            return task
        now=time.monotonic()
        if not self.close or self.close[0]!=pair:
            self.close=(pair,now)
        if now-self.close[1]<1.6 or not other or other[0]=="stage":
            return task
        if task and task[0] in ("serve","chop"):
            return task
        if task and player==1 and other[0] not in ("serve","chop"):
            return task
        # Move aside only if the first step increases clearance.
        candidates=[]
        for g in a["walkable"]:
            if not 1.5<=dist(g,here)<=2.5:continue
            path=route_to(here,g,a["walkable"])
            if path and len(path)>1 and dist(path[1],peer)>dist(here,peer):
                candidates.append((len(path),-dist(path[1],other[1]),g))
        return ("stage",min(candidates)[2],None,"yield") if candidates else task

    def decide(self, player, policy, frame, opening):
        a, c, items = frame
        a = dict(a, coordinated=True)
        with self.lock:
            other = self.claims.get(3-player)
            previous = self.claims.get(player)
            if previous and previous[0]=="fetch":
                a["preferred_fetch"]=previous[2]
            orders=a["orders"]
            if other and other[0]=="serve" and orders and other[2]==orders[0][0]:
                a["next_dish"]=orders[1][1] if len(orders)>1 else None
                a["delivery_busy"]=True
            view = a
            if other:
                action, goal, ident, raw = other
                if action == "fetch":
                    # Distinct orders may use the same dispenser.
                    view = dict(a, reserved_fetch=ident)
                elif action!="stage":
                    routes = a["routes"].copy()
                    routes.pop(str(goal), None)
                    view = dict(a, routes=routes, spare=a["spare"]-{goal})
            task = policy((view,c,items), opening)
            if task and other and task[1]==other[1] and task[0] not in ("fetch","stage") and other[0]!="stage":
                task = None
            task=self.sidestep(player,a,c,task,other)
            self.claims[player] = task
            return task

    def release(self, player):
        with self.lock:
            self.close=None
            self.claims.pop(player,None)


class Frames:
    """Only one reader binds the two snapshot ports. Never reuse a stale frame."""
    def __init__(self):
        self.lock = threading.Lock()
        self.latest = None
        self.seen = {}
        self.signature = None
        self.saved = 0

    def observe(self,r,w):
        if not r["ordersAvailable"] or (not r["orders"] and not any(
                s["kind"]=="ServerFlammable" for s in r["stations"])):
            self.signature=None
            return
        report=plan(r,w)
        report["routes"]={p:candidates(r,w,report,p) for p in (1,2)}
        signature=(r["scene"],[(t["id"],t["recipe"]) for t in r["orders"]],
                   [(s["id"],s.get("state"),s.get("contents"),round(s.get("progress",-1),1))
                    for s in r["stations"] if s["kind"] in ("ServerCookingHandler",
                    "ServerIngredientContainer","ServerCookingStation","ServerFlammable")])
        signature+=(report["tasks"],r.get("floorMask"),report["routes"])
        if signature==self.signature:
            return
        self.signature=signature
        log.info("Observe %s seq=%s ready=%s issues=%s",r["scene"],r["sequence"],
                 [report["tasks"][i]["action"] for i in report["ready"]],report["issues"])
        folder=Path("session_logs/live_observations")
        folder.mkdir(parents=True,exist_ok=True)
        dest=folder/f"slot-{self.saved%240:03}.json"
        tmp=dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(frames=[r,w],plan=report)),encoding="utf8")
        tmp.replace(dest)
        self.saved+=1

    def raw(self, player, observe=False):
        with self.lock:
            if (self.latest is None or self.seen.get(player)==self.latest[0]["sequence"]
                    or time.monotonic()-self.stamp > .075):
                self.latest = paired()
                self.stamp = time.monotonic()
                if observe and self.latest[0]["scene"]!="s_sushi_1_1":
                    self.observe(*self.latest)
            r,w = self.latest
            self.seen[player] = r["sequence"]
        return r,w

    def read(self, player):
        r,w=self.raw(player,observe=True)
        if r["scene"]!="s_sushi_1_1" or not r["orders"] or r["timeLeft"]<=0:
            raise SystemExit("Inactive kitchen")
        return perspective(r,w,player)


def run(player, agent, guard, frames, team):
    status = None
    while not guard.stop:
        if guard.paused:
            time.sleep(.1)
            continue
        try:
            frames.read(player)
            real, window = game_window(delay=0)
            guard.real = real
            guard.active = guard.epoch
            controls = Controls(guard,window,player)
            partner = Partner(agent)
            def decide(frame, opening):
                task = team.decide(player, partner, frame, opening)
                if task != getattr(decide,"last",None):
                    log.info("P%s seq=%s task=%s",player,frame[0]["sequence"],task)
                    decide.last = task
                if task is None and time.monotonic()-getattr(decide,"wait_log",0)>2:
                    a,c,_=frame
                    log.info("P%s wait pos=%s partner=%s plates=%s routes=%s",player,
                             c["position"],a["partner"],a["empty_plates"],
                             sum(bool(route) for route in a["routes"].values()))
                    decide.wait_log=time.monotonic()
                return task
            status = None
            play(controls=(controls,window),policy=decide,sample=lambda:frames.read(player))
        except (SystemExit, ValueError, KeyError, OSError) as exc:
            if str(exc)!=status:
                status = str(exc)
                print("Standby",player,status,flush=True)
        finally:
            team.release(player)
        time.sleep(.25)


def main():
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(message)s")
    agents = [load_agent(),load_agent()]
    guard, frames, team = Guard(), Frames(), Team()
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(run,p,agents[p-1],guard,frames,team) for p in (1,2)]
        try:
            while not guard.stop:
                for job in jobs:
                    if job.done():
                        job.result()
                        return
                time.sleep(.1)
        finally:
            guard.stop = True


if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--observe"]:
        logging.basicConfig(level=logging.INFO)
        frames=Frames()
        while True:
            try:
                frames.observe(*paired())
            except (ValueError,KeyError,OSError) as exc:
                log.warning("No valid frame: %s",exc)
                time.sleep(.5)
    elif sys.argv[1:]:
        raise SystemExit("Usage: python sushi_dual.py [--observe]")
    else:
        main()
