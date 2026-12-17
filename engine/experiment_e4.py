import random,time,json,itertools
from functools import lru_cache
from collections import Counter
W,H,M=580,480,6
S={'A':(30000,135),'B':(30000,135),'C':(30000,135),'L':(62500,175),'K':(25000,120),'D':(12500,90),'E':(12500,90),'P':(0,60)}
rng=random.Random(42)
@lru_cache(None)
def area(ids):return sum(S[i][0] for i in ids)
@lru_cache(None)
def splits(ids):return [(tuple(a),tuple(i for i in ids if i not in a)) for n in range(1,len(ids)) for a in itertools.combinations(ids,n)]
def gen(ids,x,y,w,h):
 if w*h<area(ids) or min(w,h)<max(S[i][1] for i in ids):return None
 if len(ids)==1:return [(ids[0],x,y,w,h)]
 for _ in range(12):
  a,b=rng.choice(splits(ids)); v=rng.randrange(2); d,t=(w,h) if v else (h,w)
  lo=max(max(S[i][1] for i in a),(area(a)+t-1)//t); hi=d-M-max(max(S[i][1] for i in b),(area(b)+t-1)//t)
  if lo>hi:continue
  k=rng.randint(lo,hi); z=d-M-k
  p=gen(a,x,y,k if v else w,h if v else k)
  if p is None:continue
  q=gen(b,x+(k+M if v else 0),y+(0 if v else k+M),z if v else w,h if v else z)
  if q is not None:return p+q
 return None
def contact(a,b):
 _,x,y,w,h=a;_,i,j,u,v=b
 if x+w+M==i or i+u+M==x:return max(0,min(y+h,j+v)-max(y,j))
 if y+h+M==j or j+v+M==y:return max(0,min(x+w,i+u)-max(x,i))
 return 0
def facade(r):
 _,x,y,w,h=r;return max(w if y==0 or y+h==H else 0,h if x==0 or x+w==W else 0)
def validate(p):
 d={r[0]:r for r in p}
 if any(facade(d[i])<70 for i in 'ABCLK'):return 'facade',None
 roots=[i for i in 'LP' if facade(d[i])>=60]
 if not roots:return 'entry',None
 if contact(d['L'],d['P'])<55:return 'distribution',None
 edges=[('L','P')]
 for i in 'ABCKDE':
  opts=[j for j in 'LP' if contact(d[i],d[j])>=55]
  if not opts:return 'access',None
  edges.append((i,'P' if 'P' in opts else 'L'))
 if sum('P' in e for e in edges)<3:return 'corridor',None
 if d['P'][3]*d['P'][4]>45000:return 'corridor_area',None
 return 'pass', (roots[0],edges)
def key(p,edges):
 d={r[0]:r for r in p}; typ=lambda i:'B' if i in 'ABC' else 'S' if i in 'DE' else i
 return tuple(sorted(tuple(sorted((typ(a[0]),typ(b[0])))) for a,b in itertools.combinations(p,2) if contact(a,b)>0)),tuple(sorted(tuple(sorted(map(typ,e))) for e in edges))
if __name__=='__main__':
 t=time.monotonic(); counts=Counter(); best={}; seen=set()
 for n in range(18000):
  p=gen(tuple(S),0,0,W,H)
  if p is None:counts['geometry_fail']+=1;continue
  k=tuple(sorted(p))
  if k in seen:counts['duplicate']+=1;continue
  seen.add(k); status,data=validate(p);counts[status]+=1
  if data:
   root,edges=data; k=key(p,edges); score=sum((r[3]*r[4]/2500-({'A':14,'B':14,'C':14,'L':28,'K':12,'D':6,'E':6,'P':7}[r[0]]))**2 for r in p)
   if k not in best or score<best[k]['score']:best[k]=dict(rooms=p,entry=root,doors=edges,score=score)
  if time.monotonic()-t>23:break
 out=dict(attempts=n+1,counts=dict(counts),seconds=round(time.monotonic()-t,2),topologies=len(best),plans=sorted(best.values(),key=lambda x:x['score'])[:10]);print({k:v for k,v in out.items() if k!='plans'});json.dump(out,open('/mnt/data/e4_results.json','w'),indent=2)
