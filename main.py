import discord
from discord.ext import commands
from discord.ui import Button, View, Modal, TextInput
import requests
import re
import time
import os
from collections import Counter
from dotenv import load_dotenv
import threading

load_dotenv()

# ---- CONFIG ----
PANEL_CHANNEL_ID = int(os.environ.get("PANEL_CHANNEL_ID", "1518288850391273663"))
LOG_CHANNEL_ID = int(os.environ.get("LOG_CHANNEL_ID", "1518288990124507136"))
TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")
BASE_URL = "https://osmanli.cv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}

session_pool = []

# ---- GATE BYPASS ----
def get_svg_signature(svg_html):
    m = re.search(r'<g class="access-gate-icon-main">(.*?)</g>', svg_html, re.DOTALL)
    if m:
        return re.sub(r'\s+', '', m.group(1).strip())
    return svg_html

def solve_gate(html):
    options = re.findall(r'<button[^>]*value="([a-f0-9]{32})"[^>]*>(.*?)</button>', html, re.DOTALL)
    sigs = [(val, get_svg_signature(btn)) for val, btn in options]
    sig_counts = Counter(sig for _, sig in sigs)
    odd_one = next((val for val, sig in sigs if sig_counts[sig] == 1), None)
    csrf = re.search(r'name="csrf_token"\s+value="([a-f0-9]+)"', html)
    return odd_one, csrf.group(1) if csrf else None

def create_session():
    s = requests.Session()
    s.headers.update(HEADERS)
    for _ in range(3):
        try:
            r = s.get(f"{BASE_URL}/kayit-ol", timeout=30)
            if r.status_code != 200: continue
            odd_val, csrf_token = solve_gate(r.text)
            if not odd_val or not csrf_token: continue
            r2 = s.post(f"{BASE_URL}/kayit-ol", data={
                "action": "osmanli_gate_continue", "csrf_token": csrf_token, "access_gate_choice": odd_val,
            }, timeout=30)
            if len(r2.text) > 10000 and "access-gate-body" not in r2.text:
                return s
        except: pass
    return None

def get_session():
    global session_pool
    session_pool = [s for s in session_pool if time.time() - getattr(s, '_last', 0) < 120]
    if session_pool:
        s = session_pool.pop(0)
        s._last = time.time()
        return s
    s = create_session()
    if s:
        s._last = time.time()
    return s

def return_session(s):
    if s and len(session_pool) < 5:
        session_pool.append(s)

# ---- SEARCH ----
def parse_table(html):
    table = re.search(r'<table[^>]*>(.*?)</table>', html, re.DOTALL)
    if not table:
        return None
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', table.group(1), re.DOTALL)
    if not rows:
        return None
    headers = None
    results = []
    for i, row in enumerate(rows):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
        if i == 0:
            headers = [re.sub(r'<[^>]+>', '', c).strip() for c in cells]
            continue
        data = {}
        for j, cell in enumerate(cells):
            clean = re.sub(r'<[^>]+>', '', cell).strip()
            clean = re.sub(r'\s+', ' ', clean)
            key = headers[j] if headers and j < len(headers) else f"col{j}"
            data[key] = clean
        if data:
            results.append(data)
    return results

