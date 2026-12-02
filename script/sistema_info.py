import os
import platform
import psutil # Si no lo tienes: pip install psutil (vale la pena)
import datetime

def get_size(bytes, suffix="B"):
    factor = 1024
    for unit in ["", "K", "M", "G", "T", "P"]:
        if bytes < factor:
            return f"{bytes:.2f} {unit}{suffix}"
        bytes /= factor

try:
    # Info Básica
    sys_info = f"🖥️ SO: {platform.system()} {platform.release()}\n"
    sys_info += f"🕒 Hora: {datetime.datetime.now().strftime('%H:%M:%S')}\n\n"
    
    # CPU
    cpu_usage = psutil.cpu_percent(interval=1)
    sys_info += f"⚡ CPU: {cpu_usage}% de uso\n"
    
    # RAM
    svmem = psutil.virtual_memory()
    sys_info += f"💾 RAM: {get_size(svmem.used)} / {get_size(svmem.total)} ({svmem.percent}% usado)\n"
    
    # Disco
    disk = psutil.disk_usage('/')
    sys_info += f"💿 Disco: {get_size(disk.used)} / {get_size(disk.total)} libres\n"
    
    # Red
    net = psutil.net_io_counters()
    sys_info += f"🌐 Red: ↑ {get_size(net.bytes_sent)} | ↓ {get_size(net.bytes_recv)}"
    
    print(sys_info)
except ImportError:
    print("⚠️ Error: Instala 'psutil' (pip install psutil) para el diagnóstico completo.")
except Exception as e:
    print(f"⚠️ Error al leer el sistema: {e}")