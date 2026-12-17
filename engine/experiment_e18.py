import json,itertools
from pathlib import Path
from shapely.geometry import box
from shapely.ops import unary_union
from collections import Counter
ROOT=Path(__file__).parent

def audit(p,case):
 W,H,nb,nl,nd=case; W=W*50-20;H=H*50-20
 B='ABCFGI'[:nb]; D='DEJ'[:nd]; L='LQ'[:nl]; expected=set(B+D+L+'KP'); errors=[]
 r={k:box(x,y,x+w,y+h) for k,x,y,w,h in p['rooms']}; domain=box(0,0,W,H)
 if set(r)!=expected or len(r)!=len(p['rooms']):errors.append('room_set')
 for k,g in r.items():
  x,y,X,Y=g.bounds; a,b=(30000,135) if k in B else (12500,90) if k in D else (62500,175) if k in L else (25000,120) if k=='K' else (0,60)
  if not domain.covers(g) or g.area<a or min(X-x,Y-y)<b:errors.append('dimensions')
 for a,b in itertools.combinations(r.values(),2):
  if a.intersection(b).area>0 or a.distance(b)<6-1e-8:errors.append('wall_separation')
 # A residual cell is explainable as wall if within 6 units of a room. Necessary, not sufficient for exact wall geometry.
 residual=domain.difference(unary_union(list(r.values())))
 unexplained=residual.difference(unary_union([g.buffer(6,join_style=2) for g in r.values()]))
 if unexplained.area>1e-6:errors.append('residual')
 edges=[]; entries=[]; door_shapes=[]
 def segment(g,o,f,z,w):
  x,y,X,Y=g.bounds
  return (f in (x,X) and y<=z and z+w<=Y) if o=='v' else (f in (y,Y) and x<=z and z+w<=X)
 for k,j,o,f,z,w,s in p['openings']:
  if not segment(r[k],o,f,z,w) or w<(50 if j is None else 40 if k in D or j in D else 45):errors.append('door_geometry')
  if j is None:
   if f not in ((0,W) if o=='v' else (0,H)):errors.append('entry_facade')
   entries.append(k)
  else:
   if not segment(r[j],o,f-s*6,z,w):errors.append('door_interface')
   edges.append(frozenset((k,j)))
  swing=box(min(f,f+s*w),z,max(f,f+s*w),z+w) if o=='v' else box(z,min(f,f+s*w),z+w,max(f,f+s*w))
  if not r[k].covers(swing):errors.append('swing')
  if any(swing.intersection(g).area>0 for g in door_shapes):errors.append('swing_collision')
  door_shapes.append(swing)
 if len(entries)!=1 or entries[0] not in L+'P':errors.append('entry')
 reach=set(entries)
 while True:
  new=reach|{k for e in edges if e& (reach&set(L+'P')) for k in e}
  if new==reach:break
  reach=new
 if reach!=expected:errors.append('access')
 for k in B:
  if any(k in e and not e&{'P'} for e in edges):errors.append('privacy')
 for k in B+L+'K':
  if not any(a==k and b-a0>=60 and f in ((0,W) if o=='v' else (0,H)) and segment(r[k],o,f,a0,b-a0) for a,o,f,a0,b in p['windows']):errors.append('window')
 furniture=p.get('full_furniture',{}); required={**{k:2 for k in B},**{k:3 for k in D+L},'K':2}
 for k,n in required.items():
  items=furniture.get(k,[])
  if len(items)<n:errors.append('furniture_missing');continue
  for _,b,a in items:
   if not r[k].covers(box(*b)) or not r[k].covers(box(*a)):errors.append('furniture_bounds')
   if any(box(*b).intersection(g).area>0 for g in door_shapes):errors.append('furniture_swing')
  for (_,b,a),(_,bb,aa) in itertools.combinations(items,2):
   if any(box(*u).intersection(box(*v)).area>0 for u,v in [(b,bb),(a,bb),(b,aa)]):errors.append('furniture_overlap')
 return sorted(set(errors))
if __name__=='__main__':
 out=[]
 for c in json.loads((ROOT/'e12_results.json').read_text()):
  for i,p in enumerate(c['plans']):out.append(dict(case=c['case'],plan=i+1,errors=audit(p,c['case'])))
 print(json.dumps(out,indent=2));(ROOT/'e18_results.json').write_text(json.dumps(out,indent=2))
