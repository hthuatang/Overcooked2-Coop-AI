"""1-1 co-op. F8 pause/resume, F9 exit. No input outside the verified game."""
import time
import threading
import ctypes
from math import dist
from types import SimpleNamespace
from demo_player2 import load_agent
from sushi_auto import choose,play,carrying,grid
from kitchen_live import held,pos
from oc2_state.order_preview import paired
from sushi_motion import route_to


def can_serve(a,ticket):
    return bool(a["orders"] and ticket in a["orders"] and
                (ticket==a["orders"][0] or 0<a["seconds"]<=5))


class Partner:
    def __init__(self,agent):
        self.agent=agent
        self.previous=None
        self.last=None
        self.shortage=None

    def release_ticket(self,a,hand):
        orders=a["orders"]
        stage=orders[0][2] if orders else None
        if (not isinstance(stage,tuple) or stage[1]!="cut" or not a["contents"]
                or a["empty_plates"] or any(not dish for dish in a["contents"].values())):
            self.shortage=None
            return None
        now=time.monotonic()
        if not self.shortage or self.shortage[0]!=orders[0][0]:
            self.shortage=(orders[0][0],now)
        if now-self.shortage[1]<4:
            return None
        return next((t for t in orders[1:] if isinstance(t[2],tuple)
                     and t[2][1]=="plated" and (not hand or t[2][2]!=hand["id"])),None)

    def __call__(self,frame,opening):
        a,c,items=frame
        p=a["partner"]
        hand=next((o for o in items if held(a["p1"],o)),None)
        name=hand["name"] if hand else ""
        if self.last!=a["sequence"]:
            if self.previous:
                old,where=self.previous
                events=[]
                if name!=old:
                    if name in a["crates"]: events=["pickup_onion"]
                    elif "plate" in name.lower() or name.startswith("Chopped"): events=["pickup_dish"]
                self.agent.estimator.observe(events,dist(where,p)>.2)
            self.last=a["sequence"]
            self.previous=name,p
        belief=self.agent.belief()
        coordinated=a.get("coordinated",False)
        def free(g):
            return a["routes"].get(str(g)) and (coordinated or dist((1.2*g[0],1.2*g[1]),p)>1.32)
        h=carrying(frame)
        release=self.release_ticket(a,hand)
        head=a["orders"][0] if a["orders"] else None
        stacked={grid(o) for o in items if o["parent"] in ("AttachPoint","StackAttachment")
                 and a["contents"].get(o["id"])==[]}
        lift=None
        # P1 holding cut food cannot lift the plate covering the stack.
        def can_lift(g):
            return free(g) or (name.startswith("Chopped") and a["routes"].get(str(g)))
        if head and not a["empty_plates"] and not (isinstance(head[2],tuple) and head[2][1]=="plated"):
            lift=next((o for o in items if o["parent"] in ("AttachPoint","StackAttachment")
                       and a["contents"].get(o["id"]) and grid(o) in stacked
                       and can_lift(grid(o)) and a["spare"]),None)
        def allowed(t):
            return can_serve(a,t) or (release is not None and release==t)
        def can_plate(raw):
            return bool(head and any(t[1].endswith("("+raw+")") for t in a["orders"])
                        and (head[1].endswith("("+raw+")") or len(a["empty_plates"])>=2
                             or isinstance(head[2],tuple) and head[2][1]=="plated"))
        def park(raw):
            spots=[(len(path),g) for g in a["spare"]
                   if dist((1.2*g[0],1.2*g[1]),p)>1.32
                   and (path:=route_to(grid(c),g,a["walkable"]))]
            return ("park",min(spots)[1],h["id"],raw) if spots else None
        if h:
            b=dict(a,empty_boards=[g for g in a["empty_boards"] if free(g)],
                   empty_plates={i:g for i,g in a["empty_plates"].items() if free(g)})
            if h["name"] in a["crates"] and not b["empty_boards"]:return None
            if h["name"].startswith("Chopped"):
                raw=h["name"][7:]
                if not can_plate(raw) or not b["empty_plates"]:
                    return park(raw)
            if h["id"] in a["contents"]:
                dish=a["contents"][h["id"]]
                if len(dish)!=1:return None
                if a.get("delivery_busy") and (a.get("next_dish") or "").endswith("("+dish[0]+")"):
                    x,z=a["serving"]
                    return "stage",(x-2,z-1),h["id"],dish[0]
                ticket=next((t for t in a["orders"] if t[2]!="unsupported"
                             and t[1].endswith("("+dish[0]+")")),None)
                if not allowed(ticket):
                    return park(dish[0])
            return choose((b,c,items),False)
        if lift:
            return "pickup",grid(lift),lift["id"],a["contents"][lift["id"]][0]
        choices=[]
        for rank,t in enumerate(a["orders"]):
            if t[2]=="fetch" and t[0]==a.get("reserved_fetch"):continue
            if t[2]=="unsupported":continue
            if t[2]!="fetch":
                ready_next=t[2][1]=="plated" and t[1]==a.get("next_dish")
                if t[2][1]=="plated" and not allowed(t) and not ready_next:
                    if not coordinated or t[1]!=head[1] or hand and a["contents"].get(hand["id"])==[t[2][0]]:continue
                if t[2][1]=="cut" and (not can_plate(t[2][0]) or not any(
                        free(g) for g in a["empty_plates"].values())):continue
            if hand and t[2]!="fetch" and t[2][2]==hand["id"]:continue
            task=choose((dict(a,orders=[t]),c,items),False)
            if not task:continue
            action,g,ident,raw=task
            # A shared dispenser has repeatable stock. Keep P1's tile blocked.
            if action=="fetch":
                if not a["routes"].get(str(g)):continue
            elif not free(g):continue
            human_distance=dist((g[0]*1.2,g[1]*1.2),p)
            if not coordinated and action!="fetch" and human_distance<1.8 and dist(pos(c),p)>1.5:continue
            if t==release:return task
            if t[2]!="fetch" and ready_next:return task
            # Prefer complementing a supplier with processing or a plater with prep.
            score=rank*1.15+len(a["routes"][str(g)])*.13
            if action=="fetch": score+=1.2+belief[0]-belief[1]
            if action=="fetch" and ident==a.get("preferred_fetch"):score-=1.8
            if action=="pickup" and ident in a["contents"]:score-=1.6+belief[0]
            if action=="chop":score-=.8
            choices.append((score,rank,task))
        return min(choices)[2] if choices else None


