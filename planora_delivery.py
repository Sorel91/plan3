import os, json, base64, uuid, time, threading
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
    live=os.environ.get("STRIPE_SECRET_KEY","").startswith(("sk_live_","rk_live_"))
    if order["payment_status"]!="paid" or bool(order["livemode"])!=live: raise ValueError("Commande payée du même environnement requise")
    if order["delivery_status"]=="sent": return {"status":"sent"}
    if order["delivery_status"]=="sending": raise ValueError("Envoi en cours ou à vérifier")
    snapshots=request("planora_searches",query="?id=eq."+order["search_id"]+"&select=criteria,plans")
    if not snapshots: raise ValueError("Dossier introuvable")
    snapshot=snapshots[0]
    criteria=snapshot["criteria"]
    if criteria.get("_planora_deferred") is True:
        from resplan_live import guarded_search
        result=guarded_search(criteria)
        if result.get("status")!="ready" or not result.get("plans"):
            raise ValueError("Génération du dossier à réessayer")
        preview=snapshot["plans"][0]
        additional=[plan for plan in result["plans"] if plan["id"]!=preview["id"]]
        snapshot["plans"]=[preview]+additional[:14]
    pdf=generate_pdf(criteria,snapshot["plans"])
    if len(pdf)>20*1024*1024: raise ValueError("PDF trop volumineux")
    params=order.get("stripe_parameters") or {}
    if live and params.get("metadata[terms_version]") not in ("2026-12-19-live-v1","2026-12-20-live-v2","2026-12-20-live-v3"): raise ValueError("Version CGV inconnue")
    claimed=request("planora_orders","PATCH",{"delivery_status":"sending"},query="?id=eq."+oid+"&payment_status=eq.paid&delivery_status=in.(pending,failed)")
    if not claimed: raise ValueError("Envoi déjà pris en charge")
    params=order.get("stripe_parameters") or {}
    version=params.get("metadata[terms_version]")
    accepted=params.get("metadata[terms_accepted_at]")
    terms_text="PLANORA — Conditions contractuelles de test\nVersion 2026-12-19-test-v1\n\nConditions générales de vente\n\nVersion du 19 décembre 2026 — offre en mode test, aucun paiement réel.\n\n1. Offre et prix\n\nDelectio propose un dossier numérique PDF contenant jusqu’à 15 propositions de plans de maison selon les critères renseignés et les résultats disponibles. Le prix prévu est de 4,99 € TTC, paiement unique, sans abonnement ni compte. Le nombre de propositions peut être inférieur à 15.\n\n2. Nature du dossier\n\nLes plans sont des propositions préliminaires d’aménagement. Ils ne constituent ni des plans techniques, ni des plans d’exécution, ni des documents de permis de construire. Les dimensions, surfaces et implantations sont estimatives. Un professionnel qualifié doit vérifier et adapter les propositions avant toute construction.\n\n3. Commande et livraison\n\nLe client vérifie ses critères et son adresse électronique avant de confirmer sa commande. Le paiement est traité par Stripe. Après confirmation du paiement, le dossier PDF correspondant à la recherche est envoyé automatiquement par e-mail. Un lecteur PDF et une connexion internet sont nécessaires. En cas de non-réception, contacter contact@planora.immo.\n\n4. Rétractation\n\nLe consommateur bénéficie en principe d’un délai de 14 jours à compter de la conclusion du contrat. Pour les modalités et le formulaire type, voir Droit de rétractation. Aucune renonciation automatique n’est présumée.\n\n5. Garanties et réclamations\n\nLes garanties légales applicables, notamment la garantie de conformité des contenus numériques prévue aux articles L. 224-25-12 et suivants du Code de la consommation, demeurent intégralement applicables. En cas de défaut, le consommateur peut demander la mise en conformité et, dans les conditions légales, une réduction du prix ou la résolution du contrat. Les réclamations peuvent être adressées à contact@planora.immo. Le consommateur conserve ses droits à la médiation de la consommation et aux recours judiciaires. Le droit français s’applique sans priver le consommateur des protections impératives applicables.\n\nDroit de rétractation\n\nLe consommateur dispose en principe de 14 jours après la conclusion du contrat pour notifier sa rétractation. Le remboursement intervient selon les conditions légales, en principe dans les 14 jours suivant la notification.\n\nFormulaire type\n\nÀ adresser à Delectio, 4 rue Molière, 91300 Massy, ou à contact@planora.immo :\n\nJe vous notifie ma rétractation du contrat portant sur le dossier PDF Planora.\nDate de commande : …\nRéférence ou adresse e-mail de commande : …\nNom et adresse du consommateur : …\nDate : …\nSignature (uniquement sur papier) : …\n\nContacter Delectio pour une rétractation\n\nÉditeur : Delectio, SASU, 4 rue Molière, 91300 Massy. Contact : contact@planora.immo.\n"
    if live:
        terms_text=terms_text.replace("Conditions contractuelles de test","Conditions contractuelles").replace("2026-12-19-test-v1","2026-12-19-live-v1").replace("offre en mode test, aucun paiement réel.","offre commerciale.").replace("Le prix prévu est","Le prix est")
    new_terms=version in ("2026-12-20-live-v2","2026-12-20-test-v2","2026-12-20-live-v3","2026-12-20-test-v3")
    if new_terms:
        terms_text=terms_text.replace("2026-12-19-live-v1",version).replace("2026-12-19-test-v1",version).replace("19 décembre 2026","20 décembre 2026").replace("Le consommateur bénéficie en principe d’un délai de 14 jours à compter de la conclusion du contrat. Pour les modalités et le formulaire type, voir Droit de rétractation. Aucune renonciation automatique n’est présumée.","Le délai légal de rétractation est en principe de 14 jours. Pour les plans PDF, conformément à l’article L. 221-28, 13° du Code de la consommation, le droit de rétractation prend fin lorsque la fourniture commence après consentement exprès préalable du client, reconnaissance de la perte de ce droit et confirmation de cet accord sur support durable. Les garanties légales, notamment en cas de non-livraison ou de défaut de conformité, restent applicables.").replace("Le consommateur dispose en principe de 14 jours après la conclusion du contrat pour notifier sa rétractation. Le remboursement intervient selon les conditions légales, en principe dans les 14 jours suivant la notification.","Le délai légal de rétractation est en principe de 14 jours. Pour les plans PDF, conformément à l’article L. 221-28, 13° du Code de la consommation, le droit de rétractation prend fin lorsque la fourniture commence après consentement exprès préalable du client, reconnaissance de la perte de ce droit et confirmation de cet accord sur support durable. Les garanties légales, notamment en cas de non-livraison ou de défaut de conformité, restent applicables.")
    body=("Bonjour,\n\nVotre commande "+("Planora est confirmée." if live else "de test Planora est confirmée. Aucun débit réel.")+"\n\n"
          +"Référence : "+oid+"\n"
          +("Montant payé : " if live else "Montant simulé : ")+"4,99 EUR\n"
          +"Nombre de propositions : "+str(len(snapshot["plans"]))+"\n"
          +"Paiement confirmé le (UTC) : "+str(order.get("paid_at") or "non renseigné")+"\n"
          +"Version des CGV : "+str(version or "commande de test antérieure")+"\n"
          +"Acceptation (UTC) : "+str(accepted or "non enregistrée")+"\n\n"
          +"Votre dossier PDF est joint. Les plans sont indicatifs et doivent être validés par un professionnel avant construction.\n"
          +"Pour toute question ou rétractation : contact@planora.immo.\n\nDelectio — Planora")
    if new_terms and params.get("metadata[immediate_consent]")=="true":
        body += "\n\nConfirmation de votre accord exprès : Je demande la livraison immédiate des plans numériques avant la fin du délai de 14 jours et reconnais perdre mon droit de rétractation dès le début de leur fourniture.\nConsentement enregistré (UTC) : "+str(params.get("metadata[immediate_consent_at]"))
    attachments=[{"filename":"Planora-dossier.pdf","content":base64.b64encode(pdf).decode("ascii")}]
    if new_terms or version==("2026-12-19-live-v1" if live else "2026-12-19-test-v1"):
        attachments.append({"filename":"Planora-CGV-2026-12-20.txt" if new_terms else "Planora-CGV-2026-12-19.txt","content":base64.b64encode(terms_text.encode("utf-8")).decode("ascii")})
    payload={"from":sender,"to":[order["email"]],"subject":"Planora — Confirmation de commande et dossier maison"+("" if live else " (TEST)"),"text":body,"attachments":attachments}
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

