import sys
import tempfile
import unittest
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,'/Users/rockarun/freshthreads-billing')
from portal_handoff import mint
from staff_handoff import verify,HandoffError

class HandoffTests(unittest.TestCase):
    def test_billing_portal_interop_expiry_tamper_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'used.db';secret='synthetic-shared-secret-'*3;now=int(time.time())
            ticket=mint(1,'9000000001','test-staff',secret,now)
            result=verify(ticket,secret,db,now)
            self.assertEqual(result['customerId'],1)
            self.assertEqual(result['actor'],'test-staff')
            with self.assertRaises(HandoffError):verify(ticket,secret,db,now)
            with self.assertRaises(HandoffError):verify(ticket+'x',secret,db,now)
            with self.assertRaises(HandoffError):verify(ticket,secret+'wrong',db,now)
            with self.assertRaises(HandoffError):verify(mint(1,'9000000001','staff',secret,now),secret,db,now+61)
