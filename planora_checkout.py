import os, re, uuid, hmac, hashlib
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import json
from datetime import datetime, timezone
from planora_store import request, digest

BASE="https://www.planora.immo"
def stripe_call(path, params=None, idem=None):
    key=os.environ.get("STRIPE_SECRET_KEY","")
    if not key.startswith(("sk_test_","rk_test_","sk_live_","rk_live_")):
        raise ValueError("Paiement indisponible")
    headers={"Authorization":"Bearer "+key,"Content-Type":"application/x-www-form-urlencoded"}
    if idem: headers["Idempotency-Key"]=idem
    data=urlencode(params).encode() if params is not None else None
    try:
        with urlopen(Request("https://api.stripe.com/v1/"+path,data=data,headers=headers),timeout=25) as r:
            return json.load(r)
    except HTTPError as e:
        try:
            err=json.loads(e.read()).get("error",{})
            code=re.sub(r"[^a-zA-Z0-9_]", "", str(err.get("code") or err.get("type") or "unknown"))[:80]
        except Exception:
            code="unknown"
        detail=str(err.get("message","")) if "err" in locals() else ""
        detail=re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}", "[email]", detail)
        detail=re.sub(r"(?:sk|rk|pk|whsec|cs|pi|acct|req)_[A-Za-z0-9_]+", "[redacted]", detail)
        print("Stripe API failure",e.code,code,detail[:400],flush=True)
        raise ValueError("Stripe: HTTP "+str(e.code)+" / "+code) from None

def checkout(q):
    key=os.environ.get("STRIPE_SECRET_KEY","")
    live=key.startswith(("sk_live_","rk_live_"))
    base=BASE if live else "https://test.planora.immo"
    terms_version="2026-12-20-live-v2" if live else "2026-12-20-test-v2"
    if q.get("terms_accepted") is not True or q.get("terms_version")!=terms_version:
        raise ValueError("Veuillez accepter les CGV en vigueur.")
    if q.get("immediate_consent") is not True: raise ValueError("Veuillez confirmer votre demande de livraison immédiate et la perte du droit de rétractation.")
    token=str(q.get("search_token",""))
    email=str(q.get("email","")).strip()
    req=str(uuid.UUID(str(q.get("request_key",""))))
    if len(token)!=43 or not re.fullmatch(r"[A-Za-z0-9_-]+",token) or len(email)>254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
        raise ValueError("Recherche ou adresse e-mail invalide")
    rows=request("planora_searches",query="?token_hash=eq."+digest(token)+"&expires_at=gt.now()&select=id")
    if not rows: raise ValueError("Recherche expirée, veuillez recommencer")
    sid=rows[0]["id"]
    if not key.startswith(("sk_test_","rk_test_","sk_live_","rk_live_")): raise ValueError("Paiement indisponible")
    order_token=hmac.new(key.encode(),(token+":"+req).encode(),hashlib.sha256).hexdigest()
    existing=request("planora_orders",query="?request_key=eq."+req)
    if not existing:
        oid=str(uuid.uuid4())
        params={"mode":"payment","allowed_payment_method_types[0]":"card","line_items[0][price_data][currency]":"eur","line_items[0][price_data][unit_amount]":"499","line_items[0][price_data][product_data][name]":"Planora - Dossier maison PDF"+(" (TEST)" if not live else ""),"line_items[0][quantity]":"1","customer_email":email,"client_reference_id":oid,"metadata[order_id]":oid,"metadata[terms_version]":terms_version,"metadata[immediate_consent]":"true","metadata[immediate_consent_at]":datetime.now(timezone.utc).isoformat(),"metadata[terms_accepted_at]":datetime.now(timezone.utc).isoformat(),"success_url":base+"/?payment="+("success" if live else "test-success"),"cancel_url":base+"/?payment=cancelled"}
        try:
            existing=request("planora_orders","POST",{"id":oid,"search_id":sid,"request_key":req,"token_hash":digest(order_token),"email":email,"livemode":live,"stripe_parameters":params})
        except Exception:
            existing=request("planora_orders",query="?request_key=eq."+req)
            if not existing: raise
    order=existing[0]
    if order.get("stripe_parameters",{}).get("metadata[terms_version]")!=terms_version:
        raise ValueError("Veuillez relancer la recherche pour accepter les CGV en vigueur.")
    if order["search_id"]!=sid or order["email"]!=email or not hmac.compare_digest(order["token_hash"],digest(order_token)):
        raise ValueError("Commande invalide")
    if order.get("stripe_session_id"):
        session=stripe_call("checkout/sessions/"+order["stripe_session_id"])
    else:
        params=dict(order["stripe_parameters"])
        if "payment_method_types[0]" in params:
            params["allowed_payment_method_types[0]"]=params.pop("payment_method_types[0]")
            request("planora_orders","PATCH",{"stripe_parameters":params},query="?id=eq."+order["id"])
        session=stripe_call("checkout/sessions",params,"planora-v2-"+order["id"])
        if bool(session.get("livemode"))!=live or session.get("amount_total")!=499 or session.get("currency")!="eur":
            raise ValueError("Session Stripe invalide")
        request("planora_orders","PATCH",{"stripe_session_id":session["id"]},query="?id=eq."+order["id"])
    if bool(session.get("livemode"))!=live or session.get("amount_total")!=499 or session.get("currency")!="eur" or session.get("status")!="open" or not session.get("url"):
        raise ValueError("Session indisponible")
    return {"status":"ready","url":session["url"],"receipt_token":order_token}

