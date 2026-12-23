"""Read-only tutorial role inference and task selection."""
import socket
from types import SimpleNamespace
from math import dist
from demo_player2 import load_agent
from kitchen_live import held,pos,read_state

def state(obs):
    items=[o for o in obs if o["kind"]=="ServerCarryableItem"]
    players=[]
    for n in (1,2):
        c=next(o for o in obs if o["kind"]=="ServerChefSynchroniser" and o["name"]==f"Player {n}")
        players.append(SimpleNamespace(position=tuple(round(v/.3) for v in pos(c)),
            item=next((o["name"] for o in items if held(c,o)),None)))
    shared=[o for o in items if abs(pos(o)[1]+3.6)<.06 and o["parent"]=="AttachPoint"]
    return SimpleNamespace(players=players,raw=[o for o in shared if o["name"]=="Lettuce"],
        ready=[o for o in shared if o["name"]=="ChoppedLettuce"])

def events(before,after):
    old,new=before.players[0].item,after.players[0].item
    if old==new: return []
    if new=="Lettuce": return ["pickup_onion"]
    if new and "plate" in new: return ["pickup_dish"]
    if new=="ChoppedLettuce": return ["pickup_dish"]  # downstream collection proxy
    if old=="Lettuce" and len(after.raw)>len(before.raw): return ["put_onion"]
    return []

class Tasks:
    def action(self,state,role):
        if state.players[1].item=="Lettuce": return "process"
        if state.players[1].item=="ChoppedLettuce": return "return"
        if role=="fetch" and state.raw: return "process"
        return "wait"

def planner():
    base=load_agent()
    import numpy as np
    class Tutorial(type(base)):
        def candidate_values(self,s):
            # Estimated utility by partner class: fetch, plate, idle, generalist.
            # P2 can prepare ingredients but cannot reach the serving area.
            returns=np.array([[1.,2.,.5,1.5],[-10.]*4,[0.]*4])
            if not s.raw: returns[0]=-1
            if s.ready: returns[0]-=1.25
            self.last_belief=self.belief()
            means=returns@self.last_belief
            return means-self.config["planning_risk"]*np.sqrt(((returns-means[:,None])**2)@self.last_belief)
    a=Tutorial(base.mdp,base.planner,base.method,dict(base.config,planning_interval=1))
    a.executor=Tasks()
    return a

if __name__=="__main__":
    import argparse
    from test_player2_input import game_window
    from approach_lettuce import approach
    from kitchen_live import run
    parser=argparse.ArgumentParser()
    parser.add_argument("--execute",action="store_true",help="At most one new lettuce cycle")
    parser.add_argument("--watch",action="store_true",help="Repeat until focus loss or Ctrl+C")
    args=parser.parse_args()
    a=planner()
    controls=game_window(6) if args.execute else None
    prev=None
    while True:
        slot=None
        with socket.socket(2,2) as sock:
            sock.bind(("127.0.0.1",38192))
            sock.settimeout(3)
            for _ in range(12):
                s=state(read_state(sock)[2])
                if controls and controls[0].GetForegroundWindow()!=controls[1]:
                    raise SystemExit("Focus lost")
                if prev: a.observe(prev,s,(events(prev,s),[]))
                task=a.action(s)
                print(task,len(s.raw),len(s.ready),a.last_belief.round(3),flush=True)
                if controls and prev and task=="process" and not s.players[1].item and s.raw:
                    slot=True
                    break
                prev=s
        if slot:
            slot=approach(True,True,controls)
            with socket.socket(2,2) as feedback:
                feedback.bind(("127.0.0.1",38192))
                feedback.settimeout(3)
                run(feedback,*controls,slot)
                run(feedback,*controls,slot)
            prev=None
        if not args.watch: break
