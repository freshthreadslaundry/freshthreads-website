import sys
import os
import json
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from msg91_auth import verify_access_token, VerificationError, VERIFY_URL

class Response:
    def __init__(self,data,status=200):self.data=data;self.status=status
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,*args):return json.dumps(self.data).encode()

class Msg91VerificationTests(unittest.TestCase):
    def test_server_key_and_token_sent_only_to_fixed_endpoint(self):
        def opener(request,timeout):
            self.assertEqual(request.full_url,VERIFY_URL)
            self.assertEqual(request.method,'POST')
            self.assertEqual(request.get_header('Authkey'),'synthetic-key')
            self.assertEqual(json.loads(request.data),{'authkey':'synthetic-key','access-token':'synthetic-token'})
            self.assertEqual(timeout,15)
            return Response({'type':'success','message':'919000000001'})
        with patch.dict(os.environ,{'MSG91_AUTHKEY':'synthetic-key'}):
            self.assertEqual(verify_access_token('synthetic-token',opener),'9000000001')
    def test_provider_permission_errors_are_actionable_without_secrets(self):
        with patch.dict(os.environ,{'MSG91_AUTHKEY':'synthetic-key'}):
            with self.assertRaises(VerificationError) as error:
                verify_access_token('token',lambda *a,**kw:Response({'type':'error','message':'Invalid authkey private-detail','code':201}))
            self.assertIn('authkey or its permissions',str(error.exception))
            self.assertIn('201',str(error.exception))
            self.assertNotIn('private-detail',str(error.exception))
    def test_207_is_authkey_error_not_expired_otp(self):
        with patch.dict(os.environ,{'MSG91_AUTHKEY':'synthetic-key'}):
            with self.assertRaises(VerificationError) as error:
                verify_access_token('token',lambda *a,**kw:Response({'type':'error','message':'Rejected','code':207}))
            self.assertIn('authentication key',str(error.exception))
            self.assertNotIn('expired',str(error.exception))
    def test_missing_key_fails_closed(self):
        with patch.dict(os.environ,{'MSG91_AUTHKEY':''}):
            with self.assertRaises(VerificationError) as error: verify_access_token('token')
            self.assertEqual(error.exception.status,503)
    def test_errors_and_missing_or_non_phone_identity_never_verify(self):
        with patch.dict(os.environ,{'MSG91_AUTHKEY':'synthetic-key'}):
            for data in [{'type':'error','message':'expired'}, {'type':'success'}, {'type':'success','message':'test@example.com'}, {'type':'success','message':'9000000001'}, {'type':'success','message':{'mobile':'919000000001'}}, []]:
                with self.subTest(data=data), self.assertRaises(VerificationError):
                    verify_access_token('token',lambda *a,**kw:Response(data))
    def test_timeout_and_http_error_sanitized(self):
        with patch.dict(os.environ,{'MSG91_AUTHKEY':'synthetic-key'}):
            for exception in [TimeoutError('private detail'),urllib.error.HTTPError(VERIFY_URL,401,'secret',{},None)]:
                def opener(*a,**kw):raise exception
                with self.assertRaises(VerificationError) as error:verify_access_token('token',opener)
                self.assertNotIn('secret',str(error.exception))
                self.assertNotIn('private detail',str(error.exception))
if __name__=='__main__':unittest.main()
