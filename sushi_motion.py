"""Eight-direction planning for the 1-1 controller."""
import heapq
import time
from math import dist, hypot
from demo_player2 import player2_key
from test_player2_input import send_key, hold_key
from sushi_preview import STEP, neighbors, grid
from kitchen_live import pos, stride


def route_to(start, goal, cells):
    walk=set(cells)
    goals=set(neighbors(goal)) & walk
    return route_to_cells(start,goals,walk)


def route_to_cells(start,goals,walk):
    if not goals or start not in walk:
        return None
    root=(start,(0,0))
    costs={root:0}
    parent={root:None}
    queue=[(0,0,root)]
    while queue:
        _,cost,node=heapq.heappop(queue)
        if cost!=costs[node]:
            continue
        (x,z),heading=node
        if (x,z) in goals:
            route=[]
            while node:
                route.append(node[0])
                node=parent[node]
            return route[::-1]
        for dx in (-1,0,1):
            for dz in (-1,0,1):
                point=(x+dx,z+dz)
                if not (dx or dz) or point not in walk:
                    continue
                if dx and dz and ((x+dx,z) not in walk or (x,z+dz) not in walk):
                    continue
                step=(dx,dz)
                nxt=(point,step)
                new=cost+hypot(dx,dz)+(.85 if node!=root and step!=heading else 0)
                if new<costs.get(nxt,float("inf")):
                    costs[nxt]=new
                    parent[nxt]=node
                    heapq.heappush(queue,(new+min(dist(point,g) for g in goals),new,nxt))
    return None


def diagonal(c,route):
    if len(route)<2:
        return None
    i,j=route[0]
    dx,dz=route[1][0]-i,route[1][1]-j
    if not dx*dz:
        return None
    x,z=pos(c)
    # Start near the grid centre so the diagonal clears both corners.
    if abs(i*STEP-x)>.22:
        return (1 if i*STEP>x else -1,0),stride(abs(i*STEP-x))
    if abs(j*STEP-z)>.22:
        return (0,-1 if j*STEP>z else 1),stride(abs(j*STEP-z))
    end=route[1]
    for p in route[2:]:
        if p!=(end[0]+dx,end[1]+dz): break
        end=p
    length=((end[0]*STEP-x)*dx+(end[1]*STEP-z)*dz)/2**.5
    return (dx,-dz),stride(length)


def walk_keys(u,w,key,duration):
    x,y=key
    if not x*y:
        return hold_key(u,w,*player2_key(key),duration)
    from contextlib import ExitStack
    with ExitStack() as stack:
        for direction in ((x,0),(0,y)):
            if u.GetForegroundWindow()!=w: raise SystemExit("Focus lost")
            code,flags=player2_key(direction)
            send_key(u,code,flags)
            stack.callback(send_key,u,code,flags|2)
        end=time.monotonic()+duration
        while time.monotonic()<end:
            if u.GetForegroundWindow()!=w: raise SystemExit("Focus lost")
            time.sleep(min(.01,max(0,end-time.monotonic())))
    time.sleep(.15)


def side_possible(frame,task):
    a,c,items=frame
    action,goal,ident,_=task
    if action not in ("fetch","pickup","place","plate"):
        return False
    i,j=grid(c)
    dx,dz=goal[0]-i,goal[1]-j
    if abs(dx)+abs(dz)!=1 or abs(c["forward"]["x"]*dx+c["forward"]["z"]*dz)>.2:
        return False
    x,z=pos(c)
    if hypot(goal[0]*STEP-x,goal[1]*STEP-z)>1.26:
        return False
    nearby={tuple(p) for p in a["blocked"] if dist((x,z),(p[0]*STEP,p[1]*STEP))<1.55}
    if nearby!={goal} or dist(pos(c),a["partner"])<1.6:
        return False
    return not any(o["parent"].endswith("_Rigidbody") and dist(pos(c),pos(o))<1.55 for o in items)
