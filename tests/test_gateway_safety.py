import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.gateway_safety import safe_proxy

class GatewaySafetyTests(unittest.TestCase):
    def test_empty(self): self.assertIsNone(safe_proxy(None))
    def test_hostname(self): self.assertEqual(safe_proxy("sip.example.com"),"sip.example.com")
    def test_port(self): self.assertEqual(safe_proxy("sip:example.com:5060"),"sip:example.com:5060")
    def test_ipv6(self): self.assertEqual(safe_proxy("[2001:db8::1]:5061"),"[2001:db8::1]:5061")
    def test_credentials(self): self.assertEqual(safe_proxy("sip:user:secret@example.com"),"[redacted]")
    def test_parameters(self): self.assertEqual(safe_proxy("example.com;token=secret"),"[redacted]")
    def test_query(self): self.assertEqual(safe_proxy("example.com?password=secret"),"[redacted]")
    def test_bad_port(self): self.assertEqual(safe_proxy("example.com:99999"),"[redacted]")
    def test_newline(self): self.assertEqual(safe_proxy("example.com\n"),"[redacted]")
    def test_url(self): self.assertEqual(safe_proxy("https://example.com"),"[redacted]")
if __name__=="__main__": unittest.main()
