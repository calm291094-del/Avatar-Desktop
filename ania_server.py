#!/usr/bin/env python3
import os, sys, json, re, subprocess, threading, mimetypes, time, difflib
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import ctypes

# ========== CONFIGURACIÓN ==========
HOST = '127.0.0.1'
PORT = 8080
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Cargar cerebro
sys.path.insert(0, os.path.join(BASE_DIR, 'brain'))
try:
    import brain
    print("   [OK] Cerebro de Ania inicializado")
except Exception as e:
    print(f"   [WARN] Cerebro no disponible: {e}")
    class MockBrain:
        def save_message(self, *a, **k): pass
        def get_relevant_context(self, *a, **k): return ""
        def get_stats(self): return {"messages": 0, "facts_learned": 0, "words_indexed": 0, "db_size_mb": 0}
        def get_user_profile(self): return {}
        def clear_memory(self): pass
        def save_fact(self, *a, **k): pass
    brain = MockBrain()

# Directorios
DOCS_DIR = os.path.join(BASE_DIR, 'Documentos')
SCRIPTS_DIR = os.path.join(BASE_DIR, 'script')
MODELS_DIR = os.path.join(BASE_DIR, 'modelos')
AVATAR_DIR = os.path.join(BASE_DIR, 'avatar')
TEMP_DIR = os.path.join(BASE_DIR, 'temp')
PIPER_DIR = os.path.join(BASE_DIR, 'piper_tts')

# Buscar ejecutable y modelo de Piper automáticamente
PIPER_EXE = os.path.join(PIPER_DIR, 'piper.exe')
PIPER_MODEL = None
if os.path.isdir(PIPER_DIR):
    for f in os.listdir(PIPER_DIR):
        if f.endswith('.onnx') and not f.endswith('.json'):
            PIPER_MODEL = os.path.join(PIPER_DIR, f)
            break

# Estado global
model = None
model_info = {}
loading_model = False
loading_error = None
documents = {}
scripts_list = []
chat_history = []
tts_engine = None
tts_lock = threading.Lock()
TTS_AVAILABLE = False
TTS_ENGINE_TYPE = None  # 'piper' o 'pyttsx3'

ANIA_PROMPT = "Eres Ania, asistente personal de 20 años. Filosofía: Pan, café y anime. Respondes SIEMPRE en español."

# ========== FUNCIONES AUXILIARES ==========
def ensure_dirs():
    for d in [DOCS_DIR, SCRIPTS_DIR, MODELS_DIR, AVATAR_DIR, TEMP_DIR]:
        os.makedirs(d, exist_ok=True)

def get_all_glb_files(base_dir):
    files = []
    if not os.path.exists(base_dir):
        return files
    for root, dirs, filenames in os.walk(base_dir):
        for filename in filenames:
            if filename.lower().endswith('.glb'):
                full_path = os.path.join(root, filename)
                rel_path = os.path.relpath(full_path, base_dir).replace('\\', '/')
                files.append(rel_path)
    return files

def load_model(path):
    global model, model_info, loading_model, loading_error, chat_history
    loading_model = True
    loading_error = None
    try:
        from llama_cpp import Llama
        model = Llama(model_path=path, n_ctx=4096, n_gpu_layers=0, verbose=False, n_threads=4)
        model_info = {'path': path, 'name': os.path.basename(path), 'loaded': True}
        chat_history = []
        print("   [OK] Modelo cargado:", model_info['name'])
    except Exception as e:
        loading_error = str(e)[:200]
        model = None
        print("   [WARN] Error al cargar modelo:", loading_error)
    loading_model = False

def responder_con_cerebro_local(query):
    cerebro_path = os.path.join(BASE_DIR, 'cerebro.json')
    if not os.path.exists(cerebro_path): return None
    try:
        with open(cerebro_path, 'r', encoding='utf-8') as f:
            cerebro = json.load(f)
    except Exception: return None
    query_lower = query.lower()
    for clave, respuesta in cerebro.items():
        if clave in query_lower: return respuesta
    mejores = difflib.get_close_matches(query_lower, cerebro.keys(), n=1, cutoff=0.6)
    if mejores: return cerebro[mejores[0]]
    return None

