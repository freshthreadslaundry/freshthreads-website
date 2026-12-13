"""Local HTTP tests use synthetic customers and mock MSG91; no paid OTPs sent."""
import sys
import json
import threading
import tempfile
from urllib.parse import urlencode
import unittest
import urllib.request
import urllib.error
import http.cookiejar
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local_portal as portal
from msg91_auth import VerificationError

class Store:
    def customer(self,phone):
        return {'id':1} if phone=='9000000001' else {'id':2} if phone=='9000000002' else None
    def account(self,cid):return {'customer':{'name':f'Synthetic {cid}'},'invoices':[{'id':str(cid)}]}

class Msg91HttpTests(unittest.TestCase):
    def setUp(self):
        self.server=portal.ThreadingHTTPServer(('127.0.0.1',0),portal.Handler)
        portal.configure_auth(self.server);self.server.store=Store()
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.base=f'http://localhost:{self.server.server_port}'
        class BrowserRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):
                request=super().redirect_request(*args,**kwargs)
                if request:request.remove_header('Origin')
                return request
        self.client=urllib.request.build_opener(BrowserRedirect(),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):self.server.shutdown();self.server.server_close()
    def request(self,path,data=None,headers=None,method=None):
        req=urllib.request.Request(self.base+path,data=json.dumps(data).encode() if data is not None else None,
            headers={'Content-Type':'application/json',**(headers or {})},method=method)
        try:
            with self.client.open(req) as response:return response.status,json.loads(response.read()),response.headers
        except urllib.error.HTTPError as error:return error.code,json.loads(error.read()),error.headers
    def test_verified_identity_customer_scope_replay_and_logout(self):
        verify='/api/customer/v1/auth/msg91'
        self.assertEqual(self.request('/api/customer/v1/account')[0],401)
        with patch.object(portal,'verify_access_token',return_value='9000000001') as provider:
            status,_,headers=self.request(verify,{'accessToken':'token-one'})
            self.assertEqual(status,200);self.assertIn('HttpOnly',headers['Set-Cookie'])
            self.assertIn('SameSite=Strict',headers['Set-Cookie'])
            self.assertEqual(self.request('/api/customer/v1/account')[1]['customer']['name'],'Synthetic 1')
            self.assertEqual(self.request(verify,{'accessToken':'token-one'})[0],401)
            self.assertEqual(provider.call_count,1)
            self.assertEqual(self.request(verify,{'accessToken':'x','phone':'9000000002'})[0],400)
        with patch.object(portal,'verify_access_token',return_value='9000000002'):
            self.assertEqual(self.request(verify,{'accessToken':'token-two'})[0],200)
            self.assertEqual(self.request('/api/customer/v1/account')[1]['invoices'],[{'id':'2'}])
        self.assertEqual(self.request('/api/customer/v1/auth/logout',{})[0],200)
        self.assertEqual(self.request('/api/customer/v1/account')[0],401)
    def test_no_bypass_missing_key_invalid_tokens_unknown_customer_and_origin(self):
        verify='/api/customer/v1/auth/msg91'
        self.assertEqual(self.request('/api/customer/v1/auth/test-login',{'phone':'9000000001'})[0],404)
        with patch.dict(portal.os.environ,{'MSG91_AUTHKEY':''}):
            self.assertFalse(self.request('/api/customer/v1/config')[1]['otpConfigured'])
            self.assertEqual(self.request(verify,{'accessToken':'missing-key'})[0],503)
        with patch.object(portal,'verify_access_token',side_effect=VerificationError('Expired')):
            self.assertEqual(self.request(verify,{'accessToken':'invalid'})[0],401)
        with patch.object(portal,'verify_access_token',return_value='9000000003'):
            self.assertEqual(self.request(verify,{'accessToken':'unknown'})[0],404)
        self.assertEqual(self.request('/api/customer/v1/account')[0],401)
        self.assertEqual(self.request(verify,{'accessToken':'cross-origin'},{'Origin':'https://example.com'})[0],403)
        for path in ['/dev/msg91_auth.py','/.env','/.env.example','/assets/%2e%2e/.env']:
            self.assertEqual(self.request(path)[0],404)
    def test_old_staff_entry_points_are_gone(self):
        for path in ['/staff.html','/staff.js','/api/customer/v1/admin/session']:
            self.assertEqual(self.request(path)[0],404)
        self.assertEqual(self.request('/api/customer/v1/admin/login',{'code':'anything'})[0],404)
        self.assertEqual(self.request('/api/customer/v1/admin/impersonate',{'phone':'9000000001'})[0],404)
    def test_billing_handoff_customer_scope_readonly_origin_and_replay(self):
        sys.path.insert(0,'/Users/rockarun/freshthreads-billing')
        from portal_handoff import mint
        secret='synthetic-handoff-secret-'*3
        with tempfile.TemporaryDirectory() as tmp, patch.dict(portal.os.environ,{'FT_PORTAL_HANDOFF_SECRET':secret}):
            self.server.store.db=Path(tmp)/'snapshot.db'
            ticket=mint(1,'9000000001','test-staff',secret)
            def handoff(ticket,origin):
                request=urllib.request.Request(self.base+'/staff-handoff',data=urlencode({'ticket':ticket}).encode(),headers={'Content-Type':'application/x-www-form-urlencoded','Origin':origin})
                try:
                    with self.client.open(request) as response:return response.status,response.read()
                except urllib.error.HTTPError as error:return error.code,error.read()
            self.assertEqual(handoff(ticket,'https://evil.example')[0],403)
            self.assertEqual(handoff(ticket,self.server.billing_origin)[0],200)
            account=self.request('/api/customer/v1/account')[1]
            self.assertTrue(account['impersonating']);self.assertEqual(account['customer']['name'],'Synthetic 1')
            self.assertEqual(account['staffReturnUrl'],self.server.billing_origin+'/customers')
            self.assertEqual(self.request('/api/customer/v1/profile',{'name':'Wrong','email':'','address':''},method='PATCH')[0],403)
            self.assertEqual(handoff(ticket,self.server.billing_origin)[0],401)
            self.assertEqual(handoff(mint(2,'9000000001','test-staff',secret),self.server.billing_origin)[0],401)
            self.assertEqual(self.request('/api/customer/v1/auth/logout',{})[0],200)
            self.assertEqual(self.request('/api/customer/v1/account')[0],401)
    def test_rate_limit(self):
        with patch.object(portal,'verify_access_token',side_effect=VerificationError('Invalid')):
            for i in range(20):self.assertEqual(self.request('/api/customer/v1/auth/msg91',{'accessToken':str(i)})[0],401)
            self.assertEqual(self.request('/api/customer/v1/auth/msg91',{'accessToken':'limited'})[0],429)
if __name__=='__main__':unittest.main()
