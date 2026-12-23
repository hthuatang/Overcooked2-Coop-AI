import unittest
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
import timed_salad as t
from kitchen_live import nearest_board,run


def obj(i,x,z=-2.4,name="board",parent="AttachPoint"):
    return dict(id=i,name=name,parent=parent,position=dict(x=x,y=.5,z=z),
                kind="ServerCarryableItem",forward=dict(x=1,z=0))


class TutorialTests(unittest.TestCase):
    def test_board(self):
        left,right=obj(1,9.6),obj(2,24)
        boards=[left,right,obj(3,22,0)]
        self.assertEqual(nearest_board(obj(4,21.6),boards,[],5),right)
        self.assertEqual(nearest_board(obj(4,12),boards,[],5),left)
        self.assertEqual(nearest_board(obj(4,21.6),boards,[obj(6,24)],5),left)

    def test_right_placement(self):
        board=obj(2,24,name="chopping_board")
        board["kind"]="ServerWorkstation"
        def frame(x,placed=False):
            item=obj(5,24 if placed else x+.65,name="Lettuce",
                     parent="AttachPoint" if placed else "Attachment")
            return obj(4,x),{},[board,item]
        with patch("kitchen_live.read_state",side_effect=[frame(20),frame(23),frame(23,True)]),patch("kitchen_live.hold_key") as key,patch("kitchen_live.discard_motion"):
            run(None,None,None)
            self.assertEqual(key.call_args_list[0].args[2],0x4D)
            self.assertEqual(key.call_count,2)

    def test_lettuce_used_by_earlier_ticket(self):
        def frame(seq,ids,cut):
            r=dict(scene="s_tutorial_01",sequence=seq,timeLeft=30,stations=[],
                   ordersAvailable=True,errors=0,orders=[
                       dict(id=str(i),remaining=50,recipe="Salad_Plain(Lettuce)" if i==8 else "Salad_Cucumber(Lettuce,Tomato,Cucumber)") for i in ids])
            items=[obj(1,12,-3.6,"Lettuce")]
            if cut: items.append(obj(2,13.2,-3.6,"ChoppedLettuce"))
            return r,dict(scene=r["scene"],sequence=seq,objects=items)
        frames=[frame(1,[8],True),frame(2,[8,9],True),frame(3,[9],True),frame(4,[9],False)]
        with TemporaryDirectory() as tmp:
            tracker=t.Tracker(log_dir=tmp)
            decisions=[]
            for r,w in frames:
                w["objects"].append(dict(obj(10,13,name="Player 2"),kind="ServerChefSynchroniser"))
                choice=tracker.update(r,w)
                decisions.append(choice and choice[0])
            self.assertEqual(decisions,[None,"9",None,"9"])
            self.assertEqual(tracker.orders["8"]["outcome"],"unknown")

    def test_loose_item_stability(self):
        from tutorial_tracker import location
        item=obj(42,16,1,"Tomato","Tomato(Clone)_Rigidbody")
        self.assertEqual(location(item,None,[],[]),"loose_moving_or_new")
        self.assertEqual(location(item,item,[],[]),"loose_stable")
        moved=dict(item,position=dict(x=16,y=.9,z=1))
        self.assertEqual(location(moved,item,[],[]),"loose_moving_or_new")

    def test_recheck_before_pickup(self):
        stream=t.LiveFrames(None,None,None,Mock(choice=None),None)
        with self.assertRaises(t.Replan):
            stream.check_pickup(42)
