import os
import re
import json
import sqlite3
import threading
from datetime import datetime
from collections import defaultdict

BRAIN_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BRAIN_DIR, 'memory.db')
db_lock = threading.Lock()

def init_brain():
    os.makedirs(BRAIN_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS conversations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  timestamp TEXT,
                  role TEXT,
                  content TEXT,
                  importance REAL DEFAULT 0.5)''')
    c.execute('''CREATE TABLE IF NOT EXISTS facts
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  category TEXT,
                  key TEXT,
                  value TEXT,
                  confidence REAL DEFAULT 0.8,
                  first_seen TEXT,
                  last_seen TEXT,
                  mentions INTEGER DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS preferences
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id TEXT DEFAULT "default",
                  key TEXT UNIQUE,
                  value TEXT,
                  updated TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS word_index
                 (word TEXT,
                  conv_id INTEGER,
                  frequency INTEGER,
                  PRIMARY KEY (word, conv_id))''')
    conn.commit()
    conn.close()
    print("   [OK] Cerebro de Ania inicializado")

FACT_PATTERNS = {
    'nombre_usuario': [r'me llamo\s+(\w+)', r'mi nombre es\s+(\w+)', r'soy\s+(\w+)', r'llamame\s+(\w+)'],
    'edad_usuario': [r'tengo\s+(\d+)\s+anos', r'mi edad es\s+(\d+)'],
    'trabajo_usuario': [r'soy\s+(?:un|una)\s+([\w\s]+?)(?:\.|,|$)', r'trabajo\s+(?:de|como|en)\s+([\w\s]+?)(?:\.|,|$)'],
    'gustos': [r'me gusta\s+(.+?)(?:\.|,|$)', r'me encanta\s+(.+?)(?:\.|,|$)'],
    'ubicacion': [r'vivo en\s+(.+?)(?:\.|,|$)', r'soy de\s+(.+?)(?:\.|,|$)'],
}

def extract_facts(text):
    text_lower = text.lower()
    facts = []
    for category, patterns in FACT_PATTERNS.items():
        for pattern in patterns:
            matches = re.findall(pattern, text_lower)
            for match in matches:
                value = match.strip()
                if len(value) > 2 and len(value) < 100:
                    facts.append({'category': category, 'key': category, 'value': value})
    return facts

def calculate_importance(text):
    score = 0.3
    important_words = ['nombre', 'llamo', 'edad', 'anos', 'trabajo', 'gusta', 'encanta', 'favorito', 'familia', 'esposa', 'hijo', 'hermano', 'cumpleanos', 'vivo', 'direccion', 'telefono', 'email', 'correo', 'proyecto', 'idea', 'importante', 'recuerda', 'apunta', 'anota', 'guarda']
    text_lower = text.lower()
    for word in important_words:
        if word in text_lower:
            score += 0.15
    if len(text) < 10:
        score -= 0.2
    elif len(text) > 500:
        score -= 0.1
    return max(0.0, min(1.0, score))

STOPWORDS = set(['el', 'la', 'los', 'las', 'un', 'una', 'de', 'del', 'y', 'o', 'que', 'en', 'con', 'por', 'para', 'es', 'son', 'fue', 'al', 'lo', 'mi', 'tu', 'su', 'yo', 'me', 'te', 'se', 'si', 'no', 'mas', 'muy', 'pero', 'ya', 'bien', 'hay'])

def tokenize(text):
    text = text.lower()
    text = re.sub(r'[^\w\s]', ' ', text)
    words = text.split()
    return [w for w in words if len(w) > 2 and w not in STOPWORDS]

def save_message(role, content):
    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            importance = calculate_importance(content)
            timestamp = datetime.now().isoformat()
            c.execute('INSERT INTO conversations (timestamp, role, content, importance) VALUES (?, ?, ?, ?)',
                      (timestamp, role, content, importance))
            conv_id = c.lastrowid
            words = tokenize(content)
            freq = defaultdict(int)
            for w in words:
                freq[w] += 1
            for word, count in freq.items():
                c.execute('INSERT OR REPLACE INTO word_index (word, conv_id, frequency) VALUES (?, ?, ?)',
                          (word, conv_id, count))
            if role == 'user' and importance > 0.5:
                facts = extract_facts(content)
                for fact in facts:
                    now = datetime.now().isoformat()
                    c.execute('SELECT id FROM facts WHERE category = ? AND key = ?', (fact['category'], fact['key']))
                    existing = c.fetchone()
                    if existing:
                        c.execute('UPDATE facts SET value = ?, last_seen = ?, mentions = mentions + 1 WHERE id = ?',
                                  (fact['value'], now, existing[0]))
                    else:
                        c.execute('INSERT INTO facts (category, key, value, confidence, first_seen, last_seen) VALUES (?, ?, ?, 0.8, ?, ?)',
                                  (fact['category'], fact['key'], fact['value'], now, now))
            conn.commit()
            conn.close()
            return {'saved': True, 'importance': importance, 'conv_id': conv_id}
        except Exception as e:
            print("   [WARN] Error cerebro:", e)
            return {'saved': False}

def get_user_profile():
    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            c.execute('SELECT category, key, value, confidence, mentions FROM facts ORDER BY mentions DESC')
            facts = c.fetchall()
            conn.close()
            profile = {}
            for cat, key, value, conf, mentions in facts:
                if cat not in profile:
                    profile[cat] = []
                profile[cat].append({'value': value, 'confidence': conf, 'mentions': mentions})
            return profile
        except Exception:
            return {}

def get_relevant_context(query, max_facts=5, max_conversations=3):
    context_parts = []
    profile = get_user_profile()
    if profile:
        profile_text = "LO QUE SE DEL USUARIO:\n"
        for cat, facts_list in profile.items():
            for f in facts_list[:2]:
                profile_text += f"- {cat}: {f['value']} (confianza: {int(f['confidence']*100)}%)\n"
        context_parts.append(profile_text)

    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            query_words = tokenize(query)
            if query_words:
                placeholders = ','.join(['?' for _ in query_words])
                sql = f'SELECT conv_id, SUM(frequency) as score FROM word_index WHERE word IN ({placeholders}) GROUP BY conv_id ORDER BY score DESC LIMIT ?'
                c.execute(sql, query_words + [max_conversations])
                results = c.fetchall()
                for conv_id, score in results:
                    c.execute('SELECT role, content FROM conversations WHERE id = ? ORDER BY id', (conv_id,))
                    msgs = c.fetchall()
                    if msgs:
                        conv_text = "CONVERSACIONES RELACIONADAS:\n"
                        for msg in msgs[:4]:
                            conv_text += f"[{msg[0]}]: {msg[1][:200]}\n"
                        conv_text += "---\n"
                        context_parts.append(conv_text)
            conn.close()
        except Exception:
            pass

    return "\n\n".join(context_parts)

def get_stats():
    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            c.execute('SELECT COUNT(*) FROM conversations')
            total_msgs = c.fetchone()[0]
            c.execute('SELECT COUNT(*) FROM facts')
            total_facts = c.fetchone()[0]
            c.execute('SELECT COUNT(DISTINCT word) FROM word_index')
            total_words = c.fetchone()[0]
            conn.close()
            db_size = 0
            if os.path.exists(DB_PATH):
                db_size = round(os.path.getsize(DB_PATH) / 1024 / 1024, 2)
            return {'messages': total_msgs, 'facts_learned': total_facts, 'words_indexed': total_words, 'db_size_mb': db_size}
        except Exception:
            return {'messages': 0, 'facts_learned': 0, 'words_indexed': 0, 'db_size_mb': 0}

def clear_memory():
    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            c.execute('DELETE FROM conversations')
            c.execute('DELETE FROM facts')
            c.execute('DELETE FROM preferences')
            c.execute('DELETE FROM word_index')
            conn.commit()
            conn.close()
        except Exception:
            pass

def save_fact(category, key, value):
    with db_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            c = conn.cursor()
            now = datetime.now().isoformat()
            c.execute('SELECT id FROM facts WHERE category = ? AND key = ?', (category, key))
            existing = c.fetchone()
            if existing:
                c.execute('UPDATE facts SET value = ?, last_seen = ?, mentions = mentions + 1 WHERE id = ?',
                          (value, now, existing[0]))
            else:
                c.execute('INSERT INTO facts (category, key, value, confidence, first_seen, last_seen) VALUES (?, ?, ?, 0.8, ?, ?)',
                          (category, key, value, now, now))
            conn.commit()
            conn.close()
        except Exception:
            pass

init_brain()