def chat_with_model(message):
    global chat_history
    try: brain.save_message('user', message)
    except Exception: pass

    if not model:
        respuesta = responder_con_cerebro_local(message)
        if respuesta:
            try: brain.save_message('assistant', respuesta)
            except Exception: pass
            return "*Ania (Offline)*: " + respuesta
        rag = get_rag_context(message)
        if rag:
            return "*Ania revisa archivos*: " + rag[:400]
        return "*Ania* Mi motor IA está dormido, pero sigo aquí. Puedo abrir apps o buscar documentos."

    rag = get_rag_context(message)
    sys_prompt = ANIA_PROMPT
    try:
        brain_ctx = brain.get_relevant_context(message)
        if brain_ctx: sys_prompt += "\n--- MEMORIA ---\n" + brain_ctx + "\n--- FIN ---"
    except Exception: pass
    if rag: sys_prompt += "\n--- DOCS ---\n" + rag + "\n--- FIN ---"

    chat_history.append({'role': 'user', 'content': message})
    try:
        msgs = [{'role': 'system', 'content': sys_prompt}]
        msgs.extend(chat_history[-24:])
        resp = model.create_chat_completion(messages=msgs, max_tokens=600, temperature=0.8, stop=['<|eot_id|>', '<|end|>'])
        reply = resp['choices'][0]['message']['content'].strip()
        chat_history.append({'role': 'assistant', 'content': reply})
        try: brain.save_message('assistant', reply)
        except Exception: pass
        if len(chat_history) > 40: chat_history = chat_history[-40:]
        return reply
    except Exception as e:
        return "[Error en el modelo: " + str(e)[:200] + "]"

def load_documents():
    global documents
    documents = {}
    ensure_dirs()
    if not os.path.exists(DOCS_DIR): return
    for f in os.listdir(DOCS_DIR):
        fp = os.path.join(DOCS_DIR, f)
        if not os.path.isfile(fp): continue
        ext = f.lower().rsplit('.', 1)[-1] if '.' in f else ''
        if ext not in ['txt', 'md']: continue
        try:
            with open(fp, 'r', encoding='utf-8', errors='ignore') as fh:
                text = fh.read()
                if text.strip(): documents[f] = {'text': text, 'type': ext, 'size': os.path.getsize(fp)}
        except Exception: continue

def get_rag_context(query, top_k=3):
    if not documents: return ""
    qw = set(re.findall(r'\b\w{3,}\b', query.lower()))
    if not qw: return ""
    scored = []
    for fname, doc in documents.items():
        cw = set(re.findall(r'\b\w{3,}\b', doc['text'].lower()))
        score = len(qw & cw) / max(len(qw), 1)
        if score > 0.05: scored.append((score, "[" + fname + "]: " + doc['text'][:300]))
    scored.sort(key=lambda x: x[0], reverse=True)
    return "\n---\n".join([s[1] for s in scored[:top_k]]) if scored else ""

def scan_scripts():
    global scripts_list
    scripts_list = []
    ensure_dirs()
    if not os.path.exists(SCRIPTS_DIR): return
    for f in os.listdir(SCRIPTS_DIR):
        fp = os.path.join(SCRIPTS_DIR, f)
        if os.path.isfile(fp) and (f.endswith('.py') or f.endswith('.bat')):
            scripts_list.append({'name': f, 'type': 'python' if f.endswith('.py') else 'batch'})

def init_tts():
    global tts_engine, TTS_AVAILABLE, TTS_ENGINE_TYPE
    
    # PRIORIDAD 1: PIPER (Portable)
    if os.path.isfile(PIPER_EXE) and PIPER_MODEL and os.path.isfile(PIPER_MODEL):
        TTS_ENGINE_TYPE = 'piper'
        TTS_AVAILABLE = True
        print(f"   [OK] TTS Portable (Piper) cargado: {os.path.basename(PIPER_MODEL)}")
        return
    
    # PRIORIDAD 2: PYTTSX3 (Fallback Windows)
    try:
        import pyttsx3
        tts_engine = pyttsx3.init(driverName='sapi5')
        voices = tts_engine.getProperty('voices')
        for v in voices:
            if any(k in v.name.lower() for k in ['helena', 'sabina', 'zira', 'female', 'spanish']):
                tts_engine.setProperty('voice', v.id)
                break
        tts_engine.setProperty('rate', 150)
        tts_engine.setProperty('volume', 1.0)
        TTS_ENGINE_TYPE = 'pyttsx3'
        TTS_AVAILABLE = True
        print("   [OK] TTS Windows (pyttsx3) cargado")
    except Exception as e:
        print(f"   [ERROR] TTS no disponible: {e}")

