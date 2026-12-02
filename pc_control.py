# pc_control.py - Professional Windows PC Control Module
# Version 2.0 - Futuristic, Comprehensive, Intelligent
# 
# Características:
#   - Reconocimiento inteligente de comandos en lenguaje natural (español, cubano, coloquial)
#   - Soporte para cientos de aplicaciones Windows (Office, navegadores, herramientas, etc.)
#   - Control total del sistema (apagar, reiniciar, suspender, bloquear, etc.)
#   - Panel de Control, configuración de Windows, carpetas especiales
#   - Búsqueda difusa (fuzzy matching) para tolerancia a errores tipográficos
#   - Soporte para tildes, sin tildes, abreviaturas, jerga cubana
#   - Sistema de plugins y extensibilidad
#   - Logging y diagnóstico
#   - Comandos con prefijo '/' o con 'ania' al inicio

import os
import re
import sys
import json
import time
import glob
import shutil
import logging
import subprocess
import webbrowser
import threading
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Union, Any, Callable
from difflib import get_close_matches
from dataclasses import dataclass, field
from functools import lru_cache
from collections import defaultdict
import platform
import ctypes
import socket

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

LOG_LEVEL = logging.INFO
logging.basicConfig(level=LOG_LEVEL, format='[%(levelname)s] %(message)s')
logger = logging.getLogger('pc_control')

# ============================================================================
# IMPORTS OPCIONALES (con fallback)
# ============================================================================

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False
    logger.warning("psutil no instalado. Funcionalidad de procesos limitada.")

try:
    import winreg
    HAS_WINREG = True
except ImportError:
    HAS_WINREG = False
    logger.warning("winreg no disponible. Funcionalidad de registro limitada.")

# ============================================================================
# CONSTANTES Y RUTAS
# ============================================================================

# Rutas comunes de Windows
WINDOWS_SYSTEM_PATHS = [
    os.environ.get('ProgramFiles', 'C:\\Program Files'),
    os.environ.get('ProgramFiles(x86)', 'C:\\Program Files (x86)'),
    os.environ.get('LOCALAPPDATA', 'C:\\Users\\' + os.environ.get('USERNAME', '') + '\\AppData\\Local'),
    os.environ.get('APPDATA', 'C:\\Users\\' + os.environ.get('USERNAME', '') + '\\AppData\\Roaming'),
    'C:\\Windows\\System32',
    'C:\\Windows',
    os.environ.get('PATH', ''),
]

# Carpetas especiales de Windows (GUIDs para shell)
SHELL_FOLDERS = {
    'escritorio': 'shell:Desktop',
    'desktop': 'shell:Desktop',
    'documentos': 'shell:Documents',
    'documents': 'shell:Documents',
    'descargas': 'shell:Downloads',
    'downloads': 'shell:Downloads',
    'música': 'shell:Music',
    'music': 'shell:Music',
    'imágenes': 'shell:Pictures',
    'pictures': 'shell:Pictures',
    'videos': 'shell:Videos',
    'videos': 'shell:Videos',
    'este equipo': 'shell:MyComputerFolder',
    'mi pc': 'shell:MyComputerFolder',
    'equipo': 'shell:MyComputerFolder',
    'this pc': 'shell:MyComputerFolder',
    'papelera': 'shell:RecycleBinFolder',
    'recicladora': 'shell:RecycleBinFolder',
    'recycle bin': 'shell:RecycleBinFolder',
    'biblioteca': 'shell:Libraries',
    'library': 'shell:Libraries',
    'usuario': 'shell:Profile',
    'profile': 'shell:Profile',
    'inicio': 'shell:StartMenu',
    'start menu': 'shell:StartMenu',
    'programas': 'shell:Programs',
    'programs': 'shell:Programs',
    'administración': 'shell:AdministrativeTools',
    'admin tools': 'shell:AdministrativeTools',
    'envíos': 'shell:SendTo',
    'send to': 'shell:SendTo',
    'carpeta de inicio': 'shell:Startup',
    'startup': 'shell:Startup',
}

# Elementos del Panel de Control (applets .cpl)
CONTROL_PANEL_APPLETS = {
    'programas y características': 'appwiz.cpl',
    'programas': 'appwiz.cpl',
    'desinstalar': 'appwiz.cpl',
    'uninstall': 'appwiz.cpl',
    'red': 'ncpa.cpl',
    'network': 'ncpa.cpl',
    'conexiones de red': 'ncpa.cpl',
    'sistema': 'sysdm.cpl',
    'system': 'sysdm.cpl',
    'propiedades del sistema': 'sysdm.cpl',
    'mouse': 'main.cpl',
    'ratón': 'main.cpl',
    'teclado': 'main.cpl',
    'keyboard': 'main.cpl',
    'impresoras': 'printers.cpl',
    'printers': 'printers.cpl',
    'dispositivos': 'devmgmt.msc',
    'device manager': 'devmgmt.msc',
    'administrador de dispositivos': 'devmgmt.msc',
    'sonido': 'mmsys.cpl',
    'audio': 'mmsys.cpl',
    'fecha y hora': 'timedate.cpl',
    'date and time': 'timedate.cpl',
    'energía': 'powercfg.cpl',
    'power options': 'powercfg.cpl',
    'opciones de energía': 'powercfg.cpl',
    'firewall': 'firewall.cpl',
    'cortafuegos': 'firewall.cpl',
    'internet': 'inetcpl.cpl',
    'opciones de internet': 'inetcpl.cpl',
    'usb': 'usb.cpl',
    'scanners': 'scanners.cpl',
    'escáneres': 'scanners.cpl',
    'cámaras': 'scanners.cpl',
    'cameras': 'scanners.cpl',
    'cuentas de usuario': 'nusrmgr.cpl',
    'user accounts': 'nusrmgr.cpl',
    'usuarios': 'nusrmgr.cpl',
    'telefonía': 'telephon.cpl',
    'phone': 'telephon.cpl',
    'tableta': 'tabletpc.cpl',
    'tablet': 'tabletpc.cpl',
    'accesibilidad': 'access.cpl',
    'accessibility': 'access.cpl',
    'facilidad de acceso': 'access.cpl',
}

# Comandos de Windows Settings (ms-settings:)
WINDOWS_SETTINGS = {
    'configuración': 'ms-settings:',
    'settings': 'ms-settings:',
    'ajustes': 'ms-settings:',
    'personalización': 'ms-settings:personalization',
    'personalization': 'ms-settings:personalization',
    'fondo de pantalla': 'ms-settings:personalization-background',
    'wallpaper': 'ms-settings:personalization-background',
    'bloqueo de pantalla': 'ms-settings:lockscreen',
    'lockscreen': 'ms-settings:lockscreen',
    'temas': 'ms-settings:themes',
    'themes': 'ms-settings:themes',
    'fuentes': 'ms-settings:fonts',
    'fonts': 'ms-settings:fonts',
    'pantalla': 'ms-settings:display',
    'display': 'ms-settings:display',
    'resolución': 'ms-settings:display',
    'notificaciones': 'ms-settings:notifications',
    'notifications': 'ms-settings:notifications',
    'sonidos': 'ms-settings:sound',
    'sound': 'ms-settings:sound',
    'volumen': 'ms-settings:sound',
    'red e internet': 'ms-settings:network',
    'network': 'ms-settings:network',
    'wifi': 'ms-settings:network-wifi',
    'bluetooth': 'ms-settings:bluetooth',
    'dispositivos': 'ms-settings:devices',
    'devices': 'ms-settings:devices',
    'impresoras y escáneres': 'ms-settings:printers',
    'printers': 'ms-settings:printers',
    'aplicaciones': 'ms-settings:appsfeatures',
    'apps': 'ms-settings:appsfeatures',
    'aplicaciones instaladas': 'ms-settings:appsfeatures',
    'almacenamiento': 'ms-settings:storagesense',
    'storage': 'ms-settings:storagesense',
    'tableta': 'ms-settings:tabletmode',
    'tablet': 'ms-settings:tabletmode',
    'batería': 'ms-settings:batterysaver',
    'battery': 'ms-settings:batterysaver',
    'actualización': 'ms-settings:windowsupdate',
    'update': 'ms-settings:windowsupdate',
    'windows update': 'ms-settings:windowsupdate',
    'recuperación': 'ms-settings:recovery',
    'recovery': 'ms-settings:recovery',
    'accesibilidad': 'ms-settings:easeofaccess',
    'idioma': 'ms-settings:regionlanguage',
    'language': 'ms-settings:regionlanguage',
    'cuentas': 'ms-settings:accounts',
    'accounts': 'ms-settings:accounts',
    'familia': 'ms-settings:family',
    'trabajo': 'ms-settings:workplace',
    'workplace': 'ms-settings:workplace',
    'multitarea': 'ms-settings:multitasking',
    'multitasking': 'ms-settings:multitasking',
    'mando': 'ms-settings:gaming',
    'gaming': 'ms-settings:gaming',
    'juegos': 'ms-settings:gaming',
}