def search_upstream(search_type, **params):
    s = get_session()
    if not s:
        return None, "Baglanti hatasi"
    try:
        r = s.get(f"{BASE_URL}/kayit-ol", timeout=30)
        if "access-gate-body" in r.text:
            odd_val, csrf_token = solve_gate(r.text)
            if odd_val and csrf_token:
                s.post(f"{BASE_URL}/kayit-ol", data={"action": "osmanli_gate_continue", "csrf_token": csrf_token, "access_gate_choice": odd_val}, timeout=30)
                r = s.get(f"{BASE_URL}/kayit-ol", timeout=30)
        csrf = re.search(r'name="csrf_token"\s+value="([a-f0-9]+)"', r.text)
        if not csrf:
            return None, "Token alinamadi"

        all_results = []
        page = 1
        max_pages = 20

        while page <= max_pages:
            data = {"action": "ara", "search_type": search_type, "csrf_token": csrf.group(1), "sayfa": str(page)}
            data.update(params)
            r2 = s.post(f"{BASE_URL}/kayit-ol", data=data, timeout=30)

            if "access-gate-body" in r2.text:
                odd_val2, csrf2 = solve_gate(r2.text)
                if odd_val2 and csrf2:
                    s.post(f"{BASE_URL}/kayit-ol", data={"action": "osmanli_gate_continue", "csrf_token": csrf2, "access_gate_choice": odd_val2}, timeout=30)
                    continue
                return None, "Oturum hatasi, tekrar dene"

            results = parse_table(r2.text)
            if not results:
                if page == 1:
                    print(f"[DEBUG] search_type={search_type} params={params} response (first 1500 chars):")
                    print(r2.text[:1500])
                    return None, "Sonuc bulunamadi"
                break

            # Sayfada yeni sonuç var mı kontrol et
            new_ids = {r.get("col0", "") for r in results if r.get("col0")}
            if new_ids:
                existing_ids = {r.get("col0", "") for r in all_results if r.get("col0")}
                if new_ids.issubset(existing_ids):
                    break

            all_results.extend(results)

            has_pagination = bool(re.search(
                r'(sayfa[-_]?\s*=|page[-_]?\s*=|pagination|class=["\'].*page)', r2.text, re.IGNORECASE
            ))
            if not has_pagination:
                break

            if len(results) < 20:
                break

            page += 1

        return all_results, None
    except Exception as e:
        return None, str(e)
    finally:
        return_session(s)

def format_text(results, query_info):
    lines = [f"=== 404Services Sorgu Sonucu ===", f"Sorgu: {query_info}", f"Tarih: {time.strftime('%Y-%m-%d %H:%M:%S')}", ""]
    ads = [
        "🔥 discord.gg/404services 🔥",
        "📌 discord.gg/404services 📌",
        "⚡ discord.gg/404services ⚡",
        "💀 discord.gg/404services 💀",
        "🔍 discord.gg/404services 🔍",
        "👑 discord.gg/404services 👑",
        "🤖 discord.gg/404services 🤖",
        "💎 discord.gg/404services 💎",
        "🌟 discord.gg/404services 🌟",
        "📢 discord.gg/404services 📢",
        "🎯 discord.gg/404services 🎯",
        "🚀 discord.gg/404services 🚀",
    ]
    if not results:
        lines.append("Sonuc bulunamadi.")
    else:
        for i, r in enumerate(results):
            parts = []
            for k, v in r.items():
                if v:
                    label = {"col0": "TC", "col1": "Ad Soyad", "col2": "GSM", "col3": "Dogum", "col4": "Baba", "col5": "Anne", "col6": "Adres", "col7": "Kutuk"}.get(k, k)
                    parts.append(f"{label}: {v}")
            if parts:
                lines.append(" | ".join(parts))
                lines.append(f"   👉 discord.gg/404services 👈")
    lines.append("")
    lines.append("═" * 55)
    for ad in ads:
        lines.append(ad)
        lines.append("")
    lines.append("═" * 55)
    return "\n".join(lines)

def upload_paste(text):
    try:
        r = requests.post("https://paste.rs/", data=text.encode(), headers={"Content-Type": "text/plain"}, timeout=15)
        if r.status_code == 201:
            url = r.text.strip()
            paste_id = url.rstrip("/").split("/")[-1]
            return url, paste_id
    except Exception as e:
        print(f"[Paste] Hata: {e}")
    return None, None

