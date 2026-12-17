import itertools,random,time,json,inspect,math
from pathlib import Path
import experiment_e5 as v, experiment_e8 as f, experiment_e7 as j
from scipy.optimize import minimize
import numpy as np
CASES=[(10,8,2,1,1),(12,10,3,1,2),(15,10,4,1,2),(16,12,5,1,3),(18,14,6,2,3),(8,15,3,1,2)]
def run(case):
 start=time.monotonic(); W,H,nb,nl,nd=case; W=W*50-20;H=H*50-20
 B='ABC'+ 'FGI';B=B[:nb]; D='DEJ'[:nd]; L='LQ'[:nl]; public=L+'P'; facade=B+L+'K'; S={k:(30000,135) for k in B}|{k:(12500,90) for k in D}|{k:(62500,175) for k in L}|{'K':(25000,120),'P':(0,60)}
 src=inspect.getsource(v.validate).replace("'LP'",repr(public)).replace("'ABC'",repr(B)).replace("'DE'",repr(D)).replace("'ABCLK'",repr(facade))
 ns=dict(vars(v),W=W,H=H,mins=S);exec(src,ns);validate=ns['validate']
 fs=inspect.getsource(f.run).replace("'ABC'",repr(B)).replace("'DE'",repr(D)).replace('else k,wins[k]','else \'L\' if k in '+repr(L)+' else k,wins[k]'); fn=dict(vars(f));exec(fs,fn)
 rng=random.Random(120);f.rng.seed(120); plans=[]; counts=dict(trees=0,geometry=0,doors=0,full=0); seen=set()
 # Two banks of rooms on either side of a rectangular distribution spine. Kitchen shares a bank with salon.
 for attempt in range(160):
  axis=attempt%2; w,h=(W,H) if axis==0 else (H,W); items=list(B+D+L);rng.shuffle(items); cut=rng.randrange(1,len(items)); banks=[items[:cut],items[cut:]]
  # kitchen nested with main salon, either next to it along bank or behind it
  side=0 if 'L' in banks[0] else 1; mode=attempt//2%2; attach=attempt//4%2
  if mode==0:banks[side].insert(banks[side].index('L')+attach,'K')
  sig=(axis,tuple(map(tuple,banks)),mode,attach)
  if sig in seen:continue
  seen.add(sig);counts['trees']+=1
  edges=[('L','K')]+[(k,'P') for k in B+D+L];
  def rect(z):
   dep=z[0]; p=z[1]; depths=[dep,h-dep-p-12]; out={'P':(0,dep+6,w,p)};i=2
   for b,bank in enumerate(banks):
    y=0 if b==0 else dep+p+12; d=depths[b];x=0
    for n,k in enumerate(bank):
     width=z[i] if n<len(bank)-1 else w-x
     if n<len(bank)-1:i+=1
     if k=='L' and mode==1:
      kd=z[-1]; ky=y if b==0 else y+d-kd; ly=y+kd+6 if b==0 else y;out['K']=(x,ky,width,kd);out[k]=(x,ly,width,d-kd-6)
     else:out[k]=(x,y,width,d)
     x+=width+6
   return out
  def cons(z):
   out=[];r=rect(z)
   for k,(x,y,a,b) in r.items():
    ar,mi=S[k];out.extend([a-mi-2,b-mi-2,b-ar/max(a,1)-2])
   return np.array(out)
  z=[(h-75)/2,63]+[ (w-6*(len(bank)-1))/len(bank) for bank in banks for _ in bank[:-1]]+([130] if mode else [])
  def obj(z):
   r=rect(z);return sum(((a*b/2500-({'P':8,'K':12}.get(k,14 if k in B else 6 if k in D else 28)))/5)**2 for k,(x,y,a,b) in r.items())
  res=minimize(obj,z,method='SLSQP',constraints={'type':'ineq','fun':cons},bounds=[(1,max(w,h))]*len(z),options={'maxiter':45,'ftol':1e-5})
  if min(cons(res.x))<-.01:continue
  r=rect(np.rint(res.x)); rooms=[(k,*map(int,(x,y,a,b) if axis==0 else (y,x,b,a))) for k,(x,y,a,b) in r.items()];counts['geometry']+=1
  status,p=validate(dict(rooms=rooms,doors=edges,entry='L',score=0));
  if not p:continue
  counts['doors']+=1; fails,fit=fn['run'](p)
  if not fails:counts['full']+=1;plans.append(dict(p,full_furniture=fit,objective=obj(res.x)))
  if len(plans)>=3:break
 return dict(case=case,counts=counts,seconds=round(time.monotonic()-start,2),plans=plans)
if __name__=='__main__':
 out=[]
 for c in CASES:
  r=run(c);out.append(r);print(c,r['counts'],r['seconds'],flush=True);Path(__file__).with_name('e12_results.json').write_text(json.dumps(out,indent=2))