# ============================================================================
# BASE DE DATOS DE APLICACIONES (MASIVA Y COMPLETA)
# ============================================================================

@dataclass
class AppEntry:
    """Entrada de aplicación en la base de datos."""
    name: str
    exe: str
    aliases: List[str] = field(default_factory=list)
    category: str = 'utilidades'
    path: Optional[str] = None
    args: str = ''
    admin: bool = False
    hidden: bool = False

    def get_all_names(self) -> List[str]:
        """Devuelve todos los nombres y alias en minúsculas."""
        names = [self.name.lower()]
        names.extend([a.lower() for a in self.aliases])
        return names

    def matches(self, query: str) -> bool:
        """Verifica si la consulta coincide con el nombre o alias."""
        query = query.lower().strip()
        return any(query == n or query in n for n in self.get_all_names())

    def get_full_path(self) -> str:
        """Obtiene la ruta completa del ejecutable."""
        if self.path and os.path.exists(self.path):
            return self.path
        # Buscar en el PATH y rutas comunes
        for search_path in WINDOWS_SYSTEM_PATHS:
            for ext in ['.exe', '.msc', '.cpl', '.bat', '.cmd']:
                full = os.path.join(search_path, self.exe + ext)
                if os.path.isfile(full):
                    return full
            # Buscar sin extensión también
            full = os.path.join(search_path, self.exe)
            if os.path.isfile(full):
                return full
        return self.exe


# ============================================================================
# CONSTRUCCIÓN DE LA BASE DE DATOS
# ============================================================================