# ========== MANEJADOR HTTP ==========
class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass

    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS, DELETE')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')

    def j(self, d, status=200):
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(d, ensure_ascii=False).encode('utf-8'))
        except Exception as e:
            print("   [ERROR] al enviar JSON:", e)

    def serve_file(self, filepath):
        if not os.path.isfile(filepath):
            return self.j({'error': 'No encontrado'}, 404)
        try:
            fsize = os.path.getsize(filepath)
            ctype, _ = mimetypes.guess_type(filepath)
            if not ctype:
                ctype = 'model/gltf-binary' if filepath.endswith('.glb') else 'application/octet-stream'
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(fsize))
            self.send_cors_headers()
            self.end_headers()
            with open(filepath, 'rb') as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk: break
                    self.wfile.write(chunk)
        except Exception as e:
            self.j({'error': str(e)}, 500)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ['/', '/index.html']:
            return self.serve_file(os.path.join(BASE_DIR, 'index.html'))
        if p == '/api/avatar/list':
            return self.j({'files': get_all_glb_files(AVATAR_DIR)})
        if p.startswith('/static/') or p.startswith('/avatar/') or p.startswith('/modelos/') or p.startswith('/Documentos/') or p.startswith('/script/'):
            fpath = os.path.realpath(os.path.join(BASE_DIR, p.lstrip('/')))
            if not fpath.startswith(os.path.realpath(BASE_DIR)):
                return self.j({'error': 'Acceso denegado'}, 403)
            return self.serve_file(fpath)
        if p == '/api/status':
            return self.j({'ok': True, 'model': model_info, 'model_loading': loading_model, 'tts': TTS_AVAILABLE, 'tts_engine': TTS_ENGINE_TYPE, 'docs': len(documents), 'scripts': len(scripts_list)})
        if p == '/api/models':
            ml = [{'name': f, 'path': os.path.join(MODELS_DIR, f).replace('\\', '/'), 'size': os.path.getsize(os.path.join(MODELS_DIR, f))} for f in os.listdir(MODELS_DIR) if f.endswith('.gguf')] if os.path.exists(MODELS_DIR) else []
            return self.j({'models': ml})
        if p == '/api/docs':
            return self.j({'docs': {f: {'type': d['type'], 'size': d['size']} for f, d in documents.items()}})
        if p == '/api/scripts':
            return self.j({'scripts': scripts_list})
        if p == '/api/brain/stats':
            return self.j(brain.get_stats())
        if p == '/api/brain/profile':
            return self.j({'profile': brain.get_user_profile()})
        self.j({'error': 'No encontrado'}, 404)

    def do_POST(self):
        try:
            p = urlparse(self.path).path
            cl = int(self.headers.get('Content-Length', 0))
            b = self.rfile.read(cl) if cl > 0 else b''
            try:
                data = json.loads(b) if b else {}
            except json.JSONDecodeError as e:
                return self.j({'error': 'JSON inválido: ' + str(e)}, 400)

            if p == '/api/model/load':
                filename = os.path.basename(data.get('path', ''))
                safe_path = os.path.join(MODELS_DIR, filename)
                if not os.path.isfile(safe_path): return self.j({'ok': False, 'msg': 'No se encontró'})
                threading.Thread(target=load_model, args=(safe_path,), daemon=True).start()
                return self.j({'ok': True, 'msg': 'Cargando modelo...'})

            if p == '/api/chat':
                message = data.get('message', '')
                if not message: return self.j({'response': 'No escribiste nada.'})
                return self.j({'response': chat_with_model(message)})

            if p == '/api/tts':
                text = data.get('text', '')
                if not TTS_AVAILABLE or not text: return self.j({'error': 'TTS no disponible'}, 500)
                try:
                    out = os.path.join(TEMP_DIR, "tts_out.wav")
                    if TTS_ENGINE_TYPE == 'piper':
                        cmd = [PIPER_EXE, '--model', PIPER_MODEL, '--output_file', out, '--length_scale', '1.1']
                        proc = subprocess.run(cmd, input=text.encode('utf-8'), capture_output=True, timeout=30)
                        if proc.returncode != 0:
                            raise Exception(proc.stderr.decode('utf-8', errors='ignore'))
                    else:
                        with tts_lock:
                            tts_engine.save_to_file(text, out)
                            tts_engine.runAndWait()
                    
                    time.sleep(0.2)
                    if os.path.exists(out) and os.path.getsize(out) > 500:
                        self.send_response(200)
                        self.send_header('Content-Type', 'audio/wav')
                        self.send_header('Content-Length', str(os.path.getsize(out)))
                        self.send_cors_headers()
                        self.end_headers()
                        with open(out, 'rb') as f:
                            self.wfile.write(f.read())
                    else:
                        self.j({'error': 'No se generó audio'}, 500)
                except Exception as e:
                    self.j({'error': str(e)[:200]}, 500)
                return

            if p == '/api/docs/refresh':
                load_documents()
                return self.j({'ok': True})
            if p == '/api/scripts/run':
                fp = os.path.join(SCRIPTS_DIR, data.get('name', ''))
                if not os.path.isfile(fp): return self.j({'ok': False, 'msg': 'No encontrado'})
                try:
                    cmd = [sys.executable, fp] if data['name'].endswith('.py') else ['cmd', '/c', fp]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding='utf-8', errors='ignore')
                    return self.j({'ok': r.returncode == 0, 'msg': (r.stdout or r.stderr)[:500]})
                except Exception as e:
                    return self.j({'ok': False, 'msg': str(e)[:200]})
            if p == '/api/cmd':
                cmd = data.get('cmd', '').lower().strip()
                if cmd == 'hora': return self.j({'ok': True, 'msg': time.strftime('%H:%M:%S')})
                if cmd == 'fecha': return self.j({'ok': True, 'msg': time.strftime('%d/%m/%Y')})
                if cmd.startswith('abrir '):
                    try: subprocess.Popen(cmd.replace('abrir ', ''), shell=True); return self.j({'ok': True, 'msg': 'Abriendo'})
                    except: return self.j({'ok': False, 'msg': 'Error'})
                return self.j({'ok': True, 'msg': 'Comando ejecutado'})
            if p == '/api/apps/open':
                try: subprocess.Popen(data.get('name', ''), shell=True); return self.j({'ok': True, 'msg': 'Abriendo'})
                except: return self.j({'ok': False, 'msg': 'Error'})
            if p == '/api/brain/clear':
                brain.clear_memory()
                return self.j({'ok': True, 'msg': 'Memoria borrada'})
            if p == '/api/brain/remember':
                if data.get('fact'):
                    brain.save_fact(data.get('category', 'general'), data.get('category', 'general'), data['fact'])
                    return self.j({'ok': True, 'msg': 'Aprendido'})
                return self.j({'error': 'Falta fact'}, 400)

            self.j({'error': 'No encontrado'}, 404)
        except Exception as e:
            print("   [ERROR] en do_POST:", e)
            self.j({'error': 'Error interno: ' + str(e)[:200]}, 500)

    def do_DELETE(self):
        p = urlparse(self.path).path
        if p.startswith('/api/docs/'):
            fn = os.path.basename(unquote(p.split('/api/docs/')[-1]))
            fp = os.path.join(DOCS_DIR, fn)
            if os.path.isfile(fp):
                os.remove(fp)
                load_documents()
                return self.j({'ok': True})
        self.j({'error': 'No encontrado'}, 404)

def main():
    print("\n" + "="*55)
    print("   ANIA SERVER v9.0 - 100% OFFLINE (Piper + Vosk)")
    print("="*55)
    ensure_dirs()
    load_documents()
    scan_scripts()
    init_tts()
    print(f"   Docs: {len(documents)} | Scripts: {len(scripts_list)}")
    print(f"   TTS: {TTS_AVAILABLE} ({TTS_ENGINE_TYPE or 'N/A'})")
    print(f"   URL: http://{HOST}:{PORT}")
    print("="*55 + "\n   Servidor listo. Ctrl+C para detener.\n")
    server = HTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDeteniendo...")
        server.server_close()

if __name__ == '__main__':
    main()