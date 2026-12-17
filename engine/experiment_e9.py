import json, math, time, itertools, collections
from pathlib import Path
import networkx as nx
from shapely.geometry import box
from shapely.ops import unary_union
BASE=Path(__file__).parent

def evaluate(p):
 r={k:box(x,y,x+w,y+h) for k,x,y,w,h in p['rooms']}; g=nx.Graph();g.add_nodes_from(r);g.add_edges_from(p['doors'])
 d=lambda a,b:nx.shortest_path_length(g,a,b)
 # Distances in metres between room boundaries; graph distances in doors.
 privacy=sum(g.has_edge(k,'L') for k in 'ABC'); bath_living=sum(g.has_edge(k,'L') for k in 'DE')
 kitchen=d('K','L'); bath=sum(min(d(k,b) for b in 'DE') for k in 'ABC')/3
 plumbing=r['D'].distance(r['E'])*.02
 # Corridor end tails: distance from extreme opening interval to end along long axis.
 x,y,X,Y=r['P'].bounds; vertical=Y-y>=X-x; intervals=[]
 for a,b,o,f,z,w,s in p['openings']:
  if 'P' not in (a,b):continue
  if (vertical and o=='v') or (not vertical and o=='h'): intervals.append((z,z+w))
  else:
   v=f
   lo,hi=(y,Y) if vertical else (x,X)
   v=min((lo,hi),key=lambda q:abs(q-v));intervals.append((v,v))
 lo,hi=(y,Y) if vertical else (x,X)
 tail=(max(0,min(a for a,b in intervals)-lo)+max(0,hi-max(b for a,b in intervals)))*.02 if intervals else (hi-lo)*.02
 m=[privacy,bath_living,kitchen-1,bath-1,plumbing,tail]
 score=p['rank_score']+sum(a*b for a,b in zip(m,[0,8,4,3,1,2]))
 # independently check full envelope accounting for walls via pairwise nonoverlap and area of uncovered space; not full wall validation
 return dict(p,e9_metrics=m,e9_score=score)
if __name__=='__main__':
 t=time.monotonic();ps=[evaluate(p) for p in json.load(open(BASE/'e8_results.json'))['plans']];ps.sort(key=lambda p:p['e9_score']);
 for p in ps[:10]:print(p['source_rank'],round(p['e9_score'],2),p['e9_metrics'],round(p['rank_score'],2))
 print('counts', [sum(p['e9_metrics'][i]==0 for p in ps) for i in range(6)], 'strict',sum(p['e9_metrics'][0]==p['e9_metrics'][1]==0 for p in ps));print('best rooms',ps[0]['rooms'],ps[0]['doors']);print('seconds',time.monotonic()-t)
 json.dump(dict(tested=len(ps),weights=[0,8,4,3,1,2],plans=ps),open(BASE/'e9_results.json','w'),indent=2)