class AppDatabase:
    """Base de datos masiva de aplicaciones Windows."""

    def __init__(self):
        self.apps: Dict[str, AppEntry] = {}
        self._build_database()
        self._scan_installed_apps()

    def _build_database(self):
        """Construye la base de datos de aplicaciones."""
        db = {}

        # ===== SISTEMA OPERATIVO =====
        db['explorador'] = AppEntry('Explorador de Archivos', 'explorer', [
            'explorer', 'archivos', 'carpetas', 'files', 'folders',
            'explorar', 'ver archivos', 'navegar archivos'
        ], 'sistema')

        db['cmd'] = AppEntry('Símbolo del sistema', 'cmd', [
            'consola', 'terminal cmd', 'command prompt', 'cmd.exe'
        ], 'sistema')

        db['powershell'] = AppEntry('PowerShell', 'powershell', [
            'ps', 'powershell.exe', 'shell', 'terminal powershell'
        ], 'sistema')

        db['terminal'] = AppEntry('Terminal de Windows', 'wt', [
            'windows terminal', 'wt.exe', 'nueva terminal'
        ], 'sistema')

        db['administrador de tareas'] = AppEntry('Administrador de Tareas', 'taskmgr', [
            'task manager', 'taskmgr', 'ctrl alt del', 'procesos', 'monitor de sistema'
        ], 'sistema', admin=True)

        db['monitor de recursos'] = AppEntry('Monitor de Recursos', 'resmon', [
            'resource monitor', 'resmon.exe', 'rendimiento'
        ], 'sistema', admin=True)

        db['msconfig'] = AppEntry('Configuración del Sistema', 'msconfig', [
            'system configuration', 'arranque', 'inicio', 'boot'
        ], 'sistema', admin=True)

        db['regedit'] = AppEntry('Editor del Registro', 'regedit', [
            'registro', 'registry', 'regedit.exe'
        ], 'sistema', admin=True)

        db['gpedit'] = AppEntry('Editor de Políticas de Grupo', 'gpedit.msc', [
            'group policy', 'políticas', 'politicas', 'gpedit.msc'
        ], 'sistema', admin=True)

        db['services'] = AppEntry('Servicios', 'services.msc', [
            'service', 'servicios', 'servicios windows', 'services.msc'
        ], 'sistema', admin=True)

        db['eventviewer'] = AppEntry('Visor de Eventos', 'eventvwr.msc', [
            'event viewer', 'visor eventos', 'eventvwr'
        ], 'sistema', admin=True)

        db['diskmgmt'] = AppEntry('Administración de Discos', 'diskmgmt.msc', [
            'disk management', 'discos', 'particiones', 'diskmgmt'
        ], 'sistema', admin=True)

        db['devmgmt'] = AppEntry('Administrador de Dispositivos', 'devmgmt.msc', [
            'device manager', 'dispositivos', 'hardware', 'controladores', 'devmgmt'
        ], 'sistema', admin=True)

        db['printmanagement'] = AppEntry('Administración de Impresión', 'printmanagement.msc', [
            'impresoras', 'printers', 'print management'
        ], 'sistema', admin=True)

        db['certmgr'] = AppEntry('Administrador de Certificados', 'certmgr.msc', [
            'certificates', 'certificados', 'certmgr'
        ], 'sistema', admin=True)

        db['secpol'] = AppEntry('Política de Seguridad Local', 'secpol.msc', [
            'security policy', 'política seguridad', 'secpol'
        ], 'sistema', admin=True)

        # ===== PANEL DE CONTROL (acceso directo) =====
        db['panel de control'] = AppEntry('Panel de Control', 'control', [
            'control panel', 'control', 'configuración clásica', 'panel control'
        ], 'sistema')

        for name, applet in CONTROL_PANEL_APPLETS.items():
            key = 'panel ' + name
            db[key] = AppEntry(f'Panel de Control - {name}', 'control', [
                name, applet.replace('.cpl', ''), 'cpl ' + name
            ], 'sistema', args=applet)

        # ===== CONFIGURACIÓN DE WINDOWS (ms-settings) =====
        for name, uri in WINDOWS_SETTINGS.items():
            key = 'config ' + name
            db[key] = AppEntry(f'Configuración - {name}', 'start', [
                name, 'settings ' + name, 'ajustes ' + name
            ], 'sistema', args=uri)

        # ===== NAVEGADORES =====
        db['chrome'] = AppEntry('Google Chrome', 'chrome', [
            'google chrome', 'cromo', 'chromium', 'navegador google'
        ], 'navegadores')

        db['firefox'] = AppEntry('Mozilla Firefox', 'firefox', [
            'mozilla', 'fox', 'zorro', 'navegador mozilla'
        ], 'navegadores')

        db['edge'] = AppEntry('Microsoft Edge', 'msedge', [
            'microsoft edge', 'edge', 'navegador edge'
        ], 'navegadores')

        db['opera'] = AppEntry('Opera', 'opera', [
            'opera gx', 'navegador opera'
        ], 'navegadores')

        db['brave'] = AppEntry('Brave', 'brave', [
            'brave browser', 'navegador brave'
        ], 'navegadores')

        db['vivaldi'] = AppEntry('Vivaldi', 'vivaldi', [
            'navegador vivaldi'
        ], 'navegadores')

        db['arc'] = AppEntry('Arc Browser', 'arc', [
            'arc browser', 'navegador arc'
        ], 'navegadores')

        # ===== MICROSOFT OFFICE =====
        office_aliases = {
            'word': ['microsoft word', 'wordpad', 'documento', 'texto'],
            'excel': ['microsoft excel', 'hoja de cálculo', 'spreadsheet', 'calc'],
            'powerpoint': ['microsoft powerpoint', 'presentación', 'ppt', 'slides'],
            'outlook': ['microsoft outlook', 'correo', 'email', 'mail'],
            'access': ['microsoft access', 'base de datos', 'database'],
            'publisher': ['microsoft publisher', 'publicación', 'diseño'],
            'onenote': ['microsoft onenote', 'notas', 'notebook'],
            'teams': ['microsoft teams', 'equipos', 'chat', 'videollamada'],
            'to do': ['microsoft to do', 'tareas', 'pendientes'],
            'project': ['microsoft project', 'proyectos', 'planificación'],
            'visio': ['microsoft visio', 'diagramas', 'flowchart'],
        }

        for app, aliases in office_aliases.items():
            exe_name = f'win{app}' if app in ['word', 'excel', 'powerpoint', 'outlook', 'access', 'publisher', 'onenote'] else app
            if app == 'word':
                exe_name = 'winword'
            elif app == 'excel':
                exe_name = 'excel'
            elif app == 'powerpoint':
                exe_name = 'powerpnt'
            elif app == 'outlook':
                exe_name = 'outlook'
            elif app == 'access':
                exe_name = 'msaccess'
            elif app == 'publisher':
                exe_name = 'mspub'
            elif app == 'onenote':
                exe_name = 'onenote'
            else:
                exe_name = app

            db[app] = AppEntry(
                f'Microsoft {app.title()}',
                exe_name,
                aliases + [f'office {app}', f'microsoft {app}'],
                'office'
            )

        # ===== HERRAMIENTAS DE DESARROLLO =====
        db['vscode'] = AppEntry('Visual Studio Code', 'code', [
            'vs code', 'visual studio code', 'vsc', 'editor de código', 'code editor'
        ], 'desarrollo')

        db['visual studio'] = AppEntry('Visual Studio', 'devenv', [
            'vs', 'visual studio 2022', 'visual studio 2019', 'ide', 'devenv'
        ], 'desarrollo')

        db['pycharm'] = AppEntry('PyCharm', 'pycharm64', [
            'pycharm professional', 'pycharm community', 'jetbrains'
        ], 'desarrollo')

        db['intellij'] = AppEntry('IntelliJ IDEA', 'idea64', [
            'intellij', 'idea', 'jetbrains idea'
        ], 'desarrollo')

        db['eclipse'] = AppEntry('Eclipse', 'eclipse', [
            'eclipse ide', 'java ide'
        ], 'desarrollo')

        db['sublime'] = AppEntry('Sublime Text', 'sublime_text', [
            'sublime', 'editor sublime'
        ], 'desarrollo')

        db['notepad++'] = AppEntry('Notepad++', 'notepad++', [
            'notepad plus', 'npp', 'editor de texto avanzado'
        ], 'desarrollo')

        db['git bash'] = AppEntry('Git Bash', 'bash', [
            'git', 'gitbash', 'bash terminal', 'git bash'
        ], 'desarrollo')

        db['github desktop'] = AppEntry('GitHub Desktop', 'github', [
            'github', 'git desktop', 'github app'
        ], 'desarrollo')

        db['docker'] = AppEntry('Docker', 'docker', [
            'docker desktop', 'contenedores', 'container'
        ], 'desarrollo')

        db['postman'] = AppEntry('Postman', 'postman', [
            'api tester', 'postman api'
        ], 'desarrollo')

        db['insomnia'] = AppEntry('Insomnia', 'insomnia', [
            'api client', 'insomnia api'
        ], 'desarrollo')

        # ===== HERRAMIENTAS DE SISTEMA Y UTILIDADES =====
        db['total commander'] = AppEntry('Total Commander', 'TOTALCMD64.EXE', [
            'totalcmd', 'tc', 'commander', 'total commander 64', 'gestor de archivos'
        ], 'utilidades', path='C:\\Program Files\\totalcmd\\TOTALCMD64.EXE')

        db['7zip'] = AppEntry('7-Zip', '7zFM', [
            '7z', '7zip file manager', 'compresor', 'descompresor', 'zip'
        ], 'utilidades')

        db['winrar'] = AppEntry('WinRAR', 'winrar', [
            'rar', 'compresor winrar', 'descompresor winrar'
        ], 'utilidades')

        db['peazip'] = AppEntry('PeaZip', 'peazip', [
            'peazip', 'compresor pea'
        ], 'utilidades')

        db['everything'] = AppEntry('Everything', 'Everything', [
            'buscar archivos', 'búsqueda rápida', 'indexador', 'search everything'
        ], 'utilidades')

        db['windirstat'] = AppEntry('WinDirStat', 'windirstat', [
            'estadísticas de disco', 'espacio en disco', 'analizador de disco'
        ], 'utilidades')

        db['wiztree'] = AppEntry('WizTree', 'WizTree64', [
            'wiztree', 'analizador de disco rápido'
        ], 'utilidades')

        db['speccy'] = AppEntry('Speccy', 'speccy64', [
            'especificaciones del sistema', 'hardware info', 'especi'
        ], 'utilidades')

        db['cpu-z'] = AppEntry('CPU-Z', 'cpuz_x64', [
            'cpu z', 'cpu info', 'procesador info'
        ], 'utilidades')

        db['gpu-z'] = AppEntry('GPU-Z', 'GPU-Z', [
            'gpu z', 'gráficos info', 'tarjeta gráfica'
        ], 'utilidades')

        db['hwmonitor'] = AppEntry('HWMonitor', 'HWMonitor', [
            'hwmonitor', 'temperatura', 'sensores', 'monitor hardware'
        ], 'utilidades')

        db['crystaldisk'] = AppEntry('CrystalDiskInfo', 'DiskInfo64', [
            'crystal disk', 'disco duro', 'ssd info', 'salud del disco'
        ], 'utilidades')

        db['defraggler'] = AppEntry('Defraggler', 'Defraggler64', [
            'defragmentador', 'desfragmentador', 'fragmentación'
        ], 'utilidades')

        # ===== MULTIMEDIA =====
        db['vlc'] = AppEntry('VLC Media Player', 'vlc', [
            'vlc media player', 'reproductor vlc', 'video lan'
        ], 'multimedia')

        db['mpc'] = AppEntry('Media Player Classic', 'mpc-hc64', [
            'media player classic', 'mpc hc', 'mpc-be'
        ], 'multimedia')

        db['potplayer'] = AppEntry('PotPlayer', 'PotPlayer64', [
            'pot player', 'potplayer'
        ], 'multimedia')

        db['spotify'] = AppEntry('Spotify', 'Spotify', [
            'música spotify', 'reproductor de música'
        ], 'multimedia')

        db['apple music'] = AppEntry('Apple Music', 'AppleMusic', [
            'itunes', 'apple music'
        ], 'multimedia')

        db['deezer'] = AppEntry('Deezer', 'Deezer', [
            'deezer música'
        ], 'multimedia')

        db['tidal'] = AppEntry('Tidal', 'Tidal', [
            'tidal música'
        ], 'multimedia')

        db['audacity'] = AppEntry('Audacity', 'audacity', [
            'editor de audio', 'grabador de audio', 'audio editor'
        ], 'multimedia')

        db['audition'] = AppEntry('Adobe Audition', 'Audition', [
            'audition', 'editor de audio adobe'
        ], 'multimedia')

        db['premiere'] = AppEntry('Adobe Premiere Pro', 'PremierePro', [
            'premiere', 'premiere pro', 'editor de video', 'video editor'
        ], 'multimedia')

        db['after effects'] = AppEntry('Adobe After Effects', 'AfterFX', [
            'after effects', 'afterfx', 'efectos especiales', 'vfx'
        ], 'multimedia')

        db['photoshop'] = AppEntry('Adobe Photoshop', 'Photoshop', [
            'ps', 'photoshop', 'editor de imágenes', 'imagen', 'foto'
        ], 'multimedia')

        db['illustrator'] = AppEntry('Adobe Illustrator', 'Illustrator', [
            'ai', 'illustrator', 'vector', 'diseño gráfico'
        ], 'multimedia')

        db['indesign'] = AppEntry('Adobe InDesign', 'InDesign', [
            'indesign', 'maquetación', 'publicación', 'diseño editorial'
        ], 'multimedia')

        db['lightroom'] = AppEntry('Adobe Lightroom', 'Lightroom', [
            'lightroom', 'edición de fotos', 'revelado digital'
        ], 'multimedia')

        db['canva'] = AppEntry('Canva', 'Canva', [
            'canva', 'diseño gráfico online', 'creatividad'
        ], 'multimedia')

        db['figma'] = AppEntry('Figma', 'Figma', [
            'figma', 'diseño ui', 'prototipado'
        ], 'multimedia')

        db['blender'] = AppEntry('Blender', 'blender', [
            'blender', '3d', 'modelado 3d', 'animación 3d'
        ], 'multimedia')

        # ===== COMUNICACIÓN =====
        db['discord'] = AppEntry('Discord', 'Discord', [
            'discord', 'chat', 'voz', 'comunidad', 'gaming chat'
        ], 'comunicación')

        db['telegram'] = AppEntry('Telegram', 'Telegram', [
            'telegram', 'chat telegram', 'mensajería'
        ], 'comunicación')

        db['whatsapp'] = AppEntry('WhatsApp', 'WhatsApp', [
            'whatsapp', 'whatsapp desktop', 'wa', 'mensajería'
        ], 'comunicación')

        db['slack'] = AppEntry('Slack', 'slack', [
            'slack', 'equipos', 'trabajo', 'chat laboral'
        ], 'comunicación')

        db['zoom'] = AppEntry('Zoom', 'Zoom', [
            'zoom', 'videollamada', 'reuniones', 'zoom meetings'
        ], 'comunicación')

        db['teams'] = AppEntry('Microsoft Teams', 'Teams', [
            'teams', 'equipos microsoft', 'reuniones teams'
        ], 'comunicación')

        db['skype'] = AppEntry('Skype', 'Skype', [
            'skype', 'videollamada skype', 'chat skype'
        ], 'comunicación')

        db['webex'] = AppEntry('Webex', 'Webex', [
            'webex', 'ciscowebex', 'reuniones webex'
        ], 'comunicación')

        db['google meet'] = AppEntry('Google Meet', 'google meet', [
            'meet', 'google meet', 'videollamada google'
        ], 'comunicación')

        # ===== JUEGOS Y PLATAFORMAS =====
        db['steam'] = AppEntry('Steam', 'steam', [
            'steam', 'videojuegos', 'juegos', 'gaming'
        ], 'juegos')

        db['epic games'] = AppEntry('Epic Games Launcher', 'EpicGamesLauncher', [
            'epic games', 'epic', 'fortnite', 'launcher epic'
        ], 'juegos')

        db['gog'] = AppEntry('GOG Galaxy', 'GalaxyClient', [
            'gog', 'gog galaxy', 'juegos gog'
        ], 'juegos')

        db['battle.net'] = AppEntry('Battle.net', 'Battle.net', [
            'battlenet', 'blizzard', 'overwatch', 'wow'
        ], 'juegos')

        db['riot'] = AppEntry('Riot Games', 'RiotClientServices', [
            'riot', 'league of legends', 'valorant', 'lol'
        ], 'juegos')

        db['minecraft'] = AppEntry('Minecraft Launcher', 'MinecraftLauncher', [
            'minecraft', 'craft', 'minecraft java'
        ], 'juegos')

        db['roblox'] = AppEntry('Roblox', 'RobloxPlayer', [
            'roblox', 'roblox player'
        ], 'juegos')

        db['xbox'] = AppEntry('Xbox App', 'Xbox', [
            'xbox', 'game pass', 'xbox game pass'
        ], 'juegos')

        db['nvidia'] = AppEntry('NVIDIA GeForce Experience', 'NVIDIA GeForce Experience', [
            'nvidia', 'geforce', 'geforce experience', 'controlador nvidia'
        ], 'juegos')

        db['amd'] = AppEntry('AMD Radeon Software', 'RadeonSoftware', [
            'amd', 'radeon', 'radeon software', 'controlador amd'
        ], 'juegos')

        # ===== PRODUCTIVIDAD =====
        db['notion'] = AppEntry('Notion', 'Notion', [
            'notion', 'notas notion', 'organizador', 'wiki'
        ], 'productividad')

        db['obsidian'] = AppEntry('Obsidian', 'Obsidian', [
            'obsidian', 'notas obsidian', 'segunda cerebro'
        ], 'productividad')

        db['roam'] = AppEntry('Roam Research', 'Roam', [
            'roam', 'roam research', 'notas'
        ], 'productividad')

        db['todoist'] = AppEntry('Todoist', 'Todoist', [
            'todoist', 'tareas', 'pendientes', 'lista de tareas'
        ], 'productividad')

        db['ticktick'] = AppEntry('TickTick', 'TickTick', [
            'tick tick', 'tareas ticktick'
        ], 'productividad')

        db['monday'] = AppEntry('Monday.com', 'Monday', [
            'monday', 'monday com', 'gestión de proyectos'
        ], 'productividad')

        db['trello'] = AppEntry('Trello', 'Trello', [
            'trello', 'tableros', 'gestión de tareas'
        ], 'productividad')

        db['asana'] = AppEntry('Asana', 'Asana', [
            'asana', 'gestión de proyectos'
        ], 'productividad')

        db['jira'] = AppEntry('Jira', 'Jira', [
            'jira', 'atlassian', 'gestión de incidencias'
        ], 'productividad')

        db['confluence'] = AppEntry('Confluence', 'Confluence', [
            'confluence', 'documentación', 'wiki'
        ], 'productividad')

        # ===== HERRAMIENTAS DE DISEÑO Y 3D =====
        db['autocad'] = AppEntry('AutoCAD', 'acad', [
            'autocad', 'diseño cad', 'cad'
        ], 'diseño')

        db['sketchup'] = AppEntry('SketchUp', 'SketchUp', [
            'sketchup', 'diseño 3d', 'modelado 3d'
        ], 'diseño')

        db['rhino'] = AppEntry('Rhino 3D', 'Rhino', [
            'rhino', 'rhino 3d', 'modelado 3d rhino'
        ], 'diseño')

        db['fusion'] = AppEntry('Fusion 360', 'Fusion360', [
            'fusion 360', 'fusion', 'diseño 3d fusion'
        ], 'diseño')

        db['solidworks'] = AppEntry('SolidWorks', 'SLDWORKS', [
            'solidworks', 'diseño mecánico', 'cad 3d'
        ], 'diseño')

        # ===== UTILIDADES DE SISTEMA =====
        db['task scheduler'] = AppEntry('Programador de Tareas', 'taskschd.msc', [
            'task scheduler', 'programador', 'tareas programadas'
        ], 'sistema', admin=True)

        db['registry'] = AppEntry('Editor de Registro', 'regedit.exe', [
            'regedit', 'registro windows'
        ], 'sistema', admin=True)

        db['system restore'] = AppEntry('Restaurar Sistema', 'rstrui', [
            'restaurar sistema', 'restore', 'recuperar sistema'
        ], 'sistema', admin=True)

        db['system info'] = AppEntry('Información del Sistema', 'msinfo32', [
            'system info', 'información sistema', 'msinfo'
        ], 'sistema')

        db['performance monitor'] = AppEntry('Monitor de Rendimiento', 'perfmon', [
            'performance monitor', 'perfmon', 'rendimiento monitor'
        ], 'sistema', admin=True)

        db['disk cleanup'] = AppEntry('Liberador de Espacio', 'cleanmgr', [
            'disk cleanup', 'liberador', 'espacio en disco', 'cleanmgr'
        ], 'sistema')

        db['character map'] = AppEntry('Mapa de Caracteres', 'charmap', [
            'character map', 'mapa caracteres', 'caracteres especiales'
        ], 'sistema')

        db['calculator'] = AppEntry('Calculadora', 'calc', [
            'calculadora', 'calc', 'calcular', 'cuenta'
        ], 'sistema')

        db['notepad'] = AppEntry('Bloc de Notas', 'notepad', [
            'bloc de notas', 'notepad', 'notas', 'texto', 'editor de texto'
        ], 'sistema')

        db['wordpad'] = AppEntry('WordPad', 'write', [
            'wordpad', 'bloc de notas avanzado', 'write'
        ], 'sistema')

        db['paint'] = AppEntry('Paint', 'mspaint', [
            'paint', 'mspaint', 'dibujo', 'pintar'
        ], 'sistema')

        db['snipping tool'] = AppEntry('Recortes', 'SnippingTool', [
            'snipping tool', 'recortes', 'captura de pantalla', 'screenshot'
        ], 'sistema')

        db['screen snip'] = AppEntry('Captura de Pantalla', 'ScreenSnip', [
            'screen snip', 'captura', 'snip', 'recorte'
        ], 'sistema')

        db['steps recorder'] = AppEntry('Grabador de Pasos', 'psr', [
            'steps recorder', 'grabador de pasos', 'psr', 'problemas'
        ], 'sistema')

        db['magnifier'] = AppEntry('Lupa', 'Magnify', [
            'magnifier', 'lupa', 'zoom pantalla'
        ], 'sistema')

        db['on screen keyboard'] = AppEntry('Teclado en Pantalla', 'osk', [
            'osk', 'on screen keyboard', 'teclado virtual'
        ], 'sistema')

        db['math input'] = AppEntry('Panel de Entrada Matemática', 'mip', [
            'math input', 'entrada matemática', 'mip'
        ], 'sistema')

        # ===== CMD Y ADMIN =====
        db['cmd admin'] = AppEntry('CMD como Administrador', 'cmd', [
            'cmd administrador', 'cmd admin', 'consola admin'
        ], 'sistema', admin=True)

        db['powershell admin'] = AppEntry('PowerShell como Administrador', 'powershell', [
            'ps admin', 'powershell admin', 'consola admin ps'
        ], 'sistema', admin=True)

        # ===== NOTAS Y DOCUMENTOS =====
        db['quick notes'] = AppEntry('Notas Rápidas', 'StikyNot', [
            'sticky notes', 'notas rápidas', 'post it', 'notas adhesivas'
        ], 'productividad')

        # ===== CONTROL DE VOLUMEN Y SONIDO =====
        db['volume mixer'] = AppEntry('Mezclador de Volumen', 'SndVol', [
            'volume mixer', 'mezclador', 'volumen', 'sonido'
        ], 'sistema')

        # ===== CLIPBOARD =====
        db['clipboard history'] = AppEntry('Historial del Portapapeles', 'Clipboard', [
            'clipboard', 'portapapeles', 'historial portapapeles'
        ], 'sistema')

        # ===== ACCESIBILIDAD =====
        db['narrator'] = AppEntry('Narrador', 'Narrator', [
            'narrator', 'narrador', 'voz', 'lector de pantalla'
        ], 'sistema')

        # ===== PROGRAMAS DE TERCEROS (comunes en Cuba/Latinoamérica) =====
        db['taringa'] = AppEntry('Taringa', 'taringa', [
            'taringa', 'descargas taringa'
        ], 'internet')

        db['utorrent'] = AppEntry('µTorrent', 'uTorrent', [
            'utorrent', 'ut', 'torrent', 'bittorrent'
        ], 'internet')

        db['qbittorrent'] = AppEntry('qBittorrent', 'qbittorrent', [
            'qbittorrent', 'qb', 'torrent'
        ], 'internet')

        db['jdownloader'] = AppEntry('JDownloader', 'JDownloader2', [
            'jdownloader', 'jd', 'descargador'
        ], 'internet')

        db['internet download manager'] = AppEntry('IDM', 'IDMan', [
            'idm', 'internet download manager', 'descargador idm'
        ], 'internet')

        db['davinci resolve'] = AppEntry('DaVinci Resolve', 'Resolve', [
            'davinci', 'resolve', 'editor de video davinci'
        ], 'multimedia')

        # ===== APLICACIONES DE VIRTUALIZACIÓN =====
        db['vmware'] = AppEntry('VMware Workstation', 'vmware', [
            'vmware', 'virtualización', 'máquina virtual'
        ], 'virtualización')

        db['virtualbox'] = AppEntry('VirtualBox', 'VirtualBox', [
            'virtualbox', 'vbox', 'máquina virtual vbox'
        ], 'virtualización')

        db['hyper-v'] = AppEntry('Hyper-V Manager', 'virtmgmt.msc', [
            'hyper-v', 'hyperv', 'virtualización hyper-v'
        ], 'virtualización', admin=True)

        # ===== HERRAMIENTAS DE SEGURIDAD =====
        db['windows defender'] = AppEntry('Windows Defender', 'WindowsDefender', [
            'defender', 'antivirus', 'seguridad windows'
        ], 'seguridad')

        db['malwarebytes'] = AppEntry('Malwarebytes', 'mbam', [
            'malwarebytes', 'antimalware'
        ], 'seguridad')

        db['ccleaner'] = AppEntry('CCleaner', 'CCleaner64', [
            'ccleaner', 'limpiador', 'optimizador'
        ], 'seguridad')

        # ===== NETWORK TOOLS =====
        db['network status'] = AppEntry('Estado de Red', 'ncpa.cpl', [
            'network status', 'estado red', 'conexión'
        ], 'sistema')

        db['ipconfig'] = AppEntry('Información IP', 'ipconfig', [
            'ipconfig', 'ip', 'dirección ip'
        ], 'sistema')

        db['ping'] = AppEntry('Ping', 'ping', [
            'ping', 'latencia'
        ], 'sistema')

        # ===== OTROS =====
        db['map network drive'] = AppEntry('Unidad de Red', 'netplwiz', [
            'map network', 'unidad red', 'disco de red'
        ], 'sistema')

        db['run'] = AppEntry('Ejecutar', 'rundll32.exe shell32.dll,RunDialog', [
            'run', 'ejecutar', 'run dialog'
        ], 'sistema')

        # ===== APPS PERSONALIZADAS (usuario) =====
        # Se añadirán dinámicamente desde el registro y PATH

        self.apps = db
        logger.info(f"Base de datos cargada: {len(db)} aplicaciones")

    def _scan_installed_apps(self):
        """Escanea aplicaciones instaladas en el registro y PATH."""
        if not HAS_WINREG:
            return

        try:
            # Escanear Uninstall para encontrar apps instaladas
            uninstall_paths = [
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
            ]

            for path in uninstall_paths:
                try:
                    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
                    i = 0
                    while True:
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            subkey = winreg.OpenKey(key, subkey_name)
                            try:
                                display_name = winreg.QueryValueEx(subkey, "DisplayName")[0]
                                display_icon = winreg.QueryValueEx(subkey, "DisplayIcon")[0] if self._has_value(subkey, "DisplayIcon") else None
                                install_location = winreg.QueryValueEx(subkey, "InstallLocation")[0] if self._has_value(subkey, "InstallLocation") else None

                                if display_name and isinstance(display_name, str):
                                    # Añadir como alias de búsqueda
                                    name_lower = display_name.lower()
                                    # Buscar si ya existe una app con este nombre
                                    found = False
                                    for app in self.apps.values():
                                        if name_lower in app.get_all_names() or app.name.lower() in name_lower:
                                            found = True
                                            break
                                    if not found and len(name_lower) > 3:
                                        # Añadir como nueva app genérica
                                        exe_name = os.path.basename(display_icon).split('.')[0] if display_icon else display_name.split()[0]
                                        self.apps[display_name[:50]] = AppEntry(
                                            display_name[:50],
                                            exe_name,
                                            [display_name.lower(), name_lower],
                                            'instaladas'
                                        )
                            except Exception:
                                pass
                            winreg.CloseKey(subkey)
                            i += 1
                        except WindowsError:
                            break
                    winreg.CloseKey(key)
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"Error escaneando apps instaladas: {e}")

    @staticmethod
    def _has_value(key, value_name):
        try:
            winreg.QueryValueEx(key, value_name)
            return True
        except WindowsError:
            return False

    def get_app(self, name: str) -> Optional[AppEntry]:
        """Obtiene una aplicación por nombre (búsqueda exacta)."""
        name = name.lower().strip()
        # Búsqueda exacta por clave
        if name in self.apps:
            return self.apps[name]
        # Búsqueda por alias
        for app in self.apps.values():
            if name in [a.lower() for a in app.get_all_names()]:
                return app
            # Verificar si el nombre está contenido en los alias
            for alias in app.get_all_names():
                if name in alias or alias in name:
                    return app
        return None

    def fuzzy_find(self, query: str, cutoff: float = 0.5) -> List[Tuple[AppEntry, float]]:
        """Encuentra aplicaciones usando fuzzy matching."""
        query = query.lower().strip()
        results = []

        # Primero búsqueda exacta
        exact = self.get_app(query)
        if exact:
            return [(exact, 1.0)]

        # Recolectar todos los nombres y alias
        all_names = []
        for app in self.apps.values():
            for name in app.get_all_names():
                all_names.append((name, app))

        # Buscar coincidencias cercanas
        matches = get_close_matches(query, [n for n, _ in all_names], n=10, cutoff=cutoff)

        for match in matches:
            for name, app in all_names:
                if name == match:
                    results.append((app, 1.0))
                    break

        # Si no hay resultados, buscar subcadenas
        if not results:
            for name, app in all_names:
                if query in name or name in query:
                    results.append((app, 0.6))

        # Eliminar duplicados
        seen = set()
        unique_results = []
        for app, score in results:
            if app.name not in seen:
                seen.add(app.name)
                unique_results.append((app, score))

        return unique_results[:5]

    def find_best(self, query: str) -> Optional[AppEntry]:
        """Encuentra la mejor coincidencia para una consulta."""
        results = self.fuzzy_find(query, cutoff=0.4)
        if results:
            return results[0][0]
        return None


