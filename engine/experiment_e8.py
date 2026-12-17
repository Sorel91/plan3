import json, random,time,math
from shapely.geometry import box,Point
from shapely.ops import unary_union
from collections import Counter
from experiment_e7 import overlap
rng=random.Random(83)
# units 2 cm; furniture width along wall, depth, front clearance
spec={'A':[('lit',80,100,30),('armoire',90,30,30)],'L':[('canape',110,45,30),('TV',70,20,0),('table',70,40,30)],'K':[('plan de travail',120,30,30),('frigo',30,32.5,30)],'D':[('douche',45,45,30),('WC',20,35,30),('lavabo',30,25,30)]}
def options(r,name,w,h,c):
 x,y,X,Y=r; out=[]
 for side in range(4):
  length=X-x if side<2 else Y-y
  for z in sorted(set([0,length-w]+list(range(0,max(0,int(length-w))+1,10)))):
   if z<0 or z+w>length:continue
   if side==0:b=(x+z,y,x+z+w,y+h);a=(x+z,y+h,x+z+w,y+h+c)
   elif side==1:b=(x+z,Y-h,x+z+w,Y);a=(x+z,Y-h-c,x+z+w,Y-h)
   elif side==2:b=(x,y+z,x+h,y+z+w);a=(x+h,y+z,x+h+c,y+z+w)
   else:b=(X-h,y+z,X,y+z+w);a=(X-h-c,y+z,X-h,y+z+w)
   if min(b[0],a[0])<x or min(b[1],a[1])<y or max(b[2],a[2])>X or max(b[3],a[3])>Y:continue
   out.append((name,b,a))
 return out

def fit(r,obs,ports,kind,windows):
 room=box(*r); sets=[]
 for name,w,h,c in spec.get(kind,[]):
  opts=[]
  for n,b,a in options(r,name,w,h,c):
   if any(overlap(b,o) or overlap(a,o) for o in obs):continue
   if any(box(*b).distance(p)<15 for p in ports):continue
   if name in ('armoire','frigo') and any(overlap(b,o) for o in windows):continue
   opts.append((n,b,a))
  if not opts:return None
  rng.shuffle(opts);sets.append(opts)
 sets.sort(key=len);nodes=0
 def search(i,chosen):
  nonlocal nodes
  nodes+=1
  if nodes>1800:return None
  if i==len(sets):
   free=room.difference(unary_union([box(*b) for _,b,a in chosen]+[box(*o) for o in obs])).buffer(-15)
   parts=list(free.geoms) if free.geom_type=='MultiPolygon' else [free]
   targets=ports[:]
   for n,b,a in chosen:
    if n=='TV':continue
    targets.append(box(*a).centroid)
   if any(all(p.buffer(.01).covers(t) for t in targets) for p in parts):return chosen
   return None
  for n,b,a in sets[i]:
   if any(overlap(b,bb) or overlap(b,aa) or overlap(a,bb) for _,bb,aa in chosen):continue
   q=search(i+1,chosen+[(n,b,a)])
   if q is not None:return q
   if nodes>1800:break
  return None
 return search(0,[])
def run(p):
 obs={r[0]:[] for r in p['rooms']};ports={k:[] for k in obs};wins={k:[] for k in obs}
 for k,j,o,f,z,w,s in p['openings']:
  obs[k].append((min(f,f+s*w),z,max(f,f+s*w),z+w) if o=='v' else (z,min(f,f+s*w),z+w,max(f,f+s*w)))
  def pt(face,sign,d):return Point(face+sign*d,z+w/2) if o=='v' else Point(z+w/2,face+sign*d)
  ports[k].append(pt(f,s,w+23))
  if j:ports[j].append(pt(f-s*6,-s,23))
 for k,o,f,a,b in p['windows']:wins[k].append((f-1,a,f+1,b) if o=='v' else (a,f-1,b,f+1))
 result={};fails=[]
 for k,x,y,w,h in p['rooms']:
  q=fit((x,y,x+w,y+h),obs[k],ports[k], 'A' if k in 'ABC' else 'D' if k in 'DE' else k,wins[k])
  if q is None:fails.append(k)
  else:result[k]=q
 return fails,result
if __name__=='__main__':
 t=time.monotonic();counts=Counter();accepted=[]
 for p in json.load(open('/mnt/data/e7_results.json'))['plans']:
  f,r=run(p);counts.update(f)
  if not f:accepted.append(dict(p,full_furniture=r,rank_score=sum(a*b for a,b in zip(p['metrics'],[12,5,10,.8,3]))))
 accepted.sort(key=lambda p:p['rank_score']);out=dict(tested=73,accepted=len(accepted),failures=dict(counts),seconds=time.monotonic()-t,plans=accepted);json.dump(out,open('/mnt/data/e8_results.json','w'),indent=2);print({k:v for k,v in out.items() if k!='plans'});print([(p['source_rank'],p['rank_score']) for p in accepted[:10]])
