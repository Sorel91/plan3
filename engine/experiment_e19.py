import json,time
from pathlib import Path
from shapely.geometry import box, Point
from shapely.ops import unary_union
from experiment_e18 import audit
ROOT=Path(__file__).parent

def geometry(p):
 rooms={k:box(x,y,x+w,y+h) for k,x,y,w,h in p['rooms']}; passages=[]; obstacles=[]; targets={}; entry=None
 for k,j,o,f,z,w,s in p['openings']:
  a,b=sorted((f,f-s*6))
  if j is not None: passages.append(box(a,z,b,z+w) if o=='v' else box(z,a,z+w,b))
  # Fully open leaf, conservative 4 cm thickness inside swing room.
  obstacles.append(box(min(f,f+s*w),z,max(f,f+s*w),z+2) if o=='v' else box(z,min(f,f+s*w),z+2,max(f,f+s*w)))
  if j is None: entry=Point(f+s*26,z+w/2) if o=='v' else Point(z+w/2,f+s*26)
 for k,items in p['full_furniture'].items():
  for name,b,a in items:
   obstacles.append(box(*b));
   if name != 'TV': targets[k+':'+name]=box(*a).centroid
 return unary_union(list(rooms.values())+passages).difference(unary_union(obstacles)),entry,targets,rooms

def check(g,entry,targets,rooms,diam):
 er=g.buffer(-diam/4,resolution=32); parts=list(er.geoms) if er.geom_type=='MultiPolygon' else [er]; comp=next((x for x in parts if x.covers(entry)),None)
 if comp is None:return ['entry']
 return [k for k,p in targets.items() if not comp.covers(p)]+['room:'+k for k,r in rooms.items() if comp.intersection(r).area<1e-8]

def main():
 out=[]; start=time.perf_counter()
 for c in json.loads((ROOT/'e12_results.json').read_text()):
  for i,p in enumerate(c['plans']):
   g,e,t,r=geometry(p); checks={str(d):check(g,e,t,r,d) for d in (40,50,60,70,80,90)}
   out.append(dict(case=c['case'],plan=i+1,e18=audit(p,c['case']),failures=checks))
 # analytic control: two chambers joined by 70 cm aperture (35 units)
 g=unary_union([box(0,0,100,100),box(106,0,206,100),box(100,32.5,106,67.5)])
 control={str(d):check(g,Point(50,50),{'destination':Point(156,50)},{},d) for d in (60,69,71,80)}
 result=dict(plans=out,control=control,seconds=time.perf_counter()-start)
 (ROOT/'e19_results.json').write_text(json.dumps(result,indent=2));print('control',control,'seconds',result['seconds']);print([(d,sum(not p['failures'][str(d)] for p in out),sum(not p['failures'][str(d)] and not p['e18'] for p in out)) for d in (40,50,60,70,80,90)]);print([(p['case'],p['plan'],p['failures']['60']) for p in out])
if __name__=='__main__':main()