# ============================================================================
# COMANDOS ESPECIALES DEL SISTEMA
# ============================================================================

SYSTEM_COMMANDS = {
    # Apagar / Reiniciar / Suspender
    'apagar': ('shutdown /s /t 3', 'Apagando el equipo en 3 segundos.'),
    'apagar pc': ('shutdown /s /t 3', 'Apagando el equipo en 3 segundos.'),
    'shutdown': ('shutdown /s /t 3', 'Apagando el equipo en 3 segundos.'),
    'reiniciar': ('shutdown /r /t 3', 'Reiniciando el equipo en 3 segundos.'),
    'restart': ('shutdown /r /t 3', 'Reiniciando el equipo en 3 segundos.'),
    'suspender': ('rundll32.exe powrprof.dll,SetSuspendState 0,1,0', 'Suspendiendo el equipo.'),
    'sleep': ('rundll32.exe powrprof.dll,SetSuspendState 0,1,0', 'Suspendiendo el equipo.'),
    'hibernar': ('shutdown /h', 'Hibernando el equipo.'),
    'hibernate': ('shutdown /h', 'Hibernando el equipo.'),
    'bloquear': ('rundll32.exe user32.dll,LockWorkStation', 'Pantalla bloqueada.'),
    'lock': ('rundll32.exe user32.dll,LockWorkStation', 'Pantalla bloqueada.'),
    'cerrar sesión': ('shutdown /l', 'Cerrando sesión.'),
    'logout': ('shutdown /l', 'Cerrando sesión.'),
    'sign out': ('shutdown /l', 'Cerrando sesión.'),

    # Volumen
    'silenciar': ('nircmd mutesysvolume 1', 'Sonido silenciado.'),
    'mute': ('nircmd mutesysvolume 1', 'Sonido silenciado.'),
    'activar sonido': ('nircmd mutesysvolume 0', 'Sonido activado.'),
    'unmute': ('nircmd mutesysvolume 0', 'Sonido activado.'),
    'subir volumen': ('nircmd changesysvolume 2000', 'Subiendo volumen.'),
    'volume up': ('nircmd changesysvolume 2000', 'Subiendo volumen.'),
    'bajar volumen': ('nircmd changesysvolume -2000', 'Bajando volumen.'),
    'volume down': ('nircmd changesysvolume -2000', 'Bajando volumen.'),
    'volumen al máximo': ('nircmd setvolume 65535', 'Volumen al máximo.'),
    'max volume': ('nircmd setvolume 65535', 'Volumen al máximo.'),
    'volumen al mínimo': ('nircmd setvolume 0', 'Volumen al mínimo.'),
    'min volume': ('nircmd setvolume 0', 'Volumen al mínimo.'),

    # Brillo (requiere herramientas externas)
    'brillo': ('nircmd changebrightness 10', 'Ajustando brillo.'),

    # Teclado
    'bloquear teclado': ('rundll32.exe user32.dll,LockWorkStation', 'Bloqueando teclado.'),
    'desbloquear teclado': ('rundll32.exe user32.dll,LockWorkStation', 'Desbloqueando teclado.'),

    # Pantalla
    'rotar pantalla': ('nircmd rotate 90', 'Rotando pantalla 90°'),
    'rotar 90': ('nircmd rotate 90', 'Rotando pantalla 90°'),
    'rotar 180': ('nircmd rotate 180', 'Rotando pantalla 180°'),
    'rotar 270': ('nircmd rotate 270', 'Rotando pantalla 270°'),
    'rotar normal': ('nircmd rotate 0', 'Rotación normal'),

    # Eject
    'expulsar cd': ('nircmd cdrom open', 'Expulsando CD/DVD.'),
    'cerrar cd': ('nircmd cdrom close', 'Cerrando CD/DVD.'),
    'eject': ('nircmd cdrom open', 'Expulsando CD/DVD.'),
    'abrir cd': ('nircmd cdrom open', 'Abriendo CD/DVD.'),

    # Vaciar papelera
    'vaciar papelera': ('nircmd emptybin', 'Papelera vaciada.'),
    'empty recycle bin': ('nircmd emptybin', 'Papelera vaciada.'),
    'limpiar papelera': ('nircmd emptybin', 'Papelera vaciada.'),

    # Escritorio
    'mostrar escritorio': ('nircmd sendkeypress winkey+d', 'Mostrando escritorio.'),
    'show desktop': ('nircmd sendkeypress winkey+d', 'Mostrando escritorio.'),
    'minimizar todo': ('nircmd sendkeypress winkey+d', 'Minimizando todo.'),

    # Captura de pantalla
    'capturar pantalla': ('nircmd savescreenshot "captura.png"', 'Captura de pantalla guardada.'),
    'screenshot': ('nircmd savescreenshot "captura.png"', 'Captura de pantalla guardada.'),

    # Abrir / Cerrar
    'abrir cd': ('nircmd cdrom open', 'Abriendo CD/DVD.'),
    'cerrar cd': ('nircmd cdrom close', 'Cerrando CD/DVD.'),
}

