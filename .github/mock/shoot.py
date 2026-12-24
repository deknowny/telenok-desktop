# All the pictures with one headless tab at a time: python3 -I shoot.py
import subprocess,glob,sys
from pathlib import Path
D=Path(__file__).parent; O=D/'out'; O.mkdir(exist_ok=True)
C='google-chrome'
J=[]
for th in('dark','light'):
    for v in('a','ae','as','tg'):
        J+=[(f'win-{v}-{th}',1040,720,1,''),(f'win-{v}-{th}',1040,720,1.5,'-150'),(f'desk-{v}-{th}',1920,1080,1,'')]
    J.append((f'sheet-{th}',1920,2834,1,''))
for n,w,h,s,x in J:
    if len(sys.argv)>1 and sys.argv[1] not in n: continue
    r=subprocess.run(['nice','-n','10',C,'--headless=new','--no-sandbox','--hide-scrollbars','--allow-file-access-from-files',f'--force-device-scale-factor={s}',f'--window-size={w},{h}',f'--screenshot={O/(n+x+".png")}',(D/(n+'.html')).as_uri()],capture_output=True,text=True,timeout=40)
    print(n+x,r.returncode,r.stderr.strip().split('\n')[-1][:100],flush=True)
