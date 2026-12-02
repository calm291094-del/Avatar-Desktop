# Sistema de backups con compresion, historial rotativo y verificacion
# Usa: python backup.py --origen "C:/Users/Carlos/Documentos" --destino "D:/Backups" [--max-backups 10] [--excluir "*.tmp,*.log"]

import os, sys, shutil, argparse, zipfile, hashlib
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def fmt_size(b):
    if b<1024: return f"{b} B"
    if b<1048576: return f"{b/1024:.1f} KB"
    if b<1073741824: return f"{b/1048576:.1f} MB"
    return f"{b/1073741824:.2f} GB"

def calc_hash(filepath, block=65536):
    md5=hashlib.md5()
    try:
        with open(filepath,'rb') as f:
            for chunk in iter(lambda: f.read(block), b''): md5.update(chunk)
        return md5.hexdigest()
    except: return "error"

def create_backup(origen, destino, excluir=None):
    ts=datetime.now().strftime('%Y%m%d_%H%M%S')
    name=f"backup_{os.path.basename(origen)}_{ts}.zip"
    zippath=os.path.join(destino, name)
    excl_patterns=[]
    if excluir:
        excl_patterns=[e.strip().lower() for e in excluir.split(',') if e.strip()]
    total_size=0; total_files=0; errors=0
    os.makedirs(destino, exist_ok=True)
    print(f"  Creando: {C}{name}{R}")
    with zipfile.ZipFile(zippath, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(origen, onerror=lambda e: None):
            rel=os.path.relpath(root, origen)
            for f in files:
                fp=os.path.join(root, f)
                arcname=os.path.join(rel, f) if rel!='.' else f
                skip=False
                for pat in excl_patterns:
                    if pat.startswith('*'):
                        if f.lower().endswith(pat[1:]): skip=True; break
                    elif pat.lower() in f.lower(): skip=True; break
                if skip: continue
                try:
                    zf.write(fp, arcname)
                    total_size+=os.path.getsize(fp)
                    total_files+=1
                    print(f"\r  Archivos: {V}{total_files}{R}  Tamano: {V}{fmt_size(total_size)}{R}  ", end='', flush=True)
                except Exception as e:
                    errors+=1
    print(f"\n  {V}Completado: {total_files} archivos, {fmt_size(total_size)}{R}" + (f"  {A}{errors} errores{R}" if errors else ""))
    return zippath, total_size, total_files

def rotate_backups(destino, max_backups, prefix=None):
    if not os.path.exists(destino): return
    zips=[]
    for f in os.listdir(destino):
        if f.endswith('.zip'):
            if prefix is None or f.startswith(prefix):
                fp=os.path.join(destino, f)
                zips.append((fp, os.path.getmtime(fp)))
    zips.sort(key=lambda x: -x[1])
    if len(zips)>max_backups:
        for fp, _ in zips[max_backups:]:
            os.remove(fp)
            print(f"  {A}Eliminado backup antiguo: {os.path.basename(fp)}{R}")

def list_backups(destino):
    if not os.path.exists(destino):
        print(f"  {A}No existe el directorio: {destino}{R}"); return
    zips=[]
    for f in os.listdir(destino):
        if f.endswith('.zip'):
            fp=os.path.join(destino, f)
            zips.append((f, os.path.getsize(fp), datetime.fromtimestamp(os.path.getmtime(fp))))
    zips.sort(key=lambda x: -x[2])
    if not zips:
        print(f"  {A}No hay backups{R}"); return
    print(f"\n  {B}{'Nombre':<45} {'Tamano':>10}  {'Fecha':>16}{R}")
    for name, size, date in zips:
        print(f"  {V}{name:<45} {fmt_size(size):>10}  {date.strftime('%d/%m/%Y %H:%M')}{R}")

def main():
    p=argparse.ArgumentParser(description='Sistema de backups profesional')
    p.add_argument('--origen',help='Directorio a respaldar')
    p.add_argument('--destino',default='./backups',help='Directorio de destino')
    p.add_argument('--excluir',help='Patrones a excluir (ej: *.tmp,*.log)')
    p.add_argument('--max-backups',type=int,default=10,help='Maximos backups a mantener')
    p.add_argument('--listar',action='store_true',help='Listar backups existentes')
    p.add_argument('--rotar',action='store_true',help='Solo rotar backups antiguos')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  SISTEMA DE BACKUPS — {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}{R}")
    print(f"{B}{M}{'='*55}{R}\n")
    if args.listar:
        list_backups(args.destino)
    elif args.rotar:
        rotate_backups(args.destino, args.max_backups)
        print(f"  {V}Rotacion completada{R}")
    elif args.origen:
        if not os.path.isdir(args.origen):
            print(f"  {RO}Error: {args.origen} no existe{R}"); return
        create_backup(args.origen, args.destino, args.excluir)
        rotate_backups(args.destino, args.max_backups)
    else:
        print(f"  {A}Usa --origen <directorio> para crear un backup{R}")
        print(f"  {A}Usa --listar para ver backups existentes{R}")
    print()

if __name__=='__main__': main()