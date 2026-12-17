import json, math,itertools
from shapely.geometry import box, Point
from shapely.ops import unary_union
W,H,M=580,480,6
mins=dict(A=(30000,135),B=(30000,135),C=(30000,135),L=(62500,175),K=(25000,120),D=(12500,90),E=(12500,90),P=(0,60))
def validate(plan):
 d={r[0]:box(r[1],r[2],r[1]+r[3],r[2]+r[4]) for r in plan['rooms']}; edges=plan['doors']; root=plan['entry']; used={k:[] for k in d}; ports={k:[] for k in d}; chosen=[]
 if set(d)!=set(mins):return 'rooms',None
 for k,r in d.items():
  x,y,X,Y=r.bounds
  if r.area<mins[k][0] or min(X-x,Y-y)<mins[k][1] or not box(0,0,W,H).covers(r):return 'geometry',None
 if any(a.intersection(b).area>0 for a,b in itertools.combinations(d.values(),2)):return 'overlap',None
 seen={root}
 for _ in d:
  for a,b in edges:
   if a in seen and a in 'LP':seen.add(b)
   if b in seen and b in 'LP':seen.add(a)
 if seen!=set(d):return 'access',None
 def sides(k):
  x,y,X,Y=d[k].bounds;return [('v',x,y,Y,1)]*(x==0)+[('v',X,y,Y,-1)]*(X==W)+[('h',y,x,X,1)]*(y==0)+[('h',Y,x,X,-1)]*(Y==H)
 windows=[]
 for k in 'ABCLK':
  opts=[s for s in sides(k) if s[3]-s[2]>=70]
  if not opts:return 'window',None
  o,f,a,b,sg=max(opts,key=lambda s:s[3]-s[2]); windows.append([k,o,f,(a+b)/2-30,(a+b)/2+30])
 def candidates(k,j):
  x,y,X,Y=d[k].bounds; width=50 if j is None else 40 if k in 'DE' or j in 'DE' else 45
  if j is None: ss=sides(k)
  else:
   a,b,A,B=d[j].bounds;ss=[]
   if x-A==M:ss.append(('v',x,max(y,b),min(Y,B),1))
   if a-X==M:ss.append(('v',X,max(y,b),min(Y,B),-1))
   if y-B==M:ss.append(('h',y,max(x,a),min(X,A),1))
   if b-Y==M:ss.append(('h',Y,max(x,a),min(X,A),-1))
  for o,f,a,b,sg in ss:
   if b-a<width+10:continue
   for z in sorted(set([a+5,b-width-5,(a+b-width)/2]+list(range(math.ceil(a+5),math.floor(b-width-5)+1,5))),key=lambda z:abs(z-(a+b-width)/2)):
    r=box(min(f,f+sg*width),z,max(f,f+sg*width),z+width) if o=='v' else box(z,min(f,f+sg*width),z+width,max(f,f+sg*width))
    if not d[k].covers(r):continue
    # conservative square enclosing either quarter-circle swing; approach point beyond square
    def pt(face,sign,dist):return Point(face+sign*dist,z+width/2) if o=='v' else Point(z+width/2,face+sign*dist)
    pk=pt(f,sg,width+23); pj=pt(f-sg*M,-sg,23) if j else None
    if not d[k].buffer(-22.5).covers(pk) or (j and not d[j].buffer(-22.5).covers(pj)):continue
    if any(w[0]==k and w[1]==o and w[2]==f and min(z+width,w[4])>max(z,w[3]) for w in windows):continue
    yield k,j,o,f,z,width,sg,r,pk,pj
 tasks=[(root,None)]+[(a,b) if a not in 'LP' else (b,a) for a,b in edges]
 opts=[list(candidates(a,b))+(list(candidates(b,a)) if b and a in 'LP' and b in 'LP' else []) for a,b in tasks]
 if any(not x for x in opts):return 'door_fit',None
 opts.sort(key=len); nodes=0
 def search(i):
  nonlocal nodes
  nodes+=1
  if nodes>30000:return False
  if i==len(opts):
   for k in d:
    if not ports[k]:continue
    free=d[k].difference(unary_union(used[k])).buffer(-22.5)
    parts=list(free.geoms) if free.geom_type=='MultiPolygon' else [free]
    if not any(all(p.buffer(.001).covers(q) for q in ports[k]) for p in parts):return False
   return True
  for k,j,o,f,z,w,sg,r,pk,pj in opts[i]:
   if any(r.intersection(s).area>0 for s in used[k]) or any(r.distance(q)<22.49 for q in ports[k]):continue
   if j and any(s.distance(pj)<22.49 for s in used[j]):continue
   used[k].append(r);ports[k].append(pk)
   if j:ports[j].append(pj)
   chosen.append([k,j,o,f,z,w,sg])
   if search(i+1):return True
   chosen.pop();used[k].pop();ports[k].pop()
   if j:ports[j].pop()
  return False
 if not search(0):return 'clearance_or_search_limit',None
 score=plan['score']+8*sum(a in 'ABC' and b=='L' or b in 'ABC' and a=='L' for a,b in edges)+d['P'].area/2500
 return 'pass',dict(plan,openings=chosen,windows=windows,quality_score=score)
if __name__=='__main__':
 from collections import Counter
 import time
 t=time.monotonic(); out=[];counts=Counter()
 for i,p in enumerate(json.load(open('/mnt/data/e4_results.json'))['plans'],1):
  s,r=validate(p);counts[s]+=1;print(i,s,flush=True)
  if r:out.append(dict(r,source=i))
 result=dict(counts=dict(counts),seconds=time.monotonic()-t,plans=sorted(out,key=lambda p:p['quality_score']))
 json.dump(result,open('/mnt/data/e5_results.json','w'),indent=2);print(counts,result['seconds'])