# ---- DISCORD BOT ----
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ---- SEARCH MODALS ----
class AdSoyadModal(Modal):
    def __init__(self):
        super().__init__(title="Ad Soyad Sorgu", timeout=300)
        self.add_item(TextInput(label="Ad", placeholder="ornek: ali", max_length=50))
        self.add_item(TextInput(label="Ikinci Ad", placeholder="opsiyonel", max_length=50, required=False))
        self.add_item(TextInput(label="Soyad", placeholder="opsiyonel", max_length=50, required=False))
        self.add_item(TextInput(label="Il", placeholder="opsiyonel", max_length=30, required=False))
        self.add_item(TextInput(label="Ilce", placeholder="opsiyonel", max_length=30, required=False))

    async def on_submit(self, interaction: discord.Interaction):
        ad = self.children[0].value or ""
        ikinci_ad = self.children[1].value or ""
        soyad = self.children[2].value or ""
        il = self.children[3].value or ""
        ilce = self.children[4].value or ""

        q_parts = [ad]
        if ikinci_ad:
            q_parts.append(ikinci_ad)
        if soyad:
            q_parts.append(soyad)
        q = " ".join(q_parts)

        params = {"q": q}
        if il:
            params["il"] = il
        if ilce:
            params["ilce"] = ilce

        query_str = f"Ad: {ad}"
        if soyad:
            query_str += f" {soyad}"
        if il:
            query_str += f", {il}"
        if ilce:
            query_str += f"/{ilce}"

        await do_search(interaction, "genel", query_info=query_str, **params)

class GSMModal(Modal):
    def __init__(self):
        super().__init__(title="TC GSM - GSM TC Sorgu", timeout=300)
        self.add_item(TextInput(label="Telefon / TC", placeholder="5xxxxxxxxx veya TC no", max_length=20))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "gsm", gsm_term=self.children[0].value, query_info=f"TC/GSM: {self.children[0].value}")

class AdresModal(Modal):
    def __init__(self):
        super().__init__(title="Adres Sorgu", timeout=300)
        self.add_item(TextInput(label="TC Kimlik No", placeholder="11 hane", max_length=11, min_length=11))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "adres", adres_tc=self.children[0].value, query_info=f"Adres TC: {self.children[0].value}")

class TapuModal(Modal):
    def __init__(self):
        super().__init__(title="Tapu Sorgu", timeout=300)
        self.add_item(TextInput(label="TC Kimlik No", placeholder="11 hane", max_length=11, min_length=11))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "tapu", tapu_tc=self.children[0].value, query_info=f"Tapu TC: {self.children[0].value}")

class IsyeriModal(Modal):
    def __init__(self):
        super().__init__(title="Isyeri Sorgu", timeout=300)
        self.add_item(TextInput(label="TC Kimlik No", placeholder="11 hane", max_length=11, min_length=11))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "isyeri", isyeri_tc=self.children[0].value, query_info=f"Isyeri TC: {self.children[0].value}")

class AileModal(Modal):
    def __init__(self):
        super().__init__(title="Aile Sorgu", timeout=300)
        self.add_item(TextInput(label="TC Kimlik No", placeholder="11 hane", max_length=11, min_length=11))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "aile", aile_tc=self.children[0].value, query_info=f"Aile TC: {self.children[0].value}")

class SoyagaciModal(Modal):
    def __init__(self):
        super().__init__(title="Soy Agaci Sorgu", timeout=300)
        self.add_item(TextInput(label="TC Kimlik No", placeholder="11 hane", max_length=11, min_length=11))

    async def on_submit(self, interaction: discord.Interaction):
        await do_search(interaction, "soyagaci", soyagaci_tc=self.children[0].value, query_info=f"Soy Agaci TC: {self.children[0].value}")

