"""Right Alt pulse during a straight move, with focus checks on both keys."""
import time
from test_player2_input import send_key,hold_key,game_window
from demo_player2 import player2_key

ALT=(0x38,0x0009)


def dash(u,w,direction,duration):
    if direction not in ((1,0),(-1,0),(0,1),(0,-1)) or not .2<=duration<=2:
        raise ValueError("Invalid dash")
    key=player2_key(direction)
    def check():
        if u.GetForegroundWindow()!=w:
            raise SystemExit("Focus lost")
    def until(offset):
        end=start+offset
        while time.monotonic()<end:
            check()
            time.sleep(min(.01,max(0,end-time.monotonic())))
    check()
    start=time.monotonic()
    send_key(u,*key)
    try:
        until(.06)
        check()
        send_key(u,*ALT)
        try:
            until(.14)
        finally:
            send_key(u,ALT[0],ALT[1]|2)
        until(duration)
    finally:
        send_key(u,key[0],key[1]|2)
    time.sleep(.2)


def calibrate():
    from sushi_live import sample,pos,held
    u,w=game_window(6)
    def read():
        a,c,items=sample()
        if not any(o["name"]=="SushiFish" and held(c,o) for o in items):
            raise SystemExit("Fish not held")
        px,pz=a["partner"]
        if -6.9<pz<-4.0 and 7<px<21:
            raise SystemExit("Partner in lane")
        return pos(c)
    x,z=read()
    if abs(x-8.2)<.3 and abs(z+3.68)<.3:
        hold_key(u,w,*player2_key((0,1)),.28)
        x,z=read()
    if abs(x-8.2)>.4 or not -5.7<z<-4.95:
        raise SystemExit("Not in test lane")
    hold_key(u,w,*player2_key((1,0)),.45)
    mid,z=read()
    if not 2.25<mid-x<3.15 or not -5.7<z<-4.95:
        raise SystemExit("Walk outside expected range")
    dash(u,w,(1,0),.45)
    end,z=read()
    print("walk",mid-x,"dash",end-mid,"gain",end-2*mid+x)


if __name__=="__main__":
    calibrate()
