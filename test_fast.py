import unittest
from oc2_state.read_fast import matches

class FocusTest(unittest.TestCase):
    def test_two_chefs(self):
        chef=dict(id=2,position=dict(x=1,z=2))
        p=dict(chef,name="Player 2",pickup=632922,placement=0,available=True)
        r=dict(scene="s_sushi_1_1",sequence=42,errors=0,players=[p],
               highlights=[dict(id=632922),dict(id=630666)])
        a=dict(sequence=42,targets={632922:(18,-4),630666:(9,-3)})
        task=("fetch",(18,-4),1,"SushiPrawn")
        self.assertTrue(matches(r,a,chef,task))
        self.assertFalse(matches(r,a,chef,("pickup",(9,-3),1,"plate")))
        self.assertFalse(matches(r,a,chef,("place",(18,-4),1,"X")))
        p["pickup"]=0
        self.assertFalse(matches(r,a,chef,task))
        r["sequence"]=40
        self.assertIsNone(matches(r,a,chef,task))

class HatchTest(unittest.TestCase):
    def test_lower_edge(self):
        from sushi_serve import hatch_selected
        a=dict(sequence=11,targets={5:(18,-1),6:(18,-3)},serve_id=5,serve_pos=(21.6,-1.8))
        c=dict(id=2,position=dict(x=20.6,z=-3.6))
        p=dict(id=2,name="Player 2",available=True,placement=5,position=dict(x=20.6,z=-2.55))
        r=dict(scene="s_sushi_1_1",errors=0,sequence=12,players=[p],highlights=[dict(id=5)])
        t=("serve",(18,-1),"4","SushiFish")
        self.assertTrue(hatch_selected(r,a,c,t))
        self.assertFalse(matches(r,a,c,t))
        p["placement"]=6
        self.assertFalse(hatch_selected(r,a,c,t))
        p["placement"]=5
        r["highlights"]=[]
        self.assertFalse(hatch_selected(r,a,c,t))

class ServeBoundary(unittest.TestCase):
    def test_three_longer_routes(self):
        from unittest.mock import patch
        from sushi_serve import ready_to_serve
        from sushi_preview import grid
        a={"serve_pos":(21.6,-1.8)}
        for x,z in [(20.58,-3.18),(20.53,-3.07),(20.50,-3.08)]:
            c={"position":{"x":x,"z":z}}
            self.assertEqual(grid(c),(17,-3))
            with patch("sushi_serve.selected_now",side_effect=[False,True]):
                self.assertTrue(ready_to_serve(a,c,None,True))
            with patch("sushi_serve.selected_now",return_value=False):
                self.assertFalse(ready_to_serve(a,c,None,True))
