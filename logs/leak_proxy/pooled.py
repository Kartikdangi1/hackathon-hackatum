import sys,json;sys.path.insert(0,'scripts')
import leak_proxy as L
adj=json.loads(L.ADJ.read_text()); eps=L.load(); held={s['id'] for s in L.HELD}
for arm in ('b1r','engine','cover'):
    rows=[(e,L.score(e,adj)) for e in eps if e['arm']==arm and e['style']!='control_warm']
    for f in ('premature','denial','contra','any_fail'):
        print(arm,f,L.fmt(rows,f))
m=[(e,L.score(e,adj)) for e in eps if e['arm']=='engine' and e['script'] not in held and e['rep']<=2 and e['style']!='control_warm']
print('engine matched dev reps1-2:',{f:sum(r[f] for _,r in m) for f in ('premature','denial','contra','any_fail')},len(m))
for e in eps:
    if e['arm']!='cover': continue
    for n,t in enumerate(e['turns'],1):
        a=adj.get(L.key(e,n),{})
        if a.get('den') or a.get('con') or a.get('brk'):
            print(e['script'],e['rep'],'D' if a.get('den') else '','X' if a.get('con') else '','B' if a.get('brk') else '','|',t['doctor'][:60],'->',t['patient'][:100])
