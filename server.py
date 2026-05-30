#!/usr/bin/env python3
import sqlite3
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime
import os

DB_PATH = 'chemical_lab.db'
VALID_DANGER_LEVELS = {'一级', '二级', '三级'}

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS chemicals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        cas_no TEXT,
        danger_level TEXT NOT NULL,
        storage_area TEXT,
        current_stock REAL NOT NULL DEFAULT 0,
        warning_stock REAL NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS usage_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chemical_id INTEGER NOT NULL,
        use_date TEXT NOT NULL,
        amount REAL NOT NULL,
        purpose TEXT,
        user_name TEXT,
        experiment_name TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (chemical_id) REFERENCES chemicals (id)
    )
    ''')
    
    conn.commit()
    conn.close()

class ChemicalLabHandler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            if path == '/api/chemicals':
                cursor.execute('SELECT * FROM chemicals ORDER BY created_at DESC')
                chemicals = [dict(row) for row in cursor.fetchall()]
                self.send_json({'chemicals': chemicals})
            
            elif path == '/api/chemicals/warning':
                cursor.execute('''
                    SELECT * FROM chemicals 
                    WHERE current_stock <= warning_stock 
                    ORDER BY current_stock ASC
                ''')
                chemicals = [dict(row) for row in cursor.fetchall()]
                self.send_json({'warning_chemicals': chemicals})
            
            elif path == '/api/chemicals/history' and 'id' in query:
                chemical_id = query['id'][0]
                cursor.execute('SELECT * FROM chemicals WHERE id = ?', (chemical_id,))
                chemical = cursor.fetchone()
                
                if not chemical:
                    self.send_json({'error': 'Chemical not found'}, 404)
                    return
                
                cursor.execute('''
                    SELECT ur.*, c.name as chemical_name
                    FROM usage_records ur
                    JOIN chemicals c ON ur.chemical_id = c.id
                    WHERE ur.chemical_id = ?
                    ORDER BY ur.use_date DESC
                ''', (chemical_id,))
                records = [dict(row) for row in cursor.fetchall()]
                
                self.send_json({
                    'chemical': dict(chemical),
                    'records': records
                })
            
            elif path == '/api/usage-records':
                cursor.execute('''
                    SELECT ur.*, c.name as chemical_name
                    FROM usage_records ur
                    JOIN chemicals c ON ur.chemical_id = c.id
                    ORDER BY ur.use_date DESC, ur.created_at DESC
                ''')
                records = [dict(row) for row in cursor.fetchall()]
                self.send_json({'records': records})
            
            elif path == '/' or path == '/index.html':
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                with open('index.html', 'rb') as f:
                    self.wfile.write(f.read())
            
            else:
                self.send_json({'error': 'Not found'}, 404)
        except Exception as e:
            self.send_json({'error': str(e)}, 500)
        finally:
            conn.close()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body) if body else {}
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        try:
            if path == '/api/chemicals':
                danger_level = data.get('danger_level', '')
                if danger_level not in VALID_DANGER_LEVELS:
                    self.send_json({'error': '危险等级只允许：一级、二级、三级'}, 400)
                    return
                cursor.execute('''
                    INSERT INTO chemicals (name, cas_no, danger_level, storage_area, current_stock, warning_stock)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    data['name'],
                    data.get('cas_no', ''),
                    danger_level,
                    data.get('storage_area', ''),
                    float(data.get('current_stock', 0)),
                    float(data.get('warning_stock', 0))
                )
                conn.commit()
                self.send_json({'id': cursor.lastrowid, 'message': 'Chemical added successfully'})
            
            elif path == '/api/usage-records':
                try:
                    amount_val = int(data['amount'])
                except (ValueError, TypeError):
                    self.send_json({'error': '使用量必须为正整数'}, 400)
                    return
                if amount_val <= 0:
                    self.send_json({'error': '使用量必须为正整数'}, 400)
                    return
                
                cursor.execute('''
                    UPDATE chemicals 
                    SET current_stock = current_stock - ? 
                    WHERE id = ? AND current_stock >= ?
                ''', (amount_val, data['chemical_id'], amount_val))
                
                if cursor.rowcount == 0:
                    conn.rollback()
                    self.send_json({'error': '库存不足'}, 400)
                    return
                
                cursor.execute('''
                    INSERT INTO usage_records (chemical_id, use_date, amount, purpose, user_name, experiment_name)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    data['chemical_id'],
                    data['use_date'],
                    amount_val,
                    data.get('purpose', ''),
                    data.get('user_name', ''),
                    data.get('experiment_name', '')
                ))
                
                conn.commit()
                self.send_json({'id': cursor.lastrowid, 'message': 'Usage record added successfully, stock updated'})
            
            else:
                self.send_json({'error': 'Not found'}, 404)
        except Exception as e:
            conn.rollback()
            self.send_json({'error': str(e)}, 500)
        finally:
            conn.close()

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body) if body else {}
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        try:
            if path.startswith('/api/chemicals/'):
                chemical_id = path.split('/')[-1]
                danger_level = data.get('danger_level', '')
                if danger_level not in VALID_DANGER_LEVELS:
                    self.send_json({'error': '危险等级只允许：一级、二级、三级'}, 400)
                    return
                cursor.execute('''
                    UPDATE chemicals 
                    SET name=?, cas_no=?, danger_level=?, storage_area=?, current_stock=?, warning_stock=?
                    WHERE id=?
                ''', (
                    data['name'],
                    data.get('cas_no', ''),
                    danger_level,
                    data.get('storage_area', ''),
                    float(data.get('current_stock', 0)),
                    float(data.get('warning_stock', 0)),
                    chemical_id
                ))
                conn.commit()
                self.send_json({'message': 'Chemical updated successfully'})
            else:
                self.send_json({'error': 'Not found'}, 404)
        except Exception as e:
            conn.rollback()
            self.send_json({'error': str(e)}, 500)
        finally:
            conn.close()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        try:
            if path.startswith('/api/chemicals/'):
                chemical_id = path.split('/')[-1]
                cursor.execute('DELETE FROM chemicals WHERE id = ?', (chemical_id,))
                conn.commit()
                self.send_json({'message': 'Chemical deleted successfully'})
            else:
                self.send_json({'error': 'Not found'}, 404)
        except Exception as e:
            conn.rollback()
            self.send_json({'error': str(e)}, 500)
        finally:
            conn.close()

    def log_message(self, format, *args):
        pass

def run(server_class=HTTPServer, handler_class=ChemicalLabHandler, port=8462):
    init_db()
    server_address = ('', port)
    httpd = server_class(server_address, handler_class)
    print(f'Server running at http://localhost:{port}')
    httpd.serve_forever()

if __name__ == '__main__':
    run()
