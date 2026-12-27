import re, os, math, json, zipfile, pickle, hashlib, urllib.request, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import numpy as np
import shapely.wkb
from shapely.ops import unary_union
from shapely.affinity import scale, rotate, translate
from shapely.geometry import mapping, box
from contextlib import closing
ROOT=Path(__file__).parent
KEYS=['bedroom','bathroom','living','kitchen']
LAYERS=['inner','bedroom','bathroom','living','kitchen','balcony','wall','door','window','front_door']
class Safe(pickle.Unpickler):
 def find_class(self,m,n):
  allowed={('shapely.io','from_wkb'):shapely.wkb.loads,('numpy._core.multiarray','scalar'):np.core.multiarray.scalar,('numpy.core.multiarray','scalar'):np.core.multiarray.scalar,('numpy','dtype'):np.dtype}
  if (m,n) not in allowed: raise ValueError((m,n))
  return allowed[m,n]
def parts(g):
 return [] if g is None or g.is_empty else list(g.geoms) if hasattr(g,'geoms') else [g]
DATA=[]; STATE={'status':'loading'}
import sqlite3
import resplan_data
DB=Path(resplan_data.__file__).parent/'catalog.sqlite'
def load():
 try:
  with sqlite3.connect(DB) as db:
   for row in db.execute('select rowid,id,counts,area,w,h,scale from plans'):
    n,id,c,a,w,h,s=row;DATA.append((id,json.loads(c),a,w,h,s,n))
  STATE.update(status='ready',total=len(DATA),raw=17000)
  print('Catalog ready:',len(DATA),flush=True)
 except Exception as e:
  STATE.update(status='error',error=str(e))
  print('Catalog error:',repr(e),flush=True)
def room_labels(gs):
 out=[]
 names={'bedroom':'Chambre','bathroom':'Salle d’eau','living':'Salon','kitchen':'Cuisine','balcony':'Balcon'}
 for k,name in names.items():
  rooms=[g for g in parts(gs.get(k)) if g.geom_type=='Polygon' and g.area>.05]
  for i,g in enumerate(rooms):
   x,y,X,Y=g.bounds;p=g.representative_point()
   out.append(dict(name=name+(' '+str(i+1) if len(rooms)>1 else ''),x=p.x,y=p.y,w=round(X-x,2),h=round(Y-y,2),area=round(g.area,2)))
 return out
