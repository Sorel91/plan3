import experiment_e4 as g, experiment_e5 as v
import json,time,math,itertools
from collections import Counter
from shapely.geometry import box
from shapely.ops import unary_union
# bedroom furniture: bed 1.6x2, wardrobe .6x1.8, clear aisle .6
# conservative envelopes: bed 2.8x2.6, wardrobe 1.8x1.2; can share boundary

def furnish(r, openings):
 k,x,y,w,h=r; room=box(x,y,x+w,y+h); obstacles=[]
 for a,b,o,f,z,p,s in openings:
  if a==k: obstacles.append(box(min(f,f+s*p),z,max(f,f+s*p),z+p) if o=='v' else box(z,min(f,f+s*p),z+p,max(f,f+s*p)))
 for bw,bh in [(140,130),(130,140)]:
  for ax in range(x,x+w-bw+1,10):
   for ay in range(y,y+h-bh+1,10):
    bed=box(ax,ay,ax+bw,ay+bh)
    if any(bed.intersection(o).area>0 for o in obstacles):continue
    for ww,wh in [(90,60),(60,90)]:
     for bx,by in itertools.product([x,x+w-ww],[y,y+h-wh]):
      ward=box(bx,by,bx+ww,by+wh)
      if room.covers(ward) and bed.intersection(ward).area==0 and all(ward.intersection(o).area==0 for o in obstacles):return [list(bed.bounds),list(ward.bounds)]
 return None

def metrics(p,edges):
 d={r[0]:r for r in p}; area=lambda k:d[k][3]*d[k][4]/2500
 return [sum('L' in e and any(k in 'ABC' for k in e) for e in edges),sum(max(0,max(r[3:])/min(r[3:])-1.8)**2 for r in p if r[0]!='P'),sum(((area(k)-t)/t)**2 for k,t in dict(A=14,B=14,C=14,L=28,K=12,D=6,E=6,P=7).items()),area('P'),0 if g.contact(d['K'],d['L'])>=55 else 1]
def score(m):return 12*m[0]+5*m[1]+10*m[2]+.3*m[3]+3*m[4]
def main():
 t=time.monotonic(); counts=Counter(); pool={};g.rng.seed(83)
 for n in range(18000):
  p=g.gen(tuple(g.S),0,0,g.W,g.H)
  if p is None:counts['geometry_fail']+=1;continue
  status,data=g.validate(p);counts[status]+=1
  if data:
   root,edges=data;m=metrics(p,edges); k=g.key(p,edges); s=score(m)
   if k not in pool or s<pool[k]['score']:pool[k]=dict(rooms=p,entry=root,doors=edges,score=s,metrics=m)
 candidates=sorted(pool.values(),key=lambda p:p['score'])[:100]; accepted=[]; checks=Counter()
 for p in candidates:
  status,r=v.validate(p);checks[status]+=1
  if not r:continue
  furniture={a[0]:furnish(a,r['openings']) for a in p['rooms'] if a[0] in 'ABC'}
  if not all(furniture.values()):checks['furniture_fail']+=1;continue
  r['furniture']=furniture;accepted.append(r)
 front=[p for p in accepted if not any(all(a<=b for a,b in zip(q['metrics'],p['metrics'])) and any(a<b for a,b in zip(q['metrics'],p['metrics'])) for q in accepted)]
 out=dict(attempts=18000,counts=dict(counts),topologies=len(pool),checks=dict(checks),accepted=len(accepted),pareto=len(front),seconds=round(time.monotonic()-t,2),plans=accepted[:10],front=front)
 json.dump(out,open('/mnt/data/e6_results.json','w'),indent=2);print({k:v for k,v in out.items() if k not in ('plans','front')});print([(p['score'],p['metrics']) for p in accepted[:10]])
if __name__=='__main__':main()
