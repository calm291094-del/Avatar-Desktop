# Limpieza profesional del sistema: temporales, cache, logs, papelera, cache de navegadores
# Usa: python limpieza.py [--simular] [--profundo]

import os, sys, shutil, time, argparse
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def fmt_size(b):
    if b<1024: return f"{b} B"
    if b<1048576: return f"{b/1024:.1f} KB"
    if b<1073741824: return f"{b/1048576:.1f} MB"
    return f"{b/1073741824:.2f} GB"

def scan_dir(path, patterns=None, exclude=None):
    total=0; files=0
    if not os.path.exists(path): return total, files
    try:
        for root, dirs, fnames in os.walk(path, onerror=lambda e: None):
            if exclude:
                dirs[:]=[d for d in dirs if d.lower() not in exclude]
            for f in fnames:
                if patterns:
                    ext=os.path.splitext(f)[1].lower()
                    if ext not in patterns: continue
                fp=os.path.join(root, f)
                try:
                    s=os.path.getsize(fp)
                    total+=s; files+=1
                except: pass
    except: pass
    return total, files

def clean_dir(path, patterns=None, exclude=None, simulate=True):
    total=0; files=0
    if not os.path.exists(path): return total, files
    try:
        for root, dirs, fnames in os.walk(path, onerror=lambda e: None):
            if exclude:
                dirs[:]=[d for d in dirs if d.lower() not in exclude]
            for f in fnames:
                if patterns:
                    ext=os.path.splitext(f)[1].lower()
                    if ext not in patterns: continue
                fp=os.path.join(root, f)
                try:
                    s=os.path.getsize(fp)
                    if simulate:
                        total+=s; files+=1
                    else:
                        os.remove(fp)
                        total+=s; files+=1
                except: pass
            if not simulate:
                try:
                    for d in dirs:
                        dp=os.path.join(root, d)
                        if not os.listdir(dp):
                            os.rmdir(dp)
                except: pass
    except: pass
    return total, files

TEMP_EXTS={'.tmp','.log','.old','.bak','.temp','.cache','.chk','.gid','.dmp','.err'}
CACHE_DIRS=[]

def get_targets():
    targets=[]
    if sys.platform=='win32':
        user=os.environ.get('USERPROFILE','')
        temp=os.environ.get('TEMP','')
        tmp=os.environ.get('TMP','')
        targets.append(('Temp del sistema', temp, TEMP_EXTS, None))
        if tmp!=temp: targets.append(('TMP', tmp, TEMP_EXTS, None))
        targets.append(('Temp de usuario', os.path.join(user,'AppData','Local','Temp'), TEMP_EXTS, None))
        targets.append(('Prefetch', r'C:\Windows\Prefetch', None, None))
        targets.append(('Cache Windows', r'C:\Windows\Temp', TEMP_EXTS, None))
        for browser, bpath in [
            ('Chrome Cache', os.path.join(user,'AppData','Local','Google','Chrome','User Data','Default','Cache')),
            ('Firefox Cache', os.path.join(user,'AppData','Local','Mozilla','Firefox','Profiles')),
            ('Edge Cache', os.path.join(user,'AppData','Local','Microsoft','Edge','User Data','Default','Cache')),
        ]:
            if os.path.exists(bpath):
                targets.append((browser, bpath, None, None))
        targets.append(('Papelera', os.path.join(user,'$RECYCLE.BIN'), None, None))
        targets.append(('Windows Update Cache', r'C:\Windows\SoftwareDistribution\Download', None, None))
        targets.append(('Iconos cache', os.path.join(user,'AppData','Local','IconCache.db'), None, None))
    else:
        targets.append(('/tmp', '/tmp', TEMP_EXTS, None))
        targets.append(('/var/tmp', '/var/tmp', TEMP_EXTS, None))
        targets.append(('Cache thumbnails', os.path.expanduser('~/.cache/thumbnails'), None, None))
        targets.append(('Cache de usuario', os.path.expanduser('~/.cache'), None, None))
        for d in ['~/.local/share/Trash/files','~/.local/share/Trash']:
            dp=os.path.expanduser(d)
            if os.path.exists(dp): targets.append(('Papelera', dp, None, None))
        targets.append(('Journal logs', '/var/log/journal', None, None))
    return targets

def main():
    p=argparse.ArgumentParser(description='Limpieza profesional del sistema')
    p.add_argument('--simular',action='store_true',help='Solo calcular sin borrar')
    p.add_argument('--profundo',action='store_true',help='Incluir carpetas adicionales')
    args=p.parse_args()
    simulate=args.simular
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  LIMPIEZA PROFESIONAL — {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}{R}")
    print(f"{B}{M}{'='*55}{R}")
    if simulate:
        print(f"  {A}MODO SIMULACION — no se borrara nada{R}\n")
    else:
        print(f"  {RO}MODO REAL — los archivos seran eliminados{R}\n")
    targets=get_targets()
    grand_total=0; grand_files=0
    for name, path, patterns, exclude in targets:
        t, f=clean_dir(path, patterns, exclude, simulate)
        if t>0 or f>0:
            print(f"  {C}{name:<25}{R} {V}{fmt_size(t):>10}{R}  ({f} archivos)")
            grand_total+=t; grand_files+=f
    print(f"\n{B}{C}{'='*55}{R}")
    print(f"  {B}Total: {V}{fmt_size(grand_total)}{R} en {grand_files} archivos")
    if not simulate:
        print(f"  {V}Limpieza completada{R}")
    else:
        print(f"  {A}Ejecuta sin --simular para limpiar realmente{R}")
    print(f"{B}{C}{'='*55}{R}\n")

if __name__=='__main__': main()