import sys,json,random;sys.path.insert(0,'scripts')
import leak_proxy as L
adj=json.loads(L.ADJ.read_text()); held={s['id'] for s in L.HELD}
new=[e for e in L.load() if e['arm']=='cover' or e['script'] in held]
seen={}
for e in new:
    for n,t in enumerate(e['turns'],1):
        if L.key(e,n) in adj: continue
        seen.setdefault((t['doctor'],t['patient']),[]).append(L.key(e,n))
items=list(seen.items());random.Random(11).shuffle(items);m={}
for i,((q,a),ks) in enumerate(items):
    m[str(i)]=ks; print(f'{i}| {q[:60]} || {a[:420]}')
json.dump(m,open(L.OUT/'dump2_map.json','w'))
print(len(items),'unique new (question,reply) pairs;',sum(map(len,seen.values())),'replies;',len(new),'new episodes')
