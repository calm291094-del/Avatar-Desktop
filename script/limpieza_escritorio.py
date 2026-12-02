import os
import shutil

# Cambia esta ruta a tu carpeta de Descargas o Escritorio si lo prefieres
TARGET_DIR = os.path.join(os.path.expanduser("~"), "Downloads")

if not os.path.exists(TARGET_DIR):
    print(f"⚠️ La carpeta {TARGET_DIR} no existe.")
else:
    organized = 0
    for filename in os.listdir(TARGET_DIR):
        filepath = os.path.join(TARGET_DIR, filename)
        if os.path.isfile(filepath):
            ext = filename.split('.')[-1].lower() if '.' in filename else 'otros'
            
            # Crear carpeta si no existe
            folder_path = os.path.join(TARGET_DIR, ext.upper())
            if not os.path.exists(folder_path):
                os.makedirs(folder_path)
            
            # Mover archivo
            try:
                shutil.move(filepath, os.path.join(folder_path, filename))
                organized += 1
            except Exception:
                pass # Ignorar archivos en uso
    
    print(f"✅ Protocolo de limpieza completado. Se organizaron {organized} archivos en '{TARGET_DIR}'. Tu espacio está impecable.")