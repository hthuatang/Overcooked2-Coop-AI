"""Autonomous 1-1 single-ingredient orders. One verified interaction per step."""
import time
from oc2_state.read_fast import selected_now
from sushi_live import sample, motion, dash_time, dash, game_window, hold_key, player2_key, grid
from sushi_finish import carrying, nearest
from sushi_serve import approach_window, ready_to_serve
from sushi_motion import route_to, diagonal, walk_keys, side_possible


def choose(frame,opening):
    a,c,items=frame
    hand=carrying(frame)
    valid=[t for t in a["orders"] if t[2]!="unsupported"]
    if not valid:
        return None
    ticket=valid[0]
    if opening and not hand and ticket[2]!="fetch" and ticket[2][1]=="plated" and len(valid)>1:
        ticket=valid[1] if valid[1][2]=="fetch" or valid[1][2][1]!="plated" else ticket
    oid,recipe,stage=ticket
    raw=recipe.split("(")[1][:-1]
    if hand:
        if hand["id"] in a["contents"]:
            contents=a["contents"][hand["id"]]
            match=next((t for t in valid if len(contents)==1 and t[1].endswith("("+contents[0]+")")),None)
            if not match: raise SystemExit("No matching ticket for held plate")
            return "serve",a["serving"],match[0],contents[0]
        name=hand["name"]
        if name in a["crates"]:
            _,goal=nearest(a,{p:p for p in a["empty_boards"]})
            return "place",goal,hand["id"],name
        if name.startswith("Chopped"):
            plate,goal=nearest(a,a["empty_plates"])
            return "plate",goal,plate,name[7:]
        raise SystemExit("Unknown held object")
    if stage=="fetch":
        return "fetch",a["crates"][raw],oid,raw
    _,status,ident=stage
    item=next((o for o in items if o["id"]==ident and o["parent"] in ("AttachPoint","StackAttachment")),None)
    if not item: return None
    return ("chop" if status=="on_board" else "pickup"),grid(item),ident,raw


def confirmed(f,task,before=None):
    a,c,items=f
    action,g,i,raw=task
    h=carrying(f)
    if action=="fetch": return h and h["name"]==raw
    if action=="pickup": return h and h["id"]==i
    if action=="park":
        return not h and any(o["id"]==i and grid(o)==g and o["parent"]=="AttachPoint"
            and (a["contents"].get(i)==[raw] or o["name"]=="Chopped"+raw) for o in items)
    if action=="serve": return not h and all(t[0]!=i for t in a["orders"])
    if action=="plate":
        # A stack can accept the ingredient on a different plate than predicted.
        if before is None:
            return False
        old=before[0]["contents"]
        for o in items:
            pid=o["id"]
            if old.get(pid)!=[] or a["contents"].get(pid)!=[raw]:
                continue
            if h and h["id"]==pid:
                return True
            if not h and grid(o)==g and o["parent"] in ("AttachPoint","StackAttachment"):
                return True
        return False
    return not h and any(grid(o)==g and o["parent"]=="AttachPoint" and
        (o["id"]==i if action=="place" else o["name"]=="Chopped"+raw) for o in items)


def retryable(before,after,task,opening):
    # Never repeat a toggle if the hand, order, or target has changed.
    def hand_id(frame):
        return (carrying(frame) or {}).get("id")
    return (task[0] in ("fetch","pickup","place","plate")
            and hand_id(before)==hand_id(after)
            and before[0]["contents"]==after[0]["contents"]
            and choose(after,opening)==task)


def prep_task(frame,raw,board):
    item=carrying(frame)
    if item:
        if item["name"] not in (raw,"Chopped"+raw):
            raise SystemExit("Unexpected held item")
        return choose(frame,False)
    for o in frame[2]:
        if grid(o)==board and o["parent"]=="AttachPoint" and o["name"] in (raw,"Chopped"+raw):
            return ("chop" if o["name"]==raw else "pickup"),board,o["id"],raw
    raise SystemExit("Expected ingredient on selected board")


