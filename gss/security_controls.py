"""Composable security primitives for v0.7.0; no external runtime dependency."""
import base64, hashlib, hmac, secrets, struct, time
from collections import defaultdict
from threading import Lock

def _b32decode(secret):
    return base64.b32decode(secret.upper() + "=" * ((8-len(secret)%8)%8))
def new_totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
def totp_code(secret, at=None, step=30, digits=6):
    counter=int((time.time() if at is None else at)//step)
    digest=hmac.new(_b32decode(secret),struct.pack(">Q",counter),hashlib.sha1).digest()
    offset=digest[-1]&15
    number=(struct.unpack(">I",digest[offset:offset+4])[0]&0x7fffffff)%(10**digits)
    return str(number).zfill(digits)
def verify_totp(secret, code, at=None, window=1):
    if not isinstance(code,str) or not code.isdigit() or len(code)!=6: return False
    now=time.time() if at is None else at
    return any(hmac.compare_digest(totp_code(secret,now+delta*30),code) for delta in range(-window,window+1))
def csrf_token(): return secrets.token_urlsafe(32)
def verify_csrf(expected,supplied):
    return bool(expected and supplied and hmac.compare_digest(expected,supplied))
class ConsoleTokenProvider:
    """Development-only provider: tokens are printed, never emailed."""
    def issue(self,purpose,email,token):
        print("[GSS DEV TOKEN] purpose=%s email=%s token=%s"%(purpose,email,token))
class TokenService:
    def __init__(self,provider=None,ttl=1800):
        self.provider=provider or ConsoleTokenProvider(); self.ttl=ttl
    def issue(self,purpose,email):
        if purpose not in ("verify_email","reset_password"): raise ValueError("Unsupported token purpose")
        token=secrets.token_urlsafe(32); self.provider.issue(purpose,email,token)
        return token,int(time.time())+self.ttl
    @staticmethod
    def digest(token): return hashlib.sha256(token.encode()).hexdigest()
class RateLimiter:
    def allow(self,key,limit,window_seconds=60,now=None): raise NotImplementedError
class InMemoryRateLimiter(RateLimiter):
    def __init__(self): self._lock=Lock(); self._buckets=defaultdict(int)
    def allow(self,key,limit,window_seconds=60,now=None):
        slot=int((time.time() if now is None else now)//window_seconds); bucket=(key,slot)
        with self._lock:
            for item in list(self._buckets):
                if item[1]<slot-1: self._buckets.pop(item,None)
            if self._buckets[bucket]>=limit: return False
            self._buckets[bucket]+=1; return True
