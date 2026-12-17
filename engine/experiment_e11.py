import experiment_e10 as t, experiment_e4 as g, experiment_e7 as j, experiment_e8 as f, experiment_e9 as e, experiment_e6 as m
import numpy as np, json,time
from scipy.optimize import minimize
from pathlib import Path
# infer slicing tree from exact partition, then express each boundary as affine function of cuts
def tree(rs):
 if len(rs)==1:return rs[0][0]
 for axis in (1,2):
  for cut in sorted({r[axis]+r[axis+2] for r in rs}):
   a=[r for r in rs if r[axis]+r[axis+2]<=cut];b=[r for r in rs if r[axis]>=cut+6]
   if a and b and len(a)+len(b)==len(rs):return (axis,cut,tree(a),tree(b))
 raise ValueError('not slicing')
def solve(seed):
 tr=tree(seed); initial=[]
 def walk(tr,x,y,X,Y):
  if isinstance(tr,str):return {tr:(x,y,X,Y)}
  axis,cut,a,b=tr;idx=len(initial);initial.append(cut)
  if axis==1:return walk(a,x,y,('v',idx),Y)|walk(b,('v',idx,6),y,X,Y)
  return walk(a,x,y,X,('v',idx))|walk(b,x,('v',idx,6),X,Y)
 expr=walk(tr,0,0,580,480); keys=list(expr)
 def val(a,z):return z[a[1]]+(a[2] if len(a)>2 else 0) if isinstance(a,tuple) else a
 def rect(z):return {k:np.array([val(a,z) for a in expr[k]]) for k in keys}
 d={r[0]:r for r in seed};base=rect(initial); links=[];fac=[]
 for a,b in t.edges:
  A,B=base[a],base[b]
  axis=1 if A[2]+6==B[0] or B[2]+6==A[0] else 0
  links.append((a,b,axis))
 for k in 'ABCLK':
  x,y,X,Y=base[k];fac.append((k,0 if y==0 or Y==480 else 1))
 def constraints(z):
  r=rect(z);out=[]
  for k,(x,y,X,Y) in r.items():
   w,h=X-x,Y-y;area,mi=g.S[k];out.extend([w-mi,h-mi,h-area/max(w,1)])
  for a,b,ax in links:
   A,B=r[a],r[b];out.extend([A[ax+2]-B[ax]-55,B[ax+2]-A[ax]-55,A[ax+2]-A[ax]-55,B[ax+2]-B[ax]-55])
  for k,ax in fac:out.append(r[k][ax+2]-r[k][ax]-70)
  return np.array(out)
 targets={'A':(180,195),'B':(180,195),'C':(180,195),'D':(115,130),'E':(115,130),'K':(160,190),'L':(260,270)}
 def obj(z):
  r=rect(z);s=0
  for k,a in r.items():
   w,h=a[2:]-a[:2]
   if k=='P':s+=.8*(w+h)/50
   else:
    u,v=targets[k];u,v=(u,v) if base[k][2]-base[k][0]<=base[k][3]-base[k][1] else (v,u);s+=((w-u)/50)**2+((h-v)/50)**2
  return s
 res=minimize(obj,initial,method='SLSQP',constraints={'type':'ineq','fun':lambda z:constraints(z)-2},bounds=[(0,580)]*len(initial),options={'maxiter':100,'ftol':1e-8})
 z=np.rint(res.x).astype(int);r=rect(z);p=[(k,int(a[0]),int(a[1]),int(a[2]-a[0]),int(a[3]-a[1])) for k,a in r.items()]
 valid=all(w*h>=g.S[k][0] and min(w,h)>=g.S[k][1] for k,x,y,w,h in p) and t.check(p)
 return p, bool(res.success),bool(valid),float(obj(initial)),float(obj(z))
def signature(t):return t if isinstance(t,str) else (t[0],signature(t[2]),signature(t[3]))
def main():
 start=time.monotonic();t.R.seed(111);pool={};attempts=0
 while attempts<3500 and len(pool)<35:
  attempts+=1;p=t.gen(tuple(g.S),0,0,g.W,g.H,[])
  if p and t.check(p):pool.setdefault(str(signature(tree(p))),p)
 # deduplicate using tree orientation and leaf labels, not cut coordinates
 rows=[];accepted=[]
 for seed in pool.values():
  p,ok,valid,before,after=solve(seed);row=dict(seed=seed,rooms=p,solver=ok,geometry=valid,before=before,after=after);rows.append(row)
  if not valid:continue
  metrics=m.metrics(p,t.edges);score=sum(a*b for a,b in zip(metrics,[12,5,10,.8,3]));status,r=j.joint(dict(rooms=p,entry='L',doors=t.edges,metrics=metrics,score=score,rank_score=score));row['door']=status
  if r:
   fails,fit=f.run(r);row['furniture_fails']=fails
   if not fails:accepted.append(e.evaluate(dict(r,full_furniture=fit)))
 out=dict(attempts=attempts,trees=len(rows),solver=sum(r['solver'] for r in rows),geometry=sum(r['geometry'] for r in rows),doors=sum('furniture_fails' in r for r in rows),accepted=len(accepted),seconds=time.monotonic()-start,rows=rows,plans=sorted(accepted,key=lambda p:p['e9_score']))
 Path(__file__).with_name('e11_results.json').write_text(json.dumps(out,indent=2));print({k:v for k,v in out.items() if k not in ('rows','plans')});print([(p['e9_score'],p['rooms']) for p in out['plans'][:1]])
if __name__=='__main__':main()
