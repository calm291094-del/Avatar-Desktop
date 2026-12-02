import subprocess
import os

print("🧠 Activando Protocolo de Enfoque Profundo...")

try:
    # 1. Silenciar volumen
    subprocess.run(["powershell", "-command", "$w=New-Object -ComObject wscript.shell; $w.SendKeys('{VOLUME_MUTE}')"], capture_output=True)
    
    # 2. (Opcional) Cerrar apps de distracción (ejemplo: Spotify, Discord)
    # subprocess.run(["taskkill", "/F", "/IM", "Spotify.exe"], capture_output=True)
    
    # 3. Abrir bloc de notas o tu IDE favorito para trabajar
    # subprocess.Popen("notepad.exe", shell=True)
    
    print("✅ Entorno configurado: Notificaciones silenciadas. Es hora de brillar. ¡Tú puedes!")
except Exception as e:
    print(f"⚠️ No se pudo completar el protocolo: {e}")