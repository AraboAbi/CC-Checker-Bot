import sqlite3
from datetime import datetime, timedelta
import uuid
import os
import random
import threading

DB_FILE = "licenses.db"
DB_LOCK = threading.RLock()

def get_connection():
    conn = sqlite3.connect(DB_FILE, timeout=10.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def init_db():
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS licenses
                     (id TEXT PRIMARY KEY,
                      key TEXT UNIQUE NOT NULL,
                      duration_hours INTEGER,
                      is_used INTEGER DEFAULT 0,
                      used_by INTEGER,
                      used_at TEXT,
                      created_at TEXT,
                      blocked INTEGER DEFAULT 0)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS user_licenses
                     (user_id INTEGER PRIMARY KEY,
                      license_key TEXT,
                      activated_at TEXT,
                      expires_at TEXT)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS admin_sessions
                     (user_id INTEGER PRIMARY KEY,
                      logged_in_at TEXT)''')
        
        conn.commit()
        conn.close()

def generate_license_key():
    # Format: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX (25 Zeichen insgesamt)
    chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    key_parts = []
    for _ in range(5):
        part = ''.join(random.choices(chars, k=5))
        key_parts.append(part)
    return '-'.join(key_parts)

def create_license(duration_hours):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        key = generate_license_key()
        now = datetime.now().isoformat()
        
        c.execute('''INSERT INTO licenses (id, key, duration_hours, created_at)
                     VALUES (?, ?, ?, ?)''', (str(uuid.uuid4()), key, duration_hours, now))
        
        conn.commit()
        conn.close()
        
        return key

def activate_license(user_id, license_key):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("SELECT * FROM licenses WHERE key = ? AND is_used = 0 AND blocked = 0", (license_key,))
        license_data = c.fetchone()
        
        if not license_data:
            conn.close()
            return False, "License Key ungültig oder bereits verwendet!"
        
        license_id, key, duration_hours, is_used, used_by, used_at, created_at, blocked = license_data
        
        now = datetime.now()
        expires_at = now + timedelta(hours=duration_hours)
        
        c.execute('''INSERT OR REPLACE INTO user_licenses 
                     (user_id, license_key, activated_at, expires_at)
                     VALUES (?, ?, ?, ?)''',
                  (user_id, license_key, now.isoformat(), expires_at.isoformat()))
        
        c.execute('''UPDATE licenses SET is_used = 1, used_by = ?, used_at = ?
                     WHERE key = ?''', (user_id, now.isoformat(), license_key))
        
        conn.commit()
        conn.close()
        
        return True, expires_at.isoformat()

def get_user_license(user_id):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("SELECT license_key, activated_at, expires_at FROM user_licenses WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        
        conn.close()
        
        if not result:
            return None
        
        license_key, activated_at, expires_at = result
        expires = datetime.fromisoformat(expires_at)
        
        if datetime.now() > expires:
            return None
        
        return {
            'key': license_key,
            'activated_at': activated_at,
            'expires_at': expires_at,
            'remaining_hours': (expires - datetime.now()).total_seconds() / 3600
        }

def is_user_licensed(user_id):
    return get_user_license(user_id) is not None

def block_license(license_key):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("UPDATE licenses SET blocked = 1 WHERE key = ?", (license_key,))
        
        conn.commit()
        conn.close()

def delete_license(license_key):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("DELETE FROM licenses WHERE key = ?", (license_key,))
        
        conn.commit()
        conn.close()

def get_all_licenses():
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("SELECT key, duration_hours, is_used, used_by, created_at, blocked FROM licenses")
        results = c.fetchall()
        
        conn.close()
        
        # Filter out expired licenses
        valid_licenses = []
        for key, duration_hours, is_used, used_by, created_at, blocked in results:
            if is_used == 0:
                # Unused licenses are always valid
                valid_licenses.append((key, duration_hours, is_used, used_by, created_at, blocked))
            else:
                # Check if used license is still valid
                with DB_LOCK:
                    conn = get_connection()
                    c = conn.cursor()
                    c.execute("SELECT expires_at FROM user_licenses WHERE license_key = ?", (key,))
                    expire_result = c.fetchone()
                    conn.close()
                    
                    if expire_result:
                        expires_at = datetime.fromisoformat(expire_result[0])
                        if datetime.now() < expires_at:
                            valid_licenses.append((key, duration_hours, is_used, used_by, created_at, blocked))
                    else:
                        valid_licenses.append((key, duration_hours, is_used, used_by, created_at, blocked))
        
        return valid_licenses

def add_admin_session(user_id):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        now = datetime.now().isoformat()
        c.execute('''INSERT OR REPLACE INTO admin_sessions (user_id, logged_in_at)
                     VALUES (?, ?)''', (user_id, now))
        
        conn.commit()
        conn.close()

def remove_admin_session(user_id):
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("DELETE FROM admin_sessions WHERE user_id = ?", (user_id,))
        
        conn.commit()
        conn.close()

def get_all_admin_sessions():
    with DB_LOCK:
        conn = get_connection()
        c = conn.cursor()
        
        c.execute("SELECT user_id FROM admin_sessions")
        results = c.fetchall()
        
        conn.close()
        
        return [row[0] for row in results]
