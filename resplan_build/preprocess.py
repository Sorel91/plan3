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
import sqlite3
DATA=[]; STATE={'status':'loading'}
def load():
 try:
  path=ROOT/'ResPlan.zip'
  if not path.exists():
   urllib.request.urlretrieve('https://raw.githubusercontent.com/m-agour/ResPlan/main/ResPlan.zip',path)
  if hashlib.file_digest(path.open('rb'),'sha256').hexdigest()!='f718de8865e51bbe93b49b584798e3c536ed6b4b8a5d32f01b56812f389aeb46':raise ValueError('Archive différente de la version vérifiée')
  with zipfile.ZipFile(path) as z:
   with z.open('ResPlan.pkl') as f: plans=Safe(f).load()
  db=sqlite3.connect(ROOT/'resplan_data'/'catalog.sqlite')
  db.execute('create table if not exists plans (id text, counts text, area real, w real, h real, scale real, geom blob)')
  db.execute('delete from plans')
  for p in plans:
   try:
    gs={k:p[k] for k in LAYERS if p.get(k) is not None}
    if any(not g.is_valid for g in gs.values()):continue
    f=unary_union(list(gs.values()));s=math.sqrt(p['net_area']/p['inner'].area)
    x,y,X,Y=f.bounds;w,h=(X-x)*s,(Y-y)*s
    if not all(math.isfinite(v) and v>0 for v in (w,h,s)):continue
    db.execute('insert into plans values (?,?,?,?,?,?,?)',(str(p['id']),json.dumps([len(parts(gs.get(k))) for k in KEYS]),f.area*s*s,w,h,s,json.dumps({k:g.wkb_hex for k,g in gs.items()})))
   except Exception:continue
  db.commit();print('Indexed',db.execute('select count(*) from plans').fetchone(),flush=True);db.close()
 except Exception as e:
  print('ResPlan load error:',repr(e),flush=True)
  raise
load()