def webhook(raw, signature):
    import time
    secret=os.environ.get("STRIPE_WEBHOOK_SECRET","")
    if not secret.startswith("whsec_"): raise ValueError("Webhook not configured")
    fields=[v.split("=",1) for v in signature.split(",") if "=" in v]
    timestamp=int(next(v for k,v in fields if k=="t"))
    if abs(time.time()-timestamp)>300: raise ValueError("Expired signature")
    expected=hmac.new(secret.encode(),str(timestamp).encode()+b"."+raw,hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected,v) for k,v in fields if k=="v1"): raise ValueError("Invalid signature")
    event=json.loads(raw)
    live=os.environ.get("STRIPE_SECRET_KEY","").startswith(("sk_live_","rk_live_"))
    if bool(event.get("livemode"))!=live: raise ValueError("Webhook mode mismatch")
    if event.get("type") not in ("checkout.session.completed","checkout.session.async_payment_succeeded","checkout.session.expired","checkout.session.async_payment_failed"):
        return
    session_id=event["data"]["object"]["id"]
    if not re.fullmatch(r"cs_(?:test|live)_[A-Za-z0-9_]+",session_id): raise ValueError("Invalid session")
    session=stripe_call("checkout/sessions/"+session_id)
    oid=str(uuid.UUID(session["metadata"]["order_id"]))
    rows=request("planora_orders",query="?id=eq."+oid)
    if not rows: raise ValueError("Order not found")
    order=rows[0]
    if bool(session.get("livemode"))!=live or bool(order["livemode"])!=live or session.get("amount_total")!=order["amount"] or session.get("currency")!=order["currency"] or session.get("client_reference_id")!=oid or order.get("stripe_session_id") not in (None,session_id):
        raise ValueError("Order mismatch")
    state="paid" if session.get("payment_status")=="paid" else "expired" if session.get("status")=="expired" else "pending"
    request("rpc/planora_record_payment","POST",{"p_event":event["id"],"p_order":oid,"p_session":session_id,"p_state":state})
    if state=="paid":
        # Complete delivery before acknowledging Stripe. A transient failure makes
        # Stripe retry the webhook; Resend's order-scoped idempotency key prevents
        # duplicate messages, and an already-sent order returns immediately.
        from planora_delivery import deliver
        deliver(oid)

def receipt(q):
    token=str(q.get("receipt_token",""))
    if not re.fullmatch(r"[a-f0-9]{64}",token): raise ValueError("Invalid receipt")
    live=os.environ.get("STRIPE_SECRET_KEY","").startswith(("sk_live_","rk_live_"))
    rows=request("planora_orders",query="?token_hash=eq."+digest(token)+"&livemode=eq."+str(live).lower()+"&select=id,payment_status,delivery_status,amount,currency,stripe_session_id")
    if not rows: raise ValueError("Unknown receipt")
    order=rows[0]
    return {"status":order["payment_status"],"delivery":order["delivery_status"],"transaction_id":order["id"],"value":order["amount"]/100,"currency":order["currency"].upper(),"live":live}