def search(q, *, preview_only=False):
 if STATE['status']!='ready':return dict(STATE)
 w,h=float(q['w']),float(q['h']);court=float(q['court']);want=[int(q[k]) for k in ('beds','baths','living','kitchen')]
 if not (0<w<=100 and 0<h<=100 and 0<=court<100):raise ValueError('Dimensions ou cour invalides')
 cars=int(q.get('cars',0))
 if cars not in (0,1,2):raise ValueError('Stationnement invalide')
 if any(n<0 or n>50 for n in want) or not any(want):raise ValueError('Nombre de pièces invalide')
 # Direct street access, conservative full-width front setback, 0.9m pedestrian passage.
 setback=5.5 if cars else 0
 if cars and (w<2.5*cars+.9 or h<=setback):return {'status':'ready','matches':0,'exact':0,'exact_shown':0,'plans':[]}
 usable_h=h-setback
 cap=w*h*(1-court/100)-12.5*cars;pool=[]
 if cap<=0:return {'status':'ready','matches':0,'exact':0,'exact_shown':0,'plans':[]}
 target=min(cap,1.22*(14*want[0]+5*want[1]+30*want[2]+12*want[3]))
 # Prefer native building dimensions close to requested parcel, retaining courtyard constraint.
 def fit(u,v):return (1-u/w)+(1-v/h)
 for id,counts,a,u,v,s,gs in DATA:
  turn=v<=w and u<=usable_h and (not(u<=w and v<=usable_h) or (1-v/w)+(1-u/h)<(1-u/w)+(1-v/h))
  if turn:u,v=v,u
  if u>w or v>usable_h or a>cap:continue
  penalty=sum(abs(x-y)*z for x,y,z in zip(counts,want,[3,2,2,2]))
  pool.append((penalty+4*fit(u,v)+.25*abs(math.log(a/target)),id,counts,a,u,v,s,gs,turn))
 pool.sort(key=lambda t:(t[2]!=want,t[0])); candidates=[]; exact_valid=0; alternative_valid=0; skipped=0
 with closing(sqlite3.connect(DB)) as db:
  for score,id,counts,a,u,v,s,gs,turn in pool:
   if counts!=want and exact_valid>=15:break
   if counts!=want and alternative_valid>=80:break
   try:
    raw=db.execute('select geom from plans where rowid=?',(gs,)).fetchone()[0]
    gs={k:shapely.wkb.loads(bytes.fromhex(v)) for k,v in json.loads(raw).items()}
    gs={k:scale(g,s,s,origin=(0,0)) for k,g in gs.items()}
    if turn:gs={k:rotate(g,90,origin=(0,0)) for k,g in gs.items()}
    bounds=[g.bounds for g in gs.values() if not g.is_empty]
    x=min(b[0] for b in bounds);y=min(b[1] for b in bounds)
    oy=setback+(usable_h-v)/2
    parking=[box(.1+2.5*i,0,.1+2.5*(i+1),5) for i in range(cars)]
    # Work in Cartesian coordinates: street at y=0. Test a 90cm pedestrian corridor.
    placed=None
    for ox in dict.fromkeys([(w-u)/2,0,w-u]):
     trial={k:translate(g,ox-x,oy-y) for k,g in gs.items()}
     if 'front_door' not in trial or trial['front_door'].is_empty:continue
     if any(g.intersects(slot) for g in trial.values() for slot in parking):continue
     occupied=unary_union(list(trial.values())+parking)
     free=box(0,0,w,h).difference(occupied).buffer(-.45)
     for component in parts(free):
      if component.is_empty:continue
      if component.bounds[1]>.451:continue
      if component.bounds[3]<h-.451:continue
      if component.distance(trial['front_door'])<=.55:
       placed=trial;break
     if placed is not None:break
    if placed is None:continue
    gs=placed
    rooms=[(k,g) for k in KEYS for g in parts(gs.get(k))]
    minimum={'bedroom':(9,2.5),'living':(18,3),'kitchen':(6,2),'bathroom':(3,1.5)}
    if any(g.area<minimum[k][0] or min(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1])<minimum[k][1] for k,g in rooms):continue
    if len(rooms)!=sum(counts):continue
    comfort={'bedroom':14,'living':30,'kitchen':12,'bathroom':5}
    score+=.08*sum(max(0,math.log(g.area/comfort[k]))**2 for k,g in rooms)
    if any(not g.is_valid for g in gs.values()):
     skipped+=1
     continue
    if counts==want and exact_valid>=80:
     exact_valid+=1
     continue
    candidates.append((score,id,counts,a,u,v,gs,rooms,ox,oy))
    if counts==want:exact_valid+=1
    else:alternative_valid+=1
    if preview_only:break
   except Exception as e:
    skipped+=1
    print('Skipped ResPlan candidate',id,repr(e),flush=True)
    continue
 def signature(candidate):
  _,_,_,_,u,v,_,rooms,ox,oy=candidate
  x,y=np.meshgrid(ox+(np.arange(16)+.5)*u/16,oy+(np.arange(16)+.5)*v/16)
  points=shapely.points(x,y)
  grid=np.zeros((16,16),dtype=int)
  for k,g in rooms:
   grid[(grid==0)&shapely.covers(g,points)]=KEYS.index(k)+1
  return grid
 def dist(a,b):return min(float(np.mean(a!=v)) for v in (b,b[::-1],b[:,::-1],b[::-1,::-1]))
 selected=[]
 signatures=[None]*len(candidates)
 distances=[0.0]*len(candidates)
 while candidates and len(selected)<15:
  best=min(range(len(candidates)),key=lambda i:(candidates[i][2]!=want,candidates[i][0]-.65*distances[i]))
  selected.append(candidates.pop(best))
  chosen_signature=signatures.pop(best)
  distances.pop(best)
  if not candidates or len(selected)==15:break
  if chosen_signature is None:chosen_signature=signature(selected[-1])
  for i,candidate in enumerate(candidates):
   if signatures[i] is None:signatures[i]=signature(candidate)
   distance=dist(signatures[i],chosen_signature)
   distances[i]=min(distances[i],distance) if len(selected)>1 else distance
 return {'status':'ready','matches':len(pool),'skipped_geometry':skipped,'exact':exact_valid,'exact_shown':sum(t[2]==want for t in selected),'plans':[dict(id=str(id),counts=counts,exact=counts==want,area=round(a,2),w=round(u,2),h=round(v,2),parking=[dict(x=.1+2.5*i,y=h-5,w=2.5,h=5) for i in range(cars)],building_x=round(min(g.bounds[0] for g in gs.values() if not g.is_empty),3),building_y=round(h-(setback+(usable_h-v)/2+v),3),interior=round(gs['inner'].area,2) if 'inner' in gs else None,labels=room_labels(gs),layers={k:mapping(g) for k,g in gs.items()}) for _,id,counts,a,u,v,gs,*_ in selected]}
