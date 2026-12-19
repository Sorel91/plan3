import os, json, base64, uuid
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import datetime, timezone
from planora_store import request
from planora_pdf import generate_pdf

def deliver(order_id):
    oid=str(uuid.UUID(str(order_id)))
    key=os.environ.get("RESEND_API_KEY","")
    sender=os.environ.get("PLANORA_EMAIL_FROM","Planora <contact@planora.immo>")
    if not key: raise ValueError("Resend non configuré")
    rows=request("planora_orders",query="?id=eq."+oid)
    if not rows: raise ValueError("Commande inconnue")
    order=rows[0]
    if order["payment_status"]!="paid" or order["livemode"]: raise ValueError("Commande test payée requise")
    if order["delivery_status"]=="sent": return {"status":"sent"}
    if order["delivery_status"]=="sending": raise ValueError("Envoi en cours ou à vérifier")
    snapshots=request("planora_searches",query="?id=eq."+order["search_id"]+"&select=criteria,plans")
    if not snapshots: raise ValueError("Dossier introuvable")
    snapshot=snapshots[0]
    pdf=generate_pdf(snapshot["criteria"],snapshot["plans"])
    if len(pdf)>20*1024*1024: raise ValueError("PDF trop volumineux")
    claimed=request("planora_orders","PATCH",{"delivery_status":"sending"},query="?id=eq."+oid+"&payment_status=eq.paid&delivery_status=in.(pending,failed)")
    if not claimed: raise ValueError("Envoi déjà pris en charge")
    payload={"from":sender,"to":[order["email"]],"subject":"Planora — Votre dossier maison (TEST)","text":"Bonjour,\n\nMerci pour votre commande de test. Votre dossier de propositions de plans est joint à ce message. Ces documents sont indicatifs et ne constituent pas des plans techniques ou d’exécution.\n\nL’équipe Planora","attachments":[{"filename":"Planora-dossier.pdf","content":base64.b64encode(pdf).decode("ascii")}]}
    try:
        req=Request("https://api.resend.com/emails",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json","User-Agent":"Planora/1.0 (+https://planora.immo)","Idempotency-Key":"planora-delivery-"+oid},method="POST")
        with urlopen(req,timeout=30) as response: result=json.load(response)
        if not result.get("id"): raise ValueError("Réponse Resend invalide")
        request("planora_orders","PATCH",{"delivery_status":"sent","delivery_id":result["id"],"delivered_at":datetime.now(timezone.utc).isoformat()},query="?id=eq."+oid)
        return {"status":"sent"}
    except Exception as exc:
        # Resend idempotency makes a retry safe even when the first response was lost.
        # Release the claim so a transient HTTP/network failure cannot strand an order
        # in "sending" forever.
        try:
            request("planora_orders","PATCH",{"delivery_status":"failed"},query="?id=eq."+oid+"&delivery_status=eq.sending")
        except Exception:
            print("Planora delivery status reset failed",flush=True)
        if isinstance(exc,HTTPError):
            try:
                detail=exc.read(2048).decode("utf-8","replace")
            except Exception:
                detail=""
            print("Planora Resend HTTP error",exc.code,detail,flush=True)
        else:
            print("Planora delivery failed",type(exc).__name__,str(exc)[:500],flush=True)
        raise ValueError("Échec de l’envoi. La commande peut être relancée sans doublon.") from None
