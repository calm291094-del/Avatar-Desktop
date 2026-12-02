#!/usr/bin/env python3
"""
Ania Mascota - estilo Sheep / eSheep
Sin Firefox, sin pywebview, 100% offline.
Ventana transparente, siempre visible, arrastrable, con menú y animación.
"""

import os
import sys
import time
import math
import random
import threading
import subprocess
import webbrowser
import urllib.request
import tkinter as tk

# ========== RUTAS ==========
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AVATAR_DIR = os.path.join(BASE_DIR, 'avatar')
PIPER_DIR = os.path.join(BASE_DIR, 'piper_tts')
TEMP_DIR = os.path.join(BASE_DIR, 'temp')
SERVER_SCRIPT = os.path.join(BASE_DIR, 'ania_server.py')

PIPER_EXE = os.path.join(PIPER_DIR, 'piper.exe')
PIPER_MODEL = None

if os.path.isdir(PIPER_DIR):
    for f in os.listdir(PIPER_DIR):
        if f.endswith('.onnx') and not f.endswith('.json'):
            PIPER_MODEL = os.path.join(PIPER_DIR, f)
            break

# ========== VENTANA ==========
WIDTH = 240
HEIGHT = 300
MAGENTA = '#FF00FF'

server_process = None
own_server = False

bubble_text = ''
bubble_until = 0

root = tk.Tk()
root.overrideredirect(True)
root.attributes('-topmost', True)
root.attributes('-transparentcolor', MAGENTA)
root.configure(bg=MAGENTA)

screen_w = root.winfo_screenwidth()
screen_h = root.winfo_screenheight()

x = 150
y = screen_h - HEIGHT - 90

root.geometry(f'{WIDTH}x{HEIGHT}+{x}+{y}')

canvas = tk.Canvas(
    root,
    width=WIDTH,
    height=HEIGHT,
    bg=MAGENTA,
    highlightthickness=0
)
canvas.pack()
canvas.config(cursor='fleur')


# ========== UTILIDADES ==========
def log(msg):
    print(f"[ANIA] {msg}")


def show_bubble(text, seconds=3):
    global bubble_text, bubble_until
    bubble_text = text
    bubble_until = time.time() + seconds


# ========== SERVIDOR ==========
def server_ready():
    try:
        with urllib.request.urlopen(
            'http://127.0.0.1:8080/api/status',
            timeout=0.7
        ) as r:
            return r.getcode() == 200
    except Exception:
        return False


def start_server():
    global server_process, own_server

    if server_ready():
        return True

    if not os.path.isfile(SERVER_SCRIPT):
        return False

    log("Iniciando servidor Ania...")

    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

    server_process = subprocess.Popen(
        [sys.executable, SERVER_SCRIPT],
        cwd=BASE_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        creationflags=flags
    )

    own_server = True

    for _ in range(30):
        if server_ready():
            log("Servidor listo")
            return True
        time.sleep(0.4)

    log("Servidor no respondió")
    return False


def stop_server():
    global server_process

    if server_process and own_server:
        try:
            server_process.terminate()
            server_process.wait(timeout=3)
        except Exception:
            pass


def start_server_background():
    try:
        if not server_ready():
            start_server()
    except Exception:
        pass


# ========== VOZ ==========
def _speak(text):
    try:
        if os.path.isfile(PIPER_EXE) and PIPER_MODEL:
            os.makedirs(TEMP_DIR, exist_ok=True)
            out = os.path.join(TEMP_DIR, f'ania_{int(time.time()*1000)}.wav')

            cmd = [
                PIPER_EXE,
                '--model', PIPER_MODEL,
                '--output_file', out
            ]

            proc = subprocess.run(
                cmd,
                input=text.encode('utf-8'),
                capture_output=True,
                timeout=30
            )

            if proc.returncode == 0 and os.path.exists(out):
                if os.name == 'nt':
                    import winsound
                    winsound.PlaySound(
                        out,
                        winsound.SND_FILENAME | winsound.SND_ASYNC
                    )
                return
    except Exception:
        pass

    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    except Exception:
        pass


def speak(text):
    threading.Thread(target=_speak, args=(text,), daemon=True).start()


# ========== ACCIONES ==========
def greet():
    show_bubble("¡Hola! Soy Ania")
    speak("Hola, soy Ania")


def open_web():
    show_bubble("Abriendo Ania Web...")

    def worker():
        try:
            if not server_ready():
                start_server()
                time.sleep(2)
            webbrowser.open('http://127.0.0.1:8080')
        except Exception:
            show_bubble("No pude abrir la web")

    threading.Thread(target=worker, daemon=True).start()


def quit_app():
    stop_server()
    root.destroy()


# ========== MENÚ ==========
menu = tk.Menu(
    root,
    tearoff=0,
    bg='#0f172a',
    fg='#e5e7eb',
    activebackground='#7c3aed',
    activeforeground='white'
)

walk_var = tk.BooleanVar(value=True)

menu.add_checkbutton(label='Deambular', variable=walk_var)
menu.add_command(label='Saludar', command=greet)
menu.add_command(label='Abrir Ania Web', command=open_web)
menu.add_separator()
menu.add_command(label='Salir', command=quit_app)


# ========== CREAR DIBUJO ==========
canvas.create_oval(0, 0, 10, 10, tags='shadow', fill='#0f172a', outline='')
canvas.create_oval(0, 0, 10, 10, tags='ring_outer', outline='#7c3aed', width=2)
canvas.create_oval(0, 0, 10, 10, tags='ring_inner', outline='#22d3ee', width=1)

canvas.create_oval(0, 0, 10, 10, tags='ear_l', fill='#a78bfa', outline='#c4b5fd', width=2)
canvas.create_oval(0, 0, 10, 10, tags='ear_r', fill='#a78bfa', outline='#c4b5fd', width=2)

