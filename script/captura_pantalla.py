# Captura de pantalla con timestamp automatico, recorte y formato configurable
# Usa: python captura_pantalla.py [--pantalla completa] [--ventana] [--monitor 0]

import subprocess, os, sys, argparse
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

SAVE_DIR=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'capturas')

def capture_windows(monitor=0, region=None):
    os.makedirs(SAVE_DIR, exist_ok=True)
    ts=datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]
    filepath=os.path.join(SAVE_DIR, f'captura_{ts}.png')
    try:
        from PIL import ImageGrab
        if region and len(region)==4:
            img=ImageGrab.grab(bbox=region)
        else:
            img=ImageGrab.grab()
        img.save(filepath)
        size=os.path.getsize(filepath)
        print(f"  {V}Captura guardada: {filepath} ({size//1024}KB){R}")
        return filepath
    except ImportError:
        subprocess.run(f'nircmd.exe savescreenshot "{filepath}"', shell=True, capture_output=True)
        if os.path.exists(filepath):
            print(f"  {V}Captura guardada: {filepath}{R}")
            return filepath
        else:
            subprocess.run(f'snippingtool /clip', shell=True, capture_output=True)
            print(f"  {A}Herramienta de recorte abierta{R}")
            return None
    except Exception as e:
        print(f"  {RO}Error: {e}{R}")
        return None

def capture_linux():
    os.makedirs(SAVE_DIR, exist_ok=True)
    ts=datetime.now().strftime('%Y%m%d_%H%M%S')
    filepath=os.path.join(SAVE_DIR, f'captura_{ts}.png')
    r=subprocess.run(f'import -window root "{filepath}"', shell=True, capture_output=True, timeout=10)
    if os.path.exists(filepath):
        print(f"  {V}Captura guardada: {filepath}{R}")
        return filepath
    r=subprocess.run(f'scrot "{filepath}"', shell=True, capture_output=True, timeout=10)
    if os.path.exists(filepath):
        print(f"  {V}Captura guardada: {filepath}{R}")
        return filepath
    print(f"  {RO}Instala scrot: sudo apt install scrot{R}")
    return None

def main():
    p=argparse.ArgumentParser(description='Captura de pantalla')
    p.add_argument('--ventana',action='store_true',help='Capturar ventana activa')
    p.add_argument('--monitor',type=int,default=0,help='Numero de monitor')
    p.add_argument('--region',nargs=4,type=int,metavar=('X','Y','W','H'),help='Region especifica')
    args=p.parse_args()
    print(f"\n{B}{M}Captura de pantalla — {datetime.now().strftime('%H:%M:%S')}{R}\n")
    if sys.platform=='win32':
        capture_windows(args.monitor, args.region)
    else:
        capture_linux()
    print()

if __name__=='__main__': main()