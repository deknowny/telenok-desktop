"""Generate a root Package.swift for the core of the public telenok-ios snapshot from its BUILD files."""
import os,re,sys,glob,ast,json
R=os.path.abspath(sys.argv[1]); ROOTS=sys.argv[3:]
def rules(path):
    src=open(os.path.join(R,path,'BUILD')).read(); out={}
    try: tree=ast.parse(src)
    except SyntaxError as e: print('PARSE',path,e,file=sys.stderr); return out
    env={}
    def ev(n):
        if isinstance(n,ast.Constant): return n.value
        if isinstance(n,(ast.List,ast.Tuple)): return [x for e in n.elts for x in [ev(e)] if x is not None]
        if isinstance(n,ast.Name): return env.get(n.id,[])
        if isinstance(n,ast.BinOp): 
            a,b=ev(n.left) or [],ev(n.right) or []
            return a+b if type(a)==type(b) else a or b
        if isinstance(n,ast.Call):
            f=getattr(n.func,'id','')
            if f=='glob':
                ex=[k for k in n.keywords if k.arg=='exclude']
                return {'glob':ev(n.args[0]) if n.args else [],'exclude':ev(ex[0].value) if ex else []}
            if f=='select':
                d=n.args[0]; return ev(d.values[-1]) if isinstance(d,ast.Dict) else []
        return None
    for st in tree.body:
        if isinstance(st,ast.Assign): env[st.targets[0].id]=ev(st.value)
        elif isinstance(st,ast.Expr) and isinstance(st.value,ast.Call):
            c=st.value; kw={k.arg:ev(k.value) for k in c.keywords}
            if 'name' in kw: out[kw['name']]=(getattr(c.func,'id','?'),kw)
    return out
seen={}; cache={}
def norm(l,cur):
    if l.startswith('@'): return None
    if l.startswith(':'): return cur,l[1:]
    l=l[2:]; p,_,n=l.partition(':'); return p,(n or p.split('/')[-1])
def visit(p,n):
    if (p,n) in seen: return
    if p not in cache: cache[p]=rules(p) if os.path.exists(os.path.join(R,p,'BUILD')) else {}
    r=cache[p].get(n); seen[(p,n)]=r
    if r is None: print('MISSING',p,n,file=sys.stderr); return
    k,kw=r
    if k=='alias': visit(*norm(kw['actual'],p)); return
    for d in (kw.get('deps') or [])+(kw.get('exported_deps') or []):
        x=norm(d,p)
        if x: visit(*x)
for r in ROOTS: visit(*norm(r,''))
def res(x):
    k=seen.get(x)
    return res(norm(k[1]['actual'],x[0])) if k and k[0]=='alias' else x
def files(p,kw,key='srcs'):
    v=kw.get(key) or []; out=[]
    for part in (v if isinstance(v,list) else [v]):
        if isinstance(part,dict):
            ex=[f for g in part['exclude'] for f in glob.glob(os.path.join(R,p,g),recursive=True)]
            out+=[f for g in part['glob'] for f in glob.glob(os.path.join(R,p,g),recursive=True) if f not in ex]
        elif isinstance(part,str) and part[0] not in ':/': out.append(os.path.join(R,p,part))
    return sorted({os.path.relpath(f,R) for f in out if os.path.isfile(f)})
name={}; T=[]
for x,r in seen.items():
    if r and r[0]!='alias': name[x]=r[1].get('module_name') or x[1]
for x,r in seen.items():
    if not r or r[0]=='alias': continue
    k,kw=r; fs=files(x[0],kw)
    T.append({'label':'//%s:%s'%x,'rule':k,'module':name[x],'path':x[0],'swift':[f for f in fs if f.endswith('.swift')],
      'c':[f for f in fs if f.endswith(('.c','.m','.mm','.cpp','.cc','.S'))],'other':len([f for f in fs if not f.endswith(('.swift','.c','.m','.mm','.cpp','.cc','.S'))]),
      'deps':sorted({name[res(norm(d,x[0]))] for d in (kw.get('deps') or [])+(kw.get('exported_deps') or []) if norm(d,x[0]) and res(norm(d,x[0])) in name}),'copts':kw.get('copts') or [],'defines':kw.get('defines') or [],'data':bool(kw.get('data')),'includes':kw.get('includes'),'sdk':kw.get('sdk_frameworks')})
json.dump(T,open(sys.argv[2],'w'),indent=1)
for t in T: print(t['rule'],t['module'],t['path'],'swift',len(t['swift']),'c',len(t['c']),'other',t['other'],'→',','.join(t['deps'])[:160])
