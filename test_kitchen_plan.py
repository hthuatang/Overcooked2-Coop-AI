import json
import unittest
from pathlib import Path
from kitchen_plan import plan,parse,single_cut


class Planner(unittest.TestCase):
    def setUp(self):
        self.r,self.w=json.loads(Path("oc2_state/sushi_opening.json").read_text())
        self.r["scene"]=self.w["scene"]="unseen"
    def tasks(self,recipe):
        self.r["orders"]=[dict(id="1",recipe=recipe)]
        return plan(self.r,self.w)["tasks"]
    def test_renamed(self):
        recipe="OtherName(SushiFish)"
        self.assertEqual(single_cut(recipe),"SushiFish")
        self.assertEqual([t["action"] for t in self.tasks(recipe)],["fetch","chop","plate","serve"])
    def test_hierarchy(self):
        tasks=self.tasks("Dinner(Fillet@Fry(SushiFish),SushiPrawn,?Extra)")
        self.assertEqual([t["action"] for t in tasks],["fetch","chop","fry","fetch","chop","plate","serve"])
        self.assertEqual(tasks[-2]["after"],[2,4])
        self.assertEqual(tasks[-1]["after"],[5])
    def test_cut_before_heat(self):
        for step in ("Fry","Boil"):
            tasks=self.tasks(f"Dinner(Fillet@{step}(Pieces@Cut(SushiFish)))")
            self.assertEqual([t["action"] for t in tasks],
                             ["fetch","chop",step.lower(),"plate","serve"])
            self.assertEqual(tasks[2]["after"],[1])
        self.w["objects"].append(dict(id=42,name="ChoppedSushiFish",kind="ServerCarryableItem"))
        tasks=self.tasks("Dinner(Fillet@Boil(Pieces@Cut(SushiFish)))")
        self.assertEqual([t["action"] for t in tasks],["collect","boil","plate","serve"])
        self.assertEqual(tasks[1]["after"],[0])

    def test_assemble_before_bake(self):
        recipe="Dinner(Pie@Bake(Filling@Assemble(SushiFish@Cut,SushiPrawn@Cut)))"
        tasks=self.tasks(recipe)
        self.assertEqual([t["action"] for t in tasks],
                         ["fetch","chop","fetch","chop","combine","bake","plate","serve"])
        self.assertEqual(tasks[4]["after"],[1,3])
        self.assertEqual(tasks[5]["after"],[4])
        self.assertEqual(tasks[6]["after"],[5])
        self.assertEqual(plan(self.r,self.w)["ready"],[0,2])

    def test_partial(self):
        plate=next(s for s in self.r["stations"] if s["kind"]=="ServerIngredientContainer")
        plate["contents"]=[dict(name="Lettuce")]
        self.r["orders"]=[dict(id=str(n),recipe="Salad(Lettuce,Tomato)") for n in (1,2)]
        for s,name in zip([s for s in self.r["stations"] if s["kind"]=="ServerPickupItemSpawner"],["Lettuce","Tomato"]):
            s["state"]=name
        tasks=plan(self.r,self.w)["tasks"]
        self.assertEqual([t["target"] for t in tasks if t["action"]=="fetch"],["Tomato","Lettuce","Tomato"])
    def test_unrecognized(self):
        self.assertIsNone(single_cut("Dish(Meat)"))
        self.tasks("Dish(Meat)")
        self.assertTrue(plan(self.r,self.w)["issues"])
        for r in ["?","A(B","A(B,)","A(B))"]:
            with self.assertRaises(ValueError):
                parse(r)
    def test_inventory(self):
        self.w["objects"].append(dict(id=44,name="ChoppedSushiFish",kind="ServerCarryableItem"))
        tasks=self.tasks("Double(SushiFish,SushiFish)")
        self.assertEqual([t["action"] for t in tasks],["collect","fetch","chop","plate","serve"])
    def test_mismatch(self):
        self.w["sequence"]+=1
        with self.assertRaises(ValueError):
            plan(self.r,self.w)

    def test_pot_and_plate(self):
        recipe="AnyRoll(Seaweed,BoiledSushiRice@Pot(SushiRice),SushiFish)"
        for t in self.r["orders"]:
            t["recipe"]=recipe
        handler=dict(kind="ServerCookingHandler",id=-1,state="Progressing",position={},progress=3)
        pot=dict(kind="ServerIngredientContainer",name="pot",id=-1,position={},contents=[dict(name="SushiRice")])
        self.r["stations"].extend([handler,pot])
        def rice():
            return [t["action"] for t in plan(self.r,self.w)["tasks"] if t["target"]=="BoiledSushiRice"]
        self.assertEqual(rice(),["monitor_cooking","boil"])
        handler["state"]="Completed"
        self.assertEqual(rice(),["remove_pot","boil"])
        pot["contents"]=[]
        plate=next(s for s in self.r["stations"] if s["kind"]=="ServerIngredientContainer")
        plate["contents"]=[dict(name="SushiRice",path="/CookedCompositeAssembledNode:Cooked")]
        self.assertEqual(rice(),["boil"])
        plate["contents"][0]["path"]=""
        self.assertEqual(rice(),["boil","boil"])

    def test_fire_and_cleanup(self):
        fire=dict(kind="ServerFlammable",state="onFire",progress=1,id=71,position={})
        handler=dict(kind="ServerCookingHandler",state="Ruined",id=72,position={})
        self.r["stations"].extend([fire,handler,dict(kind="ServerFireExtinguishSpray",id=73,position={})])
        self.assertTrue(plan(self.r,self.w)["emergency"])
        tool=dict(id=73,kind="ServerCarryableItem",name="extinguisher",parent="AttachPoint")
        self.w["objects"].append(tool)
        self.assertEqual(self.tasks("Roll(SushiFish)")[1]["after"],[0])
        tool["parent"]="Attachment"
        self.assertEqual(self.tasks("Roll(SushiFish)")[0]["action"],"extinguish")
        self.r["stations"].remove(fire)
        self.assertEqual(self.tasks("Roll(SushiFish)")[0]["action"],"discard_ruined")

    def test_delivery_lag(self):
        plate=next(s for s in self.r["stations"] if s["kind"]=="ServerIngredientContainer")
        plate["contents"]=[dict(name="SushiFish")]
        obj=next(o for o in self.w["objects"] if o["id"]==plate["id"])
        obj["position"]=next(s["position"] for s in self.r["stations"] if s["kind"]=="ServerPlateStation")
        obj["parent"]="Attachment"
        self.assertEqual(self.tasks("Roll(SushiFish)")[0]["action"],"serve")
        obj["parent"]="plate_Rigidbody"
        self.assertEqual(self.tasks("Roll(SushiFish)")[0]["action"],"fetch")
