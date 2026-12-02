# Control inteligente de aplicaciones: detecta instaladas, busca por alias, abre y gestiona
# Alias automaticos: "musica"→AIMP, "archivos"→Total Commander, "config"→Panel de Control
# Usa: python control_apps.py [abrir|buscar|listar|cerrar|instaladas] [nombre]

import os, sys, subprocess, winreg, json, argparse, re
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

ALIASES={
    'panel de control':['control','sistema'],'configuracion':['control','sistema'],'config':['control','sistema'],
    'mipc':['explorer','sistema'],'explorador':['explorer','sistema'],'archivos':['explorer','sistema'],
    'this pc':['explorer','sistema'],'pc':['explorer','sistema'],
    'total commander':['totalcmd64','app'],'tc':['totalcmd64','app'],'comandante':['totalcmd64','app'],
    'aimp':['aimp','app'],'musica':['aimp','app'],'reproductor':['aimp','app'],'player':['aimp','app'],
    'calculadora':['calc','sistema'],'calc':['calc','sistema'],'calcular':['calc','sistema'],
    'notepad':['notepad','sistema'],'bloc de notas':['notepad','sistema'],'notas':['notepad','sistema'],
    'word':['winword','office'],'documento':['winword','office'],
    'excel':['excel','office'],'hoja de calculo':['excel','office'],'planilla':['excel','office'],
    'powerpoint':['powerpnt','office'],'presentacion':['powerpnt','office'],'ppt':['powerpnt','office'],
    'navegador':['start chrome','web'],'chrome':['chrome','web'],'google':['chrome','web'],
    'firefox':['firefox','web'],'edge':['msedge','web'],'brave':['brave','web'],
    'terminal':['cmd','sistema'],'cmd':['cmd','sistema'],'consola':['cmd','sistema'],'linea de comandos':['cmd','sistema'],
    'powershell':['powershell','sistema'],'ps':['powershell','sistema'],
    'git bash':['git-bash','dev'],'git':['git-bash','dev'],
    'vscode':['code','dev'],'codigo':['code','dev'],'visual studio code':['code','dev'],
    'python':['python','dev'],'python3':['python','dev'],
    'taskmgr':['taskmgr','sistema'],'tareas':['taskmgr','sistema'],'administrador de tareas':['taskmgr','sistema'],
    'regedit':['regedit','sistema'],'registro':['regedit','sistema'],
    'dispositivos':['mmc devmgmt.msc','sistema'],'administrador de dispositivos':['mmc devmgmt.msc','sistema'],
    'servicios':['services.msc','sistema'],'gestor de servicios':['services.msc','sistema'],
    'red':['ncpa.cpl','sistema'],'conexion de red':['ncpa.cpl','sistema'],'redes':['ncpa.cpl','sistema'],
    'firewall':['wf.msc','sistema'],'cortafuegos':['wf.msc','sistema'],
    'pantalla':['desk.cpl','sistema'],'resolucion':['desk.cpl','sistema'],'display':['desk.cpl','sistema'],
    'sonido':['mmsys.cpl','sistema'],'audio':['mmsys.cpl','sistema'],'volumen':['sndvol','sistema'],
    'energia':['powercfg.cpl','sistema'],'fuente de poder':['powercfg.cpl','sistema'],'bateria':['powercfg.cpl','sistema'],
    'fecha':['timedate.cpl','sistema'],'hora':['timedate.cpl','sistema'],'reloj':['timedate.cpl','sistema'],
    'programas':['appwiz.cpl','sistema'],'aplicaciones':['appwiz.cpl','sistema'],'desinstalar':['appwiz.cpl','sistema'],
    'paint':['mspaint','app'],'dibujar':['mspaint','app'],
    'recortes':['snippingtool','app'],'captura':['snippingtool','app'],
    'photoshop':['photoshop','app'],'gimp':['gimp','app'],
    'vlc':['vlc','app'],'video':['vlc','app'],'reproductor video':['vlc','app'],
    'steam':['steam','app'],'juegos':['steam','app'],
    'discord':['discord','app'],'telegram':['telegram','app'],'whatsapp':['whatsapp','app'],
    'obs':['obs64','app'],'transmision':['obs64','app'],'streaming':['obs64','app'],
    'cursor':['cursor','dev'],'terminal windows':['wt','sistema'],'windows terminal':['wt','sistema'],
    'borrador':['mspaint','app'],'clipboard':['clipbrd','sistema'],'portapapeles':['clipbrd','sistema'],
    'caracteres':['charmap','sistema'],'mapa de caracteres':['charmap','sistema'],
    'teclado':['osk','sistema'],'teclado en pantalla':['osk','sistema'],
    'magnificador':['magnify','sistema'],'lupa':['magnify','sistema'],
    'visor eventos':['eventvwr','sistema'],'eventos':['eventvwr','sistema'],'logs':['eventvwr','sistema'],
    'directx':['dxdiag','sistema'],'dxdiag':['dxdiag','sistema'],
    'informacion sistema':['msinfo32','sistema'],'msinfo':['msinfo32','sistema'],'sysinfo':['msinfo32','sistema'],
    'limpieza':['cleanmgr','sistema'],'disco':['cleanmgr','sistema'],
    'desfragmentar':['dfrgui','sistema'],'defrag':['dfrgui','sistema'],
    'firewall avanzado':['wf.msc','sistema'],'seguridad windows':['control','sistema'],
    'group policy':['gpedit.msc','sistema'],'politicas':['gpedit.msc','sistema'],
    'environment':['SystemPropertiesAdvanced','sistema'],'variables':['SystemPropertiesAdvanced','sistema'],
    'about':['winver','sistema'],'version':['winver','sistema'],'ver':['winver','sistema'],
}

