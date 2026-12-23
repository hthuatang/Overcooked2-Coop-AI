"""Finish one held fish in 1-1. Never deliver."""
from sushi_live import sample, motion, grid, game_window, player2_key, hold_key, held

def carrying(frame):
    _,c,items=frame
    return next((o for o in items if held(c,o)),None)


def on_board(frame,goal,name):
    return next((o for o in frame[2] if o["name"]==name and grid(o)==goal and o["parent"]=="AttachPoint"),None)


def nearest(a,targets):
    choices=[(len(route),i,p) for i,p in targets.items() if (route:=a["routes"].get(str(p)))]
    if not choices:
        raise SystemExit("No reachable station")
    return min(choices)[1:]


def finish():
    u,w=game_window(6)
    frame=sample()
    raw="SushiFish"
    cut="Chopped"+raw

    def walk(frame,goal,item_id,plate=None):
        for _ in range(16):
            a,c,_=frame
            item=carrying(frame)
            if not item or item["id"]!=item_id:
                raise SystemExit("Carry changed")
            if plate is None:
                if goal not in a["empty_boards"]: raise SystemExit("Board occupied")
            elif a["empty_plates"].get(plate)!=goal:
                raise SystemExit("Plate moved or filled")
            route=a["routes"].get(str(goal))
            if not route: raise SystemExit("Path blocked")
            move=motion(c,route,goal)
            if move is None: return frame
            key,t=move
            hold_key(u,w,*player2_key(key),t)
            frame=sample()
        raise SystemExit("Movement limit")

    def interact(check,label,action="pickup_or_drop"):
        hold_key(u,w,*player2_key("interact",interaction=action),.15)
        for _ in range(8 if action=="chop" else 3):
            f=sample()
            if check(f):
                print("Confirmed",label,flush=True)
                return f
        raise SystemExit("Unconfirmed: "+label)

    item=carrying(frame)
    if not item or item["name"] not in (raw,cut): raise SystemExit("Expected held fish")
    nearest(frame[0],frame[0]["empty_plates"])
    if item["name"]==raw:
        _,board=nearest(frame[0],{b:b for b in frame[0]["empty_boards"]})
        frame=walk(frame,board,item["id"])
        frame=interact(lambda f:not carrying(f) and (on_board(f,board,raw) or {}).get("id")==item["id"],"placed")
        frame=interact(lambda f:on_board(f,board,cut),"chopped","chop")
        product=on_board(frame,board,cut)
        frame=interact(lambda f:(carrying(f) or {}).get("id")==product["id"],"retrieved")
    plate,goal=nearest(frame[0],frame[0]["empty_plates"])
    print("Target plate",plate,goal,flush=True)
    frame=walk(frame,goal,carrying(frame)["id"],plate)
    interact(lambda f:not carrying(f) and f[0]["contents"].get(plate)==[raw],"plated "+str(plate))


if __name__=="__main__":
    finish()