class Guard:
    def __init__(self):
        self.api=ctypes.WinDLL("user32",use_last_error=True)
        self.api.GetForegroundWindow.restype=ctypes.c_void_p
        self.paused=False
        self.stop=False
        self.epoch=0
        self.active=-1
        threading.Thread(target=self.keys,daemon=True).start()

    def keys(self):
        prev=False
        while not self.stop:
            down=bool(self.api.GetAsyncKeyState(0x77)&32768)
            if down and not prev:
                self.paused=not self.paused
                self.epoch+=1
                print("Paused" if self.paused else "Resuming",flush=True)
            prev=down
            if self.api.GetAsyncKeyState(0x78)&32768:self.stop=True
            time.sleep(.02)

    def GetForegroundWindow(self):
        if not self.paused and not self.stop and self.active==self.epoch:
            return self.real.GetForegroundWindow()
        return None

    def SendInput(self,*args):
        return self.real.SendInput(*args)


def main():
    from test_player2_input import game_window
    guard=Guard()
    agent=load_agent()
    last_error=None
    count=0
    status=None
    while not guard.stop:
        if guard.paused:
            time.sleep(.2)
            continue
        try:
            r,w=paired()
            reason=None
            if r["scene"]!="s_sushi_1_1": reason="scene "+r["scene"]
            elif r["timeLeft"]<=0: reason="timer inactive"
            elif not r["orders"] or not r["ordersAvailable"]: reason="waiting for orders"
            elif sum(o["kind"]=="ServerChefSynchroniser" for o in w["objects"])!=2: reason="waiting for two chefs"
            if reason:
                if status!=reason: print("Standby",reason,flush=True)
                status=reason
                continue
            guard.real,window=game_window(delay=0)
            guard.active=guard.epoch
            if guard.GetForegroundWindow()!=window:continue
            status=None
            count=0
            print("Coop active",r["sequence"],flush=True)
            play(controls=(guard,window),policy=Partner(agent))
        except (SystemExit,ValueError,KeyError,TimeoutError,OSError) as exc:
            error=str(exc)
            count=count+1 if last_error==error else 1
            last_error=error
            print("Standby",error,flush=True)
            time.sleep(.2 if "foreground" in error or "Focus lost" in error else min(3,count))


if __name__=="__main__":
    main()
