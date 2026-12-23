import unittest
from kitchen_routes import approach,floor

class Terrain(unittest.TestCase):
    def test_gap(self):
        chef=dict(position=dict(x=0,z=0))
        r=dict(gridX=0,gridZ=0,gridWidth=3,floorMask="X.oooo",stations=[])
        goal=dict(position=dict(x=3.6,z=0))
        walk=floor(r,chef,[])
        path,face=approach((0,0),goal,walk)
        self.assertEqual(face,(1,0))
        self.assertNotIn((1,0),path)
        self.assertEqual(len(path),5)
        r["floorMask"]="X.oXoo"
        self.assertIsNone(approach((0,0),goal,floor(r,chef,[])))
        self.assertEqual(floor({},chef,[]),set())

    def test_half_cell(self):
        for x in (13,14):
            self.assertEqual(approach((x,7),dict(position=dict(x=16.2,z=9.6)),{(x,7)}),([(x,7)],(0,-1)))

    def test_fetch_trial(self):
        from unittest.mock import Mock,patch
        from kitchen_trial import fetch
        chef=dict(id=7,kind="ServerChefSynchroniser",name="Player 2",position=dict(x=0,z=0),forward=dict(x=1,z=0))
        r=dict(sequence=1,scene="unseen",timeLeft=100,gridX=0,gridZ=0,gridWidth=3,
               floorMask="XoX",errors=0,ordersAvailable=True,orders=[dict(id="1",recipe="Dish(Tomato)")],
               stations=[dict(id=10,kind="ServerPickupItemSpawner",state="Tomato",position=dict(x=1.2,z=0))])
        w=dict(sequence=1,scene=r["scene"],objects=[chef,dict(chef,name="Player 1",position=dict(x=2.4,z=0))])
        after=dict(w,objects=w["objects"]+[dict(id=9,kind="ServerCarryableItem",name="Tomato",
                   parent="Attachment",position=dict(x=.65,z=0))])
        u=Mock()
        u.GetForegroundWindow.return_value=1
        with patch("kitchen_trial.game_window",return_value=(u,1)), patch("kitchen_trial.paired",side_effect=[(r,w),(r,after)]), patch("kitchen_trial.selected",return_value=True), patch("kitchen_trial.hold_key") as key:
            fetch("Tomato")
            key.assert_called_once_with(u,1,0x36,8,.14)

    def test_unseen_layout(self):
        from kitchen_agent import decide
        for food,offset in [("Lettuce",10),("SushiFish",-7),("Tomato",1)]:
            chef=dict(id=7,kind="ServerChefSynchroniser",name="Player 2",position=dict(x=offset*1.2,z=0),forward=dict(x=1,z=0))
            r=dict(sequence=1,scene="unknown",timeLeft=100,gridX=offset,gridZ=0,gridWidth=4,
                   floorMask="XooX",errors=0,ordersAvailable=True,orders=[dict(id="1",recipe="Dish("+food+")")],
                   stations=[dict(id=10,kind="ServerPickupItemSpawner",state=food,position=dict(x=(offset+2)*1.2,z=0))])
            w=dict(sequence=1,scene=r["scene"],objects=[chef,dict(chef,name="Player 1",position=dict(x=0,z=3))])
            self.assertEqual(decide(r,w)["path"],[(offset,0),(offset+1,0)])
            r["floorMask"]="X.oX"
            self.assertIsNone(decide(r,w))

    def test_straight_and_diagonal_segments(self):
        from kitchen_trial import move
        c=dict(position=dict(x=0,z=0))
        key,t=move(c,[(0,0),(1,0),(2,0),(3,0),(3,1)])
        self.assertEqual(key,(1,0))
        self.assertAlmostEqual(t,3*1.2/6.1)
        key,t=move(c,[(0,0),(1,1),(2,2),(2,3)])
        self.assertEqual(key,(1,-1))
        self.assertAlmostEqual(t,2*1.2*2**.5/6.1)

    def test_shared_decision(self):
        from kitchen_agent import decide, Allocation
        from unittest.mock import Mock
        import json
        from pathlib import Path
        r,w=json.loads(Path("oc2_state/sushi_opening.json").read_text())
        r.update(scene="new",gridX=0,gridZ=-10,gridWidth=25,floorMask="o"*500)
        w["scene"]=r["scene"]
        agents={p:Mock() for p in (1,2)}
        for agent in agents.values():agent.belief.return_value=[.5,.5]
        team=Allocation(agents)
        first=decide(r,w,1,team)
        self.assertEqual(first["action"],"fetch")
        self.assertIsNone(decide(r,w,2,team))
        agents[1].belief.assert_called_once()
        r["orders"][0]["recipe"]="Another(SushiFish,SushiPrawn)"
        second=decide(r,w,2,team)
        self.assertNotEqual(first["station"],second["station"])

    def test_same_ticket_one_plate(self):
        from kitchen_allocation import Allocation
        from unittest.mock import Mock
        team=Allocation({})
        team.belief=Mock(return_value=[.5,.5])
        def take(player,station,food):
            v=dict(action="plate",station=station)
            t=dict(order=1,target=food,source=player)
            return team.select({}, {},player,[((1,1,station),v,t)])
        self.assertIsNotNone(take(1,10,"Tomato"))
        self.assertIsNone(take(2,11,"Cucumber"))
        team.select({}, {},1,[])
        self.assertIsNotNone(take(2,10,"Cucumber"))

    def test_yield_from_narrow_counter(self):
        from kitchen_routes import unblock
        chef=dict(id=1,kind="ServerChefSynchroniser",position=dict(x=1.2,z=0))
        peer=dict(id=2,kind="ServerChefSynchroniser",position=dict(x=-1.2,z=0),forward=dict(x=1,z=0))
        fish=dict(kind="ServerCarryableItem",parent="Attachment",position=dict(x=-.55,z=0))
        r=dict(gridX=0,gridZ=0,gridWidth=5,floorMask="oXoooXXXXX",
               stations=[dict(kind="ServerAttachStation",position=dict(x=x*1.2,z=1.2)) for x in range(3)])
        route=unblock(r,dict(objects=[chef,peer,fish]),chef)
        self.assertEqual(route,[(1,0),(2,0),(3,0)])

    def test_policy_isolation(self):
        from kitchen_allocation import policies
        from unittest.mock import Mock
        load=Mock(side_effect=lambda:Mock())
        baseline=policies((1,2),"independent",load)
        load.assert_not_called()
        self.assertIsNot(baseline[1],baseline[2])
        implicit=policies((1,2),"implicit",load)
        self.assertIsNot(implicit[1].claims,implicit[2].claims)
        self.assertEqual(set(implicit[2].agents),{2})
        self.assertIsNot(implicit[1].agents[1],implicit[2].agents[2])
        explicit=policies((1,2),"explicit",load)
        self.assertIs(explicit[1],explicit[2])
        for teams in (baseline,implicit,explicit):
            for team in teams.values():
                if team.mode!="independent":team.belief=Mock(return_value=[.5,.5])
            v=dict(action="fetch",station=11)
            t=dict(order=1,target="Fish",source=None)
            options=[((1,2,11),v,t)]
            self.assertEqual(teams[1].select({}, {},1,options),v)
            other=teams[2].select({}, {},2,options)
            self.assertEqual(other,None if teams is explicit else v)

    def test_belief_affects_choice(self):
        from kitchen_allocation import Allocation
        from unittest.mock import Mock
        options=[((1,1,1),dict(action="fetch",station=1),dict(order=1,target="Fish",source=None)),
                 ((1,2,2),dict(action="plate",station=2),dict(order=1,target="Rice",source=7))]
        for belief,action in [([.9,.1],"plate"),([.1,.9],"fetch")]:
            team=Allocation({},"implicit")
            team.belief=Mock(return_value=belief)
            self.assertEqual(team.select({}, {},2,options)["action"],action)
