"""Compile the core modules of the public telenok-ios snapshot for macOS, module by module. Headers only, no closed library."""
import json,os,re,subprocess,sys,time,collections
R=os.path.abspath(sys.argv[1]); T=json.load(open(sys.argv[2])); O=os.path.abspath(sys.argv[3]); FLATC=os.path.abspath(sys.argv[4]); API=os.path.abspath(sys.argv[5])
os.makedirs(O+'/mod',exist_ok=True); os.makedirs(O+'/log',exist_ok=True)
mm=[]
for ffi in ('MTHellEngineFFI','MTHellMediaFFI','MTHellCallsFFI','MTHellTde2eFFI'):
    mm.append('module %s { header "%s/third-party/mthell-engine/include/%s.h" export * }'%(ffi,R,ffi))
rel=R+'/third-party/telenok-relay/include'
hs=[h for h in sorted(os.listdir(rel)) if h.endswith('.h')]
mm.append('module TelenokRelayFFI { %s export * }'%' '.join('header "%s/%s"'%(rel,h) for h in hs))
open(O+'/module.modulemap','w').write('\n'.join(mm)+'\n')
fs=R+'/submodules/TelegramCore/FlatSerialization'; gen=O+'/flat'; os.makedirs(gen,exist_ok=True)
models=sorted(fs+'/Models/'+f for f in os.listdir(fs+'/Models') if f.endswith('.fbs'))
subprocess.run([FLATC,'--require-explicit-ids','--swift','-o',gen,*models],check=True)
flat=[]
for f in sorted(os.listdir(gen)):
    p=gen+'/'+f; s=open(p).read(); open(p,'w').write(re.sub(r'import FlatBuffers$','import TlkFlatBuf',s,flags=re.M)); flat.append(p)
by={t['module']:t for t in T}; order=[]; st={}
def walk(m):
    if st.get(m): return
    st[m]=1
    for d in by[m]['deps']: walk(d)
    order.append(m)
for m in by: walk(m)
inc=['-I',O+'/mod','-Xcc','-fmodule-map-file='+O+'/module.modulemap','-Xcc','-fmodule-map-file='+R+'/submodules/TlkSqlite/Sources/CTlkSqlite/include/module.modulemap','-Xcc','-I'+R+'/third-party/mthell-engine/include','-Xcc','-I'+rel,'-Xcc','-I'+R+'/submodules/TlkSqlite/Sources/CTlkSqlite/include']
rows=[]
for m in order:
    t=by[m]; src=flat if m=='TlkFlatCodec' else [R+'/'+f for f in t['swift']]
    if m=='Palinunob': src+=[API+'/'+f for f in sorted(os.listdir(API)) if f.endswith('.swift')]
    # As the snapshot's own Package.swift for macOS does.
    if m=='Vokibup': src=[f for f in src if not f.endswith(('/IpcGroupCallContext.swift','/OngoingCallContext.swift'))]
    if not src: continue
    log=f'{O}/log/{m}.log'; t0=time.time()
    base=['xcrun','swiftc','-swift-version','5','-parse-as-library','-target','arm64-apple-macosx13.0','-module-name',m,'-Onone','-wmo','-num-threads','3',*[x for c in t['copts'] if c.startswith('-D') for x in [c]],*['-D'+d for d in t['defines']],*inc]
    rsp=O+'/src.rsp'; open(rsp,'w').write('\n'.join('"%s"'%s for s in src))
    p=subprocess.run(base+['-emit-module','-emit-module-path',f'{O}/mod/{m}.swiftmodule','-c','@'+rsp],cwd=O,capture_output=True,text=True)
    txt=p.stdout+p.stderr
    if p.returncode and not os.path.exists(f'{O}/mod/{m}.swiftmodule'):
        q=subprocess.run(base+['-emit-module','-emit-module-path',f'{O}/mod/{m}.swiftmodule','-Xfrontend','-experimental-allow-module-with-compiler-errors','@'+rsp],cwd=O,capture_output=True,text=True)
    open(log,'w').write(txt)
    errs=sorted(set(re.findall(r'^(/\S.*?\.swift:\d+:\d+: error: .*)$',txt,re.M)))
    rows.append((m,len(src),p.returncode,len(errs),round(time.time()-t0)))
    print(f'{"OK  " if not p.returncode else "FAIL"} {m:26} files {len(src):4} errors {len(errs):4} {rows[-1][4]}s module={"yes" if os.path.exists(f"{O}/mod/{m}.swiftmodule") else "NO"}',flush=True)
    for e in errs[:60]: print('     ',e.replace(R+'/',''))
    if p.returncode and not errs: print('      '+txt[-600:])
print('TOTAL',sum(1 for r in rows if not r[2]),'of',len(rows),'modules compile for macOS')
