# Gestor avanzado de procesos: listar, buscar, matar, cambiar prioridad, arbol de dependencias
# Usa: python procesos.py [--listar] [--buscar nombre] [--matar PID] [--top 10] [--arbol]

import subprocess, os, sys, argparse, signal
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def fmt_size(b):
    if b<1048576: return f"{b/1024:.1f} MB"
    return f"{b/1048576:.2f} GB"

def get_procs():
    procs=[]
    if os.name=='nt':
        w=subprocess.run('wmic process get Name,ProcessId,ParentProcessId,WorkingSetSize,PageFileUsage,CommandLine /format:csv',
                         capture_output=True,text=True,timeout=15,shell=True)
        for line in w.stdout.split('\n'):
            if ',' not in line or 'Node' in line: continue
            parts=line.split(',')
            if len(parts)>=7 and parts[1].strip():
                try:
                    procs.append({
                        'name':parts[1].strip(),
                        'pid':int(parts[2].strip()),
                        'ppid':int(parts[3].strip()),
                        'mem':int(parts[4].strip())//(1024*1024),
                        'pf':int(parts[5].strip())//(1024*1024),
                        'cmd':','.join(parts[6:]).strip('"')
                    })
                except: pass
    else:
        w=subprocess.run("ps aux --sort=-%mem",capture_output=True,text=True,timeout=10,shell=True)
        for line in w.stdout.split('\n')[1:]:
            parts=line.split(None,10)
            if len(parts)>=11:
                try:
                    procs.append({'name':parts[10].split('/')[-1],'pid':int(parts[1]),'ppid':int(parts[0])
                    if parts[0].isdigit() else 0,'mem':0,'pf':0,'cmd':parts[10]})
                except: pass
    return procs

def kill_proc(pid):
    if os.name=='nt':
        r=subprocess.run(f'taskkill /PID {pid} /F',capture_output=True,text=True,shell=True)
        return r.returncode==0
    else:
        try: os.kill(pid, signal.SIGKILL); return True
        except: return False

def set_priority(pid, priority):
    if os.name=='nt':
        pri_map={'bajo':'BELOW_NORMAL','normal':'NORMAL','alto':'ABOVE_NORMAL','alto_real':'HIGH'}
        p=pri_map.get(priority.lower(),'NORMAL')
        r=subprocess.run(f'wmic process where ProcessId={pid} CALL setpriority {p}',capture_output=True,text=True,shell=True)
        return r.returncode==0
    else:
        pri_map={'bajo':10,'normal':0,'alto':-5,'alto_real':-10}
        v=pri_map.get(priority.lower(),0)
        try: os.setpriority(os.PRIO_PROCESS, pid, v); return True
        except: return False

def print_tree(procs, pid=0, prefix="", is_last=True):
    children=[p for p in procs if p['ppid']==pid]
    for i, child in enumerate(children):
        last=i==len(children)-1
        connector="\u2514\u2500 " if last else "\u251C\u2500 "
        mem_str=f" {V}{child['mem']}MB{R}" if child['mem'] else ""
        print(f"{prefix}{connector}{B}{child['name']}{R} (PID:{C}{child['pid']}{R}){mem_str}")
        print_tree(procs, child['pid'], prefix+("\u2502   " if not last else "    "), last)

def main():
    p=argparse.ArgumentParser(description='Gestor avanzado de procesos')
    p.add_argument('--listar',action='store_true',help='Listar todos')
    p.add_argument('--top',type=int,default=0,help='Top N por memoria')
    p.add_argument('--buscar',help='Buscar por nombre')
    p.add_argument('--matar',type=int,help='Matar proceso por PID')
    p.add_argument('--prioridad',nargs=2,metavar=('PID','NIVEL'),help='Cambiar prioridad (bajo/normal/alto/alto_real)')
    p.add_argument('--arbol',action='store_true',help='Mostrar arbol de procesos')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  GESTOR DE PROCESOS{R}")
    print(f"{B}{M}{'='*55}{R}\n")
    if args.matar:
        ok=kill_proc(args.matar)
        print(f"  {'Proceso terminado' if ok else 'Error al terminar'} PID {args.matar}")
        return
    if args.prioridad:
        ok=set_priority(int(args.prioridad[0]), args.prioridad[1])
        print(f"  {'Prioridad cambiada' if ok else 'Error al cambiar prioridad'}")
        return
    procs=get_procs()
    if args.arbol:
        print(f"{B}Arbol de procesos:{R}\n")
        if os.name=='nt':
            roots=[p for p in procs if p['ppid']==0]
            for r in roots: print_tree(procs, r['pid'])
        else:
            print_tree(procs, 1)
        return
    if args.buscar:
        term=args.buscar.lower()
        procs=[p for p in procs if term in p['name'].lower() or term in p['cmd'].lower()]
        print(f"  {B}Buscando: {args.buscar} ({len(procs)} resultados){R}\n")
    elif args.top>0:
        procs.sort(key=lambda x:-x['mem'])
        procs=procs[:args.top]
        print(f"  {B}Top {args.top} por memoria:{R}\n")
    else:
        procs.sort(key=lambda x:-x['mem'])
    print(f"  {B}{'PID':>6}  {'PPID':>6}  {'MEM':>8}  {'Nombre':<25}  {'CMD':<30}{R}")
    print(f"  {'-'*80}")
    for pr in procs[:50]:
        cmd=pr['cmd'][:30].replace('\n',' ')
        print(f"  {C}{pr['pid']:>6}{R}  {pr['ppid']:>6}  {V}{pr['mem']:>7}MB{R}  {B}{pr['name'][:25]:<25}{R}  {A}{cmd}{R}")
    print(f"\n  {V}Total: {len(procs)} procesos mostrados de {len(get_procs())}{R}\n")

if __name__=='__main__': main()