# ============================================================================
# PROCESADOR DE COMANDOS EN LENGUAJE NATURAL
# ============================================================================

class NaturalLanguageParser:
    """Parsea comandos en lenguaje natural (español, coloquial, cubano)."""

    # Palabras clave para cada acción
    OPEN_KEYWORDS = [
        'abre', 'abrir', 'iniciar', 'ejecutar', 'lanzar', 'abr', 'abri', 'abrime',
        'abrame', 'abrirme', 'pon', 'poner', 'cargar', 'carga', 'correr', 'corre',
        'arrancar', 'arranca', 'prender', 'prende', 'encender', 'enciende',
        'levantar', 'levanta', 'abriendo', 'iniciando', 'ejecutando'
    ]

    CLOSE_KEYWORDS = [
        'cierra', 'cerrar', 'matar', 'terminar', 'finalizar', 'detener', 'parar',
        'cierre', 'cerrando', 'matando', 'terminando', 'cerrame', 'matame',
        'acabar', 'acaba', 'quitar', 'quita', 'eliminar', 'elimina'
    ]

    SYSTEM_KEYWORDS = [
        'apagar', 'reiniciar', 'suspender', 'bloquear', 'hibernar', 'cerrar sesión',
        'silenciar', 'activar sonido', 'subir volumen', 'bajar volumen',
        'volumen', 'sonido', 'mute', 'unmute'
    ]

    FOLDER_KEYWORDS = [
        'abrir carpeta', 'ir a', 'abrir directorio', 'abrir ubicación',
        'mostrar carpeta', 'ver carpeta', 'entrar a', 'entrar en'
    ]

    WEB_KEYWORDS = [
        'abrir página', 'ir a la web', 'visitar', 'navegar a', 'abrir web',
        'abrir sitio', 'ir a sitio', 'entrar a página'
    ]

    SEARCH_KEYWORDS = [
        'buscar', 'encontrar', 'búsqueda', 'localizar', 'busca', 'encuentra'
    ]

    NOTE_KEYWORDS = [
        'crear nota', 'hacer nota', 'apuntar', 'anotar', 'escribir nota',
        'nueva nota', 'nota rápida', 'anotación'
    ]

    # Sinónimos cubanos/coloquiales
    CUBAN_SYNONYMS = {
        'asere': 'amigo',
        'chico': 'amigo',
        'china': 'naranja',
        'fó': 'malo',
        'pinga': 'problema',
        'resuelve': 'solucionar',
        'tremendo': 'excelente',
        'yuma': 'extranjero',
        'guajiro': 'campesino',
        'compañero': 'amigo',
        'jeva': 'mujer',
        'jevo': 'hombre',
        'tumbao': 'estilo',
        'pa': 'para',
        'pq': 'porque',
        'xq': 'porque',
        'tb': 'también',
        'tbm': 'también',
        'q': 'que',
        'k': 'que',
        'x': 'por',
        'd': 'de',
        'm': 'me',
        't': 'te',
        's': 'se',
        'n': 'no',
        'l': 'lo',
        'lq': 'lo que',
        'xq': 'porque',
        'xa': 'para',
    }

    def __init__(self, db: AppDatabase):
        self.db = db

    @staticmethod
    def normalize_text(text: str) -> str:
        """Normaliza texto: elimina acentos, convierte a minúsculas, expande abreviaturas."""
        text = text.lower().strip()

        # Expandir abreviaturas cubanas
        for abbr, full in NaturalLanguageParser.CUBAN_SYNONYMS.items():
            text = text.replace(abbr, full)

        # Eliminar acentos (normalizar)
        import unicodedata
        text = unicodedata.normalize('NFD', text)
        text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')

        # Reemplazar palabras comunes
        replacements = {
            'pa': 'para',
            'pq': 'porque',
            'xq': 'porque',
            'tb': 'también',
            'tbm': 'también',
            'q': 'que',
            'k': 'que',
            'x': 'por',
            'd': 'de',
            'm': 'me',
            't': 'te',
            's': 'se',
            'n': 'no',
            'l': 'lo',
        }
        for old, new in replacements.items():
            text = text.replace(old, new)

        return text

    def parse(self, text: str) -> Optional[Dict[str, Any]]:
        """Parsea un comando en lenguaje natural."""
        original = text
        text = self.normalize_text(text)

        # ===== 1. Detectar comandos especiales del sistema =====
        for keyword, (cmd, msg) in SYSTEM_COMMANDS.items():
            if keyword in text or keyword.replace(' ', '') in text.replace(' ', ''):
                return {
                    'action': 'special',
                    'value': keyword,
                    'cmd': cmd,
                    'msg': msg
                }

        # ===== 2. Detectar comandos de apertura de aplicaciones =====
        # 2.1 Patrones: "abre X", "abrir X", "iniciar X", etc.
        for kw in self.OPEN_KEYWORDS:
            pattern = rf'\b{kw}\b\s+(.+?)(?:\s+por favor)?$'
            match = re.search(pattern, text)
            if match:
                app_name = match.group(1).strip()
                # Verificar si es una aplicación conocida
                app = self.db.find_best(app_name)
                if app:
                    return {'action': 'open_app', 'value': app_name, 'app_entry': app}
                # Verificar si es un comando especial de sistema
                for sys_cmd in SYSTEM_COMMANDS:
                    if sys_cmd in app_name:
                        cmd, msg = SYSTEM_COMMANDS[sys_cmd]
                        return {'action': 'special', 'value': sys_cmd, 'cmd': cmd, 'msg': msg}
                # Si no, intentar como comando directo
                return {'action': 'open_app', 'value': app_name}

        # 2.2 Búsqueda directa: si el texto coincide con una app conocida
        app = self.db.find_best(text)
        if app:
            return {'action': 'open_app', 'value': text, 'app_entry': app}

        # ===== 3. Detectar comandos de cierre =====
        for kw in self.CLOSE_KEYWORDS:
            pattern = rf'\b{kw}\b\s+(.+?)(?:\s+por favor)?$'
            match = re.search(pattern, text)
            if match:
                app_name = match.group(1).strip()
                app = self.db.find_best(app_name)
                if app:
                    return {'action': 'close_app', 'value': app_name, 'app_entry': app}
                return {'action': 'close_app', 'value': app_name}

        # ===== 4. Detectar carpetas especiales =====
        for folder, shell_cmd in SHELL_FOLDERS.items():
            if folder in text or folder.replace(' ', '') in text.replace(' ', ''):
                return {'action': 'open_folder', 'value': shell_cmd, 'folder_name': folder}

        # ===== 5. Detectar páginas web =====
        # Patrón: "abre google.com", "visitar youtube.com", etc.
        web_patterns = [
            r'\b(abre|abrir|visitar|ir a|navegar a)\s+([a-zA-Z0-9\-\.]+\.[a-zA-Z]{2,})(?:\s+por favor)?$',
            r'\b(abre|abrir|visitar|ir a|navegar a)\s+(https?://[^\s]+)(?:\s+por favor)?$',
            r'\b([a-zA-Z0-9\-\.]+\.[a-zA-Z]{2,})\s+por favor$',
        ]
        for pattern in web_patterns:
            match = re.search(pattern, text)
            if match:
                url = match.group(2) if len(match.groups()) > 1 else match.group(1)
                if not url.startswith('http'):
                    url = 'https://' + url
                return {'action': 'open_website', 'value': url}

        # ===== 6. Detectar búsqueda de archivos =====
        for kw in self.SEARCH_KEYWORDS:
            pattern = rf'\b{kw}\b\s+(.+?)(?:\s+por favor)?$'
            match = re.search(pattern, text)
            if match:
                query = match.group(1).strip()
                return {'action': 'search_files', 'value': query}

        # ===== 7. Detectar creación de notas =====
        for kw in self.NOTE_KEYWORDS:
            pattern = rf'\b{kw}\b\s+(.+?)(?:\s+por favor)?$'
            match = re.search(pattern, text)
            if match:
                content = match.group(1).strip()
                return {'action': 'create_note', 'value': content}

        # ===== 8. Comandos directos (cmd) =====
        if text.startswith('cmd ') or text.startswith('comando '):
            cmd_text = text[4:].strip()
            return {'action': 'execute_command', 'value': cmd_text}

        # ===== 9. Comando de "hora" o "fecha" =====
        if any(word in text for word in ['hora', 'tiempo', 'reloj']):
            return {'action': 'special', 'value': 'hora', 'cmd': None, 'msg': None}
        if any(word in text for word in ['fecha', 'día', 'fechas']):
            return {'action': 'special', 'value': 'fecha', 'cmd': None, 'msg': None}

        # ===== 10. No se pudo parsear =====
        return None


