"""MSG91 server-side verification. Never trust identifiers provided by a browser."""
import json
import os
import re
import urllib.request
import urllib.error

VERIFY_URL = 'https://control.msg91.com/api/v5/widget/verifyAccessToken'

class VerificationError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.status = status

def rejection(data, http_status=None):
    message = str(data.get('message', '')) if isinstance(data, dict) else ''
    code = str(data.get('code', '')) if isinstance(data, dict) else ''
    suffix = f' (MSG91 code {code})' if re.fullmatch(r'[A-Za-z0-9_-]{1,30}', code) else ''
    if code == '207':
        return VerificationError('MSG91 rejected the server authentication key (code 207). Set MSG91_AUTHKEY to the account Authkey and restart the server.', 502)
    if re.search(r'auth.?key|unauthori|permission|access denied|forbidden', message, re.I):
        return VerificationError('MSG91 rejected the server authkey or its permissions. Check the authkey and assigned rule.' + suffix, 502)
    if re.search(r'ip.*(block|white)|white.*ip', message, re.I):
        return VerificationError('MSG91 blocked the server IP. Check the authkey IP restrictions.' + suffix, 502)
    if http_status in (401, 403):
        return VerificationError(f'MSG91 refused server verification (HTTP {http_status}). Check the authkey, assigned rule and IP restrictions.' + suffix, 502)
    return VerificationError('Your verification is invalid, expired or already used. Please start again.' + suffix)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None

def verify_access_token(token, opener=None):
    authkey = os.environ.get('MSG91_AUTHKEY', '').strip()
    if not authkey: raise VerificationError('Phone login is not configured yet. Please contact our team.', 503)
    if not isinstance(token, str) or not 1 <= len(token) <= 16000:
        raise VerificationError('A verification token is required.', 400)
    request = urllib.request.Request(VERIFY_URL,
        data=json.dumps({'authkey': authkey, 'access-token': token}).encode(),
        headers={'Content-Type': 'application/json', 'Accept': 'application/json', 'authkey': authkey}, method='POST')
    try:
        open_request = opener or urllib.request.build_opener(NoRedirect()).open
        with open_request(request, timeout=15) as response:
            if response.status != 200: raise VerificationError('Phone verification failed. Please start again.')
            data = json.loads(response.read(65537))
    except urllib.error.HTTPError as error:
        try: details = json.loads(error.read(65537))
        except (ValueError, TypeError, OSError): details = {}
        raise rejection(details, error.code) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise VerificationError('Verification is temporarily unavailable. Please start again in a moment.', 502) from None
    if not isinstance(data, dict) or data.get('type') != 'success':
        raise rejection(data)
    # The official response is {type: success, message: '91XXXXXXXXXX'}.
    # Do not decode an unverified JWT or fall back to a client-provided number.
    identifier = data.get('message')
    if not isinstance(identifier, str) or not re.fullmatch(r'91[6-9][0-9]{9}', identifier):
        raise VerificationError('Please verify an Indian mobile number to open your FreshThreads account.')
    return identifier[2:]
