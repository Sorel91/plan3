import hashlib, html, json, os, re, time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_recent = {}

def send_contact(data, client_ip=""):
    now = time.time()
    for key, stamp in list(_recent.items()):
        if now - stamp > 600:
            _recent.pop(key, None)
    if str(data.get("website", "")).strip():
        return {"status": "sent"}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()
    request_id = str(data.get("request_id", "")).strip()
    if not (2 <= len(name) <= 100):
        raise ValueError("Nom invalide")
    if len(email) > 254 or not _EMAIL.match(email):
        raise ValueError("Adresse e-mail invalide")
    if not (2 <= len(subject) <= 140):
        raise ValueError("Objet invalide")
    if not (10 <= len(message) <= 5000):
        raise ValueError("Le message doit contenir entre 10 et 5 000 caractères")
    if not re.fullmatch(r"[a-zA-Z0-9-]{8,80}", request_id):
        raise ValueError("Requête invalide")
    fingerprint = hashlib.sha256((client_ip + "|" + email).encode()).hexdigest()
    if fingerprint in _recent:
        raise ValueError("Veuillez patienter avant d’envoyer un autre message")
    key = os.environ.get("RESEND_API_KEY", "")
    if not key:
        raise ValueError("Messagerie temporairement indisponible")
    sender = os.environ.get("PLANORA_EMAIL_FROM", "Planora <contact@planora.immo>")
    recipient = os.environ.get("PLANORA_CONTACT_TO", "beydi.sangare@gmail.com")
    safe_name, safe_email, safe_subject, safe_message = map(html.escape, (name, email, subject, message))
    body = f"""<!doctype html><html lang="fr" dir="ltr"><head><meta charset="utf-8"><title>Nouveau message reçu sur Planora</title></head><body><div lang="fr" dir="ltr" style="font:16px Arial,sans-serif;color:#26382e;line-height:1.55"><h1 style="font-size:24px">Nouveau message Planora</h1><p><strong>Nom :</strong> {safe_name}<br><strong>E-mail :</strong> {safe_email}<br><strong>Objet :</strong> {safe_subject}</p><h2 style="font-size:19px">Message</h2><p>{safe_message.replace(chr(10), "<br>")}</p></div></body></html>"""
    payload = {
        "from": sender,
        "to": [recipient],
        "reply_to": email,
        "subject": "Planora - " + subject,
        "text": f"Nouveau message Planora\n\nNom : {name}\nE-mail : {email}\nObjet : {subject}\n\n{message}",
        "html": body,
    }
    try:
        req = Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Planora/1.0 (+https://planora.immo)",
                "Idempotency-Key": "planora-contact-" + request_id,
            },
            method="POST",
        )
        with urlopen(req, timeout=20) as response:
            result = json.load(response)
        if not result.get("id"):
            raise ValueError("Réponse Resend invalide")
        _recent[fingerprint] = now
        return {"status": "sent"}
    except HTTPError as exc:
        try:
            detail = exc.read(1024).decode("utf-8", "replace")
        except Exception:
            detail = ""
        print("Planora contact Resend error", exc.code, detail, flush=True)
        raise ValueError("Envoi momentanément indisponible") from None
