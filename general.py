import inspect,random,time,math
from collections import Counter
import architectural_v8 as g
import experiment_e5 as v
import experiment_e8 as f
from experiment_e19 import geometry,check
from shapely.geometry import box
GEN_SOURCE=inspect.getsource(g.gen)

def configure(q,W,H):
 b,s,l,d,j=[int(q[k]) for k in ('beds','suites','living','baths','wc')]
 if not(1<=b<=8 and 0<=s<=b and 1<=l<=3 and 0<=d<=4 and 0<=j<=3):raise ValueError('Programme hors limites du moteur (1–8 chambres, 1–3 salons, 0–4 SDB, 0–3 WC).')
 beds=list('ABCFGI MN'.replace(' ',''))[:b]; baths=list('DEHOUVWX')[:s+d];
 if s+d>8:raise ValueError('Maximum de huit salles d’eau au total.')
 wc=list('JYZ')[:j]; living=list('LRT')[:l]; private=dict(zip(beds[:s],baths[:s])); common=baths[s:]; halls=['P','Q']; public=set(living+halls); facade=set(beds+living+['K']); sanitary=set(baths+wc)
 mins={k:(27500 if k in private else 22500,125) for k in beds};mins.update({k:(45000,150) for k in living});mins.update({k:(7500 if k in private.values() else 8750,75) for k in baths});mins.update({k:(3750,50) for k in wc});mins.update(K=(15000,100),P=(0,45),Q=(0,45));target={k:(18 if k in private else 14) for k in beds};target.update({k:30 for k in living});target.update({k:4.5 if k in private.values() else 6 for k in baths});target.update({k:2 for k in wc});target.update(K=12,P=5,Q=3)
 labels={k:('Suite parentale' if k in private else 'Chambre') for k in beds};labels.update({k:'Salon' for k in living});labels.update({k:'SDE privée' if k in private.values() else 'SDB' for k in baths});labels.update({k:'WC' for k in wc});labels.update(K='Cuisine',P='Dégagement',Q='Dégagement')
 g.W,g.H,g.mins,g.target=W,H,mins,target
 src=GEN_SOURCE.replace("'ABCF LK'.replace(' ','')",'FACADE');g.gen.__globals__['FACADE']=facade;exec(src,g.__dict__)
 def graph(r):
  rr={a[0]:a for a in r};pub=public&rr.keys();seen={'L'};edges=[]
  while seen!=pub:
   e=next(((a,b) for a in sorted(seen) for b in sorted(pub-seen) if g.contact(rr[a],rr[b])>=55),None)
   if not e:return
   edges.append(e);seen.add(e[1])
  for a,b in private.items():
   if g.contact(rr[a],rr[b])<50:return
   edges.append((a,b))
  for k in beds+common+wc+['K']:
   opts=[a for a in pub if g.contact(rr[k],rr[a])>=55 and not(q['privacy']=='strict' and k!='K' and a in living)]
   if not opts:return
   a=min(opts,key=lambda a:(a not in living if k=='K' else a in living,a));edges.append((a,k))
  return edges
 src=inspect.getsource(v.validate).replace("'LP'",'TRANSIT').replace("'ABCLK'",'FACADE').replace("'DE'",'SANITARY').replace("'ABC'",'BEDS').replace("d['P'].area/2500","sum(d[k].area for k in ('P','Q') if k in d)/2500").replace('if b and a in TRANSIT and b in TRANSIT else []','if b else []').replace('if nodes>30000:return False','if nodes>1500 or time.monotonic()>deadline:return False').replace('   return True\n  for k,j','''   candidate=dict(plan,openings=chosen[:],windows=windows)
   candidate['full_furniture']={k:[] for k in d}
   gg,ee,tt,rr=geometry(candidate)
   if check(gg,ee,tt,rr,60):return False
   solution.update(candidate)
   return True
  for k,j''')
 if q.get('mode')=='terrain':
  a=src.index(' def sides(k):'); b=src.index(' windows=[]',a)
  src=src[:a]+''' def sides(k):
  x,y,X,Y=d[k].bounds; out=[]
  for o,f,a,b,s in [('v',x,y,Y,1),('v',X,y,Y,-1),('h',y,x,X,1),('h',Y,x,X,-1)]:
   spans=[(a,b)]
   for j,r in d.items():
    if j==k:continue
    u,v,U,V=r.bounds
    blocked=None
    if o=='v' and (u<f if s==1 else U>f) and (U>=f-35 if s==1 else u<=f+35):blocked=(v-10,V+10)
    if o=='h' and (v<f if s==1 else V>f) and (V>=f-35 if s==1 else v<=f+35):blocked=(u-10,U+10)
    if blocked:
     c,e=blocked
     spans=[z for l,r in spans for z in [(l,min(r,c)),(max(l,e),r)] if z[1]>z[0]]
   out.extend((o,f,l,r,s) for l,r in spans)
  return out
'''+src[b:]
 fs=inspect.getsource(f.run).replace("'A' if k in 'ABC' else 'D' if k in 'DE' else k","KINDS[k]")
 kinds={k:'A' for k in beds};kinds.update({k:'D' for k in baths});kinds.update({k:'J' for k in wc});kinds.update({k:'L' for k in living});kinds.update(K='K',P='P',Q='Q');ns=dict(vars(f),KINDS=kinds);ns['spec']=dict(f.spec,J=[('WC',20,35,30),('lave-mains',20,15,30)]);exec(fs,ns)
 def test(p):
  solution={};env=dict(vars(v),W=W,H=H,mins={k:mins[k] for k,*_ in p['rooms']},TRANSIT=public|set(private),FACADE=facade,SANITARY=sanitary,BEDS=set(beds),time=time,deadline=time.monotonic()+.35,fit_run=ns['run'],geometry=geometry,check=check,solution=solution);exec(src,env);status,_=env['validate'](dict(p,entry='L'));return status,solution
 return mins,target,graph,test,labels,set(beds+common+wc),set(living)
