# Gestor de clipboard con historial, busqueda y limpieza
# Usa: python clipboard.py [--historial] [--limpiar] [--buscar texto] [--vigilar]

import subprocess, os, sys, argparse, time, json
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

HIST_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'clipboard_hist.json')
MAX_HIST=100

def get_clipboard():
    if sys.platform=='win32':
        try:
            import win32clipboard
            win32clipboard.OpenClipboard()
            try:
                data=win32clipboard.GetClipboardData()
                return str(data) if data else ""
            finally:
                win32clipboard.CloseClipboard()
        except:
            r=subprocess.run('powershell -command "Get-Clipboard"',capture_output=True,text=True,shell=True,timeout=5)
            return r.stdout.strip()
    else:
        r=subprocess.run('xclip -selection clipboard -o 2>/dev/null || xsel --clipboard -o 2>/dev/null',capture_output=True,text=True,shell=True,timeout=5)
        return r.stdout.strip()

def set_clipboard(text):
    if sys.platform=='win32':
        try:
            import win32clipboard
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text)
            win32clipboard.CloseClipboard()
            return True
        except:
            pass
        subprocess.run(f'powershell -command "Set-Clipboard -Value \\"{text}\\""',shell=True,capture_output=True)
        return True
    else:
        p=subprocess.Popen(['xclip','-selection','clipboard'],stdin=subprocess.PIPE)
        p.communicate(text.encode())
        return p.returncode==0

def load_hist():
    if os.path.exists(HIST_FILE):
        try:
            with open(HIST_FILE,'r',encoding='utf-8') as f: return json.load(f)
        except: pass
    return []

def save_hist(h):
    os.makedirs(os.path.dirname(HIST_FILE),exist_ok=True)
    with open(HIST_FILE,'w',encoding='utf-8') as f: json.dump(h[-MAX_HIST:],f,indent=2,ensure_ascii=False)

def add_to_hist(text):
    if not text: return
    h=load_hist()
    if h and h[-1].get('text')==text: return
    h.append({'text':text,'time':datetime.now().isoformat(),'len':len(text)})
    save_hist(h)

def show_hist(search=None):
    h=load_hist()
    if search:
        s=search.lower()
        h=[e for e in h if s in e['text'].lower()]
    if not h:
        print(f"  {A}Historial vacio{R}"); return
    print(f"\n  {B}{'#':>3}  {'Hora':<8}  {'Len':>5}  {'Contenido':<50}{R}")
    print(f"  {'-'*70}")
    for i,e in enumerate(h[-30:]):
        t=datetime.fromisoformat(e['time']).strftime('%H:%M:%S')
        preview=e['text'][:50].replace('\n',' ')
        print(f"  {C}{i:>3}{R}  {A}{t:<8}{R}  {e['len']:>5}  {preview}")
    print(f"\n  Total: {len(h)} entradas")

def watch_clipboard():
    print(f"  {A}Vigilando clipboard... Ctrl+C para detener{R}\n")
    last=""
    try:
        while True:
            curr=get_clipboard()
            if curr and curr!=last:
                add_to_hist(curr)
                print(f"  {V}[{datetime.now().strftime('%H:%M:%S')}] Nuevo: {curr[:80]}{R}")
                last=curr
            time.sleep(0.5)
    except KeyboardInterrupt:
        print(f"\n  {V}Vigilancia detenida{R}\n")

def main():
    p=argparse.ArgumentParser(description='Gestor de clipboard')
    p.add_argument('--historial',action='store_true')
    p.add_argument('--buscar',help='Buscar en historial')
    p.add_argument('--limpiar',action='store_true',help='Limpiar historial')
    p.add_argument('--vigilar',action='store_true',help='Vigilar cambios')
    p.add_argument('--copiar',help='Copiar texto al clipboard')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  GESTOR DE CLIPBOARD{R}")
    print(f"{B}{M}{'='*55}{R}\n")
    if args.copiar: set_clipboard(args.copiar); print(f"  {V}Copiado al clipboard{R}")
    elif args.limpiar: save_hist([]); print(f"  {V}Historial limpiado{R}")
    elif args.vigilar: watch_clipboard()
    else: show_hist(args.buscar)
    print()

if __name__=='__main__': main()