"""Stop an upward approach as soon as P2 selects the serving hatch."""
import json
import socket
import time
from math import hypot
from oc2_state.read_fast import matches, selected_now
from test_player2_input import send_key,hold_key
from demo_player2 import player2_key


def hatch_selected(report,a,c,task):
    p=next((o for o in report["players"] if o["id"]==c["id"]),None)
    if not p:
        return False
    x,z=a["serve_pos"]
    if hypot(p["position"]["x"]-x,p["position"]["z"]-z)>1.85:
        return False
    # The high-rate pose replaces the pre-movement position only while walking.
    return matches(report,a,dict(c,position=p["position"]),task) is True


def approach_window(u,w,a,c,task,duration):
    return approach_selected(u,w,(0,-1),duration,lambda r:hatch_selected(r,a,c,task))


def approach_selected(u,w,direction,duration,match):
    code,flags=player2_key(direction)
    with socket.socket(2,2) as sock:
        try:
            sock.bind(("127.0.0.1",38194))
        except OSError:
            return hold_key(u,w,code,flags,duration)
        if u.GetForegroundWindow()!=w:
            raise SystemExit("Focus lost")
        acquired=False
        send_key(u,code,flags)
        try:
            end=time.monotonic()+duration
            while True:
                if u.GetForegroundWindow()!=w:
                    raise SystemExit("Focus lost")
                left=end-time.monotonic()
                if left<=0:
                    break
                sock.settimeout(min(.009,left))
                try:
                    data,addr=sock.recvfrom(65535)
                    if addr[0]=="127.0.0.1" and match(json.loads(data)):
                        acquired=True
                        print("Target acquired in motion",flush=True)
                        break
                except (TimeoutError,ValueError,KeyError,TypeError):
                    continue
        finally:
            send_key(u,code,flags|2)
    time.sleep(.10)
    return acquired


def ready_to_serve(a,c,task,acquired=False):
    # Grid rounding can leave the player three path nodes from the nominal goal.
    x,z=a["serve_pos"]
    d=hypot(c["position"]["x"]-x,c["position"]["z"]-z)
    if d>1.95:
        return False
    for _ in range(2 if acquired else 1):
        if selected_now(a,c,task) is True:
            return True
    return False