import base64, hmac
from urllib.parse import urlsplit
import time
from collections import deque
from ipaddress import ip_address
_RATE_LOCK=threading.Lock()
_RATE={}
_SEARCH_SLOTS=threading.BoundedSemaphore(2)
def rate_allowed(key,limit,window):
 now=time.monotonic()
 with _RATE_LOCK:
  for k,v in list(_RATE.items()):
   if not v or now-v[-1]>=3600: _RATE.pop(k,None)
  if key not in _RATE and len(_RATE)>=10000:return False
  q=_RATE.setdefault(key,deque())
  while q and now-q[0]>=window:q.popleft()
  if len(q)>=limit:return False
  q.append(now)
  return True
def guarded_search(q, *, preview_only=False):
 if not _SEARCH_SLOTS.acquire(blocking=False):
  return {'status':'error','error':'Service occupé. Réessayez dans quelques secondes.'}
 try:return search(q,preview_only=preview_only)
 finally:_SEARCH_SLOTS.release()
_PUBLIC_INDEX_ROUTES={
 '/':'/public.html',
 '/index.html':'/public.html',
 '/plan-maison-plain-pied-2-chambres':'/plain-pied-2-chambres.html',
 '/plan-maison-plain-pied-2-chambres/':'/plain-pied-2-chambres.html',
 '/robots.txt':'/robots.txt',
 '/sitemap.xml':'/sitemap.xml',
 '/sitemap.txt':'/sitemap.txt',
}

_INFO_PAGES={
 '/fonctionnement': ("Comment fonctionne Planora", "Découvrez les étapes pour obtenir un aperçu de plan de maison gratuit adapté à votre terrain."),
 '/tarif': ("Tarif du dossier de plans PDF", "Découvrez ce que contient le dossier de plans 2D Planora à 4,99 € et comment le recevoir par e-mail."),
 '/questions': ("Questions fréquentes sur les plans de maison", "Retrouvez les réponses sur les plans Planora, les dimensions du terrain, le prix et la livraison du dossier PDF."),
 '/contact': ("Contacter Planora", "Contactez Planora pour une question sur le générateur, un paiement ou la livraison de votre dossier."),
 '/mentions-legales': ("Mentions légales", "Consultez les informations légales et les coordonnées de l’éditeur de Planora."),
 '/cgv': ("Conditions générales de vente", "Consultez les conditions de vente et de livraison du dossier PDF Planora."),
 '/confidentialite': ("Politique de confidentialité", "Découvrez comment Planora utilise et conserve les données liées aux recherches et aux commandes."),
 '/retractation': ("Droit de rétractation", "Retrouvez les informations sur le droit de rétractation applicable aux commandes Planora."),
 '/cookies': ("Cookies et traceurs", "Consultez les informations de Planora sur les traceurs et les préférences de mesure d’audience."),
}