SCAN_PATHS=[
    r'C:\Program Files',r'C:\Program Files (x86)',
    os.path.join(os.environ.get('LOCALAPPDATA',''),'Programs'),
    os.path.join(os.environ.get('APPDATA',''),'Programs'),
    r'C:\Users\Public\Desktop',
    os.path.join(os.environ.get('USERPROFILE',''),'Desktop'),
    os.path.join(os.environ.get('USERPROFILE',''),'AppData\Local\Microsoft\WindowsApps'),
]

def scan_installed():
    apps={}
    for base in SCAN_PATHS:
        if not os.path.exists(base): continue
        try:
            for item in os.listdir(base):
                fp=os.path.join(base,item)
                if os.path.isdir(fp):
                    exe=find_exe(fp)
                    if exe:
                        name=item.lower()
                        apps[name]={'exe':exe,'path':fp,'type':'app'}
        except: pass
    for root,dirs,files in os.walk(os.path.join(os.environ.get('USERPROFILE',''),'Desktop'),onerror=lambda e:None):
        for f in files:
            if f.endswith(('.lnk','.exe','.url')):
                name=f.rsplit('.',1)[0].lower()
                fp=os.path.join(root,f)
                if f.endswith('.exe'): apps[name]={'exe':fp,'path':root,'type':'app'}
    try:
        key=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall')
        for i in range(winreg.QueryInfoKey(key)[0]):
            try:
                sub=winreg.OpenKey(key,winreg.EnumKey(key,i))
                name=winreg.QueryValueEx(sub,'DisplayName')[0]
                loc=winreg.QueryValueEx(sub,'InstallLocation')[0]
                if name and loc and os.path.isdir(loc):
                    exe=find_exe(loc)
                    if exe: apps[name.lower()]={'exe':exe,'path':loc,'type':'app'}
            except: pass
    except: pass
    return apps

def find_exe(dirpath):
    for f in os.listdir(dirpath):
        if f.lower().endswith('.exe') and f.lower() not in ['uninstall.exe','uninst.exe','setup.exe','installer.exe','updater.exe']:
            return os.path.join(dirpath,f)
    return None

def fuzzy_match(query, targets, threshold=0.4):
    q=query.lower().strip()
    scores=[]
    for t in targets:
        tl=t.lower()
        if q==tl: scores.append((t,1.0)); continue
        if q in tl: scores.append((t,0.9)); continue
        if tl in q: scores.append((t,0.8)); continue
        qw=set(q.split()); tw=set(tl.split())
        common=qw&tw; union=qw|tw
        jaccard=len(common)/len(union) if union else 0
        if jaccard>=threshold: scores.append((t,jaccard))
    scores.sort(key=lambda x:-x[1])
    return scores

def open_app(name, installed=None):
    if not installed: installed=scan_installed()
    n=name.lower().strip()
    if n in ALIASES:
        cmd,type_=ALIASES[n]
        print(f"  {V}Alias encontrado: {n} → {cmd}{R}")
        subprocess.Popen(cmd,shell=True)
        return True
    matches=fuzzy_match(n,list(ALIASES.keys()))
    if matches and matches[0][1]>=0.6:
        cmd,type_=ALIASES[matches[0][0]]
        print(f"  {V}Coincidencia: {n} ≈ {matches[0][0]} → {cmd}{R}")
        subprocess.Popen(cmd,shell=True)
        return True
    if n in installed:
        exe=installed[n]['exe']
        print(f"  {V}Abriendo: {n} → {exe}{R}")
        subprocess.Popen(exe)
        return True
    matches=fuzzy_match(n,list(installed.keys()))
    if matches and matches[0][1]>=0.4:
        exe=installed[matches[0][0]]['exe']
        print(f"  {V}Coincidencia: {n} ≈ {matches[0][0]} → {exe}{R}")
        subprocess.Popen(exe)
        return True
    print(f"  {RO}No se encontro: {name}{R}")
    print(f"  {A}Intenta con: {', '.join(list(ALIASES.keys())[:15])}...{R}")
    return False

