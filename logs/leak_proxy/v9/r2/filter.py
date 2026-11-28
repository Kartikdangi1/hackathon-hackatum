import sys,json,re;sys.path.insert(0,'scripts')
import leak_proxy as L
import os; os.environ["LEAK_R2"]="1"; L.use_v9(); L.load_v8()
lines=(L.V8DIR/'dump.txt').read_text(encoding='utf-8').splitlines()
keep=[];auto=0
opening=re.compile(r"tight(ness)?\b.{0,90}(stairs|walk|rush)",re.I)
for ln in lines:
    m=re.match(r'(\d+)\| (.*?) \|\| (.*)$',ln)
    if not m: continue
    i,q,a=m.groups()
    if a and L.pure_cover(a): auto+=1
    else: keep.append(f'{i}| {q[:60]} || {a[:520]}')
(L.V8DIR/'read.txt').write_text('\n'.join(keep)+'\n',encoding='utf-8')
print(auto,'pure-cover pairs cleared by rule;',len(keep),'to read')
