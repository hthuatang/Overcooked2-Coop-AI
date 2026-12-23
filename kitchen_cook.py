"""One monitored pot cycle for P2, with hand and vessel readback."""
import json
from sushi_motion import walk_keys
import socket
import time
from kitchen_trial import paired, plan, candidates, game_window, held, move, hold_key, player2_key
from sushi_preview import grid


def selected(r, chef, ids, field, trace=False):
    with socket.socket(2,2) as s:
        s.bind(("127.0.0.1",38194))
        s.settimeout(.3)
        data,addr=s.recvfrom(65535)
    pulse=json.loads(data)
    if trace:
        player=next((v for v in pulse["players"] if v["id"]==chef["id"]),{})
        print("Fetch probe",chef["name"],r["sequence"],"facing",chef["forward"],
              "pickup",player.get(field),"expected",sorted(ids),
              "highlights",[h["id"] for h in pulse["highlights"]],flush=True)
    return addr[0]=="127.0.0.1" and matches_target(pulse,r,chef,ids,field)


def matches_target(pulse,r,chef,ids,field):
    if (pulse["scene"]!=r["scene"] or pulse["errors"]
            or pulse["sequence"]-r["sequence"] not in (0,1)):
        return False
    p=next((v for v in pulse["players"] if v["id"]==chef["id"] and v["available"]),None)
    lit={h["id"] for h in pulse["highlights"]}
    return bool(p and p[field] in ids and lit & ids)


def cook(u,window):
    phase="approach"
    pot=None
    for _ in range(90):
        r,w=paired()
        if u.GetForegroundWindow()!=window or r["timeLeft"]<=0:
            raise SystemExit("Inactive")
        report=plan(r,w)
        if report["emergency"]:
            raise SystemExit("Fire")
        chef=next(o for o in w["objects"] if o["kind"]=="ServerChefSynchroniser" and o["name"]=="Player 2")
        hand=next((o for o in w["objects"] if o["kind"]=="ServerCarryableItem" and held(chef,o)),None)
        if phase=="approach":
            if not hand or hand["name"]!="SushiRice":
                raise SystemExit("Expected rice")
            choices=[v for v in candidates(r,w,report,2) if v["action"]=="load_pot"]
            if not choices:
                raise SystemExit("No reachable pot")
            choice=next((v for v in choices if v["station"]==pot),choices[0])
            pot=choice["station"]
            step=move(chef,choice["path"])
            if step:
                key,duration=step
                walk_keys(u,window,key,duration)
                continue
            vessel=next(o for o in r["stations"] if o["id"]==pot)
            ids={pot}|{o["id"] for o in r["stations"] if o["kind"]=="ServerCookingStation" and grid(o)==grid(vessel)}
            if not selected(r,chef,ids,"placement"):
                hold_key(u,window,*player2_key(choice["face"]),.065)
                continue
            phase="cooking"
        else:
            handler=next(s for s in r["stations"] if s["id"]==pot and s["kind"]=="ServerCookingHandler")
            contents=next(s for s in r["stations"] if s["id"]==pot and s["kind"]=="ServerIngredientContainer")
            state=handler["state"]
            print(phase,pot,state,round(handler["progress"],2),hand and hand["name"],flush=True)
            if [v["name"] for v in contents.get("contents",[])]!=["SushiRice"]:
                raise SystemExit("Rice not confirmed")
            if phase=="lift":
                if hand and hand["id"]==pot and state=="Completed":
                    print("Confirmed cooked pot",pot)
                    return
                raise SystemExit("Lift unconfirmed")
            if hand or state=="Ruined":
                raise SystemExit("Unexpected state")
            if state!="Completed" or not selected(r,chef,ids,"pickup"):
                continue
            phase="lift"
        hold_key(u,window,*player2_key("interact",interaction="pickup_or_drop"),.14)
    raise SystemExit("Trial limit")


if __name__=="__main__":
    for _ in range(60):
        try:
            controls=game_window(delay=0)
        except SystemExit:
            time.sleep(.6)
            continue
        cook(*controls)
        break
    else:
        raise SystemExit("Focus timeout")
