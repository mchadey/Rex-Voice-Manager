"""Pure routing tests; no PBX or database connection."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.routing import resolve
class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.nodes=[dict(kind=k,id=k,name=k,number=n,enabled=True) for k,n in [("extension","100"),("voicemail","100"),("ring_group","700"),("ivr","800")]]
    def route(self,a,d):
        return resolve(a,d,"demo.test",self.nodes)
    def test_extension(self): self.assertEqual(self.route("transfer","100 XML demo.test")["kind"],"extension")
    def test_voicemail(self): self.assertEqual(self.route("transfer","*99100 XML demo.test")["kind"],"voicemail")
    def test_ring(self): self.assertEqual(self.route("menu-exec-app","transfer 700 XML demo.test")["kind"],"ring_group")
    def test_nested(self): self.assertEqual(self.route("menu-sub","ivr")["target"],"ivr")
    def test_repeat(self): self.assertEqual(self.route("menu-top","")["kind"],"repeat")
    def test_cross_domain(self): self.assertEqual(self.route("transfer","100 XML other.test")["kind"],"cross-domain")
    def test_ambiguous(self):
        self.nodes.append(dict(self.nodes[0],id="duplicate"))
        self.assertEqual(self.route("transfer","100 XML demo.test")["kind"],"ambiguous")
    def test_unknown(self):
        self.assertEqual(self.route("bridge","private-data"),{"kind":"unresolved","label":"Unresolved technical route","target":None})
    def test_missing(self): self.assertEqual(self.route("transfer","999 XML demo.test")["kind"],"unresolved")
    def test_exit(self): self.assertEqual(self.route("menu-exit","")["kind"],"exit")
if __name__=="__main__": unittest.main()