class Handler(SimpleHTTPRequestHandler):
 def send_info_page(self,route,head_only=False):
  key=route[1:]
  title,description=_INFO_PAGES[route]
  page=(ROOT/'public.html').read_text(encoding='utf-8')
  page=page.replace('<body>',f'<body data-info-page="{key}">',1)
  page=page.replace('<div id="searchPage">','<div id="searchPage" hidden>',1)
  page=re.sub(r'(<section id="'+re.escape(key)+r'"[^>]*?) hidden>',r'\1>',page,count=1)
  page=re.sub(r'<title>[^<]*</title>',f'<title>{title} | Planora</title>',page,count=1)
  page=re.sub(r'<meta name="description" content="[^"]*">',f'<meta name="description" content="{description}">',page,count=1)
  page=page.replace('rel="canonical" href="https://planora.immo/"',f'rel="canonical" href="https://planora.immo{route}"',1)
  body=page.encode('utf-8')
  self.send_response(200)
  self.send_header('Content-Type','text/html; charset=utf-8')
  self.send_header('Content-Length',str(len(body)))
  self.end_headers()
  if not head_only:self.wfile.write(body)

 def rate_ip(self):
  # Render proxy header: prefer rightmost forwarded address; global limits remain independent.
  raw=self.headers.get("X-Forwarded-For",self.client_address[0]).split(",")[-1].strip()
  try:return str(ip_address(raw))
  except ValueError:return self.client_address[0]
 def limited(self,route,limit,global_limit,window):
  return not (rate_allowed((route,self.rate_ip()),limit,window) and rate_allowed((route,"global"),global_limit,window))
 def busy(self):
  return self.reply({"status":"error","error":"Trop de demandes. Veuillez réessayer dans quelques minutes."},429)

 def private_site(self):
  return os.environ.get('PLANORA_PRIVATE_SITE','').lower() in ('1','true','yes')
 def admin_ok(self):
  secret=os.environ.get('ADMIN_PASSWORD','')
  # Preserve sandbox access, but require a strong separately configured password in live mode.
  if os.environ.get('STRIPE_SECRET_KEY','').startswith(('sk_live_','rk_live_')) and len(secret)<20:return False
  expected='Basic '+base64.b64encode(('admin:'+secret).encode()).decode()
  return bool(secret) and hmac.compare_digest(self.headers.get('Authorization',''),expected)
 def challenge(self):
  if self.limited('admin-failure',8,80,900):return self.busy()
  self.send_response(401)
  self.send_header('WWW-Authenticate','Basic realm="Planora Admin", charset="UTF-8"')
  self.end_headers()
  self.wfile.write(b'Administration: authentification requise')
 def do_HEAD(self):
  route=urlsplit(self.path).path
  if self.private_site():return self.send_error(405)
  if route in _INFO_PAGES:return self.send_info_page(route,head_only=True)
  if route not in _PUBLIC_INDEX_ROUTES:return self.send_error(405)
  self.path=_PUBLIC_INDEX_ROUTES[route]
  super().do_HEAD()

 def guess_type(self,path):
  if Path(path).name in ('robots.txt','sitemap.txt'):return 'text/plain; charset=utf-8'
  if Path(path).name=='sitemap.xml':return 'application/xml; charset=utf-8'
  return super().guess_type(path)

 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
 def end_headers(self):
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Content-Type-Options','nosniff')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
  self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
  super().end_headers()
 def do_GET(self):
  route=urlsplit(self.path).path
  if self.private_site() and route!='/api/status' and not self.admin_ok():return self.challenge()
  if route in ('/admin','/admin/'):
   if not self.admin_ok():return self.challenge()
   self.path='/resplan.html'
  elif route=='/admin/checkout-test':
   if not self.admin_ok():return self.challenge()
   self.path='/checkout_test.html'
  elif route in _INFO_PAGES:return self.send_info_page(route)
  elif route in _PUBLIC_INDEX_ROUTES:self.path=_PUBLIC_INDEX_ROUTES[route]
  elif route in ('/assets/plan-6.png','/assets/planora-apercu-terrain.png'):self.path=route
  elif route=='/api/stripe/webhook':
   self.send_response(302);self.send_header('Location','/');self.end_headers();return
  elif route=='/api/status':return self.reply({'status':STATE['status'],'payments_live':os.environ.get('STRIPE_SECRET_KEY','').startswith(('sk_live_','rk_live_'))})
  else:return self.send_error(404)
  super().do_GET()
 def reply(self,r,status=200):
  b=json.dumps(r).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_POST(self):
  if self.private_site() and self.path!='/api/stripe/webhook' and not self.admin_ok():return self.challenge()
  if self.path=='/api/receipt':
   if self.limited('receipt',30,300,60):return self.busy()
   try:
    length=int(self.headers.get('Content-Length','0'))
    if not 0<length<=1024:return self.reply({'status':'error'},400)
    from planora_checkout import receipt
    return self.reply(receipt(json.loads(self.rfile.read(length))))
   except Exception:return self.reply({'status':'error'},400)
  if self.path=='/api/contact':
   if self.limited('contact',5,60,600):return self.busy()
   try:
    length=int(self.headers.get('Content-Length','0'))
    if not 0<length<=8192:return self.send_error(400)
    from planora_contact import send_contact
    data=json.loads(self.rfile.read(length))
    ip=self.headers.get('X-Forwarded-For',self.client_address[0]).split(',')[0].strip()
    return self.reply(send_contact(data,ip))
   except ValueError as exc:
    return self.reply({'status':'error','error':str(exc)})
   except Exception:
    print('Planora contact failed',flush=True)
    return self.reply({'status':'error','error':'Envoi momentanément indisponible'})
  if self.path=='/api/stripe/webhook':
   try:
    length=int(self.headers.get('Content-Length','0'))
    if not 0<length<=1048576:return self.send_error(400)
    from planora_checkout import webhook
    webhook(self.rfile.read(length),self.headers.get('Stripe-Signature',''))
    return self.reply({'received':True})
   except Exception as exc:
    detail=str(exc)
    for marker in ('sk_','rk_','pk_','whsec_','cs_','pi_','acct_','req_'):
     detail=detail.replace(marker,marker+'[redacted]-')
    print('Stripe webhook failed',type(exc).__name__,detail[:300],flush=True)
    return self.send_error(400)
  if self.path not in ('/api/search','/api/admin/search','/api/admin/pdf','/api/checkout','/api/admin/delivery-test'):return self.send_error(404)
  if self.path.startswith('/api/admin/'):
   if not self.admin_ok():return self.challenge()
   if self.headers.get('Origin') not in ('https://www.planora.immo','https://planora.immo','https://test.planora.immo','https://atelier-plans.onrender.com','https://planora-test.onrender.com'):
    return self.reply({'status':'error','error':'Origine administrative non autorisée'},403)
  if self.path=='/api/search' and self.limited('search',15,120,60):return self.busy()
  if self.path=='/api/checkout' and self.limited('checkout',8,100,600):return self.busy()
  try:
   length=int(self.headers['Content-Length'])
   if length>16384 or length<1:return self.send_error(400)
   q=json.loads(self.rfile.read(length))
   if not isinstance(q,dict):return self.reply({"status":"error","error":"Requête invalide"},400)
   if self.path=='/api/admin/delivery-test':
    from planora_store import request
    from planora_delivery import deliver
    rows=request('planora_orders',query='?payment_status=eq.paid&livemode=eq.false&order=paid_at.desc&limit=1&select=id')
    if not rows:return self.reply({'status':'error','error':'Aucune commande test payée'})
    try:return self.reply(deliver(rows[0]['id']))
    except Exception:return self.reply({'status':'error','error':'Envoi à vérifier dans les journaux et Resend'})
   if self.path=='/api/checkout':
    if not os.environ.get('STRIPE_SECRET_KEY','').startswith(('sk_test_','rk_test_','sk_live_','rk_live_')):return self.send_error(503)
    if not self.admin_ok() and self.headers.get('Origin') not in ('https://www.planora.immo','https://planora.immo'):return self.reply({'status':'error','error':'Origine de paiement non autorisée. Ouvrez www.planora.immo.'})
    from planora_checkout import checkout
    try:return self.reply(checkout(q))
    except Exception:return self.reply({'status':'error','error':'Paiement test indisponible. Vérifiez la recherche et réessayez.'})
   email=None
   if self.path=='/api/search':
    email=q.pop('email',None)
    if not isinstance(email,str):return self.reply({'status':'error','error':'Renseignez une adresse e-mail valide.'},400)
    email=email.strip()
    if len(email)>254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
     return self.reply({'status':'error','error':'Renseignez une adresse e-mail valide.'},400)
   result=guarded_search(q,preview_only=self.path=='/api/search')
   if self.path=='/api/admin/pdf':
    if not result.get('plans'):return self.send_error(422,'No plans available')
    from planora_pdf import generate_pdf
    b=generate_pdf(q,result['plans'])
    self.send_response(200);self.send_header('Content-Type','application/pdf');self.send_header('Content-Disposition','attachment; filename="Planora-dossier.pdf"');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
   if self.path=='/api/search' and 'plans' in result:
    from planora_store import save_search
    try:token=save_search(dict(q, _planora_deferred=True) if result['plans'] else q,result['plans'],email=email)
    except Exception:
     print('Search snapshot storage unavailable',flush=True)
     return self.reply({'status':'error','error':'L’aperçu est momentanément indisponible. Réessayez.'},503)
    if not result['plans']:token=None
    plans=result['plans'][:1]
    result={'status':'ready','plans':plans,'exact_shown':sum(p['exact'] for p in plans),'search_token':token}
   self.reply(result)
  except (ValueError,KeyError,TypeError):self.reply({'status':'error','error':'Critères ou requête invalides'},400)
  except Exception:
   print('Planora request failed',flush=True)
   self.reply({'status':'error','error':'Service momentanément indisponible'},500)
def run():
 threading.Thread(target=load,daemon=True).start()
 from planora_delivery import process_deferred_orders
 threading.Thread(target=process_deferred_orders,daemon=True).start()
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
