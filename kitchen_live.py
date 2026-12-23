import socket
from math import hypot
from approach_lettuce import read_state, stride, discard_motion
from test_player2_input import game_window, hold_key
from demo_player2 import player2_key

def pos(o):
    return tuple(o["position"][k] for k in "xz")

def held(c,o):
    x,z=pos(c)
    a,b=pos(o)
    f=c["forward"]
    return o["parent"]=="Attachment" and hypot(a-x-.65*f["x"],b-z-.65*f["z"])<.28

def nearest_board(c,boards,items,target):
    x,z=pos(c)
    def available(b):
        bx,bz=pos(b)
        return (abs(bz-z)<.45 and abs(bx-x)>.5 and
                all(o["id"]==target or hypot(pos(o)[0]-bx,pos(o)[1]-bz)>.45 for o in items))
    return min((b for b in boards if available(b)),
               key=lambda b:hypot(pos(b)[0]-x,pos(b)[1]-z),default=None)


def run(s,u,w,slot=13.2,ingredient="Lettuce"):
    def sample():
        c,_,obs=read_state(s)
        items=[o for o in obs if o["kind"]=="ServerCarryableItem"]
        boards=[o for o in obs if o["kind"]=="ServerWorkstation" and "chopping_board" in o["name"]]
        print("position",pos(c),flush=True)
        return c,items,boards
    def act(a,t=.15):
        key=player2_key("interact",interaction=a) if isinstance(a,str) else player2_key(a)
        hold_key(u,w,*key,t)
        discard_motion(s)
        return sample()
    c,items,boards=sample()
    def deliver(c,items,done,slot):
        for _ in range(14):
            if not any(o["id"]==done["id"] and held(c,o) for o in items): raise SystemExit("Carry unconfirmed")
            if any(o["parent"]=="AttachPoint" and hypot(pos(o)[0]-slot,pos(o)[1]+3.6)<.5 for o in items):  
                slot=next((i*1.2 for i in range(10,20) if all(
                    o["parent"]!="AttachPoint" or hypot(pos(o)[0]-i*1.2,pos(o)[1]+3.6)>.5 for o in items)),None)
                if slot is None: raise SystemExit("Shared counter full")
            x,z=pos(c)
            dx=slot-x
            if abs(dx)>.24:
                c,items,_=act((1 if dx>0 else -1,0),stride(abs(dx)))
            elif z>-2.45 or c["forward"]["z"]>-.8:
                c,items,_=act((0,1),.17)
            else:
                c,items,_=act("pickup_or_drop")
                if any(o["id"]==done["id"] and o["parent"]=="AttachPoint" and hypot(pos(o)[0]-slot,pos(o)[1]+3.6)<.1 for o in items):
                    print("Return confirmed")
                    return
                if not any(o["id"]==done["id"] for o in items) and not any(held(c,o) for o in items):
                    print("Product removed during handoff; placement unverified",flush=True)
                    return
                if not any(held(c,o) for o in items):
                    print("Handed off; recheck plate",flush=True)
                    return
                raise SystemExit("Return uncertain")
        raise SystemExit("Return limit")
    carried=next((o for o in items if o["name"]=="Chopped"+ingredient and held(c,o)),None)
    if carried and slot is not None:
        return deliver(c,items,carried,slot)
    x,z=pos(c)
    def on_board(name):
        return next((o for o in items if o["name"]==name and o["parent"]=="AttachPoint" and abs(abs(pos(o)[0]-x)-1.1)<.25 and (pos(o)[0]-x)*c["forward"]["x"]>0 and abs(pos(o)[1]-z)<.35 and any(pos(b)==pos(o) for b in boards)),None)
    if (abs(c["forward"]["x"])>.8 and not any(held(c,o) for o in items) and (on_board(ingredient) or on_board("Chopped"+ingredient))):
        original=on_board(ingredient)
        if original:
            c,items,_=act("chop")
            for _ in range(8):
                if on_board("Chopped"+ingredient): break
                c,items,_=sample()
        done=on_board("Chopped"+ingredient)
        if not done: raise SystemExit("Chop unconfirmed")
        if original and hasattr(s,"tracker"):
            s.tracker.log("processed",raw_id=original["id"],product_id=done["id"],
                          ingredient=ingredient,board_position=pos(done))
        def free(a):
            return all(hypot(pos(o)[0]-a,pos(o)[1]+3.6)>.5 for o in items)
        if slot is None or not free(slot):
            slot=next((i*1.2 for i in range(10,20) if free(i*1.2)),None)
        if slot is None: raise SystemExit("Shared counter full; product left on board")
        c,items,_=act("pickup_or_drop")
        return deliver(c,items,done,slot)
    target=next((o["id"] for o in items if o["name"]==ingredient and held(c,o)),None)
    if target is None: raise SystemExit("Need held ingredient")
    x,z=pos(c)
    board=nearest_board(c,boards,items,target)
    if board is None: raise SystemExit("No clear board in row")
    bx,bz=pos(board)
    side=1 if bx>x else -1
    print("Selected board",board["id"],bx,bz,flush=True)
    for _ in range(12):
        x,z=pos(c)
        if abs(z-bz)>.45 or (bx-x)*side<=0 or not any(o["id"]==target and held(c,o) for o in items): raise SystemExit("Route or carry changed")
        if abs(x-bx)<1.26 and c["forward"]["x"]*side>.8:
            if any(hypot(pos(o)[0]-bx,pos(o)[1]-bz)<.45 for o in items if o["id"]!=target): raise SystemExit("Board occupied")
            c,items,_=act("pickup_or_drop")
            if any(o["id"]==target and o["parent"]!="Attachment" and hypot(pos(o)[0]-bx,pos(o)[1]-bz)<.35 for o in items):
                print("Placement confirmed")
                return
            raise SystemExit("Placement uncertain")
        c,items,_=act((side,0),stride(abs(x-bx)-1))
    raise SystemExit("Movement limit")

if __name__=="__main__":
    u,w=game_window(6)
    with socket.socket(2,2) as s:
        s.bind(("127.0.0.1",38192))
        s.settimeout(3)
        run(s,u,w)
