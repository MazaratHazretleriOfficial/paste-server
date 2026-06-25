import os, json, uuid, time, threading, re as re_mod
from flask import Flask, request, jsonify, redirect, abort

PASSWORD = "discord.gg/404services"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pastes")
PORT = int(os.environ.get("PORT", 5001))

os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__)
LOCK = threading.Lock()

STYLES = r"""
*{margin:0;padding:0;box-sizing:border-box}
body{min-height:100vh;background:linear-gradient(135deg,#0f0f1e,#1a1a2e,#16213e);font-family:'Segoe UI',system-ui,-apple-system,sans-serif;display:flex;align-items:flex-start;justify-content:center;padding:40px 20px}
.container{width:100%;max-width:860px;background:rgba(15,15,35,.85);backdrop-filter:blur(12px);border-radius:20px;border:1px solid rgba(168,85,247,.15);padding:40px;box-shadow:0 25px 60px -15px rgba(0,0,0,.6);animation:fadeIn .4s ease}
@keyframes fadeIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
.logo{text-align:center;margin-bottom:28px}
.logo h1{font-size:30px;font-weight:800;background:linear-gradient(135deg,#a855f7,#d946ef,#ec4899);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;letter-spacing:-.5px}
.logo p{color:#64748b;font-size:13px;margin-top:4px}
h2{color:#e2e8f0;font-size:20px;margin-bottom:20px;text-align:center}
.form-group{margin-bottom:20px}
label{display:block;color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;text-transform:uppercase;letter-spacing:.5px}
input[type="password"]{width:100%;padding:14px 18px;background:#1e1e3a;border:1px solid rgba(168,85,247,.25);border-radius:12px;color:#e2e8f0;font-size:15px;outline:none;transition:all .25s}
input[type="password"]:focus{border-color:#a855f7;box-shadow:0 0 0 4px rgba(168,85,247,.12)}
.btn{width:100%;padding:14px;background:linear-gradient(135deg,#7c3aed,#a855f7);border:none;border-radius:12px;color:#fff;font-size:15px;font-weight:600;cursor:pointer;transition:all .25s;position:relative;overflow:hidden}
.btn:hover{transform:translateY(-1px);box-shadow:0 8px 25px -5px rgba(168,85,247,.35)}
.btn:active{transform:translateY(0)}
.error{color:#f87171;font-size:14px;margin-top:12px}
.meta{color:#64748b;font-size:12px;margin-top:20px}
.meta a{color:#a855f7;text-decoration:none}
.meta a:hover{text-decoration:underline}
.lock-icon{font-size:48px;margin-bottom:16px}
.content-meta{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px;padding-bottom:14px;border-bottom:1px solid rgba(168,85,247,.08);color:#94a3b8;font-size:13px}
.content-meta .user{color:#a855f7;font-weight:600}

.content-box{background:#1e1e3a;border:1px solid rgba(168,85,247,.12);border-radius:12px;padding:24px;white-space:pre-wrap;word-break:break-word;font-family:'Cascadia Code','Fira Code','Consolas',monospace;font-size:13px;line-height:1.7;color:#e2e8f0;max-height:600px;overflow-y:auto}

.html-content{max-height:650px;overflow-y:auto;padding:4px 0}

.result-card{background:#1e1e3a;border:1px solid rgba(168,85,247,.12);border-radius:14px;padding:20px 24px;margin-bottom:16px;transition:all .25s;animation:cardIn .35s ease backwards}
.result-card:hover{border-color:rgba(168,85,247,.3);transform:translateY(-2px);box-shadow:0 8px 30px -10px rgba(0,0,0,.4)}
@keyframes cardIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.result-card:last-child{margin-bottom:0}
.result-card .fields{display:grid;grid-template-columns:1fr 1fr;gap:8px 20px}
.result-card .field{display:flex;align-items:baseline;gap:6px;padding:4px 0;border-bottom:1px solid rgba(168,85,247,.04)}
.result-card .field .label{color:#64748b;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.4px;white-space:nowrap;min-width:56px}
.result-card .field .value{color:#e2e8f0;font-size:14px}
.result-card .divider{grid-column:1/-1;height:1px;background:rgba(168,85,247,.06);margin:4px 0}

.results-header{text-align:center;margin-bottom:24px;padding-bottom:16px;border-bottom:1px solid rgba(168,85,247,.08)}
.results-header .query{color:#a855f7;font-weight:600;font-size:15px}
.results-header .count{color:#64748b;font-size:13px;margin-top:4px}

@media(max-width:600px){body{padding:16px 10px}.container{padding:24px 16px}.result-card .fields{grid-template-columns:1fr}}
"""

PAGE_TPL = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>404Services | Paste</title>
<style>{STYLES}</style>
</head>
<body>
<div class="container">{{{{CONTENT}}}}</div>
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

def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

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
        <h2 style="color:#94a3b8">Bu paste bulunamadi veya silinmis</h2>
        <div class="meta"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
        """), 404

    ctype = data.get("content_type", "text")
    created_by = data.get("created_by", "Bilinmiyor")
    created_at = data.get("created_at", "")
    content = data.get("content", "")

    if request.method == "POST":
        given = request.form.get("password", "")
        if given == PASSWORD:
            if ctype == "html":
                body = f"""
                <div class="logo"><h1>404Services</h1></div>
                <div class="content-meta">
                    <span>Olusturan: <span class="user">{esc(created_by)}</span></span>
                    <span>{esc(created_at)}</span>
                </div>
                <div class="html-content">{content}</div>
                <div class="meta" style="margin-top:20px"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
                """
            else:
                body = f"""
                <div class="logo"><h1>404Services</h1></div>
                <div class="content-meta">
                    <span>Olusturan: <span class="user">{esc(created_by)}</span></span>
                    <span>{esc(created_at)}</span>
                </div>
                <div class="content-box">{esc(content)}</div>
                <div class="meta" style="margin-top:20px"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
                """
            return render(body)

        return render("""
        <div class="logo"><h1>404Services</h1></div>
        <h2>🔒 Sifre Korumali</h2>
        <div class="lock-icon" style="text-align:center">🔒</div>
        <form method="post">
            <div class="form-group">
                <label>Sifre</label>
                <input type="password" name="password" placeholder="sifre girin" autofocus>
            </div>
            <button class="btn" type="submit">Goruntule</button>
        </form>
        <div class="error" style="text-align:center">Yanlis sifre, tekrar dene</div>
        <div class="meta" style="text-align:center"><a href="https://discord.gg/404services">discord.gg/404services</a></div>
        """)

    return render("""
    <div class="logo"><h1>404Services</h1></div>
    <h2>🔒 Sifre Korumali</h2>
    <div class="lock-icon" style="text-align:center">🔒</div>
    <form method="post">
        <div class="form-group">
            <label>Sifre</label>
            <input type="password" name="password" placeholder="sifre girin" autofocus>
        </div>
        <button class="btn" type="submit">Goruntule</button>
    </form>
    <div class="meta" style="text-align:center">Sifre: <a href="https://discord.gg/404services">discord.gg/404services</a></div>
    """)

@app.route("/api/create", methods=["POST"])
def api_create():
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    created_by = data.get("created_by", "Bilinmiyor")
    content_type = data.get("content_type", "text")
    if not content.strip():
        return jsonify({"error": "Icerik gerekli"}), 400

    paste_id = str(uuid.uuid4())
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    save_paste(paste_id, {
        "content": content,
        "password": PASSWORD,
        "content_type": content_type,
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
