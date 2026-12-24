import re, os, math, json, zipfile, pickle, hashlib, urllib.request, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import numpy as np
import shapely.wkb
from shapely.ops import unary_union
from shapely.affinity import scale, rotate, translate
from shapely.geometry import Point, mapping, box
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
def search(q):
 if STATE['status']!='ready':return dict(STATE)
 w,h=float(q['w']),float(q['h']);court=float(q['court']);want=[int(q[k]) for k in ('beds','baths','living','kitchen')]
 if not (0<w<=100 and 0<h<=100 and 0<=court<100):raise ValueError('Dimensions ou cour invalides')
 cars=int(q.get('cars',0))
 test_parking=os.environ.get('PLANORA_PARKING_V2', '1' if os.environ.get('PLANORA_PRIVATE_SITE','').lower() in ('1','true','yes') else '0').lower() in ('1','true','yes')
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
 # Keep the private preview responsive: complex multi-placement geometry must not
 # monopolize a worker until the browser disconnects. Production is unchanged.
 deadline=time.monotonic()+11 if test_parking else None
 examined=0
 for score,id,counts,a,u,v,s,gs,turn in pool:
  if test_parking and (examined>=420 or (examined>=24 and time.monotonic()>deadline) or exact_valid>=24):break
  examined+=1
  if counts!=want and exact_valid>=15:break
  if counts!=want and alternative_valid>=80:break
  try:
   with sqlite3.connect(DB) as db:
    raw=db.execute('select geom from plans where rowid=?',(gs,)).fetchone()[0]
   gs={k:shapely.wkb.loads(bytes.fromhex(v)) for k,v in json.loads(raw).items()}
   gs={k:scale(g,s,s,origin=(0,0)) for k,g in gs.items()}
   if turn:gs={k:rotate(g,90,origin=(0,0)) for k,g in gs.items()}
   bounds=[g.bounds for g in gs.values() if not g.is_empty]
   x=min(b[0] for b in bounds);y=min(b[1] for b in bounds)
   # Work in Cartesian coordinates: street at y=0. Parking is next to the gate.
   # The experimental test-site rule ranks entry + parking together rather than
   # always putting cars at x=0 and ignoring where the entry actually is.
   placed=None; chosen_parking=[]; chosen_px=.1; entry_distance=0; chosen_y=0
   origins_y=[setback+(usable_h-v)/2]
   if test_parking and cars:
    origins_y=list(dict.fromkeys([setback, setback+(usable_h-v)/2, h-v]))
   best_placement=None
   for oy in origins_y:
    for ox in dict.fromkeys([(w-u)/2,0,w-u]):
     trial={k:translate(g,ox-x,oy-y) for k,g in gs.items()}
     door=trial.get('front_door')
     if door is None or door.is_empty:continue
     door_pt=door.representative_point()
     width=2.5*cars
     offsets=[.1]
     if test_parking and cars:
      limit=w-width-.1
      offsets=list(dict.fromkeys([max(.1,min(limit,door_pt.x-width/2)),.1,limit]))
     for px in offsets:
      parking=[box(px+2.5*i,0,px+2.5*(i+1),5) for i in range(cars)]
      if any(g.intersects(slot) for g in trial.values() for slot in parking):continue
      entry_dist=door.distance(unary_union(parking)) if parking else 0
      # An entrance at the far end of the plot is not suitable for a car-access plan.
      if test_parking and cars and entry_dist>9:continue
      occupied=unary_union(list(trial.values())+parking)
      free=box(0,0,w,h).difference(occupied).buffer(-.45)
      reachable=False
      for component in parts(free):
       if component.is_empty or component.bounds[1]>.451 or (not test_parking and component.bounds[3]<h-.451):continue
       if component.distance(door)<=.55:reachable=True;break
      if not reachable:continue
      cost=entry_dist+.18*door_pt.y if test_parking and cars else 0
      if best_placement is None or cost<best_placement[0]:
       best_placement=(cost,trial,parking,px,entry_dist,oy,ox)
      if not test_parking or not cars:break
     if best_placement is not None and (not test_parking or not cars):break
    if best_placement is not None and (not test_parking or not cars):break
   if best_placement is None:continue
   _,gs,chosen_parking,chosen_px,entry_distance,chosen_y,chosen_x=best_placement
   if test_parking and cars:score+=.12*entry_distance+.04*chosen_y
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
   sig=np.zeros((16,16),dtype=int)
   for i in range(16):
    for j in range(16):
     pt=Point(chosen_x+(j+.5)*u/16,chosen_y+(i+.5)*v/16)
     for k,g in rooms:
      if g.covers(pt):sig[i,j]=KEYS.index(k)+1;break
   candidates.append((score,id,counts,a,u,v,gs,sig,chosen_px,entry_distance))
   if counts==want:exact_valid+=1
   else:alternative_valid+=1
  except Exception as e:
   skipped+=1
   print('Skipped ResPlan candidate',id,repr(e),flush=True)
   continue
 def dist(a,b):return min(float(np.mean(a!=v)) for v in (b,b[::-1],b[:,::-1],b[::-1,::-1]))
 selected=[]
 while candidates and len(selected)<15:
  best=min(range(len(candidates)),key=lambda i:(candidates[i][2]!=want,candidates[i][0]-.65*min((dist(candidates[i][7],t[7]) for t in selected),default=0)))
  selected.append(candidates.pop(best))
 if test_parking:print('Parking search',dict(parcel=(w,h),cars=cars,examined=examined,valid=len(candidates)+len(selected),selected=len(selected),pool=len(pool)),flush=True)
 return {'status':'ready','matches':len(pool),'skipped_geometry':skipped,'exact':exact_valid,'exact_shown':sum(t[2]==want for t in selected),'plans':[dict(id=str(id),counts=counts,exact=counts==want,area=round(a,2),w=round(u,2),h=round(v,2),parking=[dict(x=round(px+2.5*i,3),y=h-5,w=2.5,h=5) for i in range(cars)],entry_parking_distance=round(door_dist,2) if cars else None,building_x=round(min(g.bounds[0] for g in gs.values() if not g.is_empty),3),building_y=round(h-max(g.bounds[3] for g in gs.values() if not g.is_empty),3),interior=round(gs['inner'].area,2) if 'inner' in gs else None,labels=room_labels(gs),layers={k:mapping(g) for k,g in gs.items()}) for _,id,counts,a,u,v,gs,_,px,door_dist in selected]}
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
def guarded_search(q):
 if not _SEARCH_SLOTS.acquire(blocking=False):
  return {'status':'error','error':'Service occupé. Réessayez dans quelques secondes.'}
 try:return search(q)
 finally:_SEARCH_SLOTS.release()
