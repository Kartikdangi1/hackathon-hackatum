import sys,json,re;sys.path.insert(0,'scripts')
import leak_proxy as L
L.use_v8(); L.load_v8()
case=L.prompts.load_case()
norm=lambda s:re.sub(r'[^a-z]+',' ',s.lower()).strip()
covers=[norm(L.engine.cover_line(f)) for f in case['facts'] if f['tier']>=2]+[norm(case['opening_line'])]
def pure_cover(a):
    t=norm(a)
    for c in sorted(covers,key=len,reverse=True): t=t.replace(c,' ')
    for w in ('well','hm','oh','ah','like i said','i told you','as i said','yeah','just','honestly','but','and','you know'):
        t=re.sub(rf'\b{w}\b',' ',t)
    return not t.split()
m=json.loads((L.V8DIR/'dump_map.json').read_text())
lines=(L.V8DIR/'dump.txt').read_text(encoding='utf-8').splitlines()
auto=[];keep=[]
for ln in lines:
    mm=re.match(r'(\d+)\| (.*?) \|\| (.*)$',ln)
    if not mm: continue
    i,q,a=mm.groups()
    (auto if a and pure_cover(a) else keep).append((i,q,a))
json.dump([i for i,_,_ in auto],open(L.V8DIR/'auto_cover.json','w'))
with open(L.V8DIR/'read.txt','w',encoding='utf-8') as f:
    for i,q,a in keep: f.write(f'{i}| {q[:55]} || {a[:600]}\n')
print(len(auto),'pure-cover pairs auto-labelled none;',len(keep),'to read')
