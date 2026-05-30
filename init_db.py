#!/usr/bin/env python3
import sqlite3
import os

DB_PATH = 'chemical_lab.db'

def init_database():
    if os.path.exists(DB_PATH):
        print(f'数据库已存在: {DB_PATH}')
        return
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
    CREATE TABLE chemicals (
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
    CREATE TABLE usage_records (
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
    
    sample_data = [
        ('硫酸', '7664-93-9', '一级', '危险品柜A区', 500, 100),
        ('盐酸', '7647-01-0', '二级', '危险品柜B区', 800, 200),
        ('氢氧化钠', '1310-73-2', '二级', '化学品柜1层', 300, 50),
        ('乙醇', '64-17-5', '三级', '普通试剂柜', 1000, 300),
        ('硫酸铜', '7758-98-7', '三级', '普通试剂柜', 200, 50)
    ]
    
    cursor.executemany('''
        INSERT INTO chemicals (name, cas_no, danger_level, storage_area, current_stock, warning_stock)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', sample_data)
    
    conn.commit()
    conn.close()
    print(f'数据库初始化成功: {DB_PATH}')
    print('已添加5种示例化学品数据')

if __name__ == '__main__':
    init_database()
