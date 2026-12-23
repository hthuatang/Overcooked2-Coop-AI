"""Explicit single-fetch P2 trial. Run only with the observer stopped."""
import json
from sushi_motion import walk_keys
import socket
from kitchen_live import game_window, held, hold_key, player2_key, pos, stride
from kitchen_plan import plan
from kitchen_routes import candidates, STEP
from oc2_state.order_preview import paired


def move(chef,path):
    if len(path)<2:
        return None
    from sushi_live import motion
    from sushi_motion import diagonal
    return diagonal(chef,path) or motion(chef,path,path[-1])


def selected(r,chef,station):
    with socket.socket(2,2) as sock:
        sock.bind(("127.0.0.1",38194))
        sock.settimeout(.15)
        data,addr=sock.recvfrom(65535)
    if addr[0]!="127.0.0.1":
        return False
    pulse=json.loads(data)
    return (pulse["scene"]==r["scene"] and not pulse["errors"]
            and pulse["sequence"]-r["sequence"] in (0,1)
            and any(p["id"]==chef["id"] and p["available"] and p["pickup"]==station
                    for p in pulse["players"])
            and any(h["id"]==station for h in pulse["highlights"]))


def fetch(ingredient):
    u,wnd=game_window(delay=0)
    goal=None
    attempted=False
    for _ in range(30):
        r,w=paired()
        if u.GetForegroundWindow()!=wnd or r["timeLeft"]<=0:
            raise SystemExit("Inactive or focus lost")
        report=plan(r,w)
        if report["emergency"]:
            raise SystemExit("Emergency")
        chef=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o["name"]=="Player 2")
        hand=next((o for o in w["objects"] if o["kind"]=="ServerCarryableItem" and held(chef,o)),None)
        if hand or attempted:
            if attempted and hand and hand["name"]==ingredient:
                print("Confirmed pickup",ingredient,hand["id"])
                return
            raise SystemExit("Hand occupied or pickup unconfirmed")
        options=[v for v in candidates(r,w,report,2) if v["action"]=="fetch"
                 and report["tasks"][v["task"]]["target"]==ingredient]
        if not options:
            raise SystemExit("No reachable active demand")
        if goal is None:
            goal=(r["scene"],options[0]["station"])
        choice=next((v for v in options if (r["scene"],v["station"])==goal),None)
        if not choice:
            raise SystemExit("Target changed")
        step=move(chef,choice["path"])
        if step:
            direction,duration=step
            walk_keys(u,wnd,direction,duration)
        elif selected(r,chef,goal[1]):
            hold_key(u,wnd,*player2_key("interact",interaction="pickup_or_drop"),.14)
            attempted=True
        else:
            hold_key(u,wnd,*player2_key(choice["face"]),.07)
    raise SystemExit("Movement limit")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--fetch",required=True)
    fetch(parser.parse_args().fetch)
