import sqlite3
from config import DB_PATH

def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, balance REAL DEFAULT 0
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price REAL NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS history(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, description TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")

def add_user(user_id, name, username):
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO users(user_id,name,username) VALUES(?,?,?)", (user_id,name,username))
        con.execute("UPDATE users SET name=?, username=? WHERE user_id=?", (name,username,user_id))

def get_user(user_id):
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            return {"name":"User","username":"","balance":0.0}
        return dict(row)

def get_products():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM products ORDER BY id DESC")]

def add_product(name, price):
    with connect() as con:
        con.execute("INSERT INTO products(name,price) VALUES(?,?)", (name,price))

def add_order(user_id, description):
    with connect() as con:
        con.execute("INSERT INTO history(user_id,description) VALUES(?,?)", (user_id,description))

def get_history(user_id):
    with connect() as con:
        rows = con.execute("SELECT description,created_at FROM history WHERE user_id=? ORDER BY id DESC LIMIT 10", (user_id,)).fetchall()
        return [f"• {r['description']} ({r['created_at']})" for r in rows]
