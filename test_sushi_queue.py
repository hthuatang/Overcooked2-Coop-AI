import unittest
from unittest.mock import Mock
from sushi_coop import Partner
from sushi_auto import confirmed


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.policy=Partner(Mock())
        self.policy.agent.belief.return_value=[.5,.5]
        self.p=dict(position=dict(x=0,z=0),forward=dict(x=1,z=0))
        self.dish=dict(position=dict(x=.65,z=0),parent="Attachment",id=4,name="Plate")
        self.a=dict(sequence=1,partner=(9,9),p1=dict(self.p,position=dict(x=9,z=9)),
                    orders=[(1,"Sushi_Plain(Fish)","fetch"),(2,"Sushi_Plain(Prawn)",("Prawn","plated",4))],
                    serving=(2,2),spare={(1,0)},walkable=[(0,0)],seconds=60,
                    crates={"Fish":(3,0)},empty_boards=[],empty_plates={},contents={4:["Prawn"]},
                    routes={"(1, 0)":[(0,0)],"(3, 0)":[(0,0)]})

    def decide(self):
        return self.policy((self.a,self.p,[self.dish]),False)

    def test_park_then_retrieve(self):
        task=self.decide()
        self.assertEqual(task[0],"park")
        self.dish.update(parent="AttachPoint",position=dict(x=1.2,z=0))
        self.assertTrue(confirmed((self.a,self.p,[self.dish]),task))
        self.assertEqual(self.decide()[0],"fetch")
        self.a["orders"].pop(0)
        self.assertEqual(self.decide()[0],"pickup")

    def test_wait_then_serve(self):
        self.a["spare"].clear()
        self.assertIsNone(self.decide())
        self.a["orders"].pop(0)
        self.assertEqual(self.decide()[:3],("serve",(2,2),2))

    def test_final_seconds(self):
        self.a["seconds"]=5
        self.assertEqual(self.decide()[0],"serve")
        self.a["orders"].pop()
        self.assertEqual(self.decide()[0],"park")

    def test_duplicate_recipe(self):
        self.a["orders"][0]=(1,"Sushi_Plain(Prawn)","fetch")
        self.assertEqual(self.decide()[2],1)

    def test_reserve_last_plate(self):
        self.dish.update(name="ChoppedPrawn")
        self.a["orders"][1]=(2,"Sushi_Plain(Prawn)",("Prawn","cut",4))
        self.a["contents"]={5:[]}
        self.a["empty_plates"]={5:(1,0)}
        task=self.decide()
        self.assertEqual(task[0],"park")
        self.a["empty_plates"][6]=(1,0)
        self.assertEqual(self.decide()[0],"plate")
        del self.a["empty_plates"][6]
        self.a["orders"][0]=(1,"Sushi_Plain(Fish)",("Fish","plated",7))
        self.assertEqual(self.decide()[0],"plate")
        self.dish.update(parent="AttachPoint",position=dict(x=1.2,z=0))
        self.assertTrue(confirmed((self.a,self.p,[self.dish]),task))

    def test_shortage_and_return(self):
        self.a["orders"][0]=(1,"Sushi_Plain(Fish)",("Fish","cut",8))
        self.dish.update(parent="AttachPoint",position=dict(x=1.2,z=0))
        self.assertIsNone(self.decide())
        self.policy.shortage=(1,-10)
        self.assertEqual(self.decide()[0],"pickup")
        self.dish.update(parent="Attachment",position=dict(x=.65,z=0))
        self.assertEqual(self.decide()[0],"serve")
        self.a["contents"][5]=[]
        self.assertEqual(self.decide()[0],"park")
        self.assertIsNone(self.policy.shortage)

    def test_stack(self):
        from sushi_preview import accessible_plates
        def plate(i,y):
            return dict(id=i,kind="ServerCarryableItem",name="Plate",parent="StackAttachment",
                        position=dict(x=1.2,y=y,z=0))
        objects=[plate(4,.7),plate(5,.6),plate(6,.5)]
        cells={5:(1,0),6:(1,0)}
        self.a["contents"].update({5:[],6:[]})
        self.assertEqual(accessible_plates(cells,self.a["contents"],objects),{})
        self.assertEqual(accessible_plates(cells,self.a["contents"],objects[1:]),{5:(1,0)})
        self.assertEqual(self.policy((self.a,self.p,objects),False),("pickup",(1,0),4,"Prawn"))
        self.a["partner"]=(1.2,1.2)
        self.a["p1"]=dict(self.p,position=dict(x=1.2,z=1.2))
        fish=dict(id=8,name="ChoppedFish",position=dict(x=1.85,z=1.2),parent="Attachment")
        self.assertEqual(self.policy((self.a,self.p,objects+[fish]),False)[2],4)
        self.a["partner"]=(9,9)
        self.dish.update(name="ChoppedFish",id=8)
        self.assertEqual(self.decide()[0],"park")

    def test_shared_crate(self):
        self.a["partner"]=(3.6,1.2)
        self.dish.update(parent="AttachPoint")
        self.assertEqual(self.decide()[0],"fetch")
        self.a["routes"]["(3, 0)"]=None
        self.assertIsNone(self.decide())

    def test_delivery_relay(self):
        from sushi_dual import Team
        team=Team()
        team.claims[1]=("serve",(2,2),1,"Fish")
        self.dish.update(parent="AttachPoint",position=dict(x=1.2,z=0))
        def plan():
            return team.decide(2,self.policy,(self.a,self.p,[self.dish]),False)
        self.assertEqual(plan()[0],"pickup")
        self.dish.update(parent="Attachment",position=dict(x=.65,z=0))
        self.assertEqual(plan()[0],"stage")
        team.release(1)
        self.a["orders"].pop(0)
        self.assertEqual(plan()[0],"serve")
