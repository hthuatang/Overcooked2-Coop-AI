import unittest
from unittest.mock import Mock,patch
from sushi_motion import route_to,diagonal,side_possible,walk_keys
from sushi_auto import retryable

class MotionTests(unittest.TestCase):
    def test_open(self):
        cells={(i,j) for i in range(4) for j in range(4)}
        r=route_to((0,0),(4,3),cells)
        self.assertEqual(r,[(0,0),(1,1),(2,2),(3,3)])
        key,t=diagonal(dict(position=dict(x=0,z=0)),r)
        self.assertEqual(key,(1,-1))
        self.assertAlmostEqual(t,3*1.2*2**.5/6.1)

    def test_corner(self):
        self.assertIsNone(route_to((0,0),(2,1),[(0,0),(1,1)]))
        r=route_to((0,0),(2,1),[(0,0),(1,0),(1,1)])
        self.assertEqual(r[1],(1,0))

    def test_release(self):
        u=Mock()
        u.GetForegroundWindow.side_effect=[1,1,2]
        with patch("sushi_motion.send_key") as send:
            with self.assertRaises(SystemExit):
                walk_keys(u,1,(1,-1),.5)
            self.assertEqual([a.args[1:] for a in send.call_args_list],[(77,9),(72,9),(72,11),(77,11)])

    def test_side(self):
        f=({"blocked":[(1,0)],"partner":(5,5)},dict(position=dict(x=0,z=0),forward=dict(x=0,z=1)),[])
        task=("pickup",(1,0),1,"SushiFish")
        self.assertTrue(side_possible(f,task))
        self.assertFalse(side_possible(f,("chop",*task[1:])))
        f[0]["blocked"].append((0,1))
        self.assertFalse(side_possible(f,task))

    def test_retry(self):
        f=({"contents":{}},{},[])
        task=("pickup",(1,0),1,"SushiFish")
        with patch("sushi_auto.choose",return_value=task):
            self.assertTrue(retryable(f,f,task,False))
            self.assertFalse(retryable(f,({"contents":{1:["SushiFish"]}},{},[]),task,False))
            self.assertFalse(retryable(f,f,("serve",*task[1:]),False))