canvas.create_oval(0, 0, 10, 10, tags='core', fill='#06b6d4', outline='#67e8f9', width=2)

canvas.create_oval(0, 0, 10, 10, tags='cheek_l', fill='#f9a8d4', outline='')
canvas.create_oval(0, 0, 10, 10, tags='cheek_r', fill='#f9a8d4', outline='')

for i in range(8):
    color = '#22d3ee' if i % 2 == 0 else '#a78bfa'
    canvas.create_oval(0, 0, 6, 6, tags=f'p{i}', fill=color, outline='')

canvas.create_oval(0, 0, 10, 10, tags='eye_l', fill='#0f172a', outline='')
canvas.create_oval(0, 0, 10, 10, tags='eye_r', fill='#0f172a', outline='')

canvas.create_arc(
    0, 0, 10, 10,
    tags='mouth',
    style='arc',
    outline='#0f172a',
    width=2,
    start=200,
    extent=140
)

canvas.create_text(
    WIDTH // 2,
    24,
    tags='bubble',
    text='',
    fill='#f8fafc',
    font=('Segoe UI', 9, 'bold')
)


# ========== ARRASTRE ==========
dragging = False
drag_dx = 0
drag_dy = 0
pause_until = 0
direction = 1

next_blink = time.time() + 3
blink_start = 0


def on_press(e):
    global dragging, drag_dx, drag_dy
    dragging = True
    drag_dx = e.x_root - root.winfo_x()
    drag_dy = e.y_root - root.winfo_y()


def on_move(e):
    global x, y

    if dragging:
        x = e.x_root - drag_dx
        y = e.y_root - drag_dy
        root.geometry(f'+{int(x)}+{int(y)}')


def on_release(e):
    global dragging, pause_until
    dragging = False
    pause_until = time.time() + 4


def show_menu(e):
    menu.tk_popup(e.x_root, e.y_root)


canvas.bind('<ButtonPress-1>', on_press)
canvas.bind('<B1-Motion>', on_move)
canvas.bind('<ButtonRelease-1>', on_release)
canvas.bind('<Double-Button-1>', lambda e: greet())
canvas.bind('<Button-3>', show_menu)


# ========== ANIMACIÓN ==========
def animate():
    global x, direction, pause_until, next_blink, blink_start

    t = time.time()

    # Deambular como mascota
    if walk_var.get() and not dragging and t > pause_until:
        x += 2 * direction

        if x <= 0:
            direction = 1
        elif x >= screen_w - WIDTH:
            direction = -1

        root.geometry(f'+{int(x)}+{int(y)}')

    # Flotación suave
    bob = math.sin(t * 2.2) * 7
    cx = WIDTH // 2
    cy = 130 + bob

    # Parpadeo
    if t > next_blink:
        blink_start = t
        next_blink = t + random.uniform(2.5, 6.0)

    eye_h = 8
    if blink_start and t - blink_start < 0.12:
        eye_h = 1

    # Sombra
    canvas.coords('shadow', cx - 55, 245, cx + 55, 262)

    # Anillos
    r_outer = 86 + math.sin(t * 1.7) * 4
    canvas.coords('ring_outer', cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer)

    r_inner = 70 + math.sin(t * 2.4 + 1.2) * 4
    canvas.coords('ring_inner', cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner)

    # Orejitas / adornos
    ear_r = 15
    ear_y = cy - 55
    canvas.coords('ear_l', cx - 52 - ear_r, ear_y - ear_r, cx - 52 + ear_r, ear_y + ear_r)
    canvas.coords('ear_r', cx + 52 - ear_r, ear_y - ear_r, cx + 52 + ear_r, ear_y + ear_r)

    # Núcleo
    r_core = 54 + math.sin(t * 3.2) * 2.5
    canvas.coords('core', cx - r_core, cy - r_core, cx + r_core, cy + r_core)

    # Mejillas
    canvas.coords('cheek_l', cx - 40, cy + 6, cx - 26, cy + 15)
    canvas.coords('cheek_r', cx + 26, cy + 6, cx + 40, cy + 15)

    # Ojos
    ew = 7
    eh = eye_h

    canvas.coords('eye_l', cx - 27 - ew, cy - 16 - eh, cx - 27 + ew, cy - 16 + eh)
    canvas.coords('eye_r', cx + 27 - ew, cy - 16 - eh, cx + 27 + ew, cy - 16 + eh)

    # Boca
    mw = 18
    mh = 12
    canvas.coords('mouth', cx - mw, cy - 2, cx + mw, cy + mh)
    canvas.itemconfig('mouth', start=200, extent=140)

    # Partículas orbitando
    for i in range(8):
        angle = t * 2.0 + i * (2 * math.pi / 8)
        pr = 76 + math.sin(t * 3 + i) * 4
        px = cx + math.cos(angle) * pr
        py = cy + math.sin(angle) * pr * 0.72
        r = 3 + (i % 2)
        canvas.coords(f'p{i}', px - r, py - r, px + r, py + r)

    # Burbuja de diálogo
    if t < bubble_until:
        canvas.itemconfig('bubble', text=bubble_text)
        canvas.coords('bubble', cx, 22)
    else:
        canvas.itemconfig('bubble', text='')

    root.after(33, animate)


# ========== MAIN ==========
if __name__ == '__main__':
    log("ANIA DESKTOP MASCOTA - estilo Sheep")
    log("Arrastra con clic izquierdo")
    log("Doble clic: saludar")
    log("Clic derecho: menú")
    log("Cerrar: menú > Salir")

    threading.Thread(target=start_server_background, daemon=True).start()

    root.after(700, lambda: show_bubble("Ania activa", 3))

    animate()
    root.mainloop()