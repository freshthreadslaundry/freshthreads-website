"""Local-only customer portal against a private, read-only AWS snapshot."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import secrets
import sqlite3
import time
import threading
from decimal import Decimal, ROUND_HALF_UP
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote, parse_qs

from time_savings import calculate_time_saved
from staff_handoff import verify as verify_handoff, HandoffError
from msg91_auth import verify_access_token, VerificationError

ROOT = Path(__file__).resolve().parents[1]

def normalize_phone(value):
    digits = re.sub(r'\D', '', str(value or ''))
    if len(digits) == 12 and digits.startswith('91'): digits = digits[2:]
    if len(digits) == 11 and digits.startswith('0'): digits = digits[1:]
    return digits if len(digits) == 10 else None

def paise(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

class Store:
    def __init__(self, db, math_path):
        self.db = Path(db).resolve(strict=True)
        spec = importlib.util.spec_from_file_location('snapshot_billing_math', math_path)
        self.math = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.math)
        self.profiles = self.db.parent / 'profile-overrides.sqlite3'
        with sqlite3.connect(self.profiles) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS profiles (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, address TEXT NOT NULL)')
        os.chmod(self.profiles, 0o600)
    def profile(self, customer):
        with sqlite3.connect(self.profiles) as conn:
            override = conn.execute('SELECT name,email,address FROM profiles WHERE customer_id=?', (customer['id'],)).fetchone()
        return dict(name=override[0] if override else customer['name'], phone=customer['phone'],
                    email=override[1] if override else customer['email_address'] or '',
                    address=override[2] if override else customer['address'] or '')
    def update_profile(self, cid, data):
        if not isinstance(data, dict) or set(data) != {'name', 'email', 'address'}:
            raise ValueError('Only name, email and address can be updated.')
        if any(not isinstance(v, str) for v in data.values()): raise ValueError('Profile fields must be text.')
        name, email, address = (data[k].strip() for k in ('name','email','address'))
        if not name or len(name) > 120: raise ValueError('Enter a name between 1 and 120 characters.')
        if len(email) > 254 or (email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email)):
            raise ValueError('Enter a valid email address or leave it blank.')
        if len(address) > 1000: raise ValueError('Address must be 1,000 characters or fewer.')
        if any(ord(ch) < 32 and ch not in '\n\r\t' for ch in name+email+address): raise ValueError('Remove unsupported characters.')
        conn = self.connect()
        try: customer = conn.execute('SELECT id,name,phone,email_address,address FROM customers WHERE id=?', (cid,)).fetchone()
        finally: conn.close()
        if not customer: raise ValueError('Customer not found.')
        with sqlite3.connect(self.profiles) as conn:
            conn.execute('INSERT INTO profiles VALUES (?,?,?,?) ON CONFLICT(customer_id) DO UPDATE SET name=excluded.name,email=excluded.email,address=excluded.address', (cid,name,email,address))
        return self.profile(customer)
    def connect(self):
        conn = sqlite3.connect(self.db.as_uri() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        return conn
    def customer(self, phone):
        conn = self.connect()
        try:
            matches = [dict(r) for r in conn.execute('SELECT id,name,phone FROM customers') if normalize_phone(r['phone']) == phone]
            if len(matches) > 1: raise ValueError('Multiple customer records use this number. Please ask the team to review them.')
            return matches[0] if matches else None
        finally: conn.close()
    def account(self, cid):
        conn = self.connect()
        try:
            customer = conn.execute('SELECT id,name,phone,email_address,address FROM customers WHERE id=?', (cid,)).fetchone()
            if not customer: raise ValueError('Customer no longer exists in this snapshot.')
            invoices = []
            review_invoices = []
            bills = conn.execute('''SELECT b.*,s.payment_status,s.delivery_status FROM bills b
                LEFT JOIN bill_status s ON s.bill_id=b.id WHERE b.customer_id=? ORDER BY b.date DESC,b.id DESC''', (cid,)).fetchall()
            for row in bills:
                bill = dict(row)
                items = [dict(i) for i in conn.execute('SELECT * FROM bill_items WHERE bill_id=? ORDER BY id', (bill['id'],))]
                wallet = conn.execute("SELECT COALESCE(SUM(amount),0) FROM subscription_ledger WHERE bill_id=? AND txn_type='DEBIT'", (bill['id'],)).fetchone()[0]
                paid = bill['payment_status'] == 'Paid'
                try:
                    amounts = self.math.totals(bill, items, wallet, paid)
                except ValueError:
                    review_invoices.append(dict(number=f"Bill #{bill['id']}", date=(bill['date'] or '')[:10], reason='Historical amounts need review in the billing system.'))
                    continue
                def amount(key): return paise(amounts[key])
                invoices.append(dict(
                    id=str(bill['id']), number=f"Bill #{bill['id']}", date=(bill['date'] or '')[:10],
                    deliveryDate=(bill['delivery_date'] or '')[:10], cancelled=bool(bill['void']),
                    paymentStatus=bill['payment_status'] or 'Pending', deliveryStatus=bill['delivery_status'] or 'Not Delivered',
                    items=[dict(service=i['service_name'], description='', quantity=i['qty'], unit='kg' if re.search(r'\bkg\b|kilogram', i['service_name'], re.I) else 'item(s)',
                                rate=paise(i['rate']),total=paise(i['total'])) for i in items],
                    subtotal=amount('subtotal'),discount=amount('discount_amount'),expressCharge=amount('surcharge_amount'),
                    invoiceTotal=amount('total_before_wallet'),walletUsed=amount('wallet_used'),advancePaid=amount('advance_paid'),
                    otherPayments=0, settledBalance=amount('balance_amount') if paid and not bill['void'] else 0,
                    amountDue=amount('amount_due')))
            wallet = conn.execute('SELECT current_balance FROM customer_subscriptions WHERE customer_id=?', (cid,)).fetchone()
            return dict(customer=self.profile(customer),walletCredit=paise(wallet[0]) if wallet else 0,
                        invoices=invoices,timeSaved=calculate_time_saved(invoices),reviewInvoices=review_invoices,localTest=True,snapshotDate=self.db.stat().st_mtime)
        finally: conn.close()

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs): super().__init__(*args, directory=str(ROOT), **kwargs)
    def log_message(self, *args): pass  # No customer/request data in logs.
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
        super().end_headers()
    def allowed(self):
        host = self.headers.get('Host', '')
        expected = {f'localhost:{self.server.server_port}',f'127.0.0.1:{self.server.server_port}'}
        origin = self.headers.get('Origin')
        return host in expected and (not origin or origin == 'http://' + host) and self.headers.get('Sec-Fetch-Site') != 'cross-site'
    def json_response(self, status, data, cookie=None):
        payload = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(payload)))
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(payload)
    def token(self, name='ft_local_session'):
        cookie=SimpleCookie()
        try: cookie.load(self.headers.get('Cookie',''))
        except Exception: return None
        return cookie[name].value if name in cookie else None
    def active_customer_session(self):
        session=self.server.sessions.get(self.token())
        if not session or session[1]<time.time(): return None
        if len(session)>2 and self.server.staff_sessions.get(session[2],0)<=time.time(): return None
        return session
    def do_GET(self):
        if not self.allowed(): return self.json_response(403,dict(message='Local requests only.'))
        path=unquote(urlsplit(self.path).path)
        if path == '/api/customer/v1/config': return self.json_response(200,dict(localTest=True, otpConfigured=bool(os.environ.get('MSG91_AUTHKEY', '').strip())))
        if path == '/api/customer/v1/account':
            session=self.active_customer_session()
            if not session: return self.json_response(401,dict(message='Please sign in.'))
            try:
                account=self.server.store.account(session[0])
                account['impersonating']=len(session)>2
                if account['impersonating']:account['staffReturnUrl']=self.server.billing_origin+'/customers'
                return self.json_response(200,account)
            except (ValueError,sqlite3.Error): return self.json_response(422,dict(message='Some invoice amounts need review in the billing system.'))
        if path.startswith('/api/'): return self.json_response(404,dict(message='Unknown endpoint.'))
        # An explicit static allowlist keeps private/server files unreachable.
        parts=Path(path.lstrip('/')).parts
        public_files={'index.html','login.html','account.html','prices.html','terms.html','pay.html','support.html',
                      'base.css','fresh-pop.css','portal.css','app.js','portal.js','msg91-widget.js','engagement.js','portal-api.js','portal-demo.js','prices-data.js','style.css','script.js'}
        if path != '/' and not (len(parts)==1 and parts[0] in public_files) and not (parts and parts[0] in {'assets','images'} and '..' not in parts):
            return self.json_response(404,dict(message='Not found.'))
        if any((ROOT.joinpath(*parts[:n])).is_symlink() for n in range(1,len(parts)+1)):
            return self.json_response(404,dict(message='Not found.'))
        super().do_GET()
    def do_HEAD(self):
        # No alternate handler that can list/read server or database paths.
        self.send_response(405);self.end_headers()
    def do_PATCH(self):
        if not self.allowed(): return self.json_response(403,dict(message='Local requests only.'))
        if unquote(urlsplit(self.path).path) != '/api/customer/v1/profile': return self.json_response(404,dict(message='Not found.'))
        session=self.active_customer_session()
        if not session: return self.json_response(401,dict(message='Please sign in again before saving.'))
        if len(session)>2: return self.json_response(403,dict(message='Staff preview is read-only.'))
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0 < length <= 10000: raise ValueError('Profile request is too large.')
            data=json.loads(self.rfile.read(length))
            profile=self.server.store.update_profile(session[0],data)
            return self.json_response(200,dict(customer=profile))
        except (ValueError,TypeError) as error: return self.json_response(400,dict(message=str(error)))
        except sqlite3.Error: return self.json_response(500,dict(message='Profile could not be saved. Please try again.'))
    def do_POST(self):
        if unquote(urlsplit(self.path).path)=='/staff-handoff': return self.accept_staff_handoff()
        if not self.allowed(): return self.json_response(403,dict(message='Local requests only.'))
        path=unquote(urlsplit(self.path).path)
        if path == '/api/customer/v1/auth/logout':
            ended=self.server.sessions.pop(self.token(),None)
            if ended and len(ended)>2:self.server.staff_sessions.pop(ended[2],None)
            return self.json_response(200,{},'ft_local_session=; HttpOnly; SameSite=Strict; Path=/api/customer/v1; Max-Age=0')
        if path != '/api/customer/v1/auth/msg91': return self.json_response(404,dict(message='Not found.'))
        if self.headers.get('Content-Type','').split(';')[0].strip() != 'application/json':
            return self.json_response(415,dict(message='A JSON verification request is required.'))
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0 < length <= 20000: raise ValueError()
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict) or set(data) != {'accessToken'}: raise ValueError()
            access_token=data['accessToken']
            if not isinstance(access_token,str) or not 1 <= len(access_token) <= 16000: raise ValueError()
        except (ValueError,TypeError): return self.json_response(400,dict(message='A valid verification token is required.'))
        now=time.time()
        digest=hashlib.sha256(access_token.encode()).hexdigest()
        with self.server.auth_lock:
            self.server.auth_attempts=[t for t in self.server.auth_attempts if t > now-60]
            if len(self.server.auth_attempts) >= 20:
                return self.json_response(429,dict(message='Too many attempts. Please wait a minute before trying again.'))
            self.server.auth_attempts.append(now)
            self.server.used_tokens={key:expiry for key,expiry in self.server.used_tokens.items() if expiry > now}
            if digest in self.server.used_tokens:
                return self.json_response(401,dict(message='This verification was already used. Please start again.'))
            self.server.used_tokens[digest]=now+3600
        try:
            phone=verify_access_token(access_token)
            customer=self.server.store.customer(phone)
        except VerificationError as error: return self.json_response(error.status,dict(message=str(error)))
        except ValueError as error: return self.json_response(409,dict(message=str(error)))
        if not customer:
            return self.json_response(404,dict(message='Your phone is verified, but no FreshThreads customer account matches it. Please contact our team.'))
        # Only the identifier returned by MSG91 can determine customer ownership.
        with self.server.auth_lock:
            self.server.sessions.pop(self.token(),None)
            token=secrets.token_urlsafe(32)
            self.server.sessions={key:value for key,value in self.server.sessions.items() if value[1]>now}
            self.server.sessions[token]=(customer['id'],now+8*3600)
        return self.json_response(200,{},f'ft_local_session={token}; HttpOnly; SameSite=Strict; Path=/api/customer/v1; Max-Age=28800')

    def accept_staff_handoff(self):
        # Cross-origin POST is allowed only from the configured billing origin,
        # on this signed-ticket endpoint. All ordinary API origin checks remain.
        expected_hosts={f'localhost:{self.server.server_port}',f'127.0.0.1:{self.server.server_port}'}
        if self.headers.get('Host','') not in expected_hosts or self.headers.get('Origin','').rstrip('/')!=self.server.billing_origin:
            return self.json_response(403,dict(message='Open the portal from the signed-in billing app.'))
        if self.headers.get('Content-Type','').split(';')[0].strip()!='application/x-www-form-urlencoded':
            return self.json_response(415,dict(message='Invalid staff handoff.'))
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=6000:raise ValueError()
            form=parse_qs(self.rfile.read(length).decode(),strict_parsing=True)
            if set(form)!={'ticket'} or len(form['ticket'])!=1:raise ValueError()
            secret=os.environ.get('FT_PORTAL_HANDOFF_SECRET','')
            if not secret:
                key_file=os.environ.get('FT_PORTAL_HANDOFF_SECRET_FILE') or str(self.server.store.db.parent/'staff-handoff.key')
                secret=Path(key_file).read_text().strip()
            data=verify_handoff(form['ticket'][0],secret,self.server.store.db.parent/'staff-handoffs.sqlite3')
            phone=normalize_phone(data['phone'])
            customer=self.server.store.customer(phone) if phone else None
            if not customer or customer['id']!=data['customerId']:raise HandoffError('Customer records do not match. Please contact the team.')
        except (ValueError,UnicodeError,KeyError) as error:
            message=str(error) if isinstance(error,HandoffError) else 'Invalid staff handoff.'
            return self.json_response(401,dict(message=message))
        except (OSError,sqlite3.Error):return self.json_response(503,dict(message='Staff portal access is not configured.'))
        now=time.time();marker=secrets.token_urlsafe(32);token=secrets.token_urlsafe(32)
        with self.server.auth_lock:
            self.server.sessions.pop(self.token(),None)
            self.server.staff_sessions[marker]=now+1800
            self.server.sessions[token]=(customer['id'],now+1800,marker)
        self.send_response(303)
        self.send_header('Location','/account.html')
        self.send_header('Set-Cookie',f'ft_local_session={token}; HttpOnly; SameSite=Strict; Path=/api/customer/v1; Max-Age=1800')
        self.end_headers()

def configure_auth(server):
    server.billing_origin=os.environ.get('FT_BILLING_ORIGIN','http://localhost:8087').rstrip('/')
    server.staff_sessions={}
    server.sessions={}
    server.auth_lock=threading.Lock()
    server.auth_attempts=[]
    server.used_tokens={}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',required=True);parser.add_argument('--billing-math',required=True);parser.add_argument('--port',type=int,default=8085)
    args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.store=Store(args.db,args.billing_math);configure_auth(server)
    print(f'Local test portal: http://localhost:{args.port}/login.html',flush=True)
    server.serve_forever()
if __name__=='__main__': main()
