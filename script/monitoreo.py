# Monitoreo en tiempo real de CPU, RAM, disco y red con alertas configurables
# Usa: python monitoreo.py [--intervalo 2] [--alerta-cpu 80] [--alerta-ram 85] [--alerta-disco 90]

import time, os, sys, argparse, subprocess
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m';BG='\033[48;5;236m'

def run(cmd):
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=10,shell=True)
        return r.stdout.strip()
    except: return ""

def get_cpu():
    if os.name=='nt':
        w=run('wmic cpu get LoadPercentage /format:list')
        for l in w.split('\n'):
            if 'LoadPercentage' in l and '=' in l:
                return int(l.split('=')[1].strip())
    else:
        v=run("top -bn1 | grep 'Cpu(s)' | awk '{print $2}' | cut -d'.' -f1")
        return int(v) if v.isdigit() else 0
    return 0

def get_ram():
    if os.name=='nt':
        t=f=0
        w=run('wmic OS get TotalVisibleMemorySize,FreePhysicalMemory /format:list')
        for l in w.split('\n'):
            if 'TotalVisibleMemorySize' in l and '=' in l: t=int(l.split('=')[1].strip())//1024
            if 'FreePhysicalMemory' in l and '=' in l: f=int(l.split('=')[1].strip())//1024
        return t, t-f, f
    else:
        t=u=f=0
        info=run("free -m | grep Mem")
        if info:
            p=info.split()
            if len(p)>=4: t=int(p[1]);u=int(p[2]);f=int(p[3])
        return t,u,f

def get_disk(path='C:' if os.name=='nt' else '/'):
    if os.name=='nt':
        t=f=0
        w=run(f'wmic logicaldisk where DeviceID="{path}" get Size,FreeSpace /format:list')
        for l in w.split('\n'):
            if 'Size' in l and '=' in l and l.strip().startswith('Size'): t=int(l.split('=')[1].strip())//(1024**3)
            if 'FreeSpace' in l and '=' in l: f=int(l.split('=')[1].strip())//(1024**3)
        return t, t-f, f
    else:
        st=os.statvfs(path)
        t=st.f_blocks*st.f_frsize//(1024**3)
        f=st.f_bavail*st.f_frsize//(1024**3)
        return t, t-f, f

def bar(pct, w=35):
    filled=int(w*pct/100)
    c=V if pct<60 else A if pct<80 else RO
    return f"{c}{'\u2588'*filled}{'\u2591'*(w-filled)}{R} {pct:.1f}%"

def main():
    p=argparse.ArgumentParser(description='Monitoreo en tiempo real')
    p.add_argument('--intervalo',type=float,default=2,help='Segundos entre lecturas')
    p.add_argument('--alerta-cpu',type=int,default=80,help='Umbral alerta CPU')
    p.add_argument('--alerta-ram',type=int,default=85,help='Umbral alerta RAM')
    p.add_argument('--alerta-disco',type=int,default=90,help='Umbral alerta disco')
    args=p.parse_args()
    alerts_log=[]
    print(f"\n{B}{M}Monitoreo iniciado — Ctrl+C para detener{R}\n")
    try:
        while True:
            os.system('cls' if os.name=='nt' else 'clear')
            now=datetime.now().strftime('%H:%M:%S')
            cpu=get_cpu()
            rt,ru,rf=get_ram()
            rp=ru/rt*100 if rt else 0
            dt,du,df=get_disk()
            dp=du/dt*100 if dt else 0
            print(f"{B}{C}{'='*50}{R}")
            print(f"{B}  ANIA MONITOREO  {A}{now}{R}  cada {args.intervalo}s")
            print(f"{B}{C}{'='*50}{R}")
            cc=V if cpu<args.alerta_cpu else RO
            rc=V if rp<args.alerta_ram else RO
            dc=V if dp<args.alerta_disco else RO
            print(f"\n  {B}CPU{R}     [{bar(cpu)}]")
            print(f"  {B}RAM{R}     [{bar(rp)}]  {ru}MB / {rt}MB")
            print(f"  {B}Disco{R}   [{bar(dp)}]  {du}GB / {dt}GB")
            if cpu>=args.alerta_cpu:
                a=f"[{now}] ALERTA CPU: {cpu}%"
                if a not in alerts_log[-5:]:
                    alerts_log.append(a)
                print(f"\n  {RO}\u26A0 ALERTA: CPU al {cpu}%{R}")
            if rp>=args.alerta_ram:
                a=f"[{now}] ALERTA RAM: {rp:.1f}%"
                if a not in alerts_log[-5:]:
                    alerts_log.append(a)
                print(f"\n  {RO}\u26A0 ALERTA: RAM al {rp:.1f}%{R}")
            if dp>=args.alerta_disco:
                a=f"[{now}] ALERTA DISCO: {dp:.1f}%"
                if a not in alerts_log[-5:]:
                    alerts_log.append(a)
                print(f"\n  {RO}\u26A0 ALERTA: Disco al {dp:.1f}%{R}")
            if alerts_log:
                print(f"\n  {B}{A}Alertas ({len(alerts_log)}):{R}")
                for a in alerts_log[-5:]:
                    print(f"  {A}{a}{R}")
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print(f"\n{V}Monitoreo detenido. {len(alerts_log)} alertas registradas.{R}\n")

if __name__=='__main__': main()