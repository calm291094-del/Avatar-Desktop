# Buscador avanzado de archivos por nombre, extension, tamano, fecha y contenido
# Usa: python archivos.py [--ruta .] [--nombre "*.py"] [--ext py,txt] [--min-size 1MB] [--contiene "texto"] [--reciente 7]

import os, sys, argparse, re
from datetime import datetime, timedelta

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def fmt_size(b):
    if b<1024: return f"{b} B"
    if b<1048576: return f"{b/1024:.1f} KB"
    if b<1073741824: return f"{b/1048576:.1f} MB"
    return f"{b/1073741824:.2f} GB"

def parse_size(s):
    s=s.strip().upper()
    m={'B':1,'KB':1024,'MB':1048576,'GB':1073741824}
    for unit, mult in m.items():
        if s.endswith(unit):
            try: return float(s[:-len(unit)])*mult
            except: return 0
    try: return float(s)
    except: return 0

def search_files(ruta, nombre=None, exts=None, min_size=0, max_size=None, reciente=0, contiene=None, max_results=100):
    results=[]
    pattern=None
    if nombre:
        pattern=re.compile(nombre.replace('.','\\.').replace('*','.*').replace('?','.'), re.IGNORECASE)
    since=datetime.now()-timedelta(days=reciente) if reciente else None
    exts=[e.lower().lstrip('.') for e in exts.split(',')] if exts else []
    for root, dirs, files in os.walk(ruta, onerror=lambda e: None):
        for f in files:
            fp=os.path.join(root, f)
            try:
                st=os.stat(fp)
                if pattern and not pattern.match(f): continue
                if exts and os.path.splitext(f)[1].lower().lstrip('.') not in exts: continue
                if st.st_size<min_size: continue
                if max_size and st.st_size>max_size: continue
                if since and datetime.fromtimestamp(st.st_mtime)<since: continue
                if contiene:
                    try:
                        with open(fp,'r',encoding='utf-8',errors='ignore') as fh:
                            if contiene.lower() not in fh.read().lower(): continue
                    except: continue
                results.append({'path':fp,'name':f,'size':st.st_size,'modified':datetime.fromtimestamp(st.st_mtime)})
                if len(results)>=max_results: return results
            except: pass
    return results

def main():
    p=argparse.ArgumentParser(description='Buscador avanzado de archivos')
    p.add_argument('--ruta',default='.',help='Directorio raiz')
    p.add_argument('--nombre',help='Patron de nombre (*.py, report_*)')
    p.add_argument('--ext',help='Extensiones (py,txt,md)')
    p.add_argument('--min-size',default='0',help='Tamano minimo (10KB, 1MB)')
    p.add_argument('--max-size',help='Tamano maximo')
    p.add_argument('--reciente',type=int,default=0,help='Modificados en los ultimos N dias')
    p.add_argument('--contiene',help='Buscar texto dentro del archivo')
    p.add_argument('--max',type=int,default=100,help='Maximos resultados')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  BUSCADOR DE ARCHIVOS{R}")
    print(f"{B}{M}{'='*55}{R}")
    print(f"  Ruta: {C}{os.path.abspath(args.ruta)}{R}")
    print(f"  Buscando...{R}\n")
    results=search_files(args.ruta, args.nombre, args.ext, parse_size(args.min_size),
                         parse_size(args.max_size) if args.max_size else None,
                         args.reciente, args.contiene, args.max)
    if not results:
        print(f"  {A}No se encontraron archivos{R}\n"); return
    print(f"  {B}{'Archivo':<45} {'Tamano':>10}  {'Modificado':>16}{R}")
    print(f"  {'-'*75}")
    for r in results:
        name=r['name'][:45]
        print(f"  {V}{name:<45}{R} {fmt_size(r['size']):>10}  {A}{r['modified'].strftime('%d/%m/%Y %H:%M')}{R}")
    print(f"\n  {V}{len(results)} archivos encontrados{R}\n")

if __name__=='__main__': main()