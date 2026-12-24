import os, json, secrets, hashlib
from urllib.request import Request, urlopen

def configured():
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVER_KEY"))

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def request(table, method="GET", data=None, query=""):
    key=os.environ["SUPABASE_SERVER_KEY"]
    url=os.environ["SUPABASE_URL"].rstrip("/")+"/rest/v1/"+table+query
    headers={"apikey":key,"Content-Type":"application/json","Prefer":"return=representation"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"]="Bearer "+key
    req=Request(url,data=None if data is None else json.dumps(data,allow_nan=False).encode(),headers=headers,method=method)
    with urlopen(req,timeout=20) as response:
        return json.load(response)

def save_search(criteria, plans, *, email=None):
    token=secrets.token_urlsafe(32)
    data={"token_hash":digest(token),"criteria":criteria,"plans":plans}
    if email is not None:
        data["email"]=email
    request("planora_searches","POST",data)
    return token
