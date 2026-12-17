import json,time,random,sys,copy,math
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,HTTPServer
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'engine'));sys.path.insert(0,str(ROOT.parent))
import architectural_v8 as g, architectural_v9 as v
from general import configure
from shapely.geometry import box
CAT=json.loads((ROOT/'catalog.json').read_text())
def kind(k):
 return 'B' if k in 'ABCFGIMN' else 'D' if k in 'DEHOUVWX' else 'L' if k in 'LRT' else 'P' if k in 'PQ' else 'J' if k in 'JYZ' else k
def features(p):
 rs=p['rooms']; W=max(x+w for k,x,y,w,h in rs); H=max(y+h for k,x,y,w,h in rs)
 edges=Counter(tuple(sorted((kind(a),kind(b)))) for a,b in p['doors']); variants=[]
 for flipx,flipy in [(0,0),(1,0),(0,1),(1,1)]:
  cells=[]
  for i in range(12):
   for j in range(12):
    X=(i+.5)*W/12;Y=(j+.5)*H/12
    if flipx:X=W-X
    if flipy:Y=H-Y
    cells.append(next((kind(k) for k,x,y,w,h in rs if x<=X<=x+w and y<=Y<=y+h),'#'))
  variants.append(cells)
 return edges,variants
def distance(a,b):
 ea,va=a;eb,vb=b
 spatial=min(sum(x!=y for x,y in zip(va[0],v))/144 for v in vb)
 graph=sum((ea-eb).values())+sum((eb-ea).values());graph/=max(1,sum(ea.values())+sum(eb.values()))
 return .75*spatial+.25*graph
def select(items,limit=5,threshold=.19):
 if not items:return []
 items=sorted(items,key=lambda a:a['plan'].get('score',0)); fs=[features(a['plan']) for a in items]; chosen=[0]; remaining=set(range(1,len(items)))
 while remaining and len(chosen)<limit:
  ds={i:min(distance(fs[i],fs[j]) for j in chosen) for i in remaining};i=max(ds,key=lambda i:(ds[i],-i))
  if ds[i]<threshold:break
  chosen.append(i);remaining.remove(i)
 return [items[i] for i in chosen]

def entrance(p):
 _,x,y,w,h=next(r for r in p['rooms'] if r[0]=='L'); k,j,o,f,z,s,sg=next(a for a in p['openings'] if a[1] is None)
 if k!='L':return
 obs=[box(*q) for _,b,a in p['full_furniture']['L'] for q in (b,a)]
 for width,depth in [(70,90),(75,85),(65,95),(60,100)]:
  if (w*h-width*depth)/2500<18:continue
  for t in range(math.ceil(z+s-width),math.floor(z)+1,2):
   X,Y=(t,f if sg>0 else f-depth) if o=='h' else (f if sg>0 else f-depth,t)
   u,b=(width,depth) if o=='h' else (depth,width); r=box(X,Y,X+u,Y+b)
   if not box(x,y,x+w,y+h).covers(r) or any(r.intersection(a).area>0 for a in obs):continue
   if any(jj is not None and 'L' in (kk,jj) and r.intersects(box(ff-6,zz,ff+6,zz+ss) if oo=='v' else box(zz,ff-6,zz+ss,ff+6)) for kk,jj,oo,ff,zz,ss,_ in p['openings']):continue
   return dict(p,entrance_zone=[X,Y,u,b],entrance_open=True,living_net_m2=(w*h-u*b)/2500)
def tree(rs):
 if len(rs)==1:return rs[0][0]
 for axis in (0,1):
  for cut in sorted({r[axis+1]+r[axis+3] for r in rs}):
   a=[r for r in rs if r[axis+1]+r[axis+3]<=cut];b=[r for r in rs if r[axis+1]>=cut+6]
   if a and b and len(a)+len(b)==len(rs):
    A,B=tree(a),tree(b)
    if A and B:
     low=min(r[axis+1] for r in rs);high=max(r[axis+1]+r[axis+3] for r in rs)
     return axis,(cut-low)/(high-low-6),A,B
 def nope():return None
 return nope()
def layout(t,x,y,w,h,rng):
 if isinstance(t,str):return [(t,x,y,w,h)]
 axis,ratio,a,b=t;d=w if axis==0 else h;q=round((d-6)*ratio+rng.randint(-8,8));u=d-6-q
 if min(q,u)<=0:raise ValueError()
 return layout(a,x,y,q if axis==0 else w,h if axis==0 else q,rng)+layout(b,x+q+6 if axis==0 else x,y if axis==0 else y+q+6,u if axis==0 else w,h if axis==0 else u,rng)
