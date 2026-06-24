import os
import json
import uuid
import time
import threading
import re as re_mod
from flask import Flask, request, jsonify, redirect, abort

PASSWORD = "discord.gg/404services"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pastes")
PORT = int(os.environ.get("PORT", 5001))

os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__)
LOCK = threading.Lock()

PAGE_TPL = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>404Services | Paste</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{min-height:100vh;background:linear-gradient(135deg,#1a1a2e,#16213e);font-family:'Segoe UI',system-ui,-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;padding:20px}
.container{width:100%;max-width:800px;background:rgba(15,15,35,.85);backdrop-filter:blur(12px);border-radius:16px;border:1px solid rgba(168,85,247,.2);padding:40px;box-shadow:0 25px 50px -12px rgba(0,0,0,.5)}
.logo{text-align:center;margin-bottom:32px}
.logo h1{font-size:28px;font-weight:700;background:linear-gradient(135deg,#a855f7,#d946ef);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.logo p{color:#64748b;font-size:14px;margin-top:4px}
h2{color:#e2e8f0;font-size:20px;margin-bottom:20px;text-align:center}
.form-group{margin-bottom:20px}
label{display:block;color:#94a3b8;font-size:13px;font-weight:600;margin-bottom:6px;text-transform:uppercase;letter-spacing:.5px}
input[type="password"]{width:100%;padding:12px 16px;background:#1e1e3a;border:1px solid rgba(168,85,247,.3);border-radius:10px;color:#e2e8f0;font-size:15px;outline:none;transition:border .2s}
input[type="password"]:focus{border-color:#a855f7;box-shadow:0 0 0 3px rgba(168,85,247,.15)}
.btn{width:100%;padding:12px;background:linear-gradient(135deg,#7c3aed,#a855f7);border:none;border-radius:10px;color:#fff;font-size:15px;font-weight:600;cursor:pointer;transition:opacity .2s}
.btn:hover{opacity:.9}
.error{color:#f87171;text-align:center;margin-top:12px;font-size:14px}
.meta{color:#64748b;font-size:12px;text-align:center;margin-top:20px}
.meta a{color:#a855f7;text-decoration:none}
.lock-icon{text-align:center;font-size:48px;margin-bottom:16px}
.content-box{background:#1e1e3a;border:1px solid rgba(168,85,247,.2);border-radius:10px;padding:20px;white-space:pre-wrap;word-break:break-word;font-family:'Cascadia Code','Fira Code','Consolas',monospace;font-size:13px;line-height:1.6;color:#e2e8f0;max-height:600px;overflow-y:auto}
.content-meta{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;padding-bottom:12px;border-bottom:1px solid rgba(168,85,247,.1);color:#94a3b8;font-size:13px}
.content-meta .user{color:#a855f7;font-weight:600}
.footer{text-align:center;margin-top:32px;padding-top:20px;border-top:1px solid rgba(168,85,247,.1);color:#475569;font-size:12px}
.footer a{color:#a855f7;text-decoration:none}
</style>
</head>
<body>
<div class="container">
{{CONTENT}}
</div>
</body>
</html>"""

def render(content):
    return PAGE_TPL.replace("{{CONTENT}}", content)

def load_paste(paste_id):
    path = os.path.join(DATA_DIR, f"{paste_id}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return None

def save_paste(paste_id, data):
    path = os.path.join(DATA_DIR, f"{paste_id}.json")
    with LOCK:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

def delete_paste(paste_id):
    path = os.path.join(DATA_DIR, f"{paste_id}.json")
    with LOCK:
        if os.path.exists(path):
            os.remove(path)

def cleanup_loop(interval=300):
    while True:
        time.sleep(interval)
        now = time.time()
        with LOCK:
            for fname in os.listdir(DATA_DIR):
                if not fname.endswith(".json"):
                    continue
                path = os.path.join(DATA_DIR, fname)
                try:
                    mtime = os.path.getmtime(path)
                    if now - mtime > 3600:
                        os.remove(path)
                except:
                    pass

@app.route("/")
def index():
    return redirect("https://discord.gg/404services")

@app.route("/<paste_id>", methods=["GET", "POST"])
def view_paste(paste_id):
    if not re_mod.match(r"^[a-f0-9\-]{36}$", paste_id):
        abort(404)
    data = load_paste(paste_id)
    if not data:
        return render("""
        <div class="logo"><h1>404Services</h1></div>
        <h2>Bu paste bulunamadi veya silinmis</h2>
        <div class="meta"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
        """), 404

    if request.method == "POST":
        given = request.form.get("password", "")
        if given == PASSWORD:
            created_by = data.get("created_by", "Bilinmiyor")
            created_at = data.get("created_at", "")
            return render(f"""
            <div class="logo"><h1>404Services</h1></div>
            <div class="content-meta">
                <span>Olusturan: <span class="user">{created_by}</span></span>
                <span>{created_at}</span>
            </div>
            <div class="content-box">{data.get("content", "")}</div>
            <div class="meta"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
            """)

        return render("""
        <div class="logo"><h1>404Services</h1></div>
        <h2>🔒 Sifre Korumali</h2>
        <div class="lock-icon">🔒</div>
        <form method="post">
            <div class="form-group">
                <label>Sifre</label>
                <input type="password" name="password" placeholder="sifre girin" autofocus>
            </div>
            <button class="btn" type="submit">Goruntule</button>
        </form>
        <div class="error">Yanlis sifre, tekrar dene</div>
        <div class="meta"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
        """)

    return render("""
    <div class="logo"><h1>404Services</h1></div>
    <h2>🔒 Sifre Korumali</h2>
    <div class="lock-icon">🔒</div>
    <form method="post">
        <div class="form-group">
            <label>Sifre</label>
            <input type="password" name="password" placeholder="sifre girin" autofocus>
        </div>
        <button class="btn" type="submit">Goruntule</button>
    </form>
    <div class="meta">Sifre: <a href="https://discord.gg/404services">discord.gg/404services</a></div>
    """)

@app.route("/api/create", methods=["POST"])
def api_create():
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    created_by = data.get("created_by", "Bilinmiyor")
    if not content.strip():
        return jsonify({"error": "Icerik gerekli"}), 400

    paste_id = str(uuid.uuid4())
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    save_paste(paste_id, {
        "content": content,
        "password": PASSWORD,
        "created_by": created_by,
        "created_at": now,
    })

    base = request.host_url.rstrip("/")
    paste_url = f"{base}/{paste_id}"
    delete_after = data.get("delete_after", 3600)
    if delete_after > 0:
        threading.Timer(delete_after, delete_paste, args=[paste_id]).start()

    return jsonify({"url": paste_url, "id": paste_id, "created_at": now})

def start():
    threading.Thread(target=cleanup_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)

if __name__ == "__main__":
    start()
