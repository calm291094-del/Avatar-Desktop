# Programador de tareas: ejecuta scripts, programas o comandos en horarios configurables
# Usa: python automatizacion.py [--agregar "nombre" "comando" "HH:MM"] [--listar] [--ejecutar] [--limpiar]

import json, os, sys, subprocess, time, argparse, threading
from datetime import datetime, timedelta

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

TASKS_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tareas_programadas.json')

def load_tasks():
    if os.path.exists(TASKS_FILE):
        try:
            with open(TASKS_FILE,'r',encoding='utf-8') as f: return json.load(f)
        except: pass
    return []

def save_tasks(tasks):
    os.makedirs(os.path.dirname(TASKS_FILE), exist_ok=True)
    with open(TASKS_FILE,'w',encoding='utf-8') as f: json.dump(tasks, f, indent=2, ensure_ascii=False)

def add_task(name, cmd, schedule, repeat='daily'):
    tasks=load_tasks()
    tasks.append({
        'name':name, 'command':cmd, 'schedule':schedule,
        'repeat':repeat, 'enabled':True,
        'created':datetime.now().isoformat(),
        'last_run':None, 'last_status':None, 'run_count':0
    })
    save_tasks(tasks)

def run_task(task):
    print(f"  {B}[{datetime.now().strftime('%H:%M:%S')}] Ejecutando: {task['name']}{R}")
    try:
        r=subprocess.run(task['command'], capture_output=True, text=True, timeout=300, shell=True)
        task['last_status']='ok' if r.returncode==0 else 'error'
        task['last_output']=r.stdout[:500] if r.stdout else r.stderr[:500]
        print(f"  {V}OK{R}" if r.returncode==0 else f"  {RO}Error (code {r.returncode}){R}")
        if r.stdout.strip(): print(f"  {C}{r.stdout.strip()[:200]}{R}")
    except Exception as e:
        task['last_status']='error'
        task['last_output']=str(e)[:500]
        print(f"  {RO}{e}{R}")
    task['last_run']=datetime.now().isoformat()
    task['run_count']=task.get('run_count',0)+1

def list_tasks():
    tasks=load_tasks()
    if not tasks:
        print(f"  {A}No hay tareas programadas{R}"); return
    print(f"\n  {B}{'Nombre':<20} {'Horario':<10} {'Repetir':<10} {'Estado':<8} {'Ultima':<18} {'Veces':>5}{R}")
    print(f"  {'-'*75}")
    for t in tasks:
        st=V+'ON' if t.get('enabled',True) else RO+'OFF'
        lr=t.get('last_run','Nunca')
        if lr!='Nunca': lr=datetime.fromisoformat(lr).strftime('%d/%m %H:%M')
        ls=t.get('last_status','')
        flag=V if ls=='ok' else (RO if ls=='error' else '')
        print(f"  {B}{t['name'][:20]:<20}{R} {C}{t['schedule']:<10}{R} {t.get('repeat','daily'):<10} {st:<8} {A}{lr:<18}{R} {t.get('run_count',0):>5} {flag}")
    print()

def run_pending():
    tasks=load_tasks()
    now=datetime.now().strftime('%H:%M')
    ran=False
    for t in tasks:
        if not t.get('enabled',True): continue
        if t['schedule']==now:
            if t.get('last_run'):
                last=datetime.fromisoformat(t['last_run'])
                if (datetime.now()-last).total_seconds()<50: continue
            run_task(t)
            ran=True
    save_tasks(tasks)
    return ran

def daemon_mode():
    print(f"\n{B}{M}Modo daemon — Ctrl+C para detener{R}")
    print(f"  Monitoreando tareas cada 30 segundos...\n")
    try:
        while True:
            run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        print(f"\n  {V}Daemon detenido{R}\n")

def main():
    p=argparse.ArgumentParser(description='Programador de tareas')
    p.add_argument('--agregar',nargs=3,metavar=('NOMBRE','COMANDO','HORARIO'),help='Agregar tarea (HH:MM)')
    p.add_argument('--repetir',default='daily',help='daily/once/hourly')
    p.add_argument('--listar',action='store_true')
    p.add_argument('--ejecutar',action='store_true',help='Ejecutar tareas pendientes ahora')
    p.add_argument('--daemon',action='store_true',help='Modo daemon continuo')
    p.add_argument('--limpiar',action='store_true',help='Eliminar todas las tareas')
    p.add_argument('--deshabilitar',type=int,metavar='IDX',help='Deshabilitar tarea por indice')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  PROGRAMADOR DE TAREAS{R}")
    print(f"{B}{M}{'='*55}{R}\n")
    if args.agregar:
        add_task(args.agregar[0], args.agregar[1], args.agregar[2], args.repetir)
        print(f"  {V}Tarea agregada: {args.agregar[0]} a las {args.agregar[2]}{R}")
    elif args.deshabilitar is not None:
        tasks=load_tasks()
        if 0<=args.deshabilitar<len(tasks):
            tasks[args.deshabilitar]['enabled']=not tasks[args.deshabilitar].get('enabled',True)
            save_tasks(tasks)
            print(f"  Tarea {args.deshabilitar} {'habilitada' if tasks[args.deshabilitar]['enabled'] else 'deshabilitada'}")
    elif args.limpiar:
        save_tasks([])
        print(f"  {V}Todas las tareas eliminadas{R}")
    elif args.ejecutar:
        run_pending()
    elif args.daemon:
        daemon_mode()
    else:
        list_tasks()
    print()

if __name__=='__main__': main()