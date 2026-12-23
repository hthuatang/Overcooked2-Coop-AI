import unittest
from unittest.mock import patch,Mock
from sushi_dash import dash
from sushi_live import dash_time


class DashTests(unittest.TestCase):
    def test_route(self):
        c=dict(position=dict(x=15.4,z=-4.8))
        route=[(13-i,-4) for i in range(6)]
        def check(path=route,partner=(11,-2),elapsed=5):
            return dash_time(c,path,(-1,0),.95,partner,elapsed)
        self.assertTrue(.5<check()<.7)
        self.assertIsNone(check(route[:-1]))
        self.assertIsNone(check(route[:-1]+[(9,-5)]))
        self.assertIsNone(check(partner=(11,-4.7)))
        self.assertIsNone(check(elapsed=1))

    def test_focus_loss(self):
        u=Mock()
        u.GetForegroundWindow.side_effect=[1,1,2]
        with patch("sushi_dash.send_key") as send,patch("sushi_dash.time.monotonic",side_effect=[0,.07,.08]):
            with self.assertRaises(SystemExit):
                dash(u,1,(1,0),.45)
            self.assertEqual([a.args[1:] for a in send.call_args_list],[(77,9),(56,9),(56,11),(77,11)])
