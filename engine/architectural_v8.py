import random,math,json,time
from collections import Counter
from pathlib import Path
R=random.Random(82); W,H,M=580,480,6
mins={**{k:(30000,135) for k in 'ABCF'},'L':(62500,175),'K':(25000,120),'D':(12500,90),'E':(10000,90),'J':(3750,50),'P':(0,60),'Q':(0,60)}
target=dict(A=15,B=12,C=12,F=12,L=27,K=10,D=5,E=4,J=1.5,P=4,Q=3)
def gen(ids,x,y,w,h):
 if w*h<sum(mins[k][0] for k in ids) or min(w,h)<max(mins[k][1] for k in ids):return
 if len(ids)==1:
  k=ids[0]
  if k in 'ABCF LK'.replace(' ','') and not (x==0 or y==0 or x+w==W or y+h==H):return
  return [(k,x,y,w,h)]
 for _ in range(5):
  a=R.sample(ids,R.randrange(1,len(ids)));b=[k for k in ids if k not in a];axis=R.randrange(2);d,z=(w,h) if axis else (h,w)
  lo=max(max(mins[k][1] for k in a),math.ceil(sum(mins[k][0] for k in a)/z));hi=d-M-max(max(mins[k][1] for k in b),math.ceil(sum(mins[k][0] for k in b)/z))
  if lo>hi:continue
  q=max(lo,min(hi,round(R.gauss((d-M)*sum(target[k] for k in a)/sum(target[k] for k in ids),max(2,(hi-lo)*.3)))))
  p=gen(a,x,y,q if axis else w,h if axis else q)
  if p is None:continue
  r=gen(b,x+(q+M if axis else 0),y+(0 if axis else q+M),d-M-q if axis else w,h if axis else d-M-q)
  if r is not None:return p+r

def contact(a,b):
 _,x,y,w,h=a;_,i,j,u,v=b
 if x+w+M==i or i+u+M==x:return max(0,min(y+h,j+v)-max(y,j))
 if y+h+M==j or j+v+M==y:return max(0,min(x+w,i+u)-max(x,i))
 return 0

def graph(p):
 d={r[0]:r for r in p}; pub=set(d)&set('LPQ'); edges=[];seen={'L'}
 while seen!=pub:
  e=next(((a,b) for a in sorted(seen) for b in sorted(pub-seen) if contact(d[a],d[b])>=55),None)
  if not e:return
  edges.append(e);seen.add(e[1])
 if contact(d['A'],d['E'])<50:return
 edges.append(('A','E'))
 for k in 'ABCFKDJ':
  options=[a for a in pub if contact(d[k],d[a])>=55]
  if not options:return
  a=min(options,key=lambda a:(a=='L' and k!='K',a!='L' and k=='K',a));edges.append((a,k))
 return edges
if __name__=='__main__':
 start=time.monotonic();c=Counter();plans=[]
 for i in range(16000):
  c['attempts']+=1;p=gen(list(mins) if i%2 else [k for k in mins if k!='Q'],0,0,W,H)
  if not p:continue
  c['geometry']+=1;e=graph(p)
  if not e:continue
  c['graph']+=1;score=sum(((w*h/2500-target[k])/target[k])**2 for k,x,y,w,h in p)+sum(a=='L' and b in 'ABCFDJ' for a,b in e)
  plans.append(dict(rooms=p,doors=e,score=score))
  if len(plans)>=30:break
  
 out=dict(counts=dict(c),seconds=time.monotonic()-start,plans=sorted(plans,key=lambda p:p['score'])[:5]);Path(__file__).with_name('v8_results.json').write_text(json.dumps(out,indent=2));print(out['counts'],out['seconds'])
