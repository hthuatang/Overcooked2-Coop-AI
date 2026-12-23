import unittest
import json
from pathlib import Path
from sushi_preview import analyze,grid,neighbors


class SushiReplay(unittest.TestCase):
    def test_opening(self):
        root=Path(__file__).parent/"oc2_state"
        frames=[json.loads((root/"sushi_opening.json").read_text())]
        frames.extend(json.loads(s) for s in (root/"sushi_observations.jsonl").read_text().splitlines())
        reports=[analyze(*pair) for pair in frames]
        self.assertEqual([a["orders"][0][2][1] for a in reports[1:]],["cut","cut","plated","plated"])
        self.assertEqual(reports[-1]["orders"][1][2][1],"on_board")
        self.assertNotIn((7,-6),reports[-1]["empty_boards"])
        blocked={grid(o) for o in frames[-1][0]["stations"] if o["kind"]=="ServerAttachStation"}
        route=reports[-1]["routes"]["(7, -6)"]
        self.assertIsNone(route)
        r,w=frames[-1]
        player=next(o for o in w["objects"] if o["name"]=="Player 1")
        player["position"].update(x=12,z=0)
        route=analyze(r,w)["routes"]["(7, -6)"]
        self.assertTrue(route)
        self.assertIn(route[-1],neighbors((7,-6)))
        self.assertFalse(set(route)&blocked)
        for a,b in zip(route,route[1:]):
            self.assertIn(b,neighbors(a))

class DockTests(unittest.TestCase):
    def test_direct(self):
        from sushi_live import motion
        c=dict(position=dict(x=19.15,z=-1.24),forward=dict(x=1,z=0))
        key,t=motion(c,[(16,-1),(17,-1)],(18,-1))
        self.assertEqual(key,(1,0))
        self.assertGreater(t,.24)
        c["position"]["x"]=20.6
        self.assertIsNone(motion(c,[(17,-1)],(18,-1)))

    def test_turn(self):
        from sushi_live import motion
        c=dict(position=dict(x=19.2,z=-1.2),forward=dict(x=1,z=0))
        self.assertLess(motion(c,[(16,-1),(17,-1)],(17,-2))[1],.21)

class StackTests(unittest.TestCase):
    def test_new_plate_in_stack(self):
        from sushi_auto import confirmed
        task=("plate",(18,-3),1,"SushiPrawn")
        dish=["SushiPrawn"]
        item=dict(id=2,parent="StackAttachment",position=dict(x=21.6,z=-3.6))
        chef=dict(position=dict(x=20.6,z=-3.6),forward=dict(x=1,z=0))
        after=({"contents":{1:[],2:dish}},chef,[item])
        self.assertTrue(confirmed(after,task,({"contents":{1:[],2:[]}},chef,[])))
        self.assertFalse(confirmed(after,task,after))
        item["position"]["x"]=12
        self.assertFalse(confirmed(after,task,({"contents":{1:[],2:[]}},chef,[])))