def generate(q):
 start=time.monotonic();c=Counter();out=[];w,h=float(q['w']),float(q['h']); W,H=round(w*50-20),round(h*50-20)
 if not (5<=w<=30 and 5<=h<=30) or abs(W-(w*50-20))>1e-6 or abs(H-(h*50-20))>1e-6:raise ValueError('Dimensions de 5 à 30 m, multiples de 2 cm.')
 fields=['beds','suites','living','baths','wc']; matches=[a for a in CAT if a['dimensions']==[w,h] and all(a[k]==int(q[k]) for k in fields) and (q['entry']=='auto' or bool(a['plan'].get('entrance_zone'))==(q['entry']=='yes')) and (q['privacy']!='strict' or a['privacy']==0)]
 mins,target,graph,test,labels,night,living=configure(q,W,H)
 rng=random.Random(q.get('seed',time.time_ns()));g.R.seed(rng.randrange(2**32));seen=set();pool=[]
 seeds=[(tree(a['plan']['rooms']),a['plan']['doors']) for a in CAT if all(a[k]==int(q[k]) for k in fields) and not a['plan'].get('entrance_zone') and set(r[0] for r in a['plan']['rooms']) in (set(mins),set(mins)-{'Q'})];seeds=[a for a in seeds if a[0]]
 for i in range(2500):
  if time.monotonic()-start>5:break
  c['attempts']+=1
  if seeds and i%3!=0:
   t,e=rng.choice(seeds)
   try:r=layout(t,0,0,W,H,rng)
   except ValueError:continue
  else:
   r=g.gen([k for k in g.mins if k!='Q' or i%2],0,0,W,H)
   if not r:continue
   e=graph(r)
  e=graph(r)
  if not e:continue
  d={a[0]:a for a in r}
  if any(min(a[3:])<g.mins[a[0]][1] or a[3]*a[4]<g.mins[a[0]][0] for a in r):continue
  if any(g.contact(d[a],d[b])<50 for a,b in e):continue
  if any(not (x==0 or y==0 or x+u==W or y+b==H) for k,x,y,u,b in r if k in labels and (labels[k] in ('Chambre','Suite parentale','Salon','Cuisine'))):continue
  privacy=sum(bool(set(edge)&living) and bool(set(edge)&night) for edge in e)
  if q['privacy']=='strict' and privacy:continue
  key=tuple(sorted(r));
  if key in seen:continue
  seen.add(key);c['geometry']+=1
  score=sum(((a[3]*a[4]/2500-g.target[a[0]])/g.target[a[0]])**2 for a in r)+(privacy*3 if q['privacy']!='flex' else 0)
  pool.append((score,privacy,dict(rooms=r,doors=e,score=score)))
 ranked=sorted(pool,key=lambda a:a[0]); ordered=[]; signatures=[]
 for item in ranked:
  f=features(item[2])
  if not signatures or min(distance(f,t) for t in signatures)>=.12:
   ordered.append(item);signatures.append(f)
  if len(ordered)>=100:break
 ordered.extend(a for a in ranked if a not in ordered)
 for score,privacy,p in ordered:
  if time.monotonic()-start>8 or c['tested']>=100 or len(out)>=35:break
  c['tested']+=1;status,z,_=(*test(p),None)
  if not z:c[status]+=1;continue
  c['accepted']+=1
  variants=[z] if q['entry']!='yes' else []
  if q['entry']!='no':
   a=entrance(z)
   if a:variants.append(a)
  for a in variants:out.append(dict(source='Calcul dynamique',labels=labels,dimensions=[w,h],privacy=privacy,plan=a,**{k:int(q[k]) for k in fields}))
 return dict(plans=select(out),catalog=[] if out else select(matches),counts=dict(c),seconds=round(time.monotonic()-start,2),note='Contrôles du moteur historique : géométrie, portes, fenêtres et passage de 60 cm sans mobilier. Audit indépendant complet non encore intégré aux nouveaux calculs.')
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
 def do_POST(self):
  if self.path!='/api/generate':self.send_error(404);return
  try:
   q=json.loads(self.rfile.read(int(self.headers['Content-Length'])));r=generate(q);status=200
  except Exception as e:r={'error':str(e)};status=400
  b=json.dumps(r).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
if __name__=='__main__':HTTPServer(('0.0.0.0',int(__import__('os').environ.get('PORT','8000'))),Handler).serve_forever()
