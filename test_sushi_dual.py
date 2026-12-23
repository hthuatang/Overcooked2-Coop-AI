import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
from concurrent.futures import ThreadPoolExecutor
from sushi_dual import Team, Controls, Frames, Partner, perspective
from sushi_live import grid


class Dual(TestCase):
    def setUp(self):
        self.pair=json.loads(Path("oc2_state/sushi_opening.json").read_text())
        self.team=Team()

    def plan(self,p):
        a=Mock()
        a.belief.return_value=[.5,.5]
        return self.team.decide(p,Partner(a),perspective(*self.pair,p),True)

    def test_two_orders(self):
        with ThreadPoolExecutor(2) as pool:
            tasks=list(pool.map(self.plan,[1,2]))
        self.assertEqual({t[2] for t in tasks},{"1","2"})

    def test_one_order(self):
        self.pair[0]["orders"]=self.pair[0]["orders"][:1]
        self.assertTrue(self.plan(2))
        self.assertIsNone(self.plan(1))
        self.team.release(2)
        self.assertTrue(self.plan(1))

    def test_frames(self):
        with patch("sushi_dual.paired",return_value=self.pair) as read:
            frames=Frames()
            a,c,_=frames.read(1)
            b,d,_=frames.read(2)
            self.assertEqual(read.call_count,1)
            self.assertEqual((c["name"],d["name"]),("Player 1","Player 2"))
            self.assertNotIn(grid(d),a["walkable"])
            self.assertNotIn(grid(c),b["walkable"])
            frames.read(1)
            self.assertEqual(read.call_count,2)

    def test_keys(self):
        guard=Mock(epoch=1)
        guard.GetForegroundWindow.return_value=10
        for p in (1,2):
            controls=Controls(guard,10,p)
            for code,target in zip([72,80,75,77,54,29,56],[17,31,30,32,42,29,56]):
                flags=8 if code==54 else 9
                expected=(target,8) if p==1 else (code,flags)
                self.assertEqual(controls.translate_key(code,flags),expected)
                guard.GetForegroundWindow.return_value=20
                with self.assertRaises(SystemExit):
                    controls.translate_key(code,flags)
                self.assertEqual(controls.translate_key(code,flags|2),(expected[0],expected[1]|2))
                guard.GetForegroundWindow.return_value=10

    def test_shared_board(self):
        a,c,items=perspective(*self.pair,1)
        goal=a["empty_boards"][0]
        self.team.claims[2]=("place",goal,1,"SushiFish")
        task=("place",goal,2,"SushiFish")
        self.assertIsNone(self.team.decide(1,lambda *_:task,(a,c,items),True))

    def test_crate_overlap(self):
        r,w=self.pair
        for o in w["objects"]:
            if o["kind"]=="ServerChefSynchroniser":
                o["position"].update(x=20.58,z=-6.2 if o["name"]=="Player 1" else -5.401)
        for p in (1,2):
            a,c,_=perspective(r,w,p)
            self.assertIn(grid(c),a["walkable"])
            self.assertTrue(a["routes"]["(6, -3)"])
            from sushi_motion import route_to
            self.assertTrue(route_to(grid(c),(18,-3),a["walkable"]))

    def test_only_one_yields(self):
        a,c,_=perspective(*self.pair,1)
        d=a["p1"]
        d["position"].update(x=12,z=-2.4)
        c["position"].update(x=10.8,z=-2.4)
        task=("fetch",(6,-3),1,"Fish")
        self.team.close=(((9,-2),(10,-2)),0)
        self.assertEqual(self.team.sidestep(1,a,c,task,task),task)
        self.assertEqual(self.team.sidestep(2,dict(a,p1=c),d,task,task)[3],"yield")
