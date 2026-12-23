"""Timed tutorial controller with matched telemetry during actions."""
from copy import copy
import argparse
import select
import socket
import time

from approach_lettuce import approach
from kitchen_live import run
from live_policy import events, planner, state
from oc2_state.order_preview import read_pair
from recover_floor import recover
from test_player2_input import game_window
from tutorial_tracker import Tracker


class Replan(Exception):
    pass


class LiveFrames:
    def __init__(self,base,ext,controls,tracker,agent):
        self.base,self.ext=base,ext
        self.controls=controls
        self.tracker=tracker
        self.agent=agent
        self.previous=None
        self.pending=None

    def check_pickup(self,item_id):
        choice=self.tracker.choice
        if not choice or (choice[0],choice[1]["id"])!=(self.pending,item_id):
            raise Replan("Demand or target changed before pickup")




    def next_world(self):
        r,w=read_pair(self.ext,self.base)
        u,window=self.controls
        if u.GetForegroundWindow()!=window:
            raise SystemExit("Focus lost")
        self.tracker.update(r,w)
        self.seconds=r["timeLeft"]
        if self.seconds<=0:
            raise SystemExit("Tutorial finished")
        if sum(o["kind"]=="ServerChefSynchroniser" for o in w["objects"])!=2:
            raise SystemExit("Expected two chefs")
        current=state(w["objects"])
        if self.previous:
            self.agent.observe(self.previous,current,(events(self.previous,current),[]))
        self.previous=current
        return w

    def drain(self):
        # Preserve movement samples for history, but act only on a fresh frame.
        while select.select([self.base],[],[],0)[0]:
            self.next_world()


def watch(prepared=None):
    agent=planner()
    controls=game_window(6)
    tracker=Tracker(prepared or ())
    print("Session log",tracker.path,flush=True)
    deadline=time.monotonic()+600
    with socket.socket(2,2) as base,socket.socket(2,2) as ext:
        ext.bind(("127.0.0.1",38193))
        base.bind(("127.0.0.1",38192))
        base.settimeout(3)
        stream=LiveFrames(base,ext,controls,tracker,agent)
        while time.monotonic()<deadline:
            stream.next_world()
            if stream.seconds<8:
                return
            choice=tracker.choice
            s=stream.previous
            if not choice or s.players[1].item:
                continue
            oid,target=choice
            veg=target["name"]
            # The planner sees only the outstanding work for this ticket.
            task_state=copy(s)
            task_state.raw,task_state.ready=[target],[]
            action=agent.action(task_state)
            tracker.log("decision",order_id=oid,target=target["id"],ingredient=veg,
                        action=action,belief=agent.last_belief.tolist())
            if action!="process":
                continue
            stream.pending=oid
            start=time.monotonic()
            print("Processing",oid,veg,target["id"],stream.seconds,flush=True)
            try:
                if target["location"]=="loose_stable":
                    recover(veg,controls,stream=stream,target=target)
                else:
                    slot=approach(True,True,controls,veg,stream=stream,target_id=target["id"])
                    run(stream,*controls,slot,veg)
                    run(stream,*controls,slot,veg)
            except Replan as exc:
                tracker.log("replan",reason=str(exc),order_id=oid)
                continue
            except SystemExit as exc:
                tracker.log("interrupted",reason=str(exc),order_id=oid)
                raise
            tracker.log("cycle_end",order_id=oid,ingredient=veg,elapsed=time.monotonic()-start)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--already",nargs="*",default=[],help="Manual orderID:ingredient overrides")
    watch(tuple(v.split(":")) for v in parser.parse_args().already)
