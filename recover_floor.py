"""Recover one loose salad ingredient in the tutorial upper aisle."""
from kitchen_live import run, held, pos, read_state, hold_key, player2_key, game_window, stride, discard_motion
from oc2_state.order_preview import paired, demand
from approach_lettuce import listener_for


def recover(veg,controls=None,*,stream=None,target=None):
    u,w=controls or game_window(6)
    if stream is None:
        r,world=paired()
        if r["scene"]!="s_tutorial_01" or not demand(r,world)["missing_visible"].get(veg):
            raise SystemExit("No unmet demand")
        target=next(o for o in world["objects"] if o["kind"]=="ServerCarryableItem" and o["name"]==veg
                    and o["parent"].endswith("_Rigidbody") and 12<pos(o)[0]<22 and 0<pos(o)[1]<2)
    item=target
    with listener_for(stream) as s:
        def act(action,t):
            key=player2_key(action,interaction="pickup_or_drop")
            hold_key(u,w,*key,t)
            discard_motion(s)
        attempted=False
        for _ in range(9):
            c,_,obs=read_state(s)
            if stream is not None and not attempted:
                stream.check_pickup(item["id"])
            o=next((i for i in obs if i["id"]==item["id"] and i["kind"]=="ServerCarryableItem"),None)
            if o is None:
                raise SystemExit("Loose item disappeared")
            x,z=pos(c)
            print(x,z,o["id"],o["parent"],pos(o),flush=True)
            tx,tz=pos(o)
            if held(c,o):
                if abs(z+2.45)<.28:
                    run(s,u,w,None,veg)
                    run(s,u,w,None,veg)
                    return
                act((0,1),stride(z+2.55))
            elif attempted or not o["parent"].endswith("_Rigidbody") or not (12<tx<22 and 0<tz<2) or any(held(c,i) for i in obs if i["kind"]=="ServerCarryableItem"):
                raise SystemExit("Pickup or target changed")
            elif abs(tx-x)>.21:
                act((1 if tx>x else -1,0),stride(abs(tx-x)))
            elif tz-z>1.12:
                act((0,-1),stride(tz-z-.98))
            elif 0<=tz-z<=1.12 and c["forward"]["z"]>.8:
                act("interact",.15)
                attempted=True
            else:
                raise SystemExit("Check facing")
        raise SystemExit("Movement limit")


if __name__=="__main__":
    recover("Tomato")
