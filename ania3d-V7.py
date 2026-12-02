#!/usr/bin/env python3
"""
Ania 3D Pro v7 - Asistente Ejecutiva + Kalm-USB Integrado
- Detección universal de copias (Windows, SuperCopier, TotalCommander, etc.)
- Soporte: USB, MicroSD, Discos duros externos
- Sistema de dueños/identidad de memorias
- Radar mejorado con umbral inteligente
- STT robusto con fallback multi-dispositivo
- Fix avatar negro (offline)
"""
import os, sys, time, json, subprocess, urllib.request, threading, platform, hashlib, string
from datetime import datetime
from pathlib import Path

os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--enable-webgl --ignore-gpu-blocklist "
    "--disable-es3-apis --disable-es3-gl-context "
    "--use-angle=d3d11 --disable-gpu-sandbox"
)

# ========== RUTAS ==========
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
AVATAR_DIR = os.path.join(BASE_DIR, "avatar")
SERVER_SCRIPT = os.path.join(BASE_DIR, "ania_server.py")
DESKTOP_HTML = os.path.join(STATIC_DIR, "desktop_avatar.html")
PIPER_DIR = os.path.join(BASE_DIR, "piper_tts")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
VOSK_MODEL_DIR = os.path.join(BASE_DIR, "models", "es", "vosk-model-small-es-0.42")
NOTES_FILE = os.path.join(BASE_DIR, "ania_notes.json")
USB_DATA_FILE = os.path.join(BASE_DIR, "usb_negocio.json")
USB_HISTORY_FILE = os.path.join(BASE_DIR, "usb_historial.json")
USB_CLIENTS_FILE = os.path.join(BASE_DIR, "usb_clientes.json")

PIPER_EXE = os.path.join(PIPER_DIR, "piper.exe")
PIPER_MODEL = None
if os.path.isdir(PIPER_DIR):
    for f in os.listdir(PIPER_DIR):
        if f.endswith(".onnx") and not f.endswith(".json"):
            PIPER_MODEL = os.path.join(PIPER_DIR, f)
            break

# ========== IMPORTS OPCIONALES ==========
try:
    import pc_control
    HAS_PC_CONTROL = True
except Exception as e:
    HAS_PC_CONTROL = False
    print(f"[WARN] pc_control no disponible: {e}")

try:
    import psutil
    HAS_PSUTIL = True
except Exception:
    HAS_PSUTIL = False
    print("[WARN] psutil no instalado (info de sistema limitada)")

server_process = None
own_server = False
alarms = []
last_hour_announced = -1

# Estado global del radar de copias (para pausar durante copia interna)
_internal_copy_active = False

# ========== LÓGICA USB (Kalm-USB-Kopy v7) ==========
def calcular_precio_usb(gb):
    """Calcula precio con tramos inteligentes (Kalm-USB-Kopy)."""
    tramos = {1:5, 2:10, 4:25, 8:50, 16:100, 32:200, 64:400,
              128:800, 256:1600, 512:3200, 1024:6400}
    if gb in tramos:
        return float(tramos[gb])
    # Interpolar si no está en tramo
    keys = sorted(tramos.keys())
    if gb < keys[0]:
        return round(gb * 5.0, 2)
    if gb > keys[-1]:
        return round(gb * (tramos[keys[-1]] / keys[-1]), 2)
    # Interpolación lineal entre tramos
    for i in range(len(keys)-1):
        if keys[i] < gb < keys[i+1]:
            ratio = (gb - keys[i]) / (keys[i+1] - keys[i])
            return round(tramos[keys[i]] + ratio * (tramos[keys[i+1]] - tramos[keys[i]]), 2)
    return round(gb * 6.25, 2)

def _safe_read_json(path, default):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}

def _safe_write_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as e:
        print(f"[WARN] No se pudo escribir {path}: {e}")

def load_usb_data():
    return _safe_read_json(USB_DATA_FILE, {
        "memorias": {},   # serial -> {id, nombre, dueno, serial, primera_vez, ultima_vez, veces, gb_total, ingresos}
    })

def save_usb_data(data):
    _safe_write_json(USB_DATA_FILE, data)

def load_usb_history():
    return _safe_read_json(USB_HISTORY_FILE, [])

def save_usb_history(h):
    _safe_write_json(USB_HISTORY_FILE, h)

def get_volume_serial(unidad):
    """Obtiene el número de serie del volumen (identifica la memoria)."""
    try:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            volume_name_buffer = ctypes.create_unicode_buffer(261)
            file_system_name_buffer = ctypes.create_unicode_buffer(261)
            volume_serial = wintypes.DWORD()
            max_component_length = wintypes.DWORD()
            file_system_flags = wintypes.DWORD()
            root = unidad.rstrip('\\').rstrip('/')
            if not root.endswith('\\'):
                root += '\\'
            ctypes.windll.kernel32.GetVolumeInformationW(
                root,
                volume_name_buffer, ctypes.sizeof(volume_name_buffer),
                ctypes.byref(volume_serial),
                ctypes.byref(max_component_length),
                ctypes.byref(file_system_flags),
                file_system_name_buffer, ctypes.sizeof(file_system_name_buffer)
            )
            return str(volume_serial.value)
    except Exception:
        pass
    # Fallback: hash de la unidad
    return hashlib.md5(unidad.encode()).hexdigest()[:10]

def get_volume_name(unidad):
    """Obtiene el nombre/etiqueta del volumen."""
    try:
        if os.name == 'nt':
            import ctypes
            volume_name_buffer = ctypes.create_unicode_buffer(261)
            root = unidad.rstrip('\\').rstrip('/')
            if not root.endswith('\\'):
                root += '\\'
            ctypes.windll.kernel32.GetVolumeInformationW(
                root,
                volume_name_buffer, ctypes.sizeof(volume_name_buffer),
                None, None, None, None, 0
            )
            name = volume_name_buffer.value.strip()
            if name:
                return name
    except Exception:
        pass
    return ""

def get_all_external_drives():
    """
    Detecta TODAS las unidades externas:
    - USB (removable)
    - MicroSD
    - Discos duros externos (a veces tipo 'fixed' pero no son C:)
    """
    drives = []
    if not HAS_PSUTIL:
        return drives
    
    # Unidades del sistema que NO contamos
    system_roots = set()
    try:
        system_drive = os.environ.get('SystemDrive', 'C:').rstrip('\\').rstrip('/').upper()
        system_roots.add(system_drive + '\\')
        system_roots.add(system_drive + '/')
    except Exception:
        system_roots.add('C:\\')
    
    try:
        for p in psutil.disk_partitions(all=False):
            mp = p.mountpoint.rstrip('\\').rstrip('/').upper() + '\\'
            # Saltar sistema y unidades ópticas
            if mp in system_roots:
                continue
            if 'cdrom' in p.opts or 'cdrom' in str(p.fstype).lower():
                continue
            
            try:
                u = psutil.disk_usage(p.mountpoint)
                opts = p.opts if isinstance(p.opts, (list, tuple)) else str(p.opts).split(',')
                drive_type = "USB"
                if 'removable' in opts:
                    drive_type = "USB/SD"
                elif 'fixed' in opts:
                    drive_type = "HDD Externo"
                else:
                    drive_type = "Externo"
                
                vol_name = get_volume_name(p.mountpoint) or "Sin nombre"
                serial = get_volume_serial(p.mountpoint)
                
                drives.append({
                    "letra": p.mountpoint,
                    "total": round(u.total/(1024**3), 2),
                    "usado": round(u.used/(1024**3), 2),
                    "libre": round(u.free/(1024**3), 2),
                    "tipo": drive_type,
                    "nombre_vol": vol_name,
                    "serial": serial,
                    "fstype": p.fstype
                })
            except Exception:
                pass
    except Exception:
        pass
    return drives

def get_system_info():
    info = {"cpu": 0, "ram": 0, "disk": 0, "os": platform.system(), "user": os.environ.get("USERNAME", "")}
    if HAS_PSUTIL:
        try:
            info["cpu"] = psutil.cpu_percent(interval=0.4)
            info["ram"] = psutil.virtual_memory().percent
            info["disk"] = psutil.disk_usage('/').percent
        except Exception:
            pass
    return json.dumps(info, ensure_ascii=False)

def power_action(action):
    cmds = {
        "lock": "rundll32.exe user32.dll,LockWorkStation",
        "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
        "restart": "shutdown /r /t 5",
        "shutdown": "shutdown /s /t 5",
        "logout": "shutdown /l",
    }
    if action in cmds:
        try:
            subprocess.Popen(cmds[action], shell=True)
            return True
        except Exception:
            return False
    return False

