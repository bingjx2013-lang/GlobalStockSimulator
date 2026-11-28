import base64, hashlib, hmac, json, os, time

def hash_password(password):
    if len(password) < 12: raise ValueError('Password must be at least 12 characters')
    salt=os.urandom(16); digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000)
    return base64.urlsafe_b64encode(salt).decode().rstrip('=')+'$'+base64.urlsafe_b64encode(digest).decode().rstrip('=')

def verify_password(password, stored):
    try:
        s,d=stored.split('$',1); salt=base64.urlsafe_b64decode(s+'='*(-len(s)%4)); expected=base64.urlsafe_b64decode(d+'='*(-len(d)%4))
        return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000),expected)
    except Exception: return False

def _b64(x): return base64.urlsafe_b64encode(x).decode().rstrip('=')
def issue_token(uid, role, secret, ttl):
    now=int(time.time()); payload=_b64(json.dumps({'sub':uid,'role':role,'iat':now,'exp':now+ttl},separators=(',',':')).encode())
    return payload+'.'+_b64(hmac.new(secret.encode(),payload.encode(),hashlib.sha256).digest())
def read_token(token,secret):
    try:
        p,s=token.split('.',1); expected=_b64(hmac.new(secret.encode(),p.encode(),hashlib.sha256).digest())
        if not hmac.compare_digest(s,expected): return None
        data=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))
        return data if int(data['exp'])>=int(time.time()) else None
    except Exception: return None
