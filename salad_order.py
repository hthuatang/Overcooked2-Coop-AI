"""Prepare one active tutorial salad, with fresh checks between ingredients."""
import argparse
import socket
from oc2_state.order_preview import paired, demand
from live_policy import state, planner, events
from kitchen_live import run, pos
from test_player2_input import game_window
from approach_lettuce import approach


def main(execute):
    agent = planner()
    controls = game_window(6) if execute else None
    ticket = None
    completed = set()
    previous = None
    for _ in range(12):
        r,w = paired()
        if w["scene"] != "s_tutorial_01" or len(r["orders"]) != 1:
            raise SystemExit("Require one tutorial order")
        order = r["orders"][0]
        key = order["id"], order["recipe"]
        if ticket is not None and ticket != key:
            raise SystemExit("Order changed")
        ticket = key
        d = demand(r,w)
        if d["unsupported"] or any(n!=1 for n in d["required"].values()):
            raise SystemExit("Unsupported order")
        pending = [v for v in d["required"] if not d["plated"].get(v) and v not in completed and not d["visible"].get("Chopped"+v)]
        print(ticket, "pending", pending, flush=True)
        if not pending:
            return
        s = state(w["objects"])
        if s.players[1].item:
            raise SystemExit("Player 2 already carrying")
        s.raw = [o for o in w["objects"] if o["kind"]=="ServerCarryableItem"
                 and o["parent"]=="AttachPoint" and abs(pos(o)[1]+3.6)<.05 and o["name"] in pending]
        s.ready = []
        if previous:
            agent.observe(previous,s,(events(previous,s),[]))
        task = agent.action(s)
        if previous and task=="process":
            x = s.players[1].position[0]*.3
            veg = min(s.raw,key=lambda o:abs(pos(o)[0]-x))["name"]
            print("Selected",veg,agent.last_belief,flush=True)
            if not execute:
                return
            slot = approach(True,True,controls,veg)
            with socket.socket(2,2) as sock:
                sock.bind(("127.0.0.1",38192))
                sock.settimeout(3)
                run(sock,*controls,slot,veg)
                run(sock,*controls,slot,veg)
            completed.add(veg)
            previous = None
        else:
            previous = s
    raise SystemExit("Observation limit")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--execute",action="store_true")
    main(parser.parse_args().execute)