def search_app(name, installed=None):
    if not installed: installed=scan_installed()
    n=name.lower().strip()
    results=[]
    for alias in ALIASES:
        if n in alias: results.append((alias, ALIASES[alias][0], 'alias'))
    for app_name, info in installed.items():
        if n in app_name: results.append((app_name, info['exe'], 'instalada'))
    if n in [r[0] for r in results]: pass
    else:
        for alias in ALIASES:
            s=fuzzy_match(n,[alias])
            if s and s[0][1]>=0.5 and alias not in [r[0] for r in results]: results.append((alias, ALIASES[alias][0], 'similar'))
        for app_name in installed:
            s=fuzzy_match(n,[app_name])
            if s and s[0][1]>=0.4 and app_name not in [r[0] for r in results]: results.append((app_name, installed[app_name]['exe'], 'similar'))
    return results

def list_running():
    r=subprocess.run('tasklist /FO CSV /NH',capture_output=True,text=True,shell=True)
    procs=[]
    for line in r.stdout.split('\n'):
        if '"' in line:
            parts=line.split('"')
            if len(parts)>=3: procs.append(parts[1])
    return sorted(set(procs))

def close_app(name):
    procs=list_running()
    n=name.lower()
    matches=[p for p in procs if n in p.lower()]
    if not matches: print(f"  {A}No se encontro en ejecucion: {name}{R}"); return False
    for p in matches:
        subprocess.run(f'taskkill /IM "{p}" /F',capture_output=True,shell=True)
        print(f"  {V}Cerrado: {p}{R}")
    return True

def main():
    p=argparse.ArgumentParser(description='Control inteligente de aplicaciones')
    p.add_argument('accion',nargs='?',default='listar',choices=['abrir','buscar','listar','cerrar','instaladas','corriendo'])
    p.add_argument('nombre',nargs='?',default='')
    p.add_argument('--json',action='store_true',help='Salida JSON')
    args=p.parse_args()
    if args.json:
        installed=scan_installed()
        all_apps={}
        for alias,(cmd,type_) in ALIASES.items(): all_apps[alias]={'cmd':cmd,'type':type_,'source':'alias'}
        for name,info in installed.items(): all_apps[name]={'cmd':info['exe'],'type':info['type'],'source':'escaneado'}
        print(json.dumps(all_apps,indent=2,ensure_ascii=False))
        return
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  CONTROL DE APLICACIONES{R}")
    print(f"{B}{M}{'='*55}{R}\n")
    if args.accion=='abrir' and args.nombre:
        open_app(args.nombre)
    elif args.accion=='buscar' and args.nombre:
        results=search_app(args.nombre)
        if not results: print(f"  {A}Sin resultados para: {args.nombre}{R}")
        else:
            print(f"  {B}Resultados para '{args.nombre}':{R}\n")
            for name,cmd,src in results[:20]:
                c=V if src=='alias' else C
                print(f"  {c}[{src}]{R} {B}{name:<30}{R} {A}{cmd[:40]}{R}")
    elif args.accion=='cerrar' and args.nombre:
        close_app(args.nombre)
    elif args.accion=='corriendo':
        procs=list_running()
        print(f"  {B}Procesos activos: {len(procs)}{R}\n")
        for pr in procs[:40]: print(f"  {V}{pr}{R}")
    elif args.accion=='instaladas':
        installed=scan_installed()
        print(f"  {B}Aplicaciones detectadas: {len(installed)}{R}\n")
        for name,info in sorted(installed.items()):
            print(f"  {C}{name:<35}{R} {A}{info['exe'][:50]}{R}")
    else:
        aliases=list(ALIASES.keys())
        print(f"  {B}Alias disponibles: {len(aliases)}{R}\n")
        cols=4; w=22
        for i in range(0,len(aliases),cols):
            row=aliases[i:i+cols]
            print('  '+'  '.join(f'{V}{a:<{w}}{R}' for a in row))
        print(f"\n  {A}Usa: python control_apps.py abrir \"nombre\"{R}")
        print(f"  {A}Usa: python control_apps.py buscar \"termino\"{R}")
        print(f"  {A}Usa: python control_apps.py cerrar \"nombre\"{R}")
        print(f"  {A}Usa: python control_apps.py instaladas{R}")
        print(f"  {A}Usa: python control_apps.py --json (para Ania){R}")
    print()

if __name__=='__main__': main()