_deferred_wake=threading.Event()

def wake_deferred_orders():
    _deferred_wake.set()

def process_deferred_orders():
    from planora_store import configured
    if not configured():
        return
    live=os.environ.get("STRIPE_SECRET_KEY","").startswith(("sk_live_","rk_live_"))
    retry_at={}
    query=("?payment_status=eq.paid&delivery_status=in.(pending,failed)"
           "&livemode=eq."+str(live).lower()
           +"&select=id,planora_searches!inner(id)&planora_searches.criteria->>_planora_deferred=eq.true"
           "&order=paid_at.asc,id.asc")
    while True:
        _deferred_wake.clear()
        try:
            now=time.monotonic()
            retry_at={oid:at for oid,at in retry_at.items() if at>now}
            for offset in range(0,10000,25):
                orders=request("planora_orders",query=query+"&limit=25&offset="+str(offset))
                eligible=[order["id"] for order in orders if order["id"] not in retry_at]
                if eligible:
                    oid=eligible[0]
                    try:
                        deliver(oid)
                    except Exception as exc:
                        retry_at[oid]=time.monotonic()+120
                        print("Deferred Planora delivery pending retry:",type(exc).__name__,flush=True)
                    _deferred_wake.set()
                    break
                if len(orders)<25:
                    break
        except Exception as exc:
            print("Deferred Planora queue unavailable:",type(exc).__name__,flush=True)
        _deferred_wake.wait(30)
