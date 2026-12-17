import inspect,json,time,random
from pathlib import Path
from collections import Counter
import experiment_e5 as v, experiment_e8 as f
from architectural_v8 import mins,gen,graph,target,R
from experiment_e19 import geometry,check
P=Path(__file__).parent
f.spec['J']=[('WC',20,35,30),('lave-mains',20,15,30)]
fs=inspect.getsource(f.run).replace("'ABC'","'ABCF'").replace("'D' if k in 'DE'","'J' if k=='J' else 'D' if k in 'DE'")
fn=dict(vars(f));exec(fs,fn)
src=inspect.getsource(v.validate).replace("'LP'","'LPQA'").replace("'ABCLK'","'ABFCLK'").replace("'ABC'","'ABCF'").replace("'DE'","'DEJ'")
src=src.replace("if b and a in 'LPQA' and b in 'LPQA' else []","if b else []")
src=src.replace('if nodes>30000:return False','if nodes>1200 or time.monotonic()>deadline:return False')
src=src.replace('   return True\n  for k,j', '''   candidate=dict(plan,openings=chosen[:],windows=windows)
   fails,fit=fit_run(candidate)
   if fails: failures.update(fails);return False
   candidate['full_furniture']=fit
   g,e,t,rooms=geometry(candidate)
   bad=check(g,e,t,rooms,60)
   if bad: failures.update(['physical']);return False
   solution.update(candidate)
   return True
  for k,j''')
def test(p,seconds=2):
 failures=Counter();solution={};ns=dict(vars(v),mins={k:mins[k] for k,*_ in p['rooms']},time=time,deadline=time.monotonic()+seconds,fit_run=fn['run'],geometry=geometry,check=check,failures=failures,solution=solution);exec(src,ns)
 status,_=ns['validate'](dict(p,entry='L'));return status,solution,dict(failures)
if __name__=='__main__':
 start=time.monotonic();out=[];plans=[]
 for i,p in enumerate(json.loads((P/'v8_results.json').read_text())['plans']):
  s,z,fails=test(p);out.append(dict(index=i+1,status=s,failures=fails));print(out[-1],flush=True)
  if z:plans.append(z)
 result=dict(seconds=time.monotonic()-start,tests=out,plans=plans);(P/'v9_results.json').write_text(json.dumps(result,indent=2));print('accepted',len(plans),flush=True)
