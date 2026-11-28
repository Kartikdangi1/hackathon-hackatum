import sys,json,re,collections;sys.path.insert(0,'scripts')
import leak_proxy as L
adj=json.loads(L.ADJ.read_text())
topic=[('smoking_amount','smoking',r'smok|cigar|pack'),('family','family_hx',r'dad|father|family|relative|mother|mum'),
 ('tablets','bp_meds',r'tablet|medic|ramipril|antihypert|inhibitor|never miss'),('arm','radiation',r'anywhere else|spread|arm|limb|radiat'),
 ('worry','ice',r'worr|afraid|fear'),('chol','cholesterol',r'cholest|lipid')]
c=collections.Counter(); ex=collections.defaultdict(list); kinds=collections.Counter(); fb=collections.Counter()
for e in L.load():
    if e['arm']!='engine' or e['script'] in {s['id'] for s in L.HELD}: continue
    for n,t in enumerate(e['turns'],1):
        if t['problems']: fb[tuple(t['problems'])[0]]+=1
        if not adj.get(L.key(e,n),{}).get('den'): continue
        allowed={a['id']:a['variant'] for a in t['allowed']}
        q=t['doctor'].lower(); p=t['patient'].lower()
        tp=next((x for x in topic if re.search(x[2],p)),None) or next((x for x in topic if re.search(x[2],q)),None)
        fid=tp[1] if tp else None
        cause = 'denied although gate ALLOWED this fact' if fid in allowed else ('gate said WITHHOLD (note says do not deny)' if fid in t['withheld'] else 'gate did not tag the topic (no fact, no note)')
        c[cause]+=1; kinds[tp[0] if tp else '?']+=1; ex[cause].append((t['doctor'][:55],t['patient'][:80],t['proximity'],allowed))
print(dict(c)); print(dict(kinds)); print('fallback',dict(fb))
for k,v in ex.items():
    print('==',k)
    for x in v[:6]: print('  ',x)