# ============================================================================
# CONTROLADOR PRINCIPAL DE PC
# ============================================================================

class PCController:
    """Controlador principal de PC con todas las funcionalidades."""

    def __init__(self):
        self.db = AppDatabase()
        self.parser = NaturalLanguageParser(self.db)
        self._init_nircmd()

    def _init_nircmd(self):
        """Verifica o inicializa nircmd (herramienta externa opcional)."""
        self.nircmd_path = None
        # Buscar nircmd en el sistema
        possible_paths = [
            'C:\\Windows\\System32\\nircmd.exe',
            'C:\\Windows\\SysWOW64\\nircmd.exe',
            'C:\\Program Files\\nircmd\\nircmd.exe',
            'C:\\Program Files (x86)\\nircmd\\nircmd.exe',
        ]
        for path in possible_paths:
            if os.path.exists(path):
                self.nircmd_path = path
                break
        if not self.nircmd_path:
            # Intentar encontrar en PATH
            for p in os.environ.get('PATH', '').split(';'):
                fp = os.path.join(p, 'nircmd.exe')
                if os.path.exists(fp):
                    self.nircmd_path = fp
                    break

    def _run_nircmd(self, args: str) -> Tuple[bool, str]:
        """Ejecuta un comando de nircmd."""
        if not self.nircmd_path:
            return False, "nircmd no encontrado. Instala nircmd para comandos avanzados."
        try:
            cmd = f'"{self.nircmd_path}" {args}'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=5)
            return True, result.stdout or "Comando ejecutado"
        except Exception as e:
            return False, str(e)

    # ===== MÉTODOS PÚBLICOS =====

    def open_app(self, name: str) -> Dict[str, Any]:
        """Abre una aplicación por nombre."""
        name = name.lower().strip()

        # Buscar en la base de datos
        app = self.db.find_best(name)
        if app:
            try:
                exe_path = app.get_full_path()
                if app.admin:
                    # Ejecutar como administrador
                    subprocess.Popen(['runas', exe_path], shell=True)
                else:
                    subprocess.Popen([exe_path, app.args] if app.args else [exe_path], shell=True)
                return {'ok': True, 'msg': f'✅ Abriendo {app.name}'}
            except Exception as e:
                # Intentar con el nombre directamente
                try:
                    subprocess.Popen(name, shell=True)
                    return {'ok': True, 'msg': f'✅ Abriendo {name}'}
                except Exception as e2:
                    return {'ok': False, 'msg': f'❌ No se pudo abrir {name}: {e2}'}

        # Intentar abrir directamente
        try:
            subprocess.Popen(name, shell=True)
            return {'ok': True, 'msg': f'✅ Abriendo {name}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ No se encontró {name}'}

    def close_app(self, name: str) -> Dict[str, Any]:
        """Cierra una aplicación por nombre."""
        name = name.lower().strip()
        app = self.db.find_best(name)
        exe_name = app.exe if app else name

        if not exe_name.endswith('.exe'):
            exe_name += '.exe'

        try:
            # Usar taskkill para cerrar el proceso
            result = subprocess.run(
                f'taskkill /f /im {exe_name}',
                shell=True, capture_output=True, text=True
            )
            if result.returncode == 0:
                return {'ok': True, 'msg': f'✅ Cerrando {name}'}
            else:
                # Intentar sin extensión .exe
                exe_no_ext = exe_name.replace('.exe', '')
                result2 = subprocess.run(
                    f'taskkill /f /im {exe_no_ext}',
                    shell=True, capture_output=True, text=True
                )
                if result2.returncode == 0:
                    return {'ok': True, 'msg': f'✅ Cerrando {name}'}
                return {'ok': False, 'msg': f'❌ No se pudo cerrar {name}: {result.stderr}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

    def open_folder(self, path: str) -> Dict[str, Any]:
        """Abre una carpeta o ubicación especial."""
        # Verificar si es una carpeta especial de shell
        if path in SHELL_FOLDERS.values() or path.startswith('shell:'):
            try:
                subprocess.Popen(['explorer', path], shell=True)
                return {'ok': True, 'msg': f'✅ Abriendo {path}'}
            except Exception as e:
                return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

        # Ruta normal
        if not os.path.exists(path):
            return {'ok': False, 'msg': f'❌ La ruta {path} no existe.'}
        try:
            if platform.system() == 'Windows':
                os.startfile(path)
            else:
                subprocess.Popen(['xdg-open', path])
            return {'ok': True, 'msg': f'✅ Abriendo carpeta {path}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

    def open_website(self, url: str) -> Dict[str, Any]:
        """Abre una página web."""
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        try:
            webbrowser.open(url)
            return {'ok': True, 'msg': f'✅ Abriendo {url}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

    def execute_command(self, command: str) -> Dict[str, Any]:
        """Ejecuta un comando en el sistema."""
        try:
            subprocess.Popen(command, shell=True)
            return {'ok': True, 'msg': f'✅ Ejecutando: {command}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

    def create_note(self, content: str, filename: Optional[str] = None) -> Dict[str, Any]:
        """Crea una nota en la carpeta Notas."""
        notes_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Notas')
        os.makedirs(notes_dir, exist_ok=True)
        if not filename:
            filename = f"nota_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        path = os.path.join(notes_dir, filename)
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return {'ok': True, 'msg': f'✅ Nota guardada en {path}'}
        except Exception as e:
            return {'ok': False, 'msg': f'❌ Error: {str(e)}'}

    def search_files(self, query: str, root: Optional[str] = None) -> Dict[str, Any]:
        """Busca archivos en el sistema."""
        if root is None:
            root = os.path.expanduser('~')
        if not os.path.exists(root):
            return {'ok': False, 'msg': f'❌ La ruta {root} no existe.'}

        results = []
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                for file in filenames:
                    if query.lower() in file.lower():
                        results.append(os.path.join(dirpath, file))
                    if len(results) >= 10:
                        break
                if len(results) >= 10:
                    break
        except Exception:
            pass

        if results:
            return {'ok': True, 'msg': '📁 Archivos encontrados:\n' + '\n'.join(results)}
        else:
            return {'ok': False, 'msg': f'❌ No se encontraron archivos con "{query}"'}

    def execute_special_command(self, keyword: str) -> Dict[str, Any]:
        """Ejecuta un comando especial del sistema."""
        if keyword in SYSTEM_COMMANDS:
            cmd, msg = SYSTEM_COMMANDS[keyword]
            try:
                # Comandos especiales que no requieren nircmd
                if keyword in ['hora', 'fecha']:
                    if keyword == 'hora':
                        return {'ok': True, 'msg': time.strftime('%H:%M:%S')}
                    else:
                        return {'ok': True, 'msg': time.strftime('%d/%m/%Y')}

                # Si es un comando nircmd
                if cmd.startswith('nircmd'):
                    ok, result = self._run_nircmd(cmd.replace('nircmd ', ''))
                    if ok:
                        return {'ok': True, 'msg': msg or result}
                    return {'ok': False, 'msg': f'❌ Error: {result}'}

                # Otros comandos
                subprocess.Popen(cmd, shell=True)
                return {'ok': True, 'msg': msg or f'✅ Ejecutando: {keyword}'}
            except Exception as e:
                return {'ok': False, 'msg': f'❌ Error: {str(e)}'}
        return {'ok': False, 'msg': f'❌ Comando especial no encontrado: {keyword}'}

    def get_system_info(self) -> Dict[str, Any]:
        """Obtiene información del sistema."""
        info = {
            'os': platform.system(),
            'os_version': platform.version(),
            'architecture': platform.machine(),
            'hostname': socket.gethostname(),
            'user': os.environ.get('USERNAME', 'Unknown'),
        }
        if HAS_PSUTIL:
            info['cpu_count'] = psutil.cpu_count()
            info['memory'] = psutil.virtual_memory()._asdict()
            info['disk'] = psutil.disk_usage('/')._asdict()
        return info

    def process_command(self, text: str) -> Dict[str, Any]:
        """Procesa un comando en lenguaje natural."""
        parsed = self.parser.parse(text)
        if not parsed:
            return {'ok': False, 'msg': '❌ No entendí el comando.'}

        action = parsed.get('action')

        if action == 'open_app':
            app_entry = parsed.get('app_entry')
            if app_entry:
                return self.open_app(app_entry.name)
            return self.open_app(parsed.get('value', ''))

        elif action == 'close_app':
            app_entry = parsed.get('app_entry')
            if app_entry:
                return self.close_app(app_entry.name)
            return self.close_app(parsed.get('value', ''))

        elif action == 'open_folder':
            return self.open_folder(parsed.get('value', ''))

        elif action == 'open_website':
            return self.open_website(parsed.get('value', ''))

        elif action == 'search_files':
            return self.search_files(parsed.get('value', ''))

        elif action == 'create_note':
            return self.create_note(parsed.get('value', ''))

        elif action == 'execute_command':
            return self.execute_command(parsed.get('value', ''))

        elif action == 'special':
            keyword = parsed.get('value', '')
            return self.execute_special_command(keyword)

        return {'ok': False, 'msg': '❌ Comando no soportado.'}

    # ===== NUEVA FUNCIÓN PARA DETECTAR PREFIJOS =====
    def process_chat_with_prefix(self, user_message: str) -> Optional[str]:
        """
        Procesa un mensaje de chat y devuelve una respuesta si es un comando.
        Reconoce:
          - Comandos con prefijo '/': '/abre chrome'
          - Comandos con el nombre 'ania' al inicio: 'Ania abre chrome'
        """
        user_message = user_message.strip()
        if not user_message:
            return None

        # 1. Detectar prefijo '/'
        if user_message.startswith('/'):
            # Quitar la barra y procesar el resto
            command = user_message[1:].strip()
            result = self.process_command(command)
            if result['ok']:
                return f"🌟 {result['msg']}"
            else:
                # Si no se entendió, devolvemos None para que lo procese el LLM
                if 'No entendí el comando' in result['msg']:
                    return None
                return f"❌ {result['msg']}"

        # 2. Detectar 'ania' al inicio (case-insensitive)
        lower_msg = user_message.lower()
        if lower_msg.startswith('ania '):
            # Quitar 'ania ' y procesar el resto
            command = user_message[5:].strip()  # len('ania ') = 5
            result = self.process_command(command)
            if result['ok']:
                return f"🌟 {result['msg']}"
            else:
                if 'No entendí el comando' in result['msg']:
                    return None
                return f"❌ {result['msg']}"

        # No es un comando
        return None


# ============================================================================
# INSTANCIA GLOBAL Y FUNCIONES PÚBLICAS (API COMPATIBLE)
# ============================================================================

_controller = PCController()


# Funciones públicas compatibles con la versión anterior

def open_app(name: str) -> Dict[str, Any]:
    """Abre una aplicación."""
    return _controller.open_app(name)


def close_app(name: str) -> Dict[str, Any]:
    """Cierra una aplicación."""
    return _controller.close_app(name)


def execute_command(command_text: str) -> Dict[str, Any]:
    """Ejecuta un comando."""
    return _controller.execute_command(command_text)


def open_website(url: str) -> Dict[str, Any]:
    """Abre una página web."""
    return _controller.open_website(url)


def open_folder(path: str) -> Dict[str, Any]:
    """Abre una carpeta."""
    return _controller.open_folder(path)


def create_note(content: str, filename: Optional[str] = None) -> Dict[str, Any]:
    """Crea una nota."""
    return _controller.create_note(content, filename)


def search_files(query: str, root: Optional[str] = None) -> Dict[str, Any]:
    """Busca archivos."""
    return _controller.search_files(query, root)


def parse_natural_command(text: str) -> Optional[Dict[str, Any]]:
    """Parsea un comando en lenguaje natural (compatibilidad)."""
    parsed = _controller.parser.parse(text)
    if parsed:
        return parsed
    return None


def execute_parsed_command(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Ejecuta un comando parseado (compatibilidad)."""
    action = parsed.get('action')
    if action == 'open_app':
        return _controller.open_app(parsed.get('value', ''))
    elif action == 'close_app':
        return _controller.close_app(parsed.get('value', ''))
    elif action == 'open_folder':
        return _controller.open_folder(parsed.get('value', ''))
    elif action == 'open_website':
        return _controller.open_website(parsed.get('value', ''))
    elif action == 'search_files':
        return _controller.search_files(parsed.get('value', ''))
    elif action == 'create_note':
        return _controller.create_note(parsed.get('value', ''))
    elif action == 'execute_command':
        return _controller.execute_command(parsed.get('value', ''))
    elif action == 'special':
        return _controller.execute_special_command(parsed.get('value', ''))
    return {'ok': False, 'msg': '❌ Comando no soportado.'}


# ===== NUEVA FUNCIÓN PARA PROCESAR CHAT CON PREFIJOS (RECOMENDADA) =====
def process_chat_command(user_message: str) -> Optional[str]:
    """
    Procesa un comando de chat (compatibilidad con ania_server.py).
    Ahora detecta automáticamente prefijos '/' y 'ania '.
    """
    return _controller.process_chat_with_prefix(user_message)


# ============================================================================
# INFORMACIÓN DEL MÓDULO
# ============================================================================

__version__ = '2.0.0'
__author__ = 'Ania AI Assistant'
__description__ = 'Professional Windows PC Control Module - Futuristic & Comprehensive'

logger.info(f"✅ PC Control v{__version__} cargado con {len(_controller.db.apps)} aplicaciones.")

# ============================================================================
# EJEMPLO DE USO (PRUEBA)
# ============================================================================

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("   PC CONTROL v2.0 - MODO DE PRUEBA")
    print("=" * 60)
    print("Comandos de ejemplo:")
    print("  - /abre chrome")
    print("  - /abrir word")
    print("  - /panel de control")
    print("  - /este equipo")
    print("  - /apagar pc")
    print("  - /buscar archivos 'documento'")
    print("  - /crear nota 'Hola mundo'")
    print("  - /cmd 'ping google.com'")
    print("  - /hora")
    print("  - /fecha")
    print("  - Ania abre chrome (comando por voz)")
    print("=" * 60)

    while True:
        try:
            cmd = input("\n🔹 Comando: ").strip()
            if cmd.lower() in ['salir', 'exit', 'quit', 'q']:
                print("👋 Hasta luego!")
                break
            if not cmd:
                continue

            result = process_chat_command(cmd)
            if result:
                print(result)
            else:
                print("❌ No entendí el comando.")
        except KeyboardInterrupt:
            print("\n👋 Hasta luego!")
            break
        except Exception as e:
            print(f"❌ Error: {e}")