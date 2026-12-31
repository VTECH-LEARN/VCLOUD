import os
import pathlib
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from vnet import generate
class VNetTests(unittest.TestCase):
    def generate_configs(self,direct):
        with tempfile.TemporaryDirectory() as d:
            out=pathlib.Path(d)/"private"
            args=["generate.py","--endpoint","vpn.example.invalid","--output",str(out),"--extra-client","windows"]
            if direct: args.append("--direct")
            # Stub wg key generation; checks formatting and private file permissions,
            # not cryptography, WireGuard interoperability or live routing.
            keypairs=iter((f"TEST-PRIVATE-{i}",f"TEST-PUBLIC-{i}") for i in range(4))
            with patch.object(sys,"argv",args),patch.object(generate,"keypair",side_effect=lambda:next(keypairs)):
                generate.main()
            self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o700)
            for p in out.iterdir():self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)
            mac=(out/"mac.conf").read_text();phone=(out/"iphone.conf").read_text()
            self.assertIn("Address = 10.77.0.2/32",mac)
            self.assertIn("Address = 10.77.0.3/32",phone)
            self.assertIn("Endpoint = vpn.example.invalid:51820",phone)
            self.assertNotIn("0.0.0.0/0",phone)
            self.assertIn("10.77.0.2/32",phone)
            if direct:
                self.assertFalse((out/"vnet0.conf").exists())
                self.assertIn("ListenPort = 51820",mac)
                self.assertIn("AllowedIPs = 10.77.0.3/32",mac)
            else:
                hub=(out/"vnet0.conf").read_text()
                self.assertIn("--dport 8787",hub)
                self.assertIn("AllowedIPs = 10.77.0.3/32",hub)
                self.assertIn("AllowedIPs = 10.77.0.4/32",hub)
    def test_direct(self):self.generate_configs(True)
    def test_hub(self):self.generate_configs(False)
if __name__=="__main__":unittest.main()
