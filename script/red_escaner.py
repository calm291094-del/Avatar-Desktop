# Escaner de red local: descubre dispositivos, puertos abiertos y servicios
# Usa: python red_escaner.py [--rango 192.168.1.0/24] [--puertos 22,80,443,3389] [--rapido]

import socket, subprocess, sys, time, argparse, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def get_local_ip():
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip=s.getsockname()[0]; s.close()
        return ip
    except: return "127.0.0.1"

def get_mac(ip):
    if sys.platform!='win32':
        try:
            r=subprocess.run(['arp','-n',ip],capture_output=True,text=True,timeout=5)
            for line in r.stdout.split('\n'):
                if ip in line:
                    parts=line.split()
                    for p in parts:
                        if ':' in p and len(p)==17: return p
        except: pass
    else:
        try:
            r=subprocess.run(['arp','-a',ip],capture_output=True,text=True,timeout=5)
            for line in r.stdout.split('\n'):
                if ip in line:
                    parts=line.split()
                    for p in parts:
                        if '-' in p and len(p)==17: return p.replace('-',':')
        except: pass
    return "??"

def ping_host(ip, timeout=0.5):
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        result=s.connect_ex((ip, 80))
        s.close()
        return result==0 or result==111
    except: return False

def scan_port(ip, port, timeout=1):
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        result=s.connect_ex((ip, port))
        s.close()
        if result==0:
            try:
                svc=socket.getservbyport(port)
            except: svc="unknown"
            return port, svc
    except: pass
    return None

def parse_range(rango):
    if '/' in rango:
        ip_part, cidr=rango.split('/')
        base=ip_part.rsplit('.',1)[0]
        cidr=int(cidr)
        if cidr==24: return [f"{base}.{i}" for i in range(1,255)]
        if cidr==16: return [f"{base.rsplit('.',1)[0]}.{j}.{i}" for j in range(256) for i in range(1,255)]
    parts=rango.split('-')
    if len(parts)==2:
        start=parts[0].rsplit('.',1)[0]; s=int(parts[0].rsplit('.',1)[1])
        e=int(parts[1])
        return [f"{start}.{i}" for i in range(s, e+1)]
    return [rango]

def main():
    p=argparse.ArgumentParser(description='Escaner de red local')
    p.add_argument('--rango',default='',help='Rango IP (ej: 192.168.1.0/24 o 192.168.1.1-50)')
    p.add_argument('--puertos',default='22,80,443,3389,8080,21,25,110,3306,5432,6379,27017',help='Puertos a escanear')
    p.add_argument('--rapido',action='store_true',help='Solo ping, sin escanear puertos')
    p.add_argument('--timeout',type=float,default=0.8,help='Timeout por puerto')
    args=p.parse_args()
    local=get_local_ip()
    base=local.rsplit('.',1)[0]+'.0/24'
    rango=args.rango or base
    puertos=[int(x) for x in args.puertos.split(',') if x.strip().isdigit()]
    hosts=parse_range(rango)
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  ESCANER DE RED — {local}{R}")
    print(f"{B}{M}{'='*55}{R}")
    print(f"  Rango: {C}{rango}{R} ({len(hosts)} hosts)")
    print(f"  Puertos: {C}{args.puertos}{R}")
    print(f"  Escaneando...{R}\n")
    alive=[]
    with ThreadPoolExecutor(max_workers=100) as ex:
        futures={ex.submit(ping_host, ip): ip for ip in hosts}
        for f in as_completed(futures):
            if f.result():
                alive.append(futures[f])
    alive.sort(key=lambda x: int(x.rsplit('.',1)[1]))
    print(f"  {B}{V}Hosts activos: {len(alive)}/{len(hosts)}{R}\n")
    for ip in alive:
        mac=get_mac(ip)
        try:
            hn=socket.gethostbyaddr(ip)[0]
        except: hn=""
        print(f"  {V}\u25CF{R} {B}{ip:<16}{R} {A}{mac:<18}{R} {C}{hn}{R}")
        if not args.rapido and puertos:
            open_ports=[]
            with ThreadPoolExecutor(max_workers=50) as ex2:
                futures2=[ex2.submit(scan_port, ip, port, args.timeout) for port in puertos]
                for f2 in as_completed(futures2):
                    r=f2.result()
                    if r: open_ports.append(r)
            open_ports.sort(key=lambda x: x[0])
            for port, svc in open_ports:
                print(f"      {V}\u2192 {port:>5}/tcp{R}  {A}{svc}{R}")
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"  {V}Escaneo completado: {len(alive)} dispositivos encontrados{R}")
    print(f"{B}{M}{'='*55}{R}\n")

if __name__=='__main__': main()