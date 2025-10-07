from flask import Flask, request, jsonify, send_file, render_template, redirect
import qrcode
import sqlite3
import os
import io
import secrets
import time

app = Flask(__name__)
DB_FILE = "tickets.db"

# --- Base de données ---
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT UNIQUE NOT NULL,
            meta TEXT,
            created_at INTEGER,
            expires_at INTEGER,
            used INTEGER DEFAULT 0,
            used_at INTEGER
        )''')
        conn.commit()

def db():
    return sqlite3.connect(DB_FILE)

# --- Helpers ---
def now():
    return int(time.time())

def generate_token():
    return secrets.token_hex(16)

# --- Routes principales ---
@app.route("/")
def index():
    return render_template("admin.html")

@app.route("/api/generate", methods=["POST"])
def generate_ticket():
    meta = request.form.get("meta", "")
    expires_hours = int(request.form.get("hours", 72))
    token = generate_token()
    created_at = now()
    expires_at = created_at + expires_hours * 3600

    with db() as conn:
        conn.execute("INSERT INTO tickets (token, meta, created_at, expires_at) VALUES (?, ?, ?, ?)",
                     (token, meta, created_at, expires_at))
        conn.commit()

    redeem_url = request.host_url + f"redeem/{token}"
    
    # Générer le QR code
    qr_img = qrcode.make(redeem_url)
    img_io = io.BytesIO()
    qr_img.save(img_io, "PNG")
    img_io.seek(0)

    return send_file(img_io, mimetype="image/png")

@app.route("/redeem/<token>")
def redeem_ticket(token):
    with db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, used, expires_at, used_at FROM tickets WHERE token = ?", (token,))
        row = cur.fetchone()
        if not row:
            return "<h3>❌ Ticket invalide</h3>", 404

        ticket_id, used, expires_at, used_at = row
        if expires_at and expires_at < now():
            return "<h3>⚠️ Ticket expiré</h3>", 403
        if used:
            return f"<h3>🚫 Ticket déjà utilisé</h3><p>Utilisé le {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(used_at))}</p>", 403

        conn.execute("UPDATE tickets SET used = 1, used_at = ? WHERE id = ?", (now(), ticket_id))
        conn.commit()
        return "<h2>✅ Ticket validé avec succès !</h2>"

@app.route("/api/tickets")
def list_tickets():
    with db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT token, meta, created_at, expires_at, used, used_at FROM tickets ORDER BY id DESC LIMIT 100")
        rows = cur.fetchall()
    tickets = []
    for r in rows:
        tickets.append({
            "token": r[0],
            "meta": r[1],
            "created_at": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r[2])),
            "expires_at": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r[3])) if r[3] else None,
            "used": bool(r[4]),
            "used_at": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r[5])) if r[5] else None
        })
    return jsonify(tickets)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