def play(prep=False,controls=None,policy=None,sample=sample):
    u,w=controls or game_window(6)
    last=-100
    opening=True
    f=sample()
    board=None
    if prep:
        raw_item=carrying(f)
        if not raw_item or raw_item["name"] not in f[0]["crates"]:
            raise SystemExit("Start with a raw ingredient")
        ingredient=raw_item["name"]
    def decide(frame):
        if policy: return policy(frame,opening)
        return prep_task(frame,ingredient,board) if prep else choose(frame,opening)
    deadline=time.monotonic()+330
    while time.monotonic()<deadline:
        if u.GetForegroundWindow()!=w: raise SystemExit("Focus lost")
        opening=opening and f[0]["seconds"]==150
        task=decide(f)
        if not task:
            print("Waiting",f[0]["orders"],flush=True)
            time.sleep(.4)
            f=sample()
            continue
        action,g,i,raw=task
        print("Task",task,f[0]["seconds"],flush=True)
        retries=0
        probed_window=False
        acquired=False
        blocked_frames=0
        for _ in range(24):
            a,c,items=f
            route=route_to(grid(c),g,a["walkable"])
            if not route:
                blocked_frames+=1
                if blocked_frames>4: raise SystemExit("Blocked route")
                f=sample()
                if decide(f)!=task: break
                continue
            if action=="stage" and len(route)==1:
                # No interaction until the queue advances.
                f=sample()
                break
            move=diagonal(c,route) or motion(c,route,g)
            side=False
            if action=="serve" and move and not retries:
                side=ready_to_serve(a,c,task,acquired)
                if acquired and not side:
                    print("Hatch selection lost after stop",grid(c),flush=True)
                acquired=False
            elif move and action not in ("park","stage") and len(route)<=2 and not retries:
                selected=selected_now(a,c,task)
                side=selected if selected is not None else len(route)==1 and side_possible(f,task)
            if side:
                print("Side interaction",action,g,flush=True)
                move=None
            if not move:
                if action=="stage":
                    f=sample()
                    break
                if policy and action in ("serve","park","plate"):
                    f=sample()
                    if decide(f)!=task: break
                before=f
                hold_key(u,w,*player2_key("interact",interaction="chop" if action=="chop" else "pickup_or_drop"),.15)
                for _ in range(8 if action=="chop" else (2 if side else 4)):
                    f=sample()
                    if confirmed(f,task,before):break
                else:
                    if action=="serve" and side and carrying(f) and carrying(f)["id"]==carrying(before)["id"] and decide(f)==task:
                        retries+=1
                        print("Serve still held, using original approach",flush=True)
                        continue
                    if not policy and not retries and retryable(before,f,task,opening):
                        retries+=1
                        print("Retry facing target",task,flush=True)
                        continue
                    if action=="plate" and not carrying(f):
                        ready=[o for o in f[2] if grid(o)==g and
                               f[0]["contents"].get(o["id"])==[raw] and
                               before[0]["contents"].get(o["id"])!=[raw]]
                        if len(ready)==1:
                            print("Reconciled stack",ready[0]["id"],flush=True)
                            break
                    raise SystemExit("Unconfirmed "+str(task)+" "+str(f[0]["orders"]))
                print("Confirmed",action,i,flush=True)
                if prep and action=="place": board=g
                if prep and action=="plate": return
                if action=="serve": opening=False
                break
            key,duration=move
            pulse=not key[1] and dash_time(c,route,key,duration,a["partner"],time.monotonic()-last)
            if action=="serve" and not retries and not probed_window and key==(0,-1) and len(route)<=3 and grid(c)[0]==g[0]-1:
                probed_window=True
                acquired=approach_window(u,w,a,c,task,duration)
            elif pulse:
                dash(u,w,key,pulse)
                last=time.monotonic()
            else:
                walk_keys(u,w,key,duration)
            f=sample()
            if decide(f)!=task: break
        else: raise SystemExit("Movement limit")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--prep-only",action="store_true")
    play(parser.parse_args().prep_only)

