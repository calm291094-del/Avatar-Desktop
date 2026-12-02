# Sistema de notificaciones de escritorio con historial y programacion
# Usa: python notificaciones.py "Mensaje" [--titulo "Titulo"] [--tipo info/warn/error] [--programar "HH:MM"]

import subprocess, os, sys, argparse, json, time
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

HIST_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'notificaciones_hist.json')

def notify(title, msg, ntype='info'):
    icons={'info':'info','warn':'warning','error':'error','ok':'info'}
    if sys.platform=='win32':
        ps_cmd=f'[System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms");$n=new-object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::{icons.get(ntype,"info")}();$n.Visible=$true;$n.ShowBalloonTip(5000,"{title}","{msg}","{ntype.upper()}");Start-Sleep 6;$n.Dispose()'
        subprocess.run(f'powershell -command "{ps_cmd}"', capture_output=True, shell=True, timeout=15)
    elif sys.platform=='darwin':
        subprocess.run(f'osascript -e \'display notification "{msg}" with title "{title}"\'', shell=True, capture_output=True)
    else:
        icon_map={'info':'dialog-information','warn':'dialog-warning','error':'dialog-error','ok':'dialog-information'}
        icon=icon_map.get(ntype,'dialog-information')
        subprocess.run(f'notify-send "{title}" "{msg}" -i {icon}', shell=True, capture_output=True, timeout=10)
    h=load_hist()
    h.append({'title':title,'msg':msg,'type':ntype,'time':datetime.now().isoformat()})
    if len(h)>50: h=h[-50:]
    save_hist(h)

def load_hist():
    if os.path.exists(HIST_FILE):
        try:
            with open(HIST_FILE,'r',encoding='utf-8') as f: return json.load(f)
        except: pass
    return []

def save_hist(h):
    os.makedirs(os.path.dirname(HIST_FILE),exist_ok=True)
    with open(HIST_FILE,'w',encoding='utf-8') as f: json.dump(h,f,indent=2,ensure_ascii=False)

def main():
    p=argparse.ArgumentParser(description='Notificaciones de escritorio')
    p.add_argument('mensaje',nargs='?',help='Mensaje a mostrar')
    p.add_argument('--titulo',default='Ania',help='Titulo de la notificacion')
    p.add_argument('--tipo',default='info',choices=['info','warn','error','ok'])
    p.add_argument('--historial',action='store_true')
    p.add_argument('--programar',help='Programar a HH:MM')
    args=p.parse_args()
    if args.historial:
        h=load_hist()
        if not h: print(f"  {A}Sin historial{R}")
        else:
            for n in h[-20:]:
                t=datetime.fromisoformat(n['time']).strftime('%d/%m %H:%M')
                c=V if n['type'] in ('info','ok') else A if n['type']=='warn' else RO
                print(f"  {A}{t}{R} {c}[{n['type']}]{R} {n['title']}: {n['msg']}")
        print(); return
    if not args.mensaje:
        p.print_help(); return
    if args.programar:
        print(f"  {A}Notificacion programada para {args.programar}{R}")
        while datetime.now().strftime('%H:%M')!=args.programar:
            time.sleep(30)
        notify(args.titulo, args.mensaje, args.tipo)
    else:
        notify(args.titulo, args.mensaje, args.tipo)
        print(f"  {V}Notificacion enviada{R}\n")

if __name__=='__main__': main()