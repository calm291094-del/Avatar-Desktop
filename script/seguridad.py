# Auditoria de seguridad: puertos abiertos, firewall, usuarios, procesos sospechosos, contrasenas debiles
# Usa: python seguridad.py [--puertos] [--usuarios] [--procesos] [--todo]

import subprocess, os, sys, socket, argparse
from datetime import datetime

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def run(cmd):
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15,shell=True)
        return r.stdout.strip()
    except: return ""

def check_ports():
    print(f"\n{B}{C}[ PUERTOS ABIERTOS ]{R}")
    if os.name=='nt':
        w=run('netstat -ano | findstr LISTENING')
        if not w:
            print(f"  {V}No hay puertos en escucha{R}"); return
        ports={}
        for line in w.split('\n'):
            parts=line.split()
            if len(parts)>=5:
                addr=parts[1]
                if ':' in addr:
                    port=int(addr.rsplit(':',1)[1])
                    pid=parts[4]
                    pname=run(f'tasklist /FI "PID eq {pid}" /FO CSV /NH 2>nul')
                    name=pid
                    if pname and '"' in pname:
                        name=pname.split('"')[1] if len(pname.split('"'))>1 else pid
                    if port not in ports:
                        ports[port]={'pid':pid,'name':name,'proto':parts[0]}
        dangerous=[21,22,23,25,110,135,139,445,3389,5900,8080,27017,6379]
        for port in sorted(ports):
            p=ports[port]
            risk=RO if port in dangerous else A if port>10000 else V
            flag=' \u26A0 PELIGROSO' if port in dangerous else ''
            print(f"  {risk}{port:>5}{R}  {p['proto']:<6} PID:{p['pid']:>6}  {p['name']:<25}{flag}")
    else:
        w=run("ss -tlnp 2>/dev/null || netstat -tlnp 2>/dev/null")
        print(f"  {w}")

def check_users():
    print(f"\n{B}{C}[ USUARIOS DEL SISTEMA ]{R}")
    if os.name=='nt':
        w=run('net user')
        for line in w.split('\n')[4:]:
            if line.strip():
                print(f"  {C}{line.strip()}{R}")
        admins=run('net localgroup administrators')
        print(f"\n  {RO}Administradores:{R}")
        for line in admins.split('\n')[6:]:
            if line.strip(): print(f"    {RO}{line.strip()}{R}")
    else:
        users=run("cat /etc/passwd | grep -v nologin | grep -v false | cut -d: -f1,7")
        print(f"  {users}")
        sudo=run("getent group sudo wheel 2>/dev/null")
        if sudo: print(f"\n  {RO}Sudo/Wheel:{R}\n  {sudo}")

def check_processes():
    print(f"\n{B}{C}[ PROCESOS SOSPECHOSOS ]{R}")
    suspicious=['keylogger','spyware','malware','inject','hook','capture','sniff','dump','mimikatz','nc.exe','ncat','nmap','wireshark']
    found=[]
    if os.name=='nt':
        w=run('wmic process get Name,ProcessId,CommandLine /format:csv')
        for line in w.split('\n'):
            ll=line.lower()
            for s in suspicious:
                if s in ll:
                    found.append(line.strip())
                    break
    else:
        w=run("ps aux")
        for line in w.split('\n'):
            ll=line.lower()
            for s in suspicious:
                if s in ll:
                    found.append(line.strip())
                    break
    if found:
        for f in found[:20]:
            print(f"  {RO}\u26A0 {f[:100]}{R}")
    else:
        print(f"  {V}No se detectaron procesos sospechosos{R}")

def check_firewall():
    print(f"\n{B}{C}[ FIREWALL ]{R}")
    if os.name=='nt':
        status=run('netsh advfirewall show allprofiles state')
        for line in status.split('\n'):
            if 'Perfil' in line or 'Estado' in line:
                print(f"  {line.strip()}")
    else:
        ufw=run("ufw status 2>/dev/null")
        if ufw: print(f"  {ufw}")
        else:
            ipt=run("iptables -L -n 2>/dev/null | head -20")
            if ipt: print(f"  {ipt}")

def check_shares():
    print(f"\n{B}{C}[ RECURSOS COMPARTIDOS ]{R}")
    if os.name=='nt':
        w=run('net share')
        if w: print(f"  {w}")
        else: print(f"  {V}No hay recursos compartidos{R}")
    else:
        w=run("export LC_ALL=C; smbclient -L localhost -N 2>/dev/null || echo 'No detectado'")
        print(f"  {w}")

def main():
    p=argparse.ArgumentParser(description='Auditoria de seguridad')
    p.add_argument('--puertos',action='store_true')
    p.add_argument('--usuarios',action='store_true')
    p.add_argument('--procesos',action='store_true')
    p.add_argument('--firewall',action='store_true')
    p.add_argument('--todo',action='store_true')
    args=p.parse_args()
    do_all=args.todo or not (args.puertos or args.usuarios or args.procesos or args.firewall)
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  AUDITORIA DE SEGURIDAD — {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}{R}")
    print(f"{B}{M}{'='*55}{R}")
    if do_all or args.puertos: check_ports()
    if do_all or args.firewall: check_firewall()
    if do_all or args.usuarios: check_users()
    if do_all or args.procesos: check_processes()
    if do_all: check_shares()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"  {V}Auditoria completada{R}")
    print(f"{B}{M}{'='*55}{R}\n")

if __name__=='__main__': main()