def load_notes():
    try:
        with open(NOTES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []

def get_memory_stats():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/api/brain/stats", timeout=2) as r:
            return r.read().decode('utf-8')
    except Exception:
        return json.dumps({"messages":0,"facts_learned":0,"words_indexed":0,"db_size_mb":0})

def remember_fact(fact):
    try:
        data = json.dumps({"fact": fact, "category": "general"}).encode('utf-8')
        req = urllib.request.Request("http://127.0.0.1:8080/api/brain/remember",
                                     data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3)
        return True
    except Exception:
        return False

# ========== RADAR DE COPIAS EXTERNAS ==========
class CopyRadar:
    """
    Detecta copias hechas por CUALQUIER programa (Windows Explorer, SuperCopier,
    TotalCommander, TeraCopy, etc.) monitoreando el delta de espacio usado
    en cada unidad externa.
    """
    def __init__(self, on_copy_finished, on_new_drive, log_fn=None):
        self.on_copy_finished = on_copy_finished  # callback(drive_info, gb, precio, dueno)
        self.on_new_drive = on_new_drive          # callback(drive_info)
        self.log = log_fn or (lambda m: None)
        self.running = False
        self.thread = None
        self._baselines = {}    # unidad -> gb usados
        self._last_used = {}
        self._deltas = {}       # acumulado durante copia activa
        self._idle_count = {}   # ciclos sin cambio
        self._known_drives = set()  # para detectar nuevos
        self._known_serials = set() # seriales ya registrados
        self.paused = False
        
        # Parámetros (ajustables)
        self.MIN_DELTA_GB = 0.010   # 10 MB mínimo para considerar copia
        self.IDLE_SECONDS = 6       # segundos sin cambio = copia terminó
        self.POLL_INTERVAL = 2      # cada cuánto revisar
    
    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        self.log("[RADAR] Iniciado - monitoreando unidades externas")
    
    def stop(self):
        self.running = False
    
    def pause(self):
        """Pausar durante copia interna (para no duplicar registro)."""
        self.paused = True
        # Resetear deltas de todas las unidades (la copia actual es nuestra)
        for d in list(self._deltas.keys()):
            self._deltas[d] = 0.0
            self._idle_count[d] = 0
    
    def resume(self):
        self.paused = False
    
    def register_known_serial(self, serial):
        """Marcar un serial como ya registrado (no pedir nombre otra vez)."""
        self._known_serials.add(serial)
    
    def _loop(self):
        while self.running:
            try:
                current_drives = get_all_external_drives()
                current_units = {d['letra'] for d in current_drives}
                
                # Detectar NUEVAS unidades conectadas
                for d in current_drives:
                    if d['serial'] not in self._known_serials:
                        # Es nueva: notificar para que el usuario ponga nombre
                        self._known_serials.add(d['serial'])
                        if d['serial'] not in self._known_drives:
                            self._known_drives.add(d['serial'])
                            self.on_new_drive(d)
                
                # Limpiar unidades desconectadas
                for d in list(self._baselines.keys()):
                    if d not in current_units:
                        for dic in (self._baselines, self._last_used, self._deltas, self._idle_count):
                            dic.pop(d, None)
                
                # Procesar cada unidad actual
                for d in current_drives:
                    unidad = d['letra']
                    try:
                        used_gb = d['usado']
                        
                        if unidad not in self._baselines:
                            self._baselines[unidad] = used_gb
                            self._last_used[unidad] = used_gb
                            self._deltas[unidad] = 0.0
                            self._idle_count[unidad] = 0
                            continue
                        
                        delta = used_gb - self._last_used[unidad]
                        
                        if delta > self.MIN_DELTA_GB and not self.paused:
                            # Hubo actividad: acumular delta
                            self._deltas[unidad] += delta
                            self._idle_count[unidad] = 0
                        else:
                            # Sin actividad o pausado
                            self._idle_count[unidad] = self._idle_count.get(unidad, 0) + self.POLL_INTERVAL
                        
                        self._last_used[unidad] = used_gb
                        
                        # ¿Copia terminada?
                        if (self._deltas[unidad] > self.MIN_DELTA_GB and
                            self._idle_count[unidad] >= self.IDLE_SECONDS and
                            not self.paused):
                            total_gb = round(self._deltas[unidad], 2)
                            precio = calcular_precio_usb(total_gb)
                            self.on_copy_finished(d, total_gb, precio)
                            # Resetear
                            self._deltas[unidad] = 0.0
                            self._idle_count[unidad] = 0
                    
                    except Exception as e:
                        self.log(f"[RADAR] Error en {unidad}: {e}")
                
                time.sleep(self.POLL_INTERVAL)
            
            except Exception as e:
                self.log(f"[RADAR] Error loop: {e}")
                time.sleep(3)

# ========== HTML MEJORADO ==========
HTML = r'''<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Ania 3D Pro v7</title>
<style>
* { margin:0; padding:0; box-sizing:border-box; user-select:none; }
html, body { width:100%; height:100%; overflow:hidden; background:transparent; font-family:"Segoe UI", system-ui, sans-serif; color:#e5e7eb; }
#view { position:absolute; inset:0; cursor:grab; }
#view:active { cursor:grabbing; }
canvas { outline:none; display:block; }
#hud { position:absolute; left:50%; bottom:6px; transform:translateX(-50%); padding:4px 10px; border-radius:999px; font-size:10px; font-weight:500; background:rgba(15,23,42,.6); border:1px solid rgba(34,211,238,.4); backdrop-filter:blur(10px); z-index:10; white-space:nowrap; }
#holo { position:absolute; inset:0; display:grid; place-items:center; z-index:2; pointer-events:none; }
#core { width:60px; height:60px; border-radius:50%; background:radial-gradient(circle at 30% 30%, #fff, #22d3ee 35%, #7c3aed 75%); box-shadow:0 0 30px rgba(34,211,238,.8), 0 0 60px rgba(124,58,237,.5); animation:pulse 2.2s ease-in-out infinite; }
#msg { position:absolute; bottom:26px; left:50%; transform:translateX(-50%); font-size:9.5px; font-weight:500; white-space:nowrap; text-shadow:0 1px 4px rgba(0,0,0,.7); }
#progress { position:absolute; bottom:18px; left:50%; transform:translateX(-50%); width:110px; height:2px; background:rgba(34,211,238,.2); border-radius:2px; overflow:hidden; display:none; }
#progressBar { height:100%; width:0%; background:linear-gradient(90deg, #22d3ee, #7c3aed); transition:width .2s; }
#error { position:absolute; top:6px; left:50%; transform:translateX(-50%); background:rgba(239,68,68,.25); border:1px solid rgba(239,68,68,.5); color:#fecaca; padding:4px 8px; border-radius:6px; font-size:9.5px; z-index:20; max-width:92%; text-align:center; backdrop-filter:blur(8px); }
#animIndicator { position:absolute; top:8px; right:8px; padding:4px 8px; border-radius:6px; background:rgba(124,58,237,.2); border:1px solid rgba(124,58,237,.4); font-size:9px; font-weight:600; color:#c4b5fd; z-index:15; opacity:0; transition:opacity .3s; }
#animIndicator.show { opacity:1; }

/* Radar indicator en el HUD */
#radarDot { display:inline-block; width:7px; height:7px; border-radius:50%; background:#10b981; box-shadow:0 0 6px #10b981; margin-right:5px; animation:radarPulse 2s ease-in-out infinite; }
#radarDot.paused { background:#f59e0b; box-shadow:0 0 6px #f59e0b; }
@keyframes radarPulse { 0%,100%{opacity:1} 50%{opacity:0.4} }

/* ===== MENÚ ===== */
#actionSheet { position:fixed; left:0; right:0; bottom:0; max-height:90%; background:rgba(15,23,42,.97); border-top:1px solid rgba(34,211,238,.3); border-radius:20px 20px 0 0; backdrop-filter:blur(24px); box-shadow:0 -20px 60px rgba(0,0,0,.6), 0 0 40px rgba(34,211,238,.15); z-index:1000; transform:translateY(100%); transition:transform .35s cubic-bezier(.4,0,.2,1); overflow-y:auto; scrollbar-width:thin; scrollbar-color:#22d3ee transparent; }
#actionSheet::-webkit-scrollbar { width:4px; }
#actionSheet::-webkit-scrollbar-thumb { background:linear-gradient(#22d3ee,#7c3aed); border-radius:2px; }
#actionSheet.show { transform:translateY(0); }
.as-handle { width:40px; height:4px; border-radius:2px; background:rgba(148,163,184,.4); margin:8px auto 6px; }
.as-header { padding:8px 16px 14px; display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid rgba(34,211,238,.15); }
.as-greeting { font-size:11px; color:#94a3b8; font-weight:500; }
.as-time { font-size:22px; font-weight:700; background:linear-gradient(135deg,#22d3ee,#c4b5fd); -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text; letter-spacing:-.5px; }
.as-date { font-size:10px; color:#94a3b8; text-transform:capitalize; letter-spacing:.5px; }
.as-close { width:26px; height:26px; border-radius:50%; background:rgba(148,163,184,.2); border:none; color:#e5e7eb; font-size:13px; cursor:pointer; display:flex; align-items:center; justify-content:center; transition:all .15s; }
.as-close:hover { background:rgba(239,68,68,.3); color:#fca5a5; }
.as-quote { padding:10px 16px; background:linear-gradient(135deg,rgba(124,58,237,.12),rgba(34,211,238,.08)); border-bottom:1px solid rgba(34,211,238,.1); font-size:10.5px; color:#cbd5e1; font-style:italic; line-height:1.5; }
.as-quote-author { font-size:9px; color:#64748b; margin-top:3px; font-style:normal; }
.as-section { padding:12px 14px; border-bottom:1px solid rgba(148,163,184,.08); }
.as-section-title { font-size:9px; font-weight:700; text-transform:uppercase; letter-spacing:1.5px; color:#64748b; margin-bottom:8px; padding-left:2px; }
.as-grid { display:grid; grid-template-columns:repeat(4, 1fr); gap:8px; }
.as-app { display:flex; flex-direction:column; align-items:center; gap:4px; padding:8px 4px; border-radius:12px; cursor:pointer; transition:all .18s; background:rgba(30,41,59,.4); border:1px solid transparent; }
.as-app:hover { background:rgba(34,211,238,.12); border-color:rgba(34,211,238,.3); transform:translateY(-2px); }
.as-app:active { transform:scale(.95); }
.as-app-icon { width:38px; height:38px; border-radius:11px; display:flex; align-items:center; justify-content:center; font-size:18px; box-shadow:0 4px 10px rgba(0,0,0,.3); position:relative; }
.as-app-icon.cyan { background:linear-gradient(135deg,#22d3ee,#0891b2); }
.as-app-icon.purple { background:linear-gradient(135deg,#a78bfa,#7c3aed); }
.as-app-icon.pink { background:linear-gradient(135deg,#f472b6,#db2777); }
.as-app-icon.orange { background:linear-gradient(135deg,#fb923c,#ea580c); }
.as-app-icon.green { background:linear-gradient(135deg,#4ade80,#16a34a); }
.as-app-icon.red { background:linear-gradient(135deg,#f87171,#dc2626); }
.as-app-icon.blue { background:linear-gradient(135deg,#60a5fa,#2563eb); }
.as-app-icon.yellow { background:linear-gradient(135deg,#fbbf24,#d97706); }
.as-app-icon.slate { background:linear-gradient(135deg,#64748b,#334155); }
.as-app-icon.teal { background:linear-gradient(135deg,#2dd4bf,#0d9488); }
.as-badge { position:absolute; top:-3px; right:-3px; background:#ef4444; color:#fff; font-size:8px; font-weight:700; min-width:14px; height:14px; border-radius:7px; display:flex; align-items:center; justify-content:center; padding:0 3px; box-shadow:0 2px 4px rgba(239,68,68,.5); border:1.5px solid rgba(15,23,42,.9); }
.as-app-label { font-size:9.5px; color:#cbd5e1; font-weight:500; text-align:center; line-height:1.1; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.as-list { display:flex; flex-direction:column; background:rgba(30,41,59,.4); border-radius:12px; overflow:hidden; }
.as-list-item { padding:10px 14px; display:flex; align-items:center; gap:10px; cursor:pointer; transition:all .15s; border-bottom:1px solid rgba(148,163,184,.08); font-size:12px; }
.as-list-item:last-child { border-bottom:none; }
.as-list-item:hover { background:rgba(34,211,238,.08); }
.as-list-item:active { background:rgba(34,211,238,.15); }
.as-list-icon { width:28px; height:28px; border-radius:7px; display:flex; align-items:center; justify-content:center; font-size:14px; flex-shrink:0; }
.as-list-content { flex:1; min-width:0; }
.as-list-title { font-weight:500; color:#e5e7eb; }
.as-list-sub { font-size:10px; color:#64748b; margin-top:1px; }
.as-list-arrow { color:#64748b; font-size:11px; }
.as-modal { position:absolute; inset:0; background:rgba(15,23,42,.98); backdrop-filter:blur(20px); z-index:10; display:none; flex-direction:column; border-radius:20px 20px 0 0; }
.as-modal.show { display:flex; animation:fadeSlideUp .25s ease; }
.as-modal-header { padding:12px 16px; display:flex; align-items:center; gap:10px; border-bottom:1px solid rgba(34,211,238,.15); }
.as-modal-back { width:28px; height:28px; border-radius:50%; background:rgba(34,211,238,.15); border:none; color:#22d3ee; font-size:14px; cursor:pointer; display:flex; align-items:center; justify-content:center; transition:all .15s; }
.as-modal-back:hover { background:rgba(34,211,238,.25); }
.as-modal-title { font-size:13px; font-weight:600; color:#e5e7eb; }
.as-modal-list { flex:1; overflow-y:auto; padding:8px 12px; scrollbar-width:thin; scrollbar-color:#22d3ee transparent; }
.as-modal-list::-webkit-scrollbar { width:4px; }
.as-modal-list::-webkit-scrollbar-thumb { background:linear-gradient(#22d3ee,#7c3aed); border-radius:2px; }
.as-avatar-item { padding:10px 12px; margin-bottom:4px; border-radius:10px; cursor:pointer; display:flex; align-items:center; gap:10px; background:rgba(30,41,59,.4); border:1px solid transparent; transition:all .15s; }
.as-avatar-item:hover { background:rgba(34,211,238,.1); border-color:rgba(34,211,238,.2); }
.as-avatar-item.current { background:rgba(34,211,238,.15); border-color:rgba(34,211,238,.4); }
.as-avatar-icon { width:32px; height:32px; border-radius:50%; background:linear-gradient(135deg,#22d3ee,#7c3aed); display:flex; align-items:center; justify-content:center; font-size:14px; flex-shrink:0; }
.as-avatar-name { flex:1; font-size:12px; font-weight:500; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.as-avatar-current-badge { font-size:9px; padding:2px 6px; border-radius:8px; background:rgba(34,211,238,.25); color:#22d3ee; font-weight:600; }
.as-avatar-empty { padding:30px; text-align:center; color:#64748b; font-size:11px; }

/* ===== PANELES ===== */
.panel { position:absolute; background:rgba(15,23,42,.96); border-radius:14px; z-index:1500; backdrop-filter:blur(18px); box-shadow:0 20px 50px rgba(0,0,0,.6); display:none; flex-direction:column; overflow:hidden; }
.panel.show { display:flex; animation:slideIn .25s cubic-bezier(.4,0,.2,1); }
.panel-h { padding:10px 12px; border-bottom:1px solid rgba(148,163,184,.15); display:flex; align-items:center; justify-content:space-between; }
.panel-t { font-size:11px; font-weight:600; }
.panel-x { width:20px; height:20px; border-radius:5px; background:transparent; border:none; color:#94a3b8; cursor:pointer; font-size:13px; }
.panel-x:hover { color:#f87171; }
.panel-body { flex:1; overflow-y:auto; padding:10px; scrollbar-width:thin; scrollbar-color:#22d3ee transparent; max-height:420px; }
.panel-body::-webkit-scrollbar { width:4px; }
.panel-body::-webkit-scrollbar-thumb { background:linear-gradient(#22d3ee,#7c3aed); border-radius:2px; }

/* PC Panel */
#pcPanel { right:8px; top:40px; width:min(270px, calc(100% - 16px)); max-height:min(420px, calc(100% - 56px)); border:1px solid rgba(96,165,250,.4); }
#pcPanel .panel-h { background:rgba(96,165,250,.12); }
#pcPanel .panel-t { color:#60a5fa; }
.pc-stats { display:grid; grid-template-columns:repeat(3,1fr); gap:6px; margin-bottom:10px; }
.pc-stat { background:rgba(30,41,59,.5); border-radius:8px; padding:8px 4px; text-align:center; }
.pc-stat-val { font-size:16px; font-weight:700; color:#60a5fa; font-variant-numeric:tabular-nums; }
.pc-stat-lbl { font-size:8px; color:#64748b; text-transform:uppercase; letter-spacing:.5px; margin-top:2px; }
.pc-actions { display:grid; grid-template-columns:repeat(3,1fr); gap:6px; margin-bottom:10px; }
.pc-act { padding:8px 4px; border-radius:8px; background:rgba(30,41,59,.5); border:1px solid rgba(148,163,184,.15); color:#cbd5e1; font-size:10px; cursor:pointer; text-align:center; transition:all .15s; }
.pc-act:hover { background:rgba(96,165,250,.15); border-color:rgba(96,165,250,.4); color:#60a5fa; }
.pc-cmd-row { display:flex; gap:5px; }
.pc-cmd-input { flex:1; background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.2); border-radius:7px; padding:7px 9px; color:#e5e7eb; font-size:11px; outline:none; font-family:inherit; }
.pc-cmd-input:focus { border-color:#60a5fa; }
.pc-cmd-btn { padding:7px 12px; border-radius:7px; background:linear-gradient(135deg,#60a5fa,#2563eb); border:none; color:#fff; font-size:11px; font-weight:600; cursor:pointer; }
.pc-hint { font-size:9px; color:#64748b; margin-top:6px; line-height:1.4; }

/* USB Panel - MEJORADO */
#usbPanel { left:8px; top:40px; width:min(300px, calc(100% - 16px)); max-height:min(500px, calc(100% - 56px)); border:1px solid rgba(16,185,129,.4); }
#usbPanel .panel-h { background:rgba(16,185,129,.12); }
#usbPanel .panel-t { color:#10b981; }
.usb-radar-status { font-size:9px; padding:2px 8px; border-radius:10px; background:rgba(16,185,129,.2); color:#10b981; font-weight:600; }
.usb-radar-status.paused { background:rgba(245,158,11,.2); color:#f59e0b; }
.usb-summary { display:grid; grid-template-columns:repeat(3,1fr); gap:5px; margin-bottom:10px; }
.usb-card { background:rgba(30,41,59,.5); border-radius:8px; padding:8px 4px; text-align:center; }
.usb-card-val { font-size:15px; font-weight:700; color:#10b981; font-variant-numeric:tabular-nums; }
.usb-card-lbl { font-size:7.5px; color:#64748b; text-transform:uppercase; letter-spacing:.5px; margin-top:2px; }
.usb-drives-title { font-size:9px; color:#64748b; text-transform:uppercase; letter-spacing:1px; margin:8px 0 5px; font-weight:700; }
.usb-drive { padding:8px; border-radius:8px; background:rgba(30,41,59,.5); margin-bottom:5px; border:1px solid rgba(148,163,184,.1); }
.usb-drive-row1 { display:flex; align-items:center; gap:7px; margin-bottom:3px; }
.usb-drive-letter { font-weight:700; color:#10b981; font-size:13px; width:26px; font-family:'Consolas',monospace; }
.usb-drive-name { flex:1; font-size:11px; color:#e5e7eb; font-weight:500; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.usb-drive-owner { font-size:8.5px; padding:1px 6px; border-radius:6px; background:rgba(124,58,237,.2); color:#c4b5fd; font-weight:600; }
.usb-drive-type { font-size:8px; padding:1px 5px; border-radius:5px; background:rgba(96,165,250,.2); color:#60a5fa; }
.usb-drive-row2 { display:flex; justify-content:space-between; font-size:9px; color:#94a3b8; margin-top:2px; }
.usb-drive-row2 b { color:#cbd5e1; }
.usb-empty { padding:14px; text-align:center; color:#64748b; font-size:10px; }
.usb-history { margin-top:10px; }
.usb-history-title { font-size:9px; color:#64748b; text-transform:uppercase; letter-spacing:1px; margin-bottom:5px; font-weight:700; }
.usb-history-item { padding:6px 8px; border-radius:6px; background:rgba(30,41,59,.4); margin-bottom:3px; font-size:9.5px; display:flex; justify-content:space-between; gap:6px; border-left:2px solid #10b981; }
.usb-history-item .hi-left { flex:1; color:#cbd5e1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.usb-history-item .hi-right { color:#10b981; font-weight:600; white-space:nowrap; }
.usb-history-item.ext { border-left-color:#a855f7; }

/* Pomodoro Panel */
#pomodoroPanel { left:8px; bottom:8px; width:min(240px, calc(100% - 16px)); border:1px solid rgba(239,68,68,.4); }
#pomodoroPanel .panel-h { background:rgba(239,68,68,.12); }
#pomodoroPanel .panel-t { color:#f87171; }
.pomo-display { padding:16px; text-align:center; }
.pomo-time { font-size:36px; font-weight:700; font-variant-numeric:tabular-nums; background:linear-gradient(135deg,#f87171,#fbbf24); -webkit-background-clip:text; -webkit-text-fill-color:transparent; letter-spacing:-1px; }
.pomo-status { font-size:10px; color:#94a3b8; margin-top:4px; text-transform:uppercase; letter-spacing:1px; font-weight:600; }
.pomo-controls { display:flex; gap:6px; padding:0 12px 12px; }
.pomo-btn { flex:1; padding:7px; border-radius:8px; background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.2); color:#e5e7eb; font-size:11px; font-weight:500; cursor:pointer; transition:all .15s; }
.pomo-btn:hover { background:rgba(34,211,238,.15); border-color:rgba(34,211,238,.3); }
.pomo-btn.primary { background:linear-gradient(135deg,#ef4444,#dc2626); border:none; color:#fff; }
.pomo-btn.primary:hover { transform:scale(1.03); }

/* Tasks Panel */
#tasksPanel { right:8px; bottom:8px; width:min(260px, calc(100% - 16px)); height:min(340px, calc(100% - 16px)); border:1px solid rgba(34,211,238,.4); }
#tasksPanel .panel-h { background:rgba(34,211,238,.1); }
#tasksPanel .panel-t { color:#22d3ee; }
.tasks-count { font-size:9px; padding:2px 7px; border-radius:8px; background:rgba(34,211,238,.2); color:#22d3ee; font-weight:600; }
.tasks-form { padding:8px; display:flex; gap:4px; border-bottom:1px solid rgba(148,163,184,.1); }
.tasks-input { flex:1; background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.2); border-radius:7px; padding:6px 9px; color:#e5e7eb; font-size:11px; outline:none; font-family:inherit; }
.tasks-input:focus { border-color:#22d3ee; }
.tasks-add { padding:6px 10px; border-radius:7px; background:linear-gradient(135deg,#22d3ee,#7c3aed); border:none; color:#fff; font-size:12px; font-weight:600; cursor:pointer; transition:all .15s; }
.tasks-add:hover { transform:scale(1.05); }
.task-item { padding:7px 9px; margin-bottom:4px; border-radius:8px; background:rgba(30,41,59,.4); display:flex; align-items:center; gap:7px; transition:all .15s; }
.task-item.done { opacity:.5; }
.task-item.done .task-text { text-decoration:line-through; color:#64748b; }
.task-check { width:16px; height:16px; border-radius:4px; background:transparent; border:1.5px solid rgba(148,163,184,.4); cursor:pointer; flex-shrink:0; display:flex; align-items:center; justify-content:center; font-size:10px; color:transparent; transition:all .15s; }
.task-check.checked { background:linear-gradient(135deg,#22d3ee,#7c3aed); border-color:transparent; color:#fff; }
.task-text { flex:1; font-size:11px; color:#e5e7eb; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.task-del { width:18px; height:18px; border-radius:4px; background:transparent; border:none; color:#64748b; cursor:pointer; font-size:11px; opacity:0; transition:all .15s; }
.task-item:hover .task-del { opacity:1; }
.task-del:hover { background:rgba(239,68,68,.2); color:#f87171; }
.tasks-empty { padding:24px; text-align:center; color:#64748b; font-size:10.5px; }

/* Chat Panel */
#chat { right:8px; bottom:8px; width:min(260px, calc(100% - 16px)); height:min(320px, calc(100% - 16px)); border:1px solid rgba(34,211,238,.45); }
#chat .panel-h { background:rgba(34,211,238,.12); }
#chat .panel-t { color:#22d3ee; }
#chatMsgs { flex:1; overflow-y:auto; padding:8px; display:flex; flex-direction:column; gap:5px; scrollbar-width:thin; scrollbar-color:#22d3ee transparent; max-height:240px; }
#chatMsgs::-webkit-scrollbar { width:4px; }
#chatMsgs::-webkit-scrollbar-thumb { background:linear-gradient(#22d3ee,#7c3aed); border-radius:2px; }
.cm { padding:7px 10px; border-radius:10px; font-size:11px; line-height:1.45; max-width:88%; animation:msgIn .22s ease; }
.cm.u { background:rgba(124,58,237,.28); border:1px solid rgba(124,58,237,.45); align-self:flex-end; }
.cm.a { background:rgba(34,211,238,.18); border:1px solid rgba(34,211,238,.35); align-self:flex-start; }
.cm .ml { font-size:8.5px; font-weight:700; text-transform:uppercase; letter-spacing:.9px; color:#22d3ee; margin-bottom:3px; }
.cm.u .ml { color:#c4b5fd; }
.ch-iw { padding:8px 10px; border-top:1px solid rgba(34,211,238,.25); display:flex; gap:5px; }
#chatIn { flex:1; background:rgba(15,23,42,.65); border:1px solid rgba(148,163,184,.35); border-radius:7px; padding:7px 10px; color:#e5e7eb; font-size:11px; font-family:inherit; outline:none; }
#chatIn:focus { border-color:#22d3ee; }
#chatSend { width:30px; height:30px; border-radius:7px; background:linear-gradient(135deg,#22d3ee,#7c3aed); border:none; color:#fff; font-size:12px; cursor:pointer; display:flex; align-items:center; justify-content:center; }
#chatSend:hover { transform:scale(1.08); }

/* Alarm Panel */
#alarmPanel { left:8px; bottom:8px; width:min(240px, calc(100% - 16px)); border:1px solid rgba(251,191,36,.4); }
#alarmPanel .panel-h { background:rgba(251,191,36,.12); }
#alarmPanel .panel-t { color:#fbbf24; }
.al-form { padding:8px; display:flex; gap:5px; flex-wrap:wrap; border-bottom:1px solid rgba(148,163,184,.1); }
.al-form input { background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.3); border-radius:6px; padding:5px 7px; color:#e5e7eb; font-size:10.5px; font-family:inherit; outline:none; }
.al-form input:focus { border-color:#fbbf24; }
.al-form input[type="time"] { width:85px; }
.al-form input[type="text"] { flex:1; min-width:90px; }
.al-form button { padding:5px 10px; border-radius:6px; background:linear-gradient(135deg,#fbbf24,#d97706); border:none; color:#fff; font-size:10.5px; font-weight:600; cursor:pointer; }
.al-item { padding:6px 8px; border-radius:7px; background:rgba(251,191,36,.08); border:1px solid rgba(251,191,36,.2); display:flex; align-items:center; gap:7px; font-size:10.5px; margin-bottom:3px; }
.al-time { font-weight:700; color:#fbbf24; font-size:11.5px; }
.al-msg { flex:1; color:#cbd5e1; }
.al-del { width:16px; height:16px; border-radius:4px; background:transparent; border:none; color:#94a3b8; cursor:pointer; font-size:10px; }
.al-del:hover { color:#f87171; }

/* Memory Panel */
#memoryPanel { right:8px; top:40px; width:min(250px, calc(100% - 16px)); border:1px solid rgba(168,85,247,.4); }
#memoryPanel .panel-h { background:rgba(168,85,247,.12); }
#memoryPanel .panel-t { color:#a855f7; }
.mem-stats { display:grid; grid-template-columns:repeat(2,1fr); gap:6px; margin-bottom:10px; }
.mem-stat { background:rgba(30,41,59,.5); border-radius:8px; padding:8px; text-align:center; }
.mem-stat-val { font-size:16px; font-weight:700; color:#a855f7; }
.mem-stat-lbl { font-size:8px; color:#64748b; text-transform:uppercase; margin-top:2px; }
.mem-row { display:flex; gap:5px; }
.mem-input { flex:1; background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.2); border-radius:7px; padding:7px 9px; color:#e5e7eb; font-size:11px; outline:none; font-family:inherit; }
.mem-input:focus { border-color:#a855f7; }
.mem-btn { padding:7px 12px; border-radius:7px; background:linear-gradient(135deg,#a855f7,#7c3aed); border:none; color:#fff; font-size:11px; font-weight:600; cursor:pointer; }
.mem-clear { width:100%; margin-top:8px; padding:7px; border-radius:7px; background:rgba(239,68,68,.15); border:1px solid rgba(239,68,68,.3); color:#f87171; font-size:10px; cursor:pointer; }
.mem-clear:hover { background:rgba(239,68,68,.25); }

/* Notes Panel */
#notesPanel { left:8px; top:40px; width:min(250px, calc(100% - 16px)); max-height:min(380px, calc(100% - 56px)); border:1px solid rgba(251,146,60,.4); }
#notesPanel .panel-h { background:rgba(251,146,60,.12); }
#notesPanel .panel-t { color:#fb923c; }
.note-item { padding:8px; border-radius:8px; background:rgba(30,41,59,.4); margin-bottom:5px; font-size:10.5px; color:#cbd5e1; }
.note-date { font-size:8px; color:#64748b; margin-top:3px; }
.notes-empty { padding:16px; text-align:center; color:#64748b; font-size:10px; }

/* ===== MODAL NUEVA MEMORIA ===== */
#newUsbModal { position:fixed; inset:0; background:rgba(0,0,0,.7); z-index:3000; display:none; align-items:center; justify-content:center; backdrop-filter:blur(8px); }
#newUsbModal.show { display:flex; animation:fadeIn .3s ease; }
.num-card { background:rgba(15,23,42,.98); border:1px solid rgba(16,185,129,.5); border-radius:18px; padding:22px; width:min(340px, 90%); box-shadow:0 30px 80px rgba(0,0,0,.8), 0 0 40px rgba(16,185,129,.25); }
.num-icon { width:60px; height:60px; border-radius:50%; background:linear-gradient(135deg,#10b981,#0d9488); margin:0 auto 14px; display:flex; align-items:center; justify-content:center; font-size:28px; box-shadow:0 8px 24px rgba(16,185,129,.4); }
.num-title { text-align:center; font-size:15px; font-weight:700; color:#e5e7eb; margin-bottom:4px; }
.num-sub { text-align:center; font-size:10px; color:#64748b; margin-bottom:16px; }
.num-info { background:rgba(30,41,59,.6); border-radius:10px; padding:10px; margin-bottom:14px; font-size:10px; color:#94a3b8; }
.num-info-row { display:flex; justify-content:space-between; margin-bottom:3px; }
.num-info-row:last-child { margin-bottom:0; }
.num-info-row b { color:#cbd5e1; }
.num-field-label { font-size:9px; color:#64748b; text-transform:uppercase; letter-spacing:1px; margin-bottom:5px; font-weight:700; }
.num-input { width:100%; background:rgba(30,41,59,.6); border:1px solid rgba(148,163,184,.3); border-radius:8px; padding:9px 12px; color:#e5e7eb; font-size:12px; outline:none; font-family:inherit; margin-bottom:10px; }
.num-input:focus { border-color:#10b981; box-shadow:0 0 0 3px rgba(16,185,129,.15); }
.num-hint { font-size:9px; color:#64748b; margin-bottom:14px; font-style:italic; }
.num-actions { display:flex; gap:8px; }
.num-btn { flex:1; padding:10px; border-radius:10px; border:none; font-size:12px; font-weight:600; cursor:pointer; transition:all .15s; }
.num-btn:hover { transform:translateY(-1px); }
.num-btn-cancel { background:rgba(148,163,184,.2); color:#cbd5e1; }
.num-btn-cancel:hover { background:rgba(148,163,184,.3); }
.num-btn-save { background:linear-gradient(135deg,#10b981,#0d9488); color:#fff; }
.num-btn-save:hover { box-shadow:0 6px 18px rgba(16,185,129,.4); }

/* ===== TOAST MEJORADO ===== */
#toast { position:fixed; top:12px; left:50%; transform:translateX(-50%) translateY(-16px); background:rgba(15,23,42,.95); border:1px solid rgba(34,211,238,.5); color:#e5e7eb; padding:7px 14px; border-radius:9px; font-size:10.5px; font-weight:500; z-index:2000; backdrop-filter:blur(18px); box-shadow:0 10px 30px rgba(34,211,238,.3); opacity:0; pointer-events:none; transition:all .3s cubic-bezier(.4,0,.2,1); max-width:85%; }
#toast.show { opacity:1; transform:translateX(-50%) translateY(0); }
#toast.success { border-color:rgba(16,185,129,.6); box-shadow:0 10px 30px rgba(16,185,129,.3); }
#toast.magic { border-color:rgba(168,85,247,.6); box-shadow:0 10px 30px rgba(168,85,247,.3); }

.hidden { display:none !important; }
@keyframes pulse { 0%,100%{transform:scale(1);opacity:1} 50%{transform:scale(1.08);opacity:.85} }
@keyframes slideIn { from{opacity:0;transform:translateY(16px) scale(.95)} to{opacity:1;transform:translateY(0) scale(1)} }
@keyframes fadeSlideUp { from{opacity:0;transform:translateY(12px)} to{opacity:1;transform:translateY(0)} }
@keyframes msgIn { from{opacity:0;transform:translateY(5px)} to{opacity:1;transform:translateY(0)} }
@keyframes fadeIn { from{opacity:0} to{opacity:1} }
</style>
</head>
<body>
<div id="view"></div>
<div id="holo">
  <div id="core"></div>
  <div id="msg">Iniciando...</div>
  <div id="progress"><div id="progressBar"></div></div>
</div>
<div id="error" class="hidden"></div>
<div id="hud"><span id="radarDot"></span>ANIA 3D</div>
<div id="toast"></div>
<div id="animIndicator"></div>

<!-- MENÚ -->
<div id="actionSheet">
  <div class="as-handle"></div>
  <div class="as-header">
    <div>
      <div class="as-greeting" id="asGreeting">Buenos días</div>
      <div class="as-time" id="asTime">--:--</div>
      <div class="as-date" id="asDate">Cargando...</div>
    </div>
    <button class="as-close" onclick="hideMenu()">✕</button>
  </div>
  <div class="as-quote" id="asQuote">"El éxito es la suma de pequeños esfuerzos repetidos día tras día."<div class="as-quote-author">— Robert Collier</div></div>

  <div class="as-section">
    <div class="as-section-title">⚡ Acceso Rápido</div>
    <div class="as-grid">
      <div class="as-app" onclick="openApp('browser')"><div class="as-app-icon cyan">🌐</div><div class="as-app-label">Navegador</div></div>
      <div class="as-app" onclick="openApp('calc')"><div class="as-app-icon purple">🧮</div><div class="as-app-label">Calculadora</div></div>
      <div class="as-app" onclick="openApp('notepad')"><div class="as-app-icon orange">📝</div><div class="as-app-label">Notas</div></div>
      <div class="as-app" onclick="openApp('explorer')"><div class="as-app-icon blue">📁</div><div class="as-app-label">Archivos</div></div>
    </div>
  </div>

  <div class="as-section">
    <div class="as-section-title">🎯 Productividad</div>
    <div class="as-grid">
      <div class="as-app" onclick="openPanel('pomodoro')"><div class="as-app-icon red">🍅</div><div class="as-app-label">Pomodoro</div></div>
      <div class="as-app" onclick="openPanel('tasks')"><div class="as-app-icon green">✅<span class="as-badge" id="tasksBadge" style="display:none">0</span></div><div class="as-app-label">Tareas</div></div>
      <div class="as-app" onclick="openPanel('alarms')"><div class="as-app-icon yellow">⏰</div><div class="as-app-label">Alarmas</div></div>
      <div class="as-app" onclick="openPanel('chat')"><div class="as-app-icon pink">💬</div><div class="as-app-label">Chat</div></div>
    </div>
  </div>

  <div class="as-section">
    <div class="as-section-title">💼 Negocio & Sistema</div>
    <div class="as-grid">
      <div class="as-app" onclick="openPanel('usb')"><div class="as-app-icon teal">💾</div><div class="as-app-label">Negocio USB</div></div>
      <div class="as-app" onclick="openPanel('pc')"><div class="as-app-icon blue">🖥️</div><div class="as-app-label">Control PC</div></div>
      <div class="as-app" onclick="openPanel('memory')"><div class="as-app-icon purple">🧠</div><div class="as-app-label">Memoria</div></div>
      <div class="as-app" onclick="openPanel('notes')"><div class="as-app-icon orange">📋</div><div class="as-app-label">Notas</div></div>
    </div>
  </div>

  <div class="as-section">
    <div class="as-section-title">👤 Personalización</div>
    <div class="as-list">
      <div class="as-list-item" onclick="showAvatarModal()">
        <div class="as-list-icon purple">👤</div>
        <div class="as-list-content"><div class="as-list-title">Cambiar Avatar</div><div class="as-list-sub" id="currentAvatarName">ania.glb</div></div>
        <div class="as-list-arrow">›</div>
      </div>
      <div class="as-list-item" onclick="menuAction('greet')"><div class="as-list-icon cyan">👋</div><div class="as-list-content"><div class="as-list-title">Saludar</div><div class="as-list-sub">Ania te saluda</div></div><div class="as-list-arrow">›</div></div>
      <div class="as-list-item" onclick="menuAction('time')"><div class="as-list-icon orange">🕐</div><div class="as-list-content"><div class="as-list-title">Decir la hora</div><div class="as-list-sub">Voz en español</div></div><div class="as-list-arrow">›</div></div>
      <div class="as-list-item" onclick="menuAction('speak')"><div class="as-list-icon pink">🔊</div><div class="as-list-content"><div class="as-list-title">Leer mensaje</div><div class="as-list-sub">Escribe y Ania lo lee</div></div><div class="as-list-arrow">›</div></div>
      <div class="as-list-item" onclick="menuAction('folder')"><div class="as-list-icon slate">📂</div><div class="as-list-content"><div class="as-list-title">Carpeta de avatares</div><div class="as-list-sub">Abrir en explorador</div></div><div class="as-list-arrow">›</div></div>
    </div>
  </div>

  <div class="as-modal" id="avatarModal">
    <div class="as-modal-header">
      <button class="as-modal-back" onclick="hideAvatarModal()">‹</button>
      <div class="as-modal-title">Seleccionar Avatar</div>
    </div>
    <div class="as-modal-list" id="avatarModalList"></div>
  </div>
</div>

<!-- PANELES -->
<div id="pomodoroPanel" class="panel">
  <div class="panel-h"><div class="panel-t">🍅 Pomodoro</div><button class="panel-x" onclick="togglePanel('pomodoro')">✕</button></div>
  <div class="pomo-display">
    <div class="pomo-time" id="pomoTime">25:00</div>
    <div class="pomo-status" id="pomoStatus">Listo para enfocar</div>
  </div>
  <div class="pomo-controls">
    <button class="pomo-btn" onclick="pomoReset()">Reset</button>
    <button class="pomo-btn primary" id="pomoMainBtn" onclick="pomoToggle()">Iniciar</button>
    <button class="pomo-btn" onclick="pomoSkip()">Saltar</button>
  </div>
</div>

<div id="tasksPanel" class="panel">
  <div class="panel-h">
    <div style="display:flex;align-items:center;gap:8px;"><div class="panel-t">✅ Mis Tareas</div><div class="tasks-count" id="tasksCount">0</div></div>
    <button class="panel-x" onclick="togglePanel('tasks')">✕</button>
  </div>
  <div class="tasks-form">
    <input type="text" class="tasks-input" id="taskInput" placeholder="Nueva tarea..." />
    <button class="tasks-add" onclick="addTask()">+</button>
  </div>
  <div class="panel-body" id="tasksList"></div>
</div>

<div id="chat" class="panel">
  <div class="panel-h"><div class="panel-t">💬 Chat con Ania</div><button class="panel-x" onclick="togglePanel('chat')">✕</button></div>
  <div id="chatMsgs"><div class="cm a"><div class="ml">Ania</div>¡Hola! Soy Ania. Escribe "/abre chrome" o "ania apagar pc" para controlar tu PC.</div></div>
  <div class="ch-iw">
    <input id="chatIn" type="text" placeholder="Escribe..." />
    <button id="chatSend">➤</button>
  </div>
</div>

<div id="alarmPanel" class="panel">
  <div class="panel-h"><div class="panel-t">⏰ Alarmas</div><button class="panel-x" onclick="togglePanel('alarms')">✕</button></div>
  <div class="al-form">
    <input type="time" id="alarmTime" />
    <input type="text" id="alarmMsg" placeholder="Mensaje..." />
    <button onclick="addAlarm()">+</button>
  </div>
  <div class="panel-body" id="alarmList"></div>
</div>

<div id="pcPanel" class="panel">
  <div class="panel-h"><div class="panel-t">🖥️ Control PC</div><button class="panel-x" onclick="togglePanel('pc')">✕</button></div>
  <div class="panel-body">
    <div class="pc-stats">
      <div class="pc-stat"><div class="pc-stat-val" id="pcCpu">0%</div><div class="pc-stat-lbl">CPU</div></div>
      <div class="pc-stat"><div class="pc-stat-val" id="pcRam">0%</div><div class="pc-stat-lbl">RAM</div></div>
      <div class="pc-stat"><div class="pc-stat-val" id="pcDisk">0%</div><div class="pc-stat-lbl">Disco</div></div>
    </div>
    <div class="pc-actions">
      <div class="pc-act" onclick="doPower('lock')">🔒 Bloquear</div>
      <div class="pc-act" onclick="doPower('sleep')">😴 Suspender</div>
      <div class="pc-act" onclick="doPower('restart')">🔄 Reiniciar</div>
      <div class="pc-act" onclick="doPower('shutdown')">⏻ Apagar</div>
      <div class="pc-act" onclick="doPower('logout')">🚪 Cerrar ses.</div>
      <div class="pc-act" onclick="refreshSystemInfo()">📊 Actualizar</div>
    </div>
    <div class="pc-cmd-row">
      <input type="text" class="pc-cmd-input" id="pcCmdInput" placeholder="abre chrome, apagar..." />
      <button class="pc-cmd-btn" onclick="runPcCommand()">➤</button>
    </div>
    <div class="pc-hint">Comandos por voz: "Ania abre word". En chat: "/abre chrome" o "ania apagar pc".</div>
  </div>
</div>

<!-- USB PANEL MEJORADO -->
<div id="usbPanel" class="panel">
  <div class="panel-h">
    <div style="display:flex;align-items:center;gap:8px;">
      <div class="panel-t">💾 Negocio USB</div>
      <span class="usb-radar-status" id="radarStatus">🟢 Radar Activo</span>
    </div>
    <button class="panel-x" onclick="togglePanel('usb')">✕</button>
  </div>
  <div class="panel-body">
    <div class="usb-summary">
      <div class="usb-card"><div class="usb-card-val" id="usbTodayGb">0</div><div class="usb-card-lbl">GB Hoy</div></div>
      <div class="usb-card"><div class="usb-card-val" id="usbTodayMoney">$0</div><div class="usb-card-lbl">Hoy</div></div>
      <div class="usb-card"><div class="usb-card-val" id="usbTotalMoney">$0</div><div class="usb-card-lbl">Total</div></div>
    </div>

    <div class="usb-drives-title">📡 Dispositivos Conectados</div>
    <div id="usbDrivesList"><div class="usb-empty">Escaneando...</div></div>

    <div class="usb-history">
      <div class="usb-history-title">📜 Últimas copias</div>
      <div id="usbHistoryList"><div class="usb-empty">Sin registros</div></div>
    </div>
  </div>
</div>

<div id="memoryPanel" class="panel">
  <div class="panel-h"><div class="panel-t">🧠 Memoria de Ania</div><button class="panel-x" onclick="togglePanel('memory')">✕</button></div>
  <div class="panel-body">
    <div class="mem-stats">
      <div class="mem-stat"><div class="mem-stat-val" id="memMsgs">0</div><div class="mem-stat-lbl">Mensajes</div></div>
      <div class="mem-stat"><div class="mem-stat-val" id="memFacts">0</div><div class="mem-stat-lbl">Datos</div></div>
      <div class="mem-stat"><div class="mem-stat-val" id="memWords">0</div><div class="mem-stat-lbl">Palabras</div></div>
      <div class="mem-stat"><div class="mem-stat-val" id="memSize">0</div><div class="mem-stat-lbl">MB</div></div>
    </div>
    <div class="mem-row">
      <input type="text" class="mem-input" id="memInput" placeholder="Recuerda: mi cumpleaños es..." />
      <button class="mem-btn" onclick="doRemember()">💾</button>
    </div>
    <button class="mem-clear" onclick="doClearMemory()">🗑️ Borrar memoria</button>
  </div>
</div>

<div id="notesPanel" class="panel">
  <div class="panel-h"><div class="panel-t">📋 Notas Rápidas</div><button class="panel-x" onclick="togglePanel('notes')">✕</button></div>
  <div class="tasks-form">
    <input type="text" class="tasks-input" id="noteInput" placeholder="Escribe una nota..." />
    <button class="tasks-add" onclick="saveNote()">+</button>
  </div>
  <div class="panel-body" id="notesList"></div>
</div>

<!-- MODAL NUEVA MEMORIA -->
<div id="newUsbModal">
  <div class="num-card">
    <div class="num-icon">💾</div>
    <div class="num-title">Nueva Memoria Detectada</div>
    <div class="num-sub">Asigna un dueño para llevar el registro</div>
    <div class="num-info" id="numInfo"></div>
    <div class="num-field-label">Nombre del dueño / Cliente</div>
    <input type="text" class="num-input" id="numOwnerInput" placeholder="Ej: Juan Pérez, Carlos, La bodega..." />
    <div class="num-field-label">Alias de la memoria (opcional)</div>
    <input type="text" class="num-input" id="numAliasInput" placeholder="Ej: USB roja, Micro SD azul..." />
    <div class="num-hint">💡 Si dejas el dueño vacío, se registrará como "Cliente Anónimo"</div>
    <div class="num-actions">
      <button class="num-btn num-btn-cancel" onclick="closeNewUsbModal(false)">Cancelar</button>
      <button class="num-btn num-btn-save" onclick="closeNewUsbModal(true)">💾 Guardar</button>
    </div>
  </div>
</div>

<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<script>
const S = {
  ready:false, model:null, mixer:null, clock:null,
  scene:null, camera:null, renderer:null,
  baseY:0, avatar:"", avatars:[],
  scale:1, baseScale:1,
  animations:[], currentAnim:null, animQueue:[],
  isWalking:false, walkDirection:1, walkSpeed:0.008,
  walkBounds:{min:-0.7, max:0.7}, fitToWindow:true
};
const $ = id => document.getElementById(id);
const holo=$("holo"), msg=$("msg"), hud=$("hud"), err=$("error"),
      prog=$("progress"), pbar=$("progressBar"), toast=$("toast"),
      actionSheet=$("actionSheet"), animIndicator=$("animIndicator");

function showErr(t){ err.textContent=t; err.classList.remove("hidden"); setTimeout(()=>err.classList.add("hidden"),4500); }
function setHud(t){ hud.innerHTML = '<span id="radarDot"></span>' + t; }
function showHolo(t){ holo.classList.remove("hidden"); msg.textContent=t; }
function hideHolo(){ holo.classList.add("hidden"); }
function showToast(t, ms=2800, cls=""){
  toast.textContent = t;
  toast.className = "show " + cls;
  setTimeout(()=>{ toast.className = ""; }, ms);
}
function getHash(){ try{ return decodeURIComponent((location.hash||"").replace(/^#/,"").trim()); }catch(e){ return ""; } }

let pyBridge = null;
function callPy(method, ...args){
  if(pyBridge && typeof pyBridge[method]==="function"){
    try{ pyBridge[method](...args); return true; }catch(e){}
  }
  return false;
}
function pyResult(method, ...args){
  if(pyBridge && typeof pyBridge[method]==="function"){
    try{ return pyBridge[method](...args); }catch(e){ return null; }
  }
  return null;
}
if(window.QWebChannel){
  try{ new QWebChannel(qt.webChannelTransport, ch=>{ pyBridge = ch.objects.bridge; }); }catch(e){}
}

const quotes = [
  {t:"El éxito es la suma de pequeños esfuerzos repetidos día tras día.", a:"Robert Collier"},
  {t:"La disciplina es el puente entre las metas y los logros.", a:"Jim Rohn"},
  {t:"No cuentes los días, haz que los días cuenten.", a:"Muhammad Ali"},
  {t:"El único modo de hacer un gran trabajo es amar lo que haces.", a:"Steve Jobs"},
  {t:"La mejor preparación para mañana es hacer lo mejor hoy.", a:"H. Jackson Brown"},
  {t:"Cada mañana trae nuevas posibilidades.", a:"Anónimo"},
  {t:"El futuro depende de lo que hagas hoy.", a:"Gandhi"},
];
function updateClock(){
  const now = new Date();
  const h = now.getHours();
  const m = String(now.getMinutes()).padStart(2,'0');
  $("asTime").textContent = `${h}:${m}`;
  let greeting;
  if(h>=5 && h<12) greeting = "☀️ Buenos días";
  else if(h>=12 && h<19) greeting = "🌤️ Buenas tardes";
  else greeting = "🌙 Buenas noches";
  $("asGreeting").textContent = greeting;
  const days = ["domingo","lunes","martes","miércoles","jueves","viernes","sábado"];
  const months = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"];
  $("asDate").textContent = `${days[now.getDay()]}, ${now.getDate()} de ${months[now.getMonth()]}`;
}
function setRandomQuote(){
  const q = quotes[Math.floor(Math.random()*quotes.length)];
  $("asQuote").innerHTML = `"${q.t}"<div class="as-quote-author">— ${q.a}</div>`;
}
setInterval(updateClock, 1000);
updateClock();
setRandomQuote();

function showMenu(){ updateClock(); actionSheet.classList.add("show"); }
function hideMenu(){ actionSheet.classList.remove("show"); hideAvatarModal(); }
document.addEventListener("contextmenu", e=>{ e.preventDefault(); showMenu(); });

const panelMap = { pomodoro:"pomodoroPanel", tasks:"tasksPanel", alarms:"alarmPanel", chat:"chat", pc:"pcPanel", usb:"usbPanel", memory:"memoryPanel", notes:"notesPanel" };
function togglePanel(name){
  const el = $(panelMap[name]);
  if(!el) return;
  const willShow = !el.classList.contains("show");
  Object.values(panelMap).forEach(id=>{ const p=$(id); if(p) p.classList.remove("show"); });
  if(willShow){
    el.classList.add("show");
    if(name==="pc") refreshSystemInfo();
    if(name==="usb") refreshUsb();
    if(name==="memory") refreshMemory();
    if(name==="notes") refreshNotes();
    if(name==="chat") $("chatIn").focus();
  }
}
function openPanel(name){ hideMenu(); togglePanel(name); }

function showAvatarModal(){ updateAvatarModal(); $("avatarModal").classList.add("show"); }
function hideAvatarModal(){ $("avatarModal").classList.remove("show"); }
function updateAvatarModal(){
  const list = $("avatarModalList");
  list.innerHTML = "";
  if(!S.avatars.length){ list.innerHTML = '<div class="as-avatar-empty">No hay avatares en /avatar/</div>'; return; }
  S.avatars.forEach(av=>{
    const name = av.split("/").pop().replace(".glb","");
    const isCurrent = av === S.avatar;
    const el = document.createElement("div");
    el.className = "as-avatar-item" + (isCurrent?" current":"");
    el.innerHTML = `<div class="as-avatar-icon">👤</div><div class="as-avatar-name">${name}</div>${isCurrent?'<div class="as-avatar-current-badge">ACTIVO</div>':''}`;
    el.onclick = ()=>{ setAvatar(av); hideAvatarModal(); hideMenu(); showToast("✓ Avatar cambiado: "+name); };
    list.appendChild(el);
  });
}
function menuAction(action){
  hideMenu();
  switch(action){
    case "greet": speakLocal("¡Hola! Soy Ania, tu asistente personal. ¿En qué puedo ayudarte?"); break;
    case "time": callPy("sayTime"); break;
    case "speak":
      const t = prompt("¿Qué quieres que lea Ania?");
      if(t && t.trim()) speakLocal(t);
      break;
    case "folder": if(!callPy("openFolder")) showToast("No se pudo abrir"); break;
  }
}
function openApp(app){
  hideMenu();
  callPy("openApp", app);
  const names = {browser:"Navegador",calc:"Calculadora",notepad:"Bloc de notas",explorer:"Explorador"};
  showToast("Abriendo "+names[app]);
}

// ===== PC CONTROL =====
function refreshSystemInfo(){
  const info = pyResult("getSystemInfo");
  if(info){
    try{
      const d = JSON.parse(info);
      $("pcCpu").textContent = Math.round(d.cpu||0)+"%";
      $("pcRam").textContent = Math.round(d.ram||0)+"%";
      $("pcDisk").textContent = Math.round(d.disk||0)+"%";
    }catch(e){}
  }
}
function doPower(action){
  if(action==="shutdown" && !confirm("¿Apagar el PC en 5 segundos?")) return;
  if(action==="restart" && !confirm("¿Reiniciar el PC en 5 segundos?")) return;
  callPy("powerAction", action);
  showToast("Ejecutando: "+action);
}
function runPcCommand(){
  const input = $("pcCmdInput");
  const cmd = input.value.trim();
  if(!cmd) return;
  const res = pyResult("pcCommand", cmd);
  if(res && res!=="NOT_COMMAND"){
    showToast(res.replace(/[✅❌🌟]/g,"").trim());
    speakLocal(res.replace(/[✅❌🌟]/g,"").trim());
  } else {
    showToast("No entendí el comando");
  }
  input.value = "";
}
$("pcCmdInput").addEventListener("keydown", e=>{ if(e.key==="Enter") runPcCommand(); });

// ===== USB NEGOCIO =====
function refreshUsb(){
  const drivesJson = pyResult("getUsbDrives");
  const list = $("usbDrivesList");
  if(drivesJson){
    try{
      const drives = JSON.parse(drivesJson);
      if(drives.length===0){
        list.innerHTML = '<div class="usb-empty">📡 No hay dispositivos externos conectados</div>';
      } else {
        list.innerHTML = drives.map(d=>{
          const owner = d.owner || 'Anónimo';
          const alias = d.alias || d.nombre_vol || 'Sin nombre';
          return `
            <div class="usb-drive">
              <div class="usb-drive-row1">
                <div class="usb-drive-letter">${d.letra.replace('\\','').replace('/','')}</div>
                <div class="usb-drive-name">${alias}</div>
                <span class="usb-drive-owner">👤 ${owner}</span>
                <span class="usb-drive-type">${d.tipo}</span>
              </div>
              <div class="usb-drive-row2">
                <span>Total: <b>${d.total} GB</b></span>
                <span>Usado: <b>${d.usado} GB</b></span>
                <span>Libre: <b>${d.libre} GB</b></span>
              </div>
            </div>`;
        }).join("");
      }
    }catch(e){ list.innerHTML = '<div class="usb-empty">Error leyendo unidades</div>'; }
  }
  // Resumen
  const summary = pyResult("getUsbSummary");
  if(summary){
    try{
      const s = JSON.parse(summary);
      $("usbTodayGb").textContent = (s.today_gb||0).toFixed(1);
      $("usbTodayMoney").textContent = "$"+(s.today_money||0).toFixed(0);
      $("usbTotalMoney").textContent = "$"+(s.total_money||0).toFixed(0);
    }catch(e){}
  }
  // Historial
  const histJson = pyResult("getUsbHistory");
  const histList = $("usbHistoryList");
  if(histJson){
    try{
      const hist = JSON.parse(histJson);
      if(hist.length===0){
        histList.innerHTML = '<div class="usb-empty">Sin registros aún</div>';
      } else {
        histList.innerHTML = hist.slice(-10).reverse().map(h=>{
          const isExt = h.estado && h.estado.includes('Externo');
          const icon = isExt ? '👁' : '💾';
          const time = h.hora || '';
          return `
            <div class="usb-history-item ${isExt?'ext':''}">
              <div class="hi-left">${icon} ${h.nombre_memoria||'?'} · ${h.gb_copiados||0} GB · ${time}</div>
              <div class="hi-right">$${(h.precio||0).toFixed(0)}</div>
            </div>`;
        }).join("");
      }
    }catch(e){}
  }
}

// ===== MODAL NUEVA MEMORIA =====
let _pendingNewUsb = null;

window.showNewUsbModal = function(driveJson){
  try{
    const d = JSON.parse(driveJson);
    _pendingNewUsb = d;
    const info = $("numInfo");
    info.innerHTML = `
      <div class="num-info-row"><span>Unidad:</span><b>${d.letra}</b></div>
      <div class="num-info-row"><span>Tipo:</span><b>${d.tipo}</b></div>
      <div class="num-info-row"><span>Nombre del volumen:</span><b>${d.nombre_vol || '—'}</b></div>
      <div class="num-info-row"><span>Capacidad:</span><b>${d.total} GB</b></div>
      <div class="num-info-row"><span>Libre:</span><b>${d.libre} GB</b></div>
    `;
    $("numOwnerInput").value = "";
    $("numAliasInput").value = d.nombre_vol || "";
    $("newUsbModal").classList.add("show");
    setTimeout(()=>$("numOwnerInput").focus(), 100);
  }catch(e){ console.error(e); }
};

window.closeNewUsbModal = function(save){
  $("newUsbModal").classList.remove("show");
  if(save && _pendingNewUsb){
    const owner = $("numOwnerInput").value.trim() || "Cliente Anónimo";
    const alias = $("numAliasInput").value.trim() || _pendingNewUsb.nombre_vol || "Sin alias";
    pyResult("setUsbIdentity", _pendingNewUsb.serial, owner, alias);
    showToast(`💾 Registrada: "${alias}" de ${owner}`, 3000, "success");
    speakLocal(`Memoria registrada a nombre de ${owner}`);
    setTimeout(refreshUsb, 400);
  }
  _pendingNewUsb = null;
};

$("numOwnerInput").addEventListener("keydown", e=>{
  if(e.key==="Enter"){ $("numAliasInput").focus(); }
});
$("numAliasInput").addEventListener("keydown", e=>{
  if(e.key==="Enter"){ closeNewUsbModal(true); }
});

// Callbacks desde Python cuando detecta copia externa
window.notifyUsbCopyFinished = function(json){
  try{
    const d = JSON.parse(json);
    const tipo = d.interna ? "💾 Copia Interna" : "👁 Copia Externa (otro programa)";
    const msg = `${tipo}\n📀 ${d.nombre_memoria}\n👤 ${d.dueno}\n💾 ${d.gb} GB → 💰 $${d.precio}`;
    showToast(msg, 5000, d.interna ? "success" : "magic");
    // Anunciar por voz
    const vozMsg = `Copia terminada. ${d.gb} gigas a la memoria de ${d.dueno}. Cobrar ${d.precio} pesos.`;
    speakLocal(vozMsg);
    refreshUsb();
  }catch(e){ console.error(e); }
};

window.updateRadarStatus = function(active){
  const dot = $("radarDot");
  const status = $("radarStatus");
  if(active){
    if(dot) dot.classList.remove("paused");
    if(status){
      status.textContent = "🟢 Radar Activo";
      status.classList.remove("paused");
    }
  } else {
    if(dot) dot.classList.add("paused");
    if(status){
      status.textContent = "⏸ Radar Pausado";
      status.classList.add("paused");
    }
  }
};

// ===== MEMORIA =====
function refreshMemory(){
  const stats = pyResult("getMemoryStats");
  if(stats){
    try{
      const d = JSON.parse(stats);
      $("memMsgs").textContent = d.messages||0;
      $("memFacts").textContent = d.facts_learned||0;
      $("memWords").textContent = d.words_indexed||0;
      $("memSize").textContent = (d.db_size_mb||0).toFixed(1);
    }catch(e){}
  }
}
function doRemember(){
  const input = $("memInput");
  const fact = input.value.trim();
  if(!fact) return;
  if(callPy("rememberFact", fact)){
    showToast("🧠 Ania lo recordará");
    input.value = "";
    setTimeout(refreshMemory, 500);
  } else {
    showToast("No se pudo guardar (¿servidor activo?)");
  }
}
$("memInput").addEventListener("keydown", e=>{ if(e.key==="Enter") doRemember(); });
function doClearMemory(){
  if(!confirm("¿Borrar toda la memoria de Ania?")) return;
  callPy("clearMemory");
  showToast("Memoria borrada");
  setTimeout(refreshMemory, 500);
}

// ===== NOTAS =====
function refreshNotes(){
  const notesJson = pyResult("getNotes");
  const list = $("notesList");
  if(notesJson){
    try{
      const notes = JSON.parse(notesJson);
      if(notes.length===0){
        list.innerHTML = '<div class="notes-empty">Sin notas aún</div>';
      } else {
        list.innerHTML = notes.map(n=>`<div class="note-item">${n.text}<div class="note-date">${n.date}</div></div>`).join("");
      }
    }catch(e){ list.innerHTML = '<div class="notes-empty">Error cargando notas</div>'; }
  }
}
function saveNote(){
  const input = $("noteInput");
  const text = input.value.trim();
  if(!text) return;
  pyResult("saveNote", text);
  input.value = "";
  refreshNotes();
  showToast("📋 Nota guardada");
}
$("noteInput").addEventListener("keydown", e=>{ if(e.key==="Enter") saveNote(); });

// ===== THREE.JS =====
async function loadThree(){
  return new Promise(r=>{
    const a=document.createElement("script");
    a.src="/static/js/three.min.js";
    a.onload=()=>{
      const b=document.createElement("script");
      b.src="/static/js/GLTFLoader.js";
      b.onload=()=>r(!!(window.THREE && window.THREE.GLTFLoader));
      b.onerror=()=>r(false);
      document.head.appendChild(b);
    };
    a.onerror=()=>r(false);
    document.head.appendChild(a);
  });
}

function initThree(){
  if(!window.THREE) throw new Error("THREE no cargado");
  S.scene=new THREE.Scene();
  S.camera=new THREE.PerspectiveCamera(38, innerWidth/innerHeight, 0.1, 100);
  S.camera.position.set(0, 1.05, 2.7);
  S.camera.lookAt(0, 0.9, 0);
  const canvas = document.createElement("canvas");
  let ctx = canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
  S.renderer=new THREE.WebGLRenderer({canvas, context:ctx, alpha:true, antialias:true, powerPreference:"high-performance"});
  S.renderer.setClearColor(0x000000, 0);
  S.renderer.setSize(innerWidth, innerHeight);
  S.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  S.renderer.outputEncoding = THREE.sRGBEncoding;
  S.renderer.toneMapping = THREE.ACESFilmicToneMapping;
  S.renderer.toneMappingExposure = 1.15;
  $("view").appendChild(S.renderer.domElement);

  S.scene.add(new THREE.AmbientLight(0xffffff, 0.65));
  S.scene.add(new THREE.HemisphereLight(0xffffff, 0x111827, 1.2));
  const k=new THREE.DirectionalLight(0xffffff, 1.1); k.position.set(2.5,4,3); S.scene.add(k);
  const f=new THREE.DirectionalLight(0xffffff, 0.5); f.position.set(-2,2,1); S.scene.add(f);
  const cy=new THREE.PointLight(0x22d3ee, 1.4, 10); cy.position.set(-2.2,1.5,-1); S.scene.add(cy);
  const pu=new THREE.PointLight(0x7c3aed, 1.2, 12); pu.position.set(2.2,1,-1.5); S.scene.add(pu);

  const ring=new THREE.Mesh(
    new THREE.RingGeometry(0.55, 0.6, 64),
    new THREE.MeshBasicMaterial({color:0x22d3ee, transparent:true, opacity:0.3, side:THREE.DoubleSide})
  );
  ring.rotation.x=-Math.PI/2; ring.position.y=0.01; S.scene.add(ring);
  S.clock=new THREE.Clock();
  setupControls();
  animate();
  window.addEventListener("resize", onResize);
}

function fixModelMaterials(obj){
  obj.traverse((child)=>{
    if(child.isMesh){
      const mats = Array.isArray(child.material)?child.material:[child.material];
      mats.forEach((m)=>{
        if(!m) return;
        m.side = THREE.DoubleSide;
        ['map','normalMap','roughnessMap','metalnessMap','aoMap','emissiveMap','alphaMap'].forEach(k=>{
          if(m[k] && m[k].image && (m[k].image.width===0 || m[k].image.height===0)){
            m[k]=null;
          }
        });
        if(m.isMeshStandardMaterial || m.isMeshPhysicalMaterial){
          if(m.metalness>0.85 && !m.envMap && !m.map){ m.metalness=0.4; m.roughness=0.6; }
          if(m.color){
            const c=m.color;
            const noEmissive = !m.emissive || (m.emissive.r===0&&m.emissive.g===0&&m.emissive.b===0);
            if(c.r===0 && c.g===0 && c.b===0 && !m.map && !m.emissiveMap && noEmissive){
              c.setHex(0x8a8a9a);
            }
          }
          m.envMapIntensity = 1.0;
          m.needsUpdate = true;
        }
      });
    }
  });
}

function onResize(){
  if(!S.renderer||!S.camera) return;
  S.camera.aspect = innerWidth/innerHeight;
  S.camera.updateProjectionMatrix();
  S.renderer.setSize(innerWidth, innerHeight);
  if(S.model){
    const ref = Math.min(innerWidth, innerHeight);
    const factor = Math.max(0.3, Math.min(1.5, ref / 300));
    S.model.scale.setScalar(S.baseScale * factor);
    S.scale = S.baseScale * factor;
  }
}
function setupControls(){
  const c=S.renderer.domElement;
  let drag=false, px=0, py=0, tX=0, tY=0;
  c.addEventListener("mousedown",e=>{ drag=true; S._dragging=true; px=e.clientX; py=e.clientY; });
  c.addEventListener("mousemove",e=>{
    if(!drag) return;
    tY += (e.clientX-px)*0.01;
    tX += (e.clientY-py)*0.01;
    tX = Math.max(-1.2, Math.min(1.2, tX));
    px=e.clientX; py=e.clientY;
    if(S.model){ S.model.rotation.y=tY; S.model.rotation.x=tX; }
  });
  const endDrag=()=>{ drag=false; S._dragging=false; };
  c.addEventListener("mouseup",endDrag);
  c.addEventListener("mouseleave",endDrag);
  c.addEventListener("wheel",e=>{
    e.preventDefault();
    if(!S.model) return;
    S.baseScale *= e.deltaY>0?0.92:1.08;
    S.baseScale = Math.max(0.2, Math.min(4, S.baseScale));
    onResize();
  });
}
function animate(){
  requestAnimationFrame(animate);
  if(!S.renderer) return;
  const dt=S.clock.getDelta(), t=S.clock.elapsedTime;
  if(S.model && !S._dragging){
    if(S.isWalking && S.currentAnim){
      S.model.position.x += S.walkDirection * S.walkSpeed;
      if(S.model.position.x > S.walkBounds.max){ S.walkDirection = -1; S.model.rotation.y = Math.PI; }
      else if(S.model.position.x < S.walkBounds.min){ S.walkDirection = 1; S.model.rotation.y = 0; }
    } else {
      S.model.rotation.y += dt*0.18;
    }
    S.model.position.y = S.baseY + Math.sin(t*1.2)*0.025;
  }
  if(S.mixer) S.mixer.update(dt);
  S.renderer.render(S.scene, S.camera);
}
function clearModel(){
  if(S.model && S.scene){
    S.scene.remove(S.model);
    S.model.traverse(o=>{
      if(o.geometry) o.geometry.dispose();
      if(o.material){
        if(Array.isArray(o.material)) o.material.forEach(m=>m.dispose());
        else o.material.dispose();
      }
    });
  }
  S.model=null; S.mixer=null; S.currentAnim=null;
  S.animations=[]; S.animQueue=[];
  S.isWalking=false; S.walkDirection=1;
}
function frame(obj){
  const b=new THREE.Box3().setFromObject(obj);
  const s=b.getSize(new THREE.Vector3());
  const max=Math.max(s.x,s.y,s.z)||1;
  S.baseScale = 1.75/max;
  const b2=new THREE.Box3().setFromObject(obj);
  const c=b2.getCenter(new THREE.Vector3());
  const s2=b2.getSize(new THREE.Vector3());
  obj.position.sub(c);
  obj.position.y += s2.y/2;
  S.baseY = obj.position.y + 0.02;
  obj.position.x = 0;
  S.walkDirection = 1;
  onResize();
}
function loadAnimations(gltf){
  S.animations = []; S.animQueue = [];
  if(!gltf.animations || gltf.animations.length === 0) return;
  gltf.animations.forEach((clip, i) => {
    const name = clip.name || `Animación ${i+1}`;
    const isWalk = /walk|caminar|run|correr|mover/i.test(name);
    S.animations.push({ name, clip, isWalk, played:false });
  });
  shuffleAnimationQueue();
}
function shuffleAnimationQueue(){
  S.animQueue = [...S.animations];
  for(let i = S.animQueue.length - 1; i > 0; i--){
    const j = Math.floor(Math.random() * (i + 1));
    [S.animQueue[i], S.animQueue[j]] = [S.animQueue[j], S.animQueue[i]];
  }
}
function playNextAnimation(){
  if(!S.mixer || S.animations.length === 0) return;
  if(S.animQueue.length === 0){ shuffleAnimationQueue(); }
  const anim = S.animQueue.shift();
  if(!anim) return;
  if(S.currentAnim){ S.currentAnim.stop(); S.isWalking = false; }
  S.currentAnim = S.mixer.clipAction(anim.clip);
  S.currentAnim.setLoop(THREE.LoopOnce);
  S.currentAnim.clampWhenFinished = true;
  S.currentAnim.play();
  if(anim.isWalk){
    S.isWalking = true;
    if(S.model) S.model.position.x = 0;
    S.walkDirection = Math.random() > 0.5 ? 1 : -1;
  } else {
    S.isWalking = false;
  }
  animIndicator.textContent = `▶ ${anim.name}`;
  animIndicator.classList.add("show");
  setTimeout(() => animIndicator.classList.remove("show"), 3000);
  S.mixer.addEventListener('finished', function onFinished(e){
    if(e.action === S.currentAnim){
      S.mixer.removeEventListener('finished', onFinished);
      setTimeout(() => playNextAnimation(), 1500);
    }
  });
}
async function loadAvatar(path){
  S.avatar=path;
  if(!path){ showHolo("Sin avatar"); setHud("ANIA 3D"); return; }
  setHud("ANIA 3D • cargando");
  prog.style.display="block"; pbar.style.width="0%";
  if(!S.ready){
    showHolo("Cargando Three.js...");
    const ok=await loadThree();
    if(!ok){ showErr("Faltan three.min.js o GLTFLoader.js"); prog.style.display="none"; return; }
    S.ready=true;
    try{ initThree(); }
    catch(e){ showErr("WebGL: "+e.message); prog.style.display="none"; return; }
  }
  clearModel();
  showHolo("Cargando "+path.split("/").pop());
  const loader=new THREE.GLTFLoader();
  loader.load(
    "/avatar/"+encodeURI(path),
    gltf=>{
      S.model=gltf.scene;
      fixModelMaterials(S.model);
      frame(S.model);
      loadAnimations(gltf);
      if(S.animations.length > 0){
        S.mixer=new THREE.AnimationMixer(S.model);
        showToast(`✓ ${S.animations.length} animaciones detectadas`);
        setTimeout(() => playNextAnimation(), 1000);
      } else {
        showToast("✓ Avatar cargado (sin animaciones)");
      }
      S.scene.add(S.model);
      hideHolo();
      prog.style.display="none";
      const name = path.split("/").pop().replace(".glb","");
      setHud("ANIA 3D • "+name);
      if($("currentAvatarName")) $("currentAvatarName").textContent = path;
    },
    p=>{
      if(p.total>0){
        const pct=Math.round(p.loaded/p.total*100);
        showHolo("Cargando... "+pct+"%");
        pbar.style.width=pct+"%";
      }
    },
    err=>{
      console.error(err);
      showErr("Error: "+path);
      prog.style.display="none";
    }
  );
}
window.setAvatar=function(p){
  if(!p) return;
  p=String(p).replace(/^#/,"");
  location.hash=p;
  loadAvatar(p);
};
addEventListener("hashchange",()=>{
  const p=getHash();
  if(p && p!==S.avatar) loadAvatar(p);
});

async function apiGet(path){
  try{ const r=await fetch(path,{cache:"no-store"}); if(!r.ok) return null; return await r.json(); }catch(e){ return null; }
}
async function apiPost(path,data){
  try{ const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}); if(!r.ok) return null; return await r.json(); }catch(e){ return null; }
}
function speakLocal(text){
  if(callPy("speak", text)){ showToast("🔊 Hablando..."); return true; }
  return speakViaServer(text);
}
async function speakViaServer(text){
  try{
    const r=await fetch("/api/tts",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text})});
    if(!r.ok){ showToast("TTS no disponible"); return false; }
    const blob=await r.blob();
    new Audio(URL.createObjectURL(blob)).play();
    return true;
  }catch(e){ showToast("TTS no disponible"); return false; }
}
async function loadAvatars(){
  const d=await apiGet("/api/avatar/list");
  if(d && d.files){ S.avatars=d.files; }
}

// ===== POMODORO =====
let pomoState = { running:false, workMode:true, remaining:25*60, interval:null, completed:0 };
function pomoUpdate(){
  const m = Math.floor(pomoState.remaining/60);
  const s = pomoState.remaining%60;
  $("pomoTime").textContent = `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
  $("pomoStatus").textContent = pomoState.workMode ? `🎯 Enfoque (${pomoState.completed} completados)` : "☕ Descanso";
}
function pomoToggle(){
  if(pomoState.running){
    clearInterval(pomoState.interval);
    pomoState.running = false;
    $("pomoMainBtn").textContent = "Reanudar";
  } else {
    pomoState.running = true;
    $("pomoMainBtn").textContent = "Pausar";
    pomoState.interval = setInterval(()=>{
      pomoState.remaining--;
      if(pomoState.remaining <= 0){
        clearInterval(pomoState.interval);
        pomoState.running = false;
        if(pomoState.workMode){
          pomoState.completed++;
          pomoState.workMode = false;
          pomoState.remaining = 5*60;
          speakLocal("¡Pomodoro completado! Tómate 5 minutos de descanso.");
          showToast("🍅 ¡Pomodoro completado!");
        } else {
          pomoState.workMode = true;
          pomoState.remaining = 25*60;
          speakLocal("Descanso terminado. ¡A trabajar!");
          showToast("☕ ¡De vuelta al trabajo!");
        }
        $("pomoMainBtn").textContent = "Iniciar";
      }
      pomoUpdate();
    }, 1000);
  }
}
function pomoReset(){
  clearInterval(pomoState.interval);
  pomoState.running = false; pomoState.workMode = true; pomoState.remaining = 25*60;
  $("pomoMainBtn").textContent = "Iniciar";
  pomoUpdate();
}
function pomoSkip(){
  clearInterval(pomoState.interval);
  pomoState.running = false;
  if(pomoState.workMode){ pomoState.workMode = false; pomoState.remaining = 5*60; }
  else { pomoState.workMode = true; pomoState.remaining = 25*60; }
  $("pomoMainBtn").textContent = "Iniciar";
  pomoUpdate();
}
pomoUpdate();

// ===== TAREAS =====
let tasks = JSON.parse(localStorage.getItem('ania_tasks') || '[]');
function saveTasks(){ localStorage.setItem('ania_tasks', JSON.stringify(tasks)); updateTasksBadge(); }
function updateTasksBadge(){
  const pending = tasks.filter(t=>!t.done).length;
  const badge = $("tasksBadge");
  if(pending > 0){ badge.textContent = pending; badge.style.display = "flex"; }
  else { badge.style.display = "none"; }
}
function addTask(){
  const input = $("taskInput");
  const text = input.value.trim();
  if(!text) return;
  tasks.unshift({text, done:false, id:Date.now()});
  input.value = "";
  saveTasks();
  renderTasks();
}
function toggleTask(id){
  const t = tasks.find(x=>x.id===id);
  if(t){ t.done = !t.done; saveTasks(); renderTasks(); }
}
function deleteTask(id){
  tasks = tasks.filter(x=>x.id!==id);
  saveTasks();
  renderTasks();
}
function renderTasks(){
  const list = $("tasksList");
  list.innerHTML = "";
  $("tasksCount").textContent = tasks.filter(t=>!t.done).length + " pendientes";
  if(!tasks.length){ list.innerHTML = '<div class="tasks-empty">✨ No hay tareas. ¡Añade una!</div>'; return; }
  const sorted = [...tasks].sort((a,b)=>a.done-b.done);
  sorted.forEach(t=>{
    const el = document.createElement("div");
    el.className = "task-item" + (t.done?" done":"");
    el.innerHTML = `<div class="task-check ${t.done?'checked':''}" onclick="toggleTask(${t.id})">${t.done?'✓':''}</div><div class="task-text">${t.text}</div><button class="task-del" onclick="deleteTask(${t.id})">✕</button>`;
    list.appendChild(el);
  });
}
$("taskInput").addEventListener("keydown", e=>{ if(e.key==="Enter") addTask(); });
updateTasksBadge();

// ===== CHAT =====
function toggleChat(){
  $("chat").classList.toggle("show");
  if($("chat").classList.contains("show")) $("chatIn").focus();
}
async function sendMsg(){
  const t=$("chatIn").value.trim();
  if(!t) return;
  addMsg("u",t); $("chatIn").value="";
  const pcRes = pyResult("pcCommand", t);
  if(pcRes && pcRes !== "NOT_COMMAND"){
    const clean = pcRes.replace(/[✅❌🌟]/g,"").trim();
    addMsg("a", clean);
    speakLocal(clean);
    return;
  }
  const d=await apiPost("/api/chat",{message:t});
  if(d && d.response){
    const clean=d.response.replace(/\*Ania.*?\*:/g,"").trim();
    addMsg("a",clean);
    speakLocal(clean);
  } else {
    const r = ["Entendido. ¿En qué más puedo ayudarte?","Interesante. Cuéntame más.","Estoy aquí para ayudarte."];
    const reply = r[Math.floor(Math.random()*r.length)];
    addMsg("a",reply);
    speakLocal(reply);
  }
}
function addMsg(who,t){
  const el=document.createElement("div");
  el.className="cm "+who;
  const lab=document.createElement("div");
  lab.className="ml"; lab.textContent=who==="u"?"Tú":"Ania";
  el.appendChild(lab);
  el.appendChild(document.createTextNode(t));
  $("chatMsgs").appendChild(el);
  $("chatMsgs").scrollTop=$("chatMsgs").scrollHeight;
}
$("chatSend").addEventListener("click",sendMsg);
$("chatIn").addEventListener("keydown",e=>{ if(e.key==="Enter") sendMsg(); });

// ===== ALARMAS =====
function addAlarm(){
  const time = $("alarmTime").value;
  const msg = $("alarmMsg").value.trim() || "¡Alarma!";
  if(!time){ showToast("⚠️ Selecciona una hora"); return; }
  callPy("addAlarm", time, msg);
  showToast("⏰ Alarma: "+time);
  $("alarmTime").value = "";
  $("alarmMsg").value = "";
  setTimeout(updateAlarmList, 500);
}
function deleteAlarm(i){ callPy("deleteAlarm", i); setTimeout(updateAlarmList, 500); }
function updateAlarmList(){ callPy("getAlarms"); }
window.updateAlarmsUI = function(json){
  const alarms = JSON.parse(json);
  const list = $("alarmList");
  list.innerHTML = "";
  if(!alarms.length){ list.innerHTML = '<div style="padding:14px;text-align:center;color:#64748b;font-size:10px;">Sin alarmas</div>'; return; }
  alarms.forEach((al,i)=>{
    const el = document.createElement("div");
    el.className = "al-item";
    el.innerHTML = `<span class="al-time">${al.time}</span><span class="al-msg">${al.message}</span><button class="al-del" onclick="deleteAlarm(${i})">✕</button>`;
    list.appendChild(el);
  });
};

// ===== INIT =====
loadAvatars();
setInterval(loadAvatars, 10000);
loadAvatar(getHash() || "ania.glb");
setTimeout(updateAlarmList, 1000);
renderTasks();
// Auto-refresh USB cada 5 seg
setInterval(()=>{ if($("usbPanel").classList.contains("show")) refreshUsb(); }, 5000);
</script>
</body>
</html>
'''

# ========== UTILIDADES PYTHON ==========
def log(msg): print(f"[ANIA] {msg}")

def ensure_html():
    os.makedirs(STATIC_DIR, exist_ok=True)
    os.makedirs(AVATAR_DIR, exist_ok=True)
    with open(DESKTOP_HTML, "w", encoding="utf-8") as f:
        f.write(HTML)
    log(f"HTML creado: {DESKTOP_HTML}")

def scan_avatar():
    avs=[]
    if os.path.isdir(AVATAR_DIR):
        for r,_,fs in os.walk(AVATAR_DIR):
            for f in fs:
                if f.lower().endswith(".glb"):
                    avs.append(os.path.relpath(os.path.join(r,f), AVATAR_DIR).replace("\\","/"))
    if "ania.glb" in avs: return "ania.glb"
    return avs[0] if avs else "ania.glb"

def server_ready():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/api/status", timeout=0.6) as r:
            return r.getcode()==200
    except: return False

def start_server():
    global server_process, own_server
    if server_ready():
        log("Servidor ya activo"); return True
    if not os.path.isfile(SERVER_SCRIPT):
        log("Sin ania_server.py"); return False
    log("Iniciando servidor...")
    kwargs={"cwd":BASE_DIR,"stdout":subprocess.DEVNULL,"stderr":subprocess.DEVNULL,"stdin":subprocess.DEVNULL}
    if os.name=="nt": kwargs["creationflags"]=getattr(subprocess,"CREATE_NO_WINDOW",0)
    server_process=subprocess.Popen([sys.executable, SERVER_SCRIPT], **kwargs)
    own_server=True
    for _ in range(50):
        if server_ready(): log("Servidor listo"); return True
        if server_process.poll() is not None: break
        time.sleep(0.4)
    log("Servidor no respondió")
    return False

def stop_server():
    global server_process
    if server_process and own_server:
        try: server_process.terminate(); server_process.wait(timeout=3)
        except: pass
    server_process=None

def local_tts(text):
    if not text: return
    def worker():
        try:
            if os.path.isfile(PIPER_EXE) and PIPER_MODEL:
                os.makedirs(TEMP_DIR, exist_ok=True)
                out=os.path.join(TEMP_DIR, f"tts_{int(time.time()*1000)}.wav")
                cmd=[PIPER_EXE,"--model",PIPER_MODEL,"--output_file",out,"--length_scale","1.05"]
                proc=subprocess.run(cmd, input=text.encode("utf-8"), capture_output=True, timeout=30)
                if proc.returncode==0 and os.path.exists(out) and os.path.getsize(out)>300:
                    if os.name=="nt":
                        import winsound
                        winsound.PlaySound(out, winsound.SND_FILENAME)
                    try: os.remove(out)
                    except: pass
                    return
        except Exception as e:
            log(f"TTS Piper error: {e}")
        try:
            import pyttsx3
            eng=pyttsx3.init()
            eng.say(text); eng.runAndWait()
        except Exception as e:
            log(f"TTS pyttsx3 error: {e}")
    threading.Thread(target=worker, daemon=True).start()

def open_avatar_folder():
    try:
        if os.name=="nt": os.startfile(AVATAR_DIR)
        elif sys.platform=="darwin": subprocess.Popen(["open", AVATAR_DIR])
        else: subprocess.Popen(["xdg-open", AVATAR_DIR])
    except Exception as e:
        log(f"Error abriendo carpeta: {e}")

def open_system_app(app_name):
    try:
        apps = {
            "browser": "start msedge" if os.name=="nt" else "xdg-open https://google.com",
            "calc": "calc.exe" if os.name=="nt" else "gnome-calculator",
            "notepad": "notepad.exe" if os.name=="nt" else "gedit",
            "explorer": "explorer.exe" if os.name=="nt" else "nautilus",
        }
        cmd = apps.get(app_name, "")
        if cmd:
            if os.name=="nt": subprocess.Popen(cmd, shell=True)
            else: subprocess.Popen(cmd.split())
    except Exception as e:
        log(f"Error abriendo app: {e}")

def say_current_time():
    now = datetime.now()
    h, m = now.hour, now.minute
    if h == 0: base, period = "las doce", "de la noche"
    elif h == 1: base, period = "la una", "de la madrugada"
    elif h == 12: base, period = "las doce", "del mediodía"
    elif h < 12: base, period = f"las {h}", "de la mañana"
    else:
        h12 = h - 12
        base = "la una" if h12 == 1 else f"las {h12}"
        period = "de la tarde" if h < 21 else "de la noche"
    if m == 0: text = f"Son {base} {period}"
    elif m == 1: text = f"Son {base} y un minuto {period}"
    elif m == 15: text = f"Son {base} y cuarto {period}"
    elif m == 30: text = f"Son {base} y media {period}"
    else: text = f"Son {base} y {m} minutos {period}"
    local_tts(text)

def announce_hour_loop():
    global last_hour_announced
    while True:
        now = datetime.now()
        if now.minute == 0 and now.hour != last_hour_announced:
            last_hour_announced = now.hour
            say_current_time()
        time.sleep(30)

# ========== STT ROBUSTO ==========
def listen_for_commands(webview_ref):
    try:
        from vosk import Model, KaldiRecognizer
        import pyaudio
    except ImportError:
        log("[STT] Vosk/PyAudio no instalado - voz desactivada")
        return
    if not os.path.isdir(VOSK_MODEL_DIR):
        log(f"[STT] Modelo no encontrado: {VOSK_MODEL_DIR}")
        return
    
    try:
        model = Model(VOSK_MODEL_DIR)
        rec = KaldiRecognizer(model, 16000)
    except Exception as e:
        log(f"[STT] Error cargando modelo Vosk: {e}")
        return
    
    p = None
    stream = None
    try:
        p = pyaudio.PyAudio()
        # Intentar varios dispositivos de audio
        opened = False
        for i in range(p.get_device_count()):
            try:
                info = p.get_device_info_by_index(i)
                if info.get('maxInputChannels', 0) > 0:
                    stream = p.open(
                        format=pyaudio.paInt16,
                        channels=1,
                        rate=16000,
                        input=True,
                        input_device_index=i,
                        frames_per_buffer=8000
                    )
                    log(f"[STT] 🎤 Micro abierto: #{i} ({info.get('name', '?')})")
                    opened = True
                    break
            except Exception:
                continue
        
        if not opened:
            log("[STT] ❌ No se pudo abrir ningún micrófono. STT desactivado.")
            log("[STT] 💡 Sugerencia: verifica que haya un micrófono conectado y con permisos.")
            return
        
        stream.start_stream()
        log("[STT] 👂 Escuchando 'Ania'...")
        last_wake = 0
        
        while True:
            try:
                data = stream.read(4000, exception_on_overflow=False)
                if rec.AcceptWaveform(data):
                    result = json.loads(rec.Result())
                    text = result.get('text', '').lower()
                    if ('ania' in text or 'anya' in text) and time.time() - last_wake > 5:
                        last_wake = time.time()
                        local_tts("¿En qué puedo ayudarte?")
                    elif time.time() - last_wake < 10:
                        if 'hora' in text: say_current_time()
                        elif 'hola' in text or 'saluda' in text:
                            local_tts("¡Hola! Soy Ania.")
                        elif HAS_PC_CONTROL:
                            try:
                                res = pc_control.process_command(text)
                                if res.get('ok'):
                                    local_tts(res.get('msg','Hecho').replace('✅','').replace('❌',''))
                            except Exception:
                                pass
            except IOError as e:
                if "Unanticipated host error" in str(e) or "Input overflowed" in str(e):
                    log(f"[STT] Buffer overflow, reintentando...")
                    time.sleep(0.5)
                    continue
                else:
                    log(f"[STT] Error IO: {e}")
                    time.sleep(1)
            except Exception as e:
                log(f"[STT] Error loop: {e}")
                time.sleep(1)
    
    except OSError as e:
        if "-9999" in str(e):
            log("[STT] ❌ Error -9999: No se pudo abrir el sistema de audio.")
            log("[STT] 💡 Causas posibles:")
            log("     • No hay micrófono conectado")
            log("     • Otro programa está usando el micro (Zoom, Discord, etc.)")
            log("     • Permisos de micrófono denegados en Windows")
            log("[STT] El resto del programa sigue funcionando normalmente.")
        else:
            log(f"[STT] Error OSError: {e}")
    except Exception as e:
        log(f"[STT] Error general: {e}")
    finally:
        try:
            if stream:
                stream.stop_stream()
                stream.close()
        except: pass
        try:
            if p:
                p.terminate()
        except: pass

# ========== MAIN ==========
def main():
    try:
        from PyQt5.QtCore import Qt, QUrl, QObject, pyqtSlot, QTimer
        from PyQt5.QtGui import QColor
        from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QSizePolicy
        from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEnginePage, QWebEngineSettings
        from PyQt5.QtWebChannel import QWebChannel
    except Exception as e:
        log("Falta PyQt5 o PyQtWebEngine")
        log(f"Error: {e}")
        return

    ensure_html()
    avatar=scan_avatar()
    log(f"Avatar: {avatar}")
    log(f"pc_control: {'OK' if HAS_PC_CONTROL else 'NO DISPONIBLE'}")
    log(f"psutil: {'OK' if HAS_PSUTIL else 'NO DISPONIBLE'}")
    start_server()

    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    screen = app.primaryScreen()
    screen_geo = screen.availableGeometry()
    screen_w = screen_geo.width()
    screen_h = screen_geo.height()

    # Referencia global a la ventana webview para el radar
    _webview_ref = {"view": None}

    class PyBridge(QObject):
        @pyqtSlot(str)
        def speak(self, text): local_tts(text)
        @pyqtSlot()
        def openFolder(self): open_avatar_folder()
        @pyqtSlot()
        def sayTime(self): say_current_time()
        @pyqtSlot(str)
        def openApp(self, app_name): open_system_app(app_name)
        @pyqtSlot(str, str)
        def addAlarm(self, time_str, message):
            global alarms
            alarms.append({"time": time_str, "message": message})
        @pyqtSlot(int)
        def deleteAlarm(self, index):
            global alarms
            if 0 <= index < len(alarms): alarms.pop(index)
        @pyqtSlot()
        def getAlarms(self): pass

        # ===== PC CONTROL =====
        @pyqtSlot(str, result=str)
        def pcCommand(self, text):
            if not HAS_PC_CONTROL: return "NOT_COMMAND"
            text = text.strip()
            if not text: return "NOT_COMMAND"
            try:
                res = pc_control.process_chat_command(text)
                if res: return res
            except Exception: pass
            try:
                lowered = text.lower()
                cmd_keywords = ['abre','abrir','cierra','cerrar','apagar','reiniciar','suspender','bloquear','hora','fecha','buscar']
                if any(lowered.startswith(k) for k in cmd_keywords):
                    r = pc_control.process_command(text)
                    if r.get('ok'): return r.get('msg', 'Hecho')
            except Exception: pass
            return "NOT_COMMAND"

        @pyqtSlot(str)
        def powerAction(self, action): power_action(action)

        @pyqtSlot(result=str)
        def getSystemInfo(self): return get_system_info()

        # ===== USB NEGOCIO =====
        @pyqtSlot(result=str)
        def getUsbDrives(self):
            """Devuelve todas las unidades externas con dueño/alias registrados."""
            drives = get_all_external_drives()
            data = load_usb_data()
            for d in drives:
                serial = d['serial']
                if serial in data['memorias']:
                    m = data['memorias'][serial]
                    d['owner'] = m.get('dueno', 'Anónimo')
                    d['alias'] = m.get('alias', '')
                else:
                    d['owner'] = ''
                    d['alias'] = ''
            return json.dumps(drives, ensure_ascii=False)

        @pyqtSlot(result=str)
        def getUsbSummary(self):
            hist = load_usb_history()
            hoy = datetime.now().date().isoformat()
            today_regs = [r for r in hist if r.get('fecha','').startswith(hoy)]
            today_gb = sum(r.get('gb_copiados', 0) for r in today_regs)
            today_money = sum(r.get('precio', 0) for r in today_regs)
            total_money = sum(r.get('precio', 0) for r in hist)
            return json.dumps({
                "today_gb": round(today_gb, 2),
                "today_money": round(today_money, 2),
                "total_money": round(total_money, 2),
                "total_copies": len(hist)
            }, ensure_ascii=False)

        @pyqtSlot(result=str)
        def getUsbHistory(self):
            hist = load_usb_history()
            return json.dumps(hist, ensure_ascii=False)

        @pyqtSlot(str, str, str)
        def setUsbIdentity(self, serial, owner, alias):
            """Guarda dueño y alias para una memoria (llamado desde modal JS)."""
            data = load_usb_data()
            now_iso = datetime.now().isoformat()
            if serial not in data['memorias']:
                data['memorias'][serial] = {
                    'id': f"MEM_{int(time.time())}",
                    'nombre': alias or f"USB_{serial[:6]}",
                    'alias': alias or '',
                    'dueno': owner or 'Cliente Anónimo',
                    'serial': serial,
                    'primera_vez': now_iso,
                    'ultima_vez': now_iso,
                    'veces': 0,
                    'gb_total': 0.0,
                    'ingresos': 0.0
                }
            else:
                data['memorias'][serial]['dueno'] = owner or 'Cliente Anónimo'
                data['memorias'][serial]['alias'] = alias or ''
                data['memorias'][serial]['nombre'] = alias or data['memorias'][serial].get('nombre', '')
                data['memorias'][serial]['ultima_vez'] = now_iso
            save_usb_data(data)
            log(f"[USB] Identidad guardada: {alias} → {owner} (serial: {serial[:8]})")
            # Marcar como conocida en el radar
            if hasattr(self, '_radar_ref') and self._radar_ref:
                self._radar_ref.register_known_serial(serial)

        @pyqtSlot()
        def pauseRadar(self):
            global _internal_copy_active
            _internal_copy_active = True
            if hasattr(self, '_radar_ref') and self._radar_ref:
                self._radar_ref.pause()
            # Actualizar UI
            if _webview_ref['view']:
                try: _webview_ref['view'].page().runJavaScript("updateRadarStatus(false)")
                except: pass

        @pyqtSlot()
        def resumeRadar(self):
            global _internal_copy_active
            _internal_copy_active = False
            if hasattr(self, '_radar_ref') and self._radar_ref:
                self._radar_ref.resume()
            if _webview_ref['view']:
                try: _webview_ref['view'].page().runJavaScript("updateRadarStatus(true)")
                except: pass

        # ===== NOTAS =====
        @pyqtSlot(str, result=str)
        def saveNote(self, text):
            notes = load_notes()
            notes.insert(0, {"text": text, "date": datetime.now().strftime("%Y-%m-%d %H:%M")})
            try:
                with open(NOTES_FILE, 'w', encoding='utf-8') as f:
                    json.dump(notes, f, ensure_ascii=False, indent=2)
            except Exception: pass
            return json.dumps(notes, ensure_ascii=False)

        @pyqtSlot(result=str)
        def getNotes(self):
            return json.dumps(load_notes(), ensure_ascii=False)

        # ===== MEMORIA =====
        @pyqtSlot(result=str)
        def getMemoryStats(self): return get_memory_stats()

        @pyqtSlot(str)
        def rememberFact(self, fact): remember_fact(fact)

        @pyqtSlot()
        def clearMemory(self):
            try:
                req = urllib.request.Request("http://127.0.0.1:8080/api/brain/clear",
                                             data=b"{}", headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=3)
            except Exception: pass

    bridge = PyBridge()

    # ===== CALLBACKS DEL RADAR =====
    def on_copy_finished(drive_info, gb, precio):
        """Callback cuando termina una copia externa o interna."""
        serial = drive_info['serial']
        data = load_usb_data()
        dueno = "Cliente Anónimo"
        nombre = drive_info.get('nombre_vol', 'Desconocida')
        if serial in data['memorias']:
            m = data['memorias'][serial]
            dueno = m.get('dueno', 'Cliente Anónimo')
            nombre = m.get('alias') or m.get('nombre', nombre)
        
        # Detectar si fue copia interna (pausada) o externa
        es_interna = _internal_copy_active
        
        registro = {
            'nombre_memoria': nombre,
            'dueno': dueno,
            'unidad': drive_info['letra'],
            'serial': serial,
            'gb_copiados': gb,
            'precio': precio,
            'fecha': datetime.now().isoformat(),
            'hora': datetime.now().strftime("%H:%M:%S"),
            'tipo_drive': drive_info.get('tipo', ''),
            'estado': 'Interno' if es_interna else 'Externo'
        }
        
        # Guardar historial
        hist = load_usb_history()
        hist.append(registro)
        # Mantener últimos 1000
        if len(hist) > 1000:
            hist = hist[-1000:]
        save_usb_history(hist)
        
        # Actualizar estadísticas de la memoria
        if serial in data['memorias']:
            m = data['memorias'][serial]
            m['veces'] = m.get('veces', 0) + 1
            m['gb_total'] = round(m.get('gb_total', 0) + gb, 2)
            m['ingresos'] = round(m.get('ingresos', 0) + precio, 2)
            m['ultima_vez'] = datetime.now().isoformat()
            save_usb_data(data)
        
        tipo_log = "INTERNA" if es_interna else "EXTERNA"
        log(f"[USB] 💾 Copia {tipo_log} completada: {nombre} ({dueno}) → {gb}GB → ${precio}")
        
        # Notificar al JS (toast + voz)
        if _webview_ref['view']:
            try:
                payload = json.dumps({
                    "nombre_memoria": nombre,
                    "dueno": dueno,
                    "gb": gb,
                    "precio": precio,
                    "interna": es_interna
                }, ensure_ascii=False)
                js = f"notifyUsbCopyFinished({json.dumps(payload)})"
                _webview_ref['view'].page().runJavaScript(js)
            except Exception as e:
                log(f"[USB] Error notificando JS: {e}")

    def on_new_drive(drive_info):
        """Callback cuando se conecta una memoria nueva (no registrada)."""
        serial = drive_info['serial']
        data = load_usb_data()
        if serial in data['memorias']:
            # Ya existe, no pedir nombre
            bridge._radar_ref.register_known_serial(serial)
            return
        
        log(f"[USB] 🆕 Nueva memoria detectada: {drive_info['letra']} ({drive_info.get('nombre_vol', '?')})")
        
        # Mostrar modal al JS
        if _webview_ref['view']:
            try:
                payload = json.dumps(drive_info, ensure_ascii=False)
                js = f"showNewUsbModal({json.dumps(payload)})"
                _webview_ref['view'].page().runJavaScript(js)
            except Exception as e:
                log(f"[USB] Error mostrando modal: {e}")

    class TitleBar(QFrame):
        def __init__(self, win):
            super().__init__()
            self.win=win; self._drag=None
            self.setFixedHeight(24)
            self.setStyleSheet("QFrame { background-color:rgba(15,23,42,220); border-bottom:1px solid rgba(34,211,238,90); }")
            lay=QHBoxLayout(self); lay.setContentsMargins(8,0,8,0); lay.setSpacing(6)
            dot=QLabel("●"); dot.setStyleSheet("color:#22d3ee; font-size:9px;")
            title=QLabel("ANIA 3D PRO"); title.setStyleSheet("color:#e5e7eb; font-size:10px; font-weight:600;")
            cb=QPushButton("✕"); cb.setFixedSize(20,16); cb.setCursor(Qt.PointingHandCursor)
            cb.setStyleSheet("""
                QPushButton { background:transparent; color:#94a3b8; border:none; border-radius:4px; font-size:11px; font-weight:600; }
                QPushButton:hover { background:rgba(239,68,68,120); color:#fca5a5; }
            """)
            cb.clicked.connect(win.close)
            lay.addWidget(dot); lay.addWidget(title); lay.addStretch(1); lay.addWidget(cb)
        def mousePressEvent(self,e):
            if e.button()==Qt.LeftButton:
                self._drag=e.globalPos()-self.win.frameGeometry().topLeft(); e.accept()
        def mouseMoveEvent(self,e):
            if self._drag and e.buttons()&Qt.LeftButton:
                self.win.move(e.globalPos()-self._drag); e.accept()
        def mouseReleaseEvent(self,e): self._drag=None

    class MainWindow(QWidget):
        def __init__(self, url):
            super().__init__()
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.resize(260, 320)
            win_w, win_h = 260, 320
            x = screen_w - win_w - 20
            y = screen_h - win_h - 20
            self.move(x, y)
            self.setMinimumSize(160, 200)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            lay=QVBoxLayout(self); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
            self.tb=TitleBar(self); lay.addWidget(self.tb)
            self.view=QWebEngineView()
            self.page=QWebEnginePage(self)
            try: self.page.setBackgroundColor(QColor(0,0,0,0))
            except: pass
            self.view.setPage(self.page)
            s=self.view.settings()
            for n in ["WebGLEnabled","JavascriptEnabled","LocalStorageEnabled","Accelerated2dCanvasEnabled","LocalContentCanAccessRemoteUrls"]:
                a=getattr(QWebEngineSettings,n,None)
                if a:
                    try: s.setAttribute(a,True)
                    except: pass
            self.view.setStyleSheet("background:transparent;")
            self.channel = QWebChannel(self.page)
            self.channel.registerObject("bridge", bridge)
            self.page.setWebChannel(self.channel)
            lay.addWidget(self.view)
            self.view.load(QUrl(url))
            self.alarm_timer = QTimer()
            self.alarm_timer.timeout.connect(self.check_alarms)
            self.alarm_timer.start(30000)
        def check_alarms(self):
            global alarms
            now = datetime.now()
            current_time = now.strftime("%H:%M")
            for alarm in alarms[:]:
                if alarm["time"] == current_time:
                    log(f"⏰ Alarma: {alarm['message']}")
                    local_tts(f"¡Alarma! {alarm['message']}")
                    alarms.remove(alarm)
                    alarms_json = json.dumps(alarms)
                    self.view.page().runJavaScript(f"updateAlarmsUI('{alarms_json}')")
        def closeEvent(self,e):
            stop_server(); e.accept()

    url=f"http://127.0.0.1:8080/static/desktop_avatar.html#{avatar}"
    log(f"Abriendo: {url}")
    win=MainWindow(url)
    _webview_ref['view'] = win.view
    win.show()

    # ===== INICIAR RADAR DE COPIAS =====
    radar = CopyRadar(on_copy_finished, on_new_drive, log)
    bridge._radar_ref = radar
    
    # Marcar como conocidas las memorias ya registradas
    data = load_usb_data()
    for serial in data['memorias'].keys():
        radar.register_known_serial(serial)
    
    radar.start()

    threading.Thread(target=listen_for_commands, args=(win.view,), daemon=True).start()
    threading.Thread(target=announce_hour_loop, daemon=True).start()

    log("="*60)
    log("ANIA 3D PRO v7 - Asistente Ejecutiva + Kalm-USB")
    log("="*60)
    log("✓ Fix avatar negro (offline)")
    log("✓ Control PC por chat y voz")
    log("✓ Negocio USB con dueños + radar universal")
    log("✓ Detecta: USB, MicroSD, HDD externos")
    log("✓ Detecta copias de CUALQUIER programa")
    log("✓ Modal al conectar memoria nueva")
    log("✓ Notificación de voz al terminar copia")
    log("✓ STT robusto con fallback multi-dispositivo")
    log("")
    log("CONTROLES:")
    log("  • Clic derecho: menú completo")
    log("  • Chat: '/abre chrome' o 'ania apagar pc'")
    log("  • Voz: di 'Ania abre word'")
    log("  • USB: conecta memoria, Ania pide nombre")
    log("  • Copias: Ania detecta y anuncia GB/precio/dueño")
    log("")
    sys.exit(app.exec_())

if __name__=="__main__":
    main()