async def do_search(interaction, search_type, query_info=None, **params):
    await interaction.response.defer(ephemeral=True)
    
    await interaction.followup.send(f"🔍 Sorgulaniyor: **{query_info or search_type}**", ephemeral=True)
    
    results, err = search_upstream(search_type, **params)
    
    if err:
        await interaction.followup.send(f"❌ Hata: {err}", ephemeral=True)
        return
    
    if not results:
        await interaction.followup.send(f"❌ Sonuc bulunamadi.", ephemeral=True)
        return
    
    text = format_text(results, query_info or search_type)
    paste_url, paste_id = upload_paste(text)
    
    log_channel = bot.get_channel(LOG_CHANNEL_ID)
    if log_channel:
        await log_channel.send(f"📊 `{interaction.user}` **{query_info or search_type}** → {len(results)} sonuc")
    
    dm = await interaction.user.create_dm()
    
    if paste_url:
        try:
            await dm.send(f"{paste_url}\n\n⏳ Bu link 1 saat sonra otomatik silinecek.")
            await interaction.followup.send(f"📬 {len(results)} sonuc DM'ine gonderildi!", ephemeral=True)
        except:
            await interaction.followup.send(f"❌ DM gonderilemedi. DM'ini ac, tekrar dene.", ephemeral=True)
    else:
        try:
            await dm.send(f"📋 **404Services Sorgu Sonucu**\n`{query_info or search_type}`\n{len(results)} sonuc\n\n```\n{text[:1800]}\n```")
            await interaction.followup.send(f"📬 {len(results)} sonuc DM'ine gonderildi (paste yuklenemedi, duz metin).", ephemeral=True)
        except:
            await interaction.followup.send(f"❌ DM gonderilemedi. Paste de calismadi, sonra dene.", ephemeral=True)

# ---- BUTTON VIEWS ----
class MethodSelectView(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ad Soyad", style=discord.ButtonStyle.primary, emoji="🔍", row=0)
    async def genel_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AdSoyadModal())

    @discord.ui.button(label="TC GSM - GSM TC", style=discord.ButtonStyle.primary, emoji="📱", row=0)
    async def gsm_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(GSMModal())

    @discord.ui.button(label="Adres", style=discord.ButtonStyle.success, emoji="📍", row=1)
    async def adres_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AdresModal())

    @discord.ui.button(label="Tapu", style=discord.ButtonStyle.success, emoji="🏛️", row=1)
    async def tapu_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(TapuModal())

    @discord.ui.button(label="Isyeri", style=discord.ButtonStyle.success, emoji="🏢", row=1)
    async def isyeri_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(IsyeriModal())

    @discord.ui.button(label="Aile", style=discord.ButtonStyle.success, emoji="👨‍👩‍👧‍👦", row=2)
    async def aile_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AileModal())

    @discord.ui.button(label="Soy Agaci", style=discord.ButtonStyle.success, emoji="🌳", row=2)
    async def soyagaci_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(SoyagaciModal())

# ---- BOT EVENTS ----
@bot.event
async def on_ready():
    print(f"Bot online: {bot.user}")
    channel = bot.get_channel(PANEL_CHANNEL_ID)
    if channel:
        await channel.purge(limit=10)
        embed = discord.Embed(
            title="S0rgu P4nel",
            description="Asagidan sorgu turunu sec, formu doldur, sonuclar DM'ine gelsin!",
            color=0xd4a843
        )
        embed.add_field(name="Kategoriler", value="🔍 **Kisi** — Ad Soyad / TC GSM - GSM TC\n📍 **Kurum** — Adres / Tapu / Isyeri\n👨‍👩‍👧‍👦 **Soy** — Aile / Soy Agaci")
        embed.set_footer(text="404services | discord.gg/404services")
        await channel.send(embed=embed, view=MethodSelectView())
        print(f"Panel mesaji {channel.name} kanalina gonderildi")

@bot.command(name="panel")
async def cmd_panel(ctx):
    embed = discord.Embed(title="S0rgu P4nel", description="Sorgu turunu sec", color=0xd4a843)
    await ctx.send(embed=embed, view=MethodSelectView())

@bot.command(name="yardim")
async def cmd_help(ctx):
    embed = discord.Embed(title="404Services Bot", color=0xd4a843)
    embed.add_field(name="!panel", value="Sorgu panelini acar", inline=False)
    embed.add_field(name="!yardim", value="Bu mesaji gosterir", inline=False)
    embed.set_footer(text="discord.gg/404services")
    await ctx.send(embed=embed)

if __name__ == "__main__":
    if TOKEN:
        bot.run(TOKEN)
    else:
        print("DISCORD_BOT_TOKEN ortam degiskeni yok!")
        print("Kullanım: $env:DISCORD_BOT_TOKEN='token'; python main.py")
