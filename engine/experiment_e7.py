import experiment_e4 as g, experiment_e6 as old
import experiment_e5 as v
import inspect,json,time,itertools
from functools import lru_cache
from collections import Counter

def overlap(a,b):return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])
@lru_cache(maxsize=20000)
def layout(w,h,o,f,z,p,s):
 obs=(min(f,f+s*p),z,max(f,f+s*p),z+p) if o=='v' else (z,min(f,f+s*p),z+p,max(f,f+s*p))
 for bw,bh in [(140,130),(130,140)]:
  if bw>w or bh>h:continue
  for ax in sorted(set(range(0,w-bw+1,10))|{w-bw}):
   for ay in sorted(set(range(0,h-bh+1,10))|{h-bh}):
    bed=(ax,ay,ax+bw,ay+bh)
    if overlap(bed,obs):continue
    for ww,wh in [(90,60),(60,90)]:
     if ww>w or wh>h:continue
     for bx,by in itertools.product([0,w-ww],[0,h-wh]):
      ward=(bx,by,bx+ww,by+wh)
      if not overlap(bed,ward) and not overlap(ward,obs):return bed,ward
 return None

def furniture(k,r,o,f,z,p,s):
 x,y,X,Y=r.bounds
 result=layout(int(X-x),int(Y-y),o,f-(x if o=='v' else y),z-(y if o=='v' else x),p,s)
 return [[a+x,b+y,c+x,d+y] for a,b,c,d in result] if result else None

src=inspect.getsource(v.validate).replace('def validate(plan):','def joint(plan):').replace('yield k,j,o,f,z,width,sg,r,pk,pj','if k in "ABC" and not furniture(k,d[k],o,f,z,width,sg):continue\n    yield k,j,o,f,z,width,sg,r,pk,pj')
ns=dict(vars(v),furniture=furniture);exec(src,ns);joint=ns['joint']
def main():
 t=time.monotonic();g.rng.seed(83);pool={};counts=Counter()
 for n in range(18000):
  p=g.gen(tuple(g.S),0,0,g.W,g.H)
  if p is None:continue
  status,data=g.validate(p);counts[status]+=1
  if data:
   root,edges=data;m=old.metrics(p,edges);k=g.key(p,edges);s=old.score(m)
   if k not in pool or s<pool[k]['score']:pool[k]=dict(rooms=p,entry=root,doors=edges,score=s,metrics=m)
 candidates=sorted(pool.values(),key=lambda p:p['score'])[:100];checks=Counter();accepted=[]
 for i,p in enumerate(candidates):
  status,r=joint(p);checks[status]+=1
  if r:
   d={a[0]:v.box(a[1],a[2],a[1]+a[3],a[2]+a[4]) for a in p['rooms']};r['furniture']={k:furniture(k,d[k],o,f,z,w,s) for k,j,o,f,z,w,s in r['openings'] if k in 'ABC'};r['source_rank']=i+1;accepted.append(r)
 out=dict(attempts=18000,counts=dict(counts),topologies=len(pool),checks=dict(checks),accepted=len(accepted),seconds=round(time.monotonic()-t,2),plans=accepted)
 json.dump(out,open('/mnt/data/e7_results.json','w'),indent=2);print({k:v for k,v in out.items() if k!='plans'});print([(p['source_rank'],p['metrics']) for p in accepted[:10]])
if __name__=='__main__':main()
