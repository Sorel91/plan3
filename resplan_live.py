import os, math, json, zipfile, pickle, hashlib, urllib.request, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import numpy as np
import shapely.wkb
from shapely.ops import unary_union
from shapely.affinity import scale, rotate, translate
from shapely.geometry import Point, mapping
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
def load():
 try:
  path=ROOT/'ResPlan.zip'
  if not path.exists():
   urllib.request.urlretrieve('https://raw.githubusercontent.com/m-agour/ResPlan/main/ResPlan.zip',path)
  if hashlib.file_digest(path.open('rb'),'sha256').hexdigest()!='f718de8865e51bbe93b49b584798e3c536ed6b4b8a5d32f01b56812f389aeb46':raise ValueError('Archive différente de la version vérifiée')
  with zipfile.ZipFile(path) as z:
   with z.open('ResPlan.pkl') as f: plans=Safe(f).load()
  for p in plans:
   try:
    gs={k:p[k] for k in LAYERS if p.get(k) is not None}
    if any(not g.is_valid for g in gs.values()):continue
    f=unary_union(list(gs.values()));s=math.sqrt(p['net_area']/p['inner'].area)
    x,y,X,Y=f.bounds;w,h=(X-x)*s,(Y-y)*s
    if not all(math.isfinite(v) and v>0 for v in (w,h,s)):continue
    DATA.append((p['id'],[len(parts(gs.get(k))) for k in KEYS],f.area*s*s,w,h,s,gs))
   except Exception:continue
  STATE.update(status='ready',total=len(DATA),raw=len(plans))
 except Exception as e:
  print('ResPlan load error:',repr(e),flush=True)
  STATE.update(status='error',error=str(e))
def search(q):
 if STATE['status']!='ready':return dict(STATE)
 w,h=float(q['w']),float(q['h']);court=float(q['court']);want=[int(q[k]) for k in ('beds','baths','living','kitchen')]
 if not (0<w<=100 and 0<h<=100 and 0<=court<100):raise ValueError('Dimensions ou cour invalides')
 cap=w*h*(1-court/100);pool=[]
 for id,counts,a,u,v,s,gs in DATA:
  turn=not(u<=w and v<=h) and v<=w and u<=h
  if turn:u,v=v,u
  if u>w or v>h or a>cap:continue
  penalty=sum(abs(x-y)*z for x,y,z in zip(counts,want,[3,2,2,2]))
  pool.append((penalty+(cap-a)/cap,id,counts,a,u,v,s,gs,turn))
 pool.sort(key=lambda t:t[0]); candidates=[]
 for score,id,counts,a,u,v,s,gs,turn in pool[:300]:
  gs={k:scale(g,s,s,origin=(0,0)) for k,g in gs.items()}
  if turn:gs={k:rotate(g,90,origin=(0,0)) for k,g in gs.items()}
  x,y,_,_=unary_union(list(gs.values())).bounds
  gs={k:translate(g,(w-u)/2-x,(h-v)/2-y) for k,g in gs.items()}
  rooms=[(k,g) for k in KEYS for g in parts(gs.get(k))]
  sig=np.zeros((16,16),dtype=int)
  for i in range(16):
   for j in range(16):
    pt=Point((w-u)/2+(j+.5)*u/16,(h-v)/2+(i+.5)*v/16)
    for k,g in rooms:
     if g.covers(pt):sig[i,j]=KEYS.index(k)+1;break
  candidates.append((score,id,counts,a,u,v,gs,sig))
 def dist(a,b):return min(float(np.mean(a!=v)) for v in (b,b[::-1],b[:,::-1],b[::-1,::-1]))
 selected=[]
 while candidates and len(selected)<15:
  best=min(range(len(candidates)),key=lambda i:candidates[i][0]-.65*min((dist(candidates[i][-1],t[-1]) for t in selected),default=0))
  selected.append(candidates.pop(best))
 return {'status':'ready','matches':len(pool),'exact':sum(t[2]==want for t in pool),'plans':[dict(id=str(id),counts=counts,area=round(a,2),w=round(u,2),h=round(v,2),layers={k:mapping(g) for k,g in gs.items()}) for _,id,counts,a,u,v,gs,_ in selected]}
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
 def end_headers(self):
  self.send_header('Cache-Control','no-store')
  super().end_headers()
 def do_GET(self):
  if self.path.split('?')[0] in ('/','/index.html'):self.path='/resplan.html'
  if self.path=='/api/status':return self.reply(STATE)
  super().do_GET()
 def reply(self,r):
  b=json.dumps(r).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_POST(self):
  if self.path!='/api/search':return self.send_error(404)
  try:self.reply(search(json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
  except Exception as e:self.reply({'status':'error','error':str(e)})
def run():
 threading.Thread(target=load,daemon=True).start()
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