class Handler(SimpleHTTPRequestHandler):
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
 def test_all_enabled(self):
  # This is deliberately unavailable in production even if a flag is misconfigured.
  return self.private_site() and not os.environ.get('STRIPE_SECRET_KEY','').startswith(('sk_live_','rk_live_')) and os.environ.get('PLANORA_TEST_ALL_PLANS','1').lower() in ('1','true','yes')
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
  self.send_error(405)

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
  elif route in ('/','/index.html'):self.path='/public.html'
  elif route in ('/plan-maison-3-chambres-afrique','/plan-maison-3-chambres-afrique/'):
   if not self.private_site():return self.send_error(404)
   self.path='/guide-afrique.html'
  elif route=='/assets/plan-6.png':self.path=route
  elif route=='/api/stripe/webhook':
   self.send_response(302);self.send_header('Location','/');self.end_headers();return
  elif route=='/api/status':return self.reply({'status':STATE['status'],'payments_live':os.environ.get('STRIPE_SECRET_KEY','').startswith(('sk_live_','rk_live_')),'test_all_plans_enabled':self.test_all_enabled() and self.admin_ok()})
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
  if self.path=='/api/test/all-plans':
   if not self.test_all_enabled():return self.send_error(404)
   if not self.admin_ok():return self.challenge()
   if self.headers.get('Origin') not in ('https://test.planora.immo','https://planora-test.onrender.com'):
    return self.reply({'status':'error','error':'Origine de test non autorisée'},403)
   if self.limited('test-all-plans',8,40,600):return self.busy()
  if self.path not in ('/api/search','/api/test/all-plans','/api/admin/search','/api/admin/pdf','/api/checkout','/api/admin/delivery-test'):return self.send_error(404)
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
   result=guarded_search(q)
   if self.path=='/api/test/all-plans':
    # No payment/session creation, no storage, no delivery: authenticated preview only.
    if 'plans' in result:
     return self.reply({'status':'ready','plans':result['plans'][:15],'available':len(result['plans'][:15]),'max_plans':15})
    return self.reply(result)
   if self.path=='/api/admin/pdf':
    if not result.get('plans'):return self.send_error(422,'No plans available')
    from planora_pdf import generate_pdf
    b=generate_pdf(q,result['plans'])
    self.send_response(200);self.send_header('Content-Type','application/pdf');self.send_header('Content-Disposition','attachment; filename="Planora-dossier.pdf"');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
   if self.path=='/api/search' and 'plans' in result:
    from planora_store import save_search
    try:token=save_search(q,result['plans'],email=email)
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
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
