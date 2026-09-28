# -*- coding: utf-8 -*-
"""Site Bot v991 — Scraper + Intel Report একসাথে।"""
import logging
import os
import re
import io
import ssl
import json
import time
import socket
import zipfile
import asyncio
import hashlib
import threading
import shutil
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlparse, quote

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup,
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes,
)
from telegram.error import TimedOut, NetworkError, RetryAfter
import requests
from bs4 import BeautifulSoup

# ==================== CONFIG ====================
BOT_TOKEN     = "8952871640:AAFOOxwVExWSJK9VVjWS2_0j74Va92JNb2M"
BOT_USERNAME  = "maria_Khondokar_2_bot"
OWNER_CHAT_ID = "7095102499"
ADMIN_IDS     = [7095102499]

DB_DIR       = "db"
DOWNLOAD_DIR = "downloads"
REPORT_DIR   = "reports"
START_TIME   = time.time()
BS_PARSER    = "html.parser"

MAX_ASSETS     = 150
MAX_ASSET_SIZE = 8 * 1024 * 1024
MAX_ZIP_SIZE   = 45 * 1024 * 1024
SESSION_TTL    = 3600

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/122.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

TECH_HEADERS = {
    "server": [("nginx", "Nginx", "High"), ("apache", "Apache", "High"),
               ("cloudflare", "Cloudflare", "High"), ("litespeed", "LiteSpeed", "High"),
               ("iis", "Microsoft IIS", "High"), ("gunicorn", "Gunicorn", "High"),
               ("caddy", "Caddy", "High"), ("openresty", "OpenResty", "High"),
               ("envoy", "Envoy", "Medium"), ("traefik", "Traefik", "Medium"),
               ("tomcat", "Tomcat", "High"), ("jetty", "Jetty", "High")],
    "x-powered-by": [("php", "PHP", "High"), ("asp.net", "ASP.NET", "High"),
                     ("express", "Express.js", "High"), ("next.js", "Next.js", "High"),
                     ("nuxt", "Nuxt", "High"), ("django", "Django", "High")],
    "x-generator": [("wordpress", "WordPress", "High"), ("drupal", "Drupal", "High"),
                    ("joomla", "Joomla", "High")],
    "x-vercel-id": [("vercel", "Vercel", "High")],
    "cf-ray": [("cloudflare", "Cloudflare", "High")],
    "x-amz-cf-id": [("cloudfront", "Amazon CloudFront", "High")],
    "x-github-request-id": [("github", "GitHub Pages", "High")],
    "x-shopify-stage": [("shopify", "Shopify", "High")],
    "x-drupal-cache": [("drupal", "Drupal", "High")],
}

TECH_HTML = [
    (r"wp-content|wp-includes", "WordPress", "High"),
    (r"shopify", "Shopify", "High"),
    (r"wix\.com", "Wix", "High"),
    (r"squarespace", "Squarespace", "High"),
    (r"webflow", "Webflow", "High"),
    (r"_next/static", "Next.js", "High"),
    (r"__nuxt", "Nuxt", "High"),
    (r"react(-dom)?[.\-]", "React", "Medium"),
    (r"vue(\.min)?\.js|vue@", "Vue.js", "Medium"),
    (r"angular", "Angular", "Medium"),
    (r"jquery", "jQuery", "High"),
    (r"bootstrap", "Bootstrap", "High"),
    (r"tailwind", "Tailwind CSS", "Medium"),
    (r"fontawesome|font-awesome", "Font Awesome", "High"),
    (r"gtag\(|googletagmanager", "Google Tag Manager", "High"),
    (r"google-analytics|analytics\.js", "Google Analytics", "High"),
    (r"facebook\.net|fbq\(", "Facebook Pixel", "High"),
    (r"recaptcha", "reCAPTCHA", "High"),
    (r"stripe\.com|stripe\.js", "Stripe", "High"),
    (r"razorpay", "Razorpay", "High"),
    (r"paypal", "PayPal", "High"),
    (r"hotjar", "Hotjar", "High"),
    (r"clarity\.ms", "Microsoft Clarity", "High"),
    (r"intercom", "Intercom", "High"),
    (r"tawk\.to", "Tawk.to", "High"),
    (r"crisp\.chat", "Crisp", "High"),
    (r"livechat", "LiveChat", "High"),
    (r"telegram\.org|t\.me/", "Telegram Widget", "Medium"),
    (r"whatsapp|wa\.me", "WhatsApp", "Medium"),
    (r"instagram\.com", "Instagram Embed", "Medium"),
    (r"fonts\.googleapis", "Google Fonts", "High"),
    (r"fonts\.gstatic", "Google Fonts CDN", "High"),
]

# ==================== STORAGE ====================
_lock = threading.RLock()

def _path(name):
    os.makedirs(DB_DIR, exist_ok=True)
    return os.path.join(DB_DIR, f"{name}.json")

def _load(name, default=None):
    p = _path(name)
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return default if default is not None else {}
    return default if default is not None else {}

def _save(name, data):
    p = _path(name); tmp = p + ".tmp"
    with _lock:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)

_stats = _load("stats", {"boots": 0, "started_at": None,
                         "total_scrapes": 0, "total_reports": 0})
if _stats.get("started_at") is None:
    _stats["started_at"] = datetime.now().isoformat()
_stats["boots"] = _stats.get("boots", 0) + 1
_save("stats", _stats)

def users():     return _load("users", {})
def save_users(d): _save("users", d)
def admins():    return _load("admins", {"ids": []})
def save_admins(d): _save("admins", d)
def stats_db():  return _load("stats", {})
def save_stats(s): _save("stats", s)

# ==================== HELPERS ====================
def esc(s):
    if s is None: return ""
    return re.sub(r"([_*\[\]()~`>#+\-=|{}.!\\])", r"\\\1", str(s))

async def safe_send(bot, chat_id, text, **kw):
    for attempt in range(3):
        try:
            return await bot.send_message(chat_id=chat_id, text=text, **kw)
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except (TimedOut, NetworkError):
            await asyncio.sleep(1.5 * (attempt + 1))
        except Exception as e:
            msg = str(e).lower()
            if "parse" in msg or "entit" in msg:
                kw.pop("parse_mode", None)
                try:
                    return await bot.send_message(chat_id=chat_id, text=text, **kw)
                except Exception: return None
            logging.warning("safe_send: %s", e)
            return None
    return None

async def safe_edit(msg_obj, text, **kw):
    if msg_obj is None: return None
    for attempt in range(3):
        try:
            return await msg_obj.edit_text(text=text, **kw)
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except (TimedOut, NetworkError):
            await asyncio.sleep(1.5 * (attempt + 1))
        except Exception as e:
            msg = str(e).lower()
            if "not modified" in msg: return msg_obj
            if "parse" in msg or "entit" in msg:
                kw.pop("parse_mode", None)
                try: return await msg_obj.edit_text(text=text, **kw)
                except Exception: return None
            logging.warning("safe_edit: %s", e)
            return None
    return None

async def safe_reply(update, text, **kw):
    return await safe_send(update.get_bot(), update.effective_chat.id, text, **kw)

def now_iso():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")

def fmt_uptime(seconds):
    td = timedelta(seconds=int(seconds))
    d = td.days; h, rem = divmod(td.seconds, 3600); m, s = divmod(rem, 60)
    parts = []
    if d: parts.append(f"{d}দি")
    if h: parts.append(f"{h}ঘ")
    if m: parts.append(f"{m}মি")
    parts.append(f"{s}সে")
    return " ".join(parts)

def normalize_domain(inp):
    inp = inp.strip()
    if inp.startswith(("http://", "https://")):
        p = urlparse(inp)
        return p.netloc.split(":")[0].lower()
    return inp.split("/")[0].split(":")[0].lower()

def normalize_url(inp):
    inp = inp.strip()
    if not inp.startswith(("http://", "https://")):
        inp = "https://" + inp
    return inp

def is_valid_url(url):
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception: return False

# ==================== USER ====================
def upsert_user(uid, name=None, username=None):
    u = users(); now = datetime.now().isoformat()
    if uid not in u:
        u[uid] = {"uid": uid, "name": name or "user", "username": username or "",
                  "joined_at": now, "last_seen": now}
    else:
        u[uid]["last_seen"] = now
        if name: u[uid]["name"] = name
        if username: u[uid]["username"] = username
    save_users(u)
    return u[uid]

def is_admin(uid):
    if uid in ADMIN_IDS: return True
    return str(uid) in admins().get("ids", [])

# ==================== SCRAPER CORE ====================
def safe_filename(url, prefix="asset"):
    try:
        p = urlparse(url)
        path = p.path.strip("/").replace("/", "_")
        if not path: path = prefix
        path = re.sub(r"[^A-Za-z0-9._\-]", "_", path)
        if len(path) > 100: path = path[-100:]
        h = hashlib.md5(url.encode()).hexdigest()[:8]
        name, ext = os.path.splitext(path)
        return f"{name}_{h}{ext}"
    except Exception:
        return f"{prefix}_{hashlib.md5(url.encode()).hexdigest()[:8]}"

def extract_assets(html, base_url):
    soup = BeautifulSoup(html, BS_PARSER)
    assets = {"css": [], "js": [], "img": [], "fonts": [], "videos": []}

    for tag in soup.find_all("link", href=True):
        rel = tag.get("rel") or []
        rel_join = " ".join(rel).lower() if isinstance(rel, list) else str(rel).lower()
        if "stylesheet" in rel_join:
            assets["css"].append(urljoin(base_url, tag["href"]))

    for tag in soup.find_all("script", src=True):
        assets["js"].append(urljoin(base_url, tag["src"]))

    for tag in soup.find_all("img"):
        src = tag.get("src") or tag.get("data-src") or tag.get("data-lazy-src")
        if src and not src.startswith("data:"):
            assets["img"].append(urljoin(base_url, src))
        srcset = tag.get("srcset")
        if srcset:
            for part in srcset.split(","):
                u = part.strip().split(" ")[0]
                if u and not u.startswith("data:"):
                    assets["img"].append(urljoin(base_url, u))

    for tag in soup.find_all("source"):
        src = tag.get("srcset") or tag.get("src")
        if src:
            for part in src.split(","):
                u = part.strip().split(" ")[0]
                if u and not u.startswith("data:"):
                    assets["img"].append(urljoin(base_url, u))

    for tag in soup.find_all("video"):
        src = tag.get("src")
        if src: assets["videos"].append(urljoin(base_url, src))
        for s in tag.find_all("source"):
            if s.get("src"): assets["videos"].append(urljoin(base_url, s["src"]))

    for tag in soup.find_all("link", href=True):
        rel = tag.get("rel") or []
        rel_join = " ".join(rel).lower() if isinstance(rel, list) else str(rel).lower()
        as_val = (tag.get("as") or "").lower()
        if "preload" in rel_join:
            if as_val == "font":
                assets["fonts"].append(urljoin(base_url, tag["href"]))
            elif as_val == "style":
                assets["css"].append(urljoin(base_url, tag["href"]))
            elif as_val == "script":
                assets["js"].append(urljoin(base_url, tag["href"]))

    for k in assets:
        seen = set(); uniq = []
        for u in assets[k]:
            if u not in seen:
                seen.add(u); uniq.append(u)
        assets[k] = uniq

    return assets

def download_asset(url, out_path):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, stream=True)
        if r.status_code >= 400: return False
        size = 0
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(8192):
                size += len(chunk)
                if size > MAX_ASSET_SIZE:
                    f.close()
                    try: os.remove(out_path)
                    except OSError: pass
                    return False
                f.write(chunk)
        return True
    except (requests.RequestException, OSError):
        return False

def rewrite_html_links(html, base_url):
    soup = BeautifulSoup(html, BS_PARSER)
    def repl(tag, attr):
        val = tag.get(attr)
        if not val or val.startswith("data:") or val.startswith("#"): return
        full = urljoin(base_url, val)
        tag[attr] = safe_filename(full, prefix="asset")
    for tag in soup.find_all("link", href=True): repl(tag, "href")
    for tag in soup.find_all("script", src=True): repl(tag, "src")
    for tag in soup.find_all("img", src=True): repl(tag, "src")
    for tag in soup.find_all("video", src=True): repl(tag, "src")
    for tag in soup.find_all("source", src=True): repl(tag, "src")
    return str(soup)

def make_zip(workdir, zip_path):
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(workdir):
                for f in files:
                    fp = os.path.join(root, f)
                    arc = os.path.relpath(fp, workdir)
                    zf.write(fp, arc)
        return os.path.getsize(zip_path) <= MAX_ZIP_SIZE
    except (OSError, zipfile.BadZipFile):
        return False

def scrape_site(url, workdir, progress_cb=None):
    os.makedirs(workdir, exist_ok=True)
    result = {
        "url": url, "title": "", "html_len": 0,
        "assets": {"css": [], "js": [], "img": [], "fonts": [], "videos": []},
        "failed": [], "saved_files": [],
    }

    if progress_cb: progress_cb("📄 index.html নামাচ্ছি...")
    try:
        r = requests.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
        if r.status_code >= 400:
            result["error"] = f"HTTP {r.status_code}"
            return result
        body = r.text
    except requests.RequestException as e:
        result["error"] = str(e)[:100]
        return result

    result["html_len"] = len(body)
    try:
        soup = BeautifulSoup(body, BS_PARSER)
        if soup.title and soup.title.string:
            result["title"] = soup.title.string.strip()
    except Exception: pass

    idx_path = os.path.join(workdir, "index.html")
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write(body)
    result["saved_files"].append("index.html")

    if progress_cb: progress_cb("🔍 অ্যাসেট খুঁজছি...")
    assets = extract_assets(body, url)
    result["assets"] = {k: assets[k] for k in ("css", "js", "img", "fonts", "videos")}

    all_urls = []
    for k in ("css", "js", "img", "fonts", "videos"):
        for u in assets[k]:
            all_urls.append((k, u))
    all_urls = all_urls[:MAX_ASSETS]
    total = len(all_urls)

    if progress_cb: progress_cb(f"⬇️ {total} অ্যাসেট...")

    for i, (kind, u) in enumerate(all_urls, 1):
        fname = safe_filename(u, prefix=kind)
        out = os.path.join(workdir, fname)
        if download_asset(u, out):
            result["saved_files"].append(fname)
        else:
            result["failed"].append(u)
        if progress_cb and (i % 5 == 0 or i == total):
            progress_cb(f"⬇️ {i}/{total}...")

    if progress_cb: progress_cb("🔗 লিংক রিরাইট...")
    try:
        with open(os.path.join(workdir, "index.original.html"), "w", encoding="utf-8") as f:
            f.write(body)
        result["saved_files"].append("index.original.html")
        with open(idx_path, "w", encoding="utf-8") as f:
            f.write(rewrite_html_links(body, url))
    except Exception as e:
        logging.warning("rewrite: %s", e)

    return result

# ==================== INTEL SECTIONS ====================
def collect_domain_info(domain):
    out = {"domain": domain, "checked": now_iso(), "sources": [], "confidence": "High"}
    try:
        parts = domain.split(".")
        out["tld"] = "." + parts[-1] if len(parts) >= 2 else "N/A"
        out["sld"] = parts[-2] if len(parts) >= 2 else domain
    except Exception: pass

    try:
        rdap_url = f"https://rdap.org/domain/{domain}"
        r = requests.get(rdap_url, headers=HEADERS, timeout=10, allow_redirects=True)
        if r.status_code == 200:
            j = r.json()
            out["rdap_available"] = True
            out["sources"].append("RDAP (rdap.org)")
            for ev in j.get("events", []):
                act = ev.get("eventAction", "")
                date = ev.get("eventDate", "")
                if act == "registration": out["registration_date"] = date
                elif act == "expiration": out["expiration_date"] = date
                elif act == "last changed": out["updated_date"] = date
            out["status"] = j.get("status", [])
            ns = []
            for n in j.get("nameservers", []):
                ldh = n.get("ldhName") or n.get("unicodeName") or ""
                if ldh: ns.append(ldh.lower())
            out["nameservers"] = ns
            for ent in j.get("entities", []):
                if "registrar" in ent.get("roles", []):
                    vc = ent.get("vcardArray", [None, []])[1]
                    for item in vc:
                        if item[0] == "fn": out["registrar"] = item[3]
                    for sub in ent.get("entities", []):
                        if "abuse" in sub.get("roles", []):
                            vc2 = sub.get("vcardArray", [None, []])[1]
                            for it in vc2:
                                if it[0] == "email": out["abuse_email"] = it[3]
                                if it[0] == "tel": out["abuse_phone"] = it[3]
        else:
            out["rdap_available"] = False
    except Exception as e:
        out["rdap_error"] = str(e)[:100]

    try:
        import whois
        w = whois.whois(domain)
        out["whois_available"] = True
        out["sources"].append("WHOIS")
        if not out.get("registrar") and w.registrar:
            out["registrar"] = str(w.registrar)
        if not out.get("registration_date") and w.creation_date:
            out["registration_date"] = str(w.creation_date)
        if not out.get("expiration_date") and w.expiration_date:
            out["expiration_date"] = str(w.expiration_date)
        if not out.get("updated_date") and w.updated_date:
            out["updated_date"] = str(w.updated_date)
        if not out.get("nameservers") and w.name_servers:
            out["nameservers"] = list(w.name_servers)
        if w.org: out["org"] = str(w.org)
        if w.country: out["country"] = str(w.country)
        if not out.get("status") and w.status:
            st = w.status
            out["status"] = st if isinstance(st, list) else [st]
    except ImportError:
        out["whois_available"] = False
        out["whois_note"] = "python-whois ইনস্টল নেই"
    except Exception as e:
        out["whois_error"] = str(e)[:100]

    out["dnssec"] = check_dnssec(domain)
    return out

def check_dnssec(domain):
    try:
        import dns.resolver
        try:
            dns.resolver.resolve(domain, "DNSKEY", lifetime=5)
            return "enabled (DNSKEY present)"
        except Exception: pass
        try:
            dns.resolver.resolve(domain, "DS", lifetime=5)
            return "enabled (DS present)"
        except Exception: return "not detected"
    except ImportError:
        return "unknown (dnspython নেই)"

def collect_dns(domain):
    out = {"records": {}, "checked": now_iso(),
           "source": "dnspython / public resolvers", "confidence": "High"}
    types = ["A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA", "SRV"]
    try:
        import dns.resolver
        for t in types:
            try:
                answers = dns.resolver.resolve(domain, t, lifetime=6)
                recs = []
                for a in answers:
                    ttl = getattr(a, "ttl", None)
                    recs.append({"value": str(a).strip(), "ttl": ttl})
                if recs: out["records"][t] = recs
            except Exception: continue
    except ImportError:
        try:
            _, _, ips = socket.gethostbyname_ex(domain)
            out["records"]["A"] = [{"value": ip, "ttl": None} for ip in ips]
            out["note"] = "dnspython নেই — শুধু A record"
        except Exception as e:
            out["error"] = str(e)[:100]
    return out

def collect_ip_network(domain, dns_data):
    out = {"checked": now_iso(), "source": "ipapi.co", "confidence": "Medium"}
    ip = None
    a_records = dns_data.get("records", {}).get("A", [])
    if a_records: ip = a_records[0]["value"]
    if not ip:
        try: ip = socket.gethostbyname(domain)
        except Exception: pass
    out["ip"] = ip or "Not resolvable"
    if ip:
        try:
            r = requests.get(f"https://ipapi.co/{ip}/json/", timeout=8)
            if r.status_code == 200:
                j = r.json()
                if not j.get("error"):
                    out["ip_version"] = "IPv6" if ":" in ip else "IPv4"
                    out["asn"] = j.get("asn", "N/A")
                    out["asn_org"] = j.get("org", "N/A")
                    out["network"] = j.get("network", "N/A")
                    out["isp"] = j.get("org", "N/A")
                    out["country"] = j.get("country_name", "N/A")
                    out["region"] = j.get("region", "N/A")
                    out["city"] = j.get("city", "N/A")
                    out["timezone"] = j.get("timezone", "N/A")
                    out["latitude"] = j.get("latitude", "N/A")
                    out["longitude"] = j.get("longitude", "N/A")
        except Exception as e:
            out["geo_error"] = str(e)[:80]
        try:
            out["reverse_dns"] = socket.gethostbyaddr(ip)[0]
        except Exception:
            out["reverse_dns"] = "Not available"
    return out

def collect_hosting(headers, dns_data, ip_info):
    out = {"checked": now_iso(), "confidence": "Medium"}
    h = {k.lower(): v for k, v in (headers or {}).items()}
    if "cloudflare" in str(headers).lower() or h.get("cf-ray"): out["cdn"] = "Cloudflare"
    if h.get("x-vercel-id"): out["hosting"] = "Vercel"; out["cloud"] = "Vercel"
    if h.get("x-amz-cf-id"): out["cdn"] = "Amazon CloudFront"
    if h.get("x-github-request-id"): out["hosting"] = "GitHub Pages"
    if "server" in h: out["server"] = h["server"]
    if "via" in h: out["reverse_proxy"] = h["via"]
    if ip_info.get("asn_org"): out["asn_org"] = ip_info["asn_org"]
    if ip_info.get("country"): out["hosting_country"] = ip_info["country"]
    ns_list = dns_data.get("records", {}).get("NS", [])
    if ns_list:
        providers = []
        for n in ns_list:
            v = n["value"].lower()
            if "cloudflare" in v: providers.append("Cloudflare")
            elif "awsdns" in v: providers.append("AWS Route 53")
            elif "googledomains" in v or "google" in v: providers.append("Google Cloud DNS")
            elif "azure" in v: providers.append("Azure DNS")
            elif "digitalocean" in v: providers.append("DigitalOcean DNS")
            elif "namecheap" in v: providers.append("Namecheap DNS")
        if providers: out["dns_provider"] = ", ".join(sorted(set(providers)))
    mx_list = dns_data.get("records", {}).get("MX", [])
    if mx_list:
        email_prov = []
        for m in mx_list:
            v = m["value"].lower()
            if "google" in v or "googlemail" in v: email_prov.append("Google Workspace")
            elif "outlook" in v or "office365" in v: email_prov.append("Microsoft 365")
            elif "zoho" in v: email_prov.append("Zoho Mail")
            elif "yandex" in v: email_prov.append("Yandex Mail")
            elif "proton" in v: email_prov.append("ProtonMail")
            elif "mailgun" in v: email_prov.append("Mailgun")
            elif "sendgrid" in v: email_prov.append("SendGrid")
        if email_prov: out["email_provider"] = ", ".join(sorted(set(email_prov)))
    return out

def collect_ssl(domain, port=443):
    out = {"checked": now_iso(), "source": "Direct TLS handshake",
           "confidence": "High", "valid": False}
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, port), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ss:
                cert = ss.getpeercert()
                out["valid"] = True
                out["tls_version"] = ss.version()
                out["cipher"] = ss.cipher()[0] if ss.cipher() else "N/A"
                out["subject"] = dict(x[0] for x in cert.get("subject", []))
                out["issuer"] = dict(x[0] for x in cert.get("issuer", []))
                out["not_before"] = cert.get("notBefore", "")
                out["not_after"] = cert.get("notAfter", "")
                out["serial"] = cert.get("serialNumber", "")
                san = cert.get("subjectAltName", [])
                out["san"] = [s[1] for s in san]
                try:
                    exp = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
                    out["days_until_expiry"] = (exp - datetime.utcnow()).days
                except Exception: pass
    except Exception as e:
        out["error"] = str(e)[:120]
    try:
        r = requests.get(f"https://crt.sh/?q={quote(domain)}&output=json",
                         headers=HEADERS, timeout=15)
        if r.status_code == 200:
            try: data = r.json()
            except Exception: data = []
            seen = {}
            for item in data[:200]:
                iss = item.get("issuer_name", "")
                name = item.get("name_value", "").replace("\n", ", ")
                nb = item.get("not_before", "")
                na = item.get("not_after", "")
                key = (name, nb[:10])
                if key not in seen:
                    seen[key] = {"names": name, "issuer": iss[:120],
                                 "not_before": nb, "not_after": na}
            out["ct_records"] = list(seen.values())[:30]
            out["ct_total"] = len(data)
    except Exception as e:
        out["ct_error"] = str(e)[:80]
    return out

def collect_http(url):
    out = {"checked": now_iso(), "source": "Direct HTTP request", "confidence": "High"}
    try:
        r = requests.get(url, headers=HEADERS, timeout=12, allow_redirects=True)
        out["final_url"] = r.url
        out["status_code"] = r.status_code
        out["https_available"] = r.url.startswith("https")
        out["redirects"] = [
            {"from": h.url, "to": h.headers.get("Location", ""), "status": h.status_code}
            for h in r.history
        ]
        if url.startswith("https"):
            http_url = "http://" + url[8:]
            try:
                r2 = requests.get(http_url, headers=HEADERS, timeout=8, allow_redirects=False)
                out["http_to_https_redirect"] = (
                    r2.status_code in (301, 302, 307, 308) and
                    "https" in (r2.headers.get("Location", "").lower()))
            except Exception: pass
        h = dict(r.headers)
        out["headers"] = h
        for k in ["Strict-Transport-Security", "Content-Security-Policy",
                  "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy",
                  "Permissions-Policy", "Server", "Content-Type", "Cache-Control"]:
            for hk, hv in h.items():
                if hk.lower() == k.lower():
                    out.setdefault("security_headers", {})[k] = hv
    except Exception as e:
        out["error"] = str(e)[:120]
    return out

def collect_tech(html, headers, domain):
    out = {"checked": now_iso(), "source": "HTTP headers + HTML patterns",
           "confidence": "Medium", "items": []}
    tech_set = {}
    h_lower = {k.lower(): v for k, v in (headers or {}).items()}
    for hkey, pats in TECH_HEADERS.items():
        val = h_lower.get(hkey, "").lower()
        for p, name, conf in pats:
            if p in val:
                tech_set[name] = {"name": name, "confidence": conf, "source": f"header: {hkey}"}
    if html:
        hl = html.lower()
        for pattern, name, conf in TECH_HTML:
            if re.search(pattern, hl):
                if name not in tech_set:
                    tech_set[name] = {"name": name, "confidence": conf, "source": "HTML pattern"}
    set_cookie = h_lower.get("set-cookie", "")
    for kw, name in [("wordpress", "WordPress"), ("woocommerce", "WooCommerce"),
                     ("laravel", "Laravel"), ("django", "Django"),
                     ("rails", "Ruby on Rails"), ("phpsessid", "PHP"),
                     ("jsessionid", "Java Servlet"), ("asp.net", "ASP.NET")]:
        if kw in set_cookie:
            if name not in tech_set:
                tech_set[name] = {"name": name, "confidence": "High", "source": "Set-Cookie"}
    out["items"] = sorted(tech_set.values(), key=lambda x: x["name"])
    return out

def collect_subdomains(domain):
    out = {"checked": now_iso(), "source": "crt.sh Certificate Transparency",
           "confidence": "Medium", "subdomains": []}
    try:
        r = requests.get(f"https://crt.sh/?q=%25.{quote(domain)}&output=json",
                         headers=HEADERS, timeout=20)
        if r.status_code == 200:
            data = r.json()
            subs = set()
            for item in data:
                names = item.get("name_value", "").replace("\n", ",")
                for n in names.split(","):
                    n = n.strip().lower()
                    if n.endswith(domain) and "*" not in n:
                        subs.add(n)
            out["total_found"] = len(subs)
            checked = []
            for sub in sorted(subs)[:30]:
                entry = {"name": sub}
                try:
                    entry["A"] = socket.gethostbyname_ex(sub)[2][:3]
                except Exception:
                    entry["A"] = []
                checked.append(entry)
            out["subdomains"] = checked
    except Exception as e:
        out["error"] = str(e)[:120]
    return out

def collect_email(domain, dns_data):
    out = {"checked": now_iso(), "source": "DNS TXT/MX lookups", "confidence": "High"}
    recs = dns_data.get("records", {})
    mx = recs.get("MX", [])
    out["mx_records"] = [m["value"] for m in mx]
    txt = [t["value"] for t in recs.get("TXT", [])]
    for t in txt:
        if t.startswith("v=spf1"):
            out["spf"] = t
            break
    try:
        import dns.resolver
        for sel in ["default", "google", "selector1", "selector2", "s1", "s2",
                    "k1", "mail", "dkim", "sendgrid"]:
            try:
                r = dns.resolver.resolve(f"{sel}._domainkey.{domain}", "TXT", lifetime=4)
                for a in r:
                    out.setdefault("dkim_selectors_found", []).append(f"{sel}: {str(a)[:80]}")
                    break
            except Exception: continue
    except ImportError: pass
    out.setdefault("dkim_selectors_found", [])
    try:
        import dns.resolver
        r = dns.resolver.resolve(f"_dmarc.{domain}", "TXT", lifetime=5)
        for a in r:
            s = str(a)
            if "v=DMARC1" in s:
                out["dmarc"] = s
                m = re.search(r"\bp=(\w+)", s)
                if m: out["dmarc_policy"] = m.group(1)
                break
    except Exception: pass
    try:
        import dns.resolver
        r = dns.resolver.resolve(f"_mta-sts.{domain}", "TXT", lifetime=5)
        for a in r:
            out["mta_sts"] = str(a)
            break
    except Exception: pass
    try:
        import dns.resolver
        r = dns.resolver.resolve(f"_smtp._tls.{domain}", "TXT", lifetime=5)
        for a in r:
            out["tls_rpt"] = str(a)
            break
    except Exception: pass
    return out

def collect_security(domain, http_data, ssl_data, dns_data, email_data, domain_info):
    out = {"checked": now_iso(), "confidence": "High", "checks": []}
    def add(name, ok, detail=""):
        out["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    add("HTTPS Available", http_data.get("https_available", False))
    add("HTTP→HTTPS Redirect", http_data.get("http_to_https_redirect", False))
    sh = http_data.get("security_headers", {})
    add("HSTS", "Strict-Transport-Security" in sh, sh.get("Strict-Transport-Security", ""))
    add("CSP", "Content-Security-Policy" in sh, (sh.get("Content-Security-Policy", "") or "")[:100])
    add("X-Content-Type-Options", "X-Content-Type-Options" in sh)
    add("X-Frame-Options", "X-Frame-Options" in sh)
    add("Referrer-Policy", "Referrer-Policy" in sh)
    add("Permissions-Policy", "Permissions-Policy" in sh)
    add("DNSSEC", "enabled" in str(domain_info.get("dnssec", "")),
        domain_info.get("dnssec", ""))
    add("CAA Records", bool(dns_data.get("records", {}).get("CAA")))
    add("SPF", bool(email_data.get("spf")))
    add("DMARC", bool(email_data.get("dmarc")), email_data.get("dmarc_policy", ""))
    add("TLS Valid", ssl_data.get("valid", False))
    ok_count = sum(1 for c in out["checks"] if c["ok"])
    out["score"] = f"{ok_count}/{len(out['checks'])}"
    return out

def collect_robots_meta(base_url, domain):
    out = {"checked": now_iso(), "source": "Direct file fetches", "confidence": "High"}
    try:
        r = requests.get(urljoin(base_url, "/robots.txt"), headers=HEADERS, timeout=8)
        if r.status_code == 200: out["robots_txt"] = r.text[:2000]
    except Exception: pass
    for path in ["/sitemap.xml", "/sitemap_index.xml", "/sitemap-index.xml"]:
        try:
            r = requests.get(urljoin(base_url, path), headers=HEADERS, timeout=8)
            if r.status_code == 200 and ("<urlset" in r.text or "<sitemapindex" in r.text):
                out["sitemap"] = {"path": path, "urls": r.text.count("<url>"),
                                  "sample": r.text[:800]}
                break
        except Exception: pass
    for path in ["/.well-known/security.txt", "/security.txt"]:
        try:
            r = requests.get(urljoin(base_url, path), headers=HEADERS, timeout=8)
            if r.status_code == 200 and ("Contact:" in r.text or "Policy:" in r.text):
                out["security_txt"] = {"path": path, "content": r.text[:500]}
                break
        except Exception: pass
    try:
        r = requests.get(base_url, headers=HEADERS, timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, BS_PARSER)
            m = soup.find("link", attrs={"rel": "manifest"})
            if m and m.get("href"): out["manifest"] = urljoin(base_url, m["href"])
            fav = soup.find("link", rel=lambda x: x and "icon" in str(x).lower())
            if fav and fav.get("href"): out["favicon"] = urljoin(base_url, fav["href"])
    except Exception: pass
    return out

def collect_content(html, base_url):
    out = {"checked": now_iso(), "source": "HTML parse", "confidence": "High"}
    if not html: return out
    try:
        soup = BeautifulSoup(html, BS_PARSER)
        if soup.title and soup.title.string:
            out["title"] = soup.title.string.strip()[:200]
        meta = {}
        for m in soup.find_all("meta"):
            name = m.get("name") or m.get("property") or m.get("http-equiv")
            content = m.get("content")
            if name and content: meta[name[:50]] = content[:300]
        out["meta_tags"] = meta
        out["description"] = meta.get("description", "")
        out["og"] = {k: v for k, v in meta.items() if k.startswith("og:")}
        out["twitter"] = {k: v for k, v in meta.items() if k.startswith("twitter:")}
        can = soup.find("link", rel="canonical")
        if can and can.get("href"): out["canonical"] = can["href"]
        html_tag = soup.find("html")
        if html_tag and html_tag.get("lang"): out["language"] = html_tag["lang"]
        if soup.meta and soup.meta.get("charset"): out["charset"] = soup.meta["charset"]
        scripts = soup.find_all("script", type="application/ld+json")
        ld = []
        for s in scripts[:5]:
            try: ld.append(json.loads(s.string or "{}"))
            except Exception: pass
        if ld: out["structured_data"] = ld
        external = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.startswith("http"):
                host = urlparse(href).netloc.lower()
                if host and host != urlparse(base_url).netloc.lower():
                    external.add(host)
        out["external_domains"] = sorted(external)[:50]
    except Exception as e:
        out["error"] = str(e)[:120]
    return out

def collect_historical(domain):
    out = {"checked": now_iso(), "source": "Wayback Machine CDX API",
           "confidence": "Medium"}
    try:
        url = (f"http://web.archive.org/cdx/search/cdx?url={quote(domain)}"
               f"&output=json&limit=50&collapse=timestamp:6")
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200:
            data = r.json()
            if len(data) > 1:
                headers = data[0]
                snaps = [dict(zip(headers, row)) for row in data[1:]]
                out["total_snapshots"] = len(snaps)
                out["first_snapshot"] = snaps[0].get("timestamp", "")
                out["last_snapshot"] = snaps[-1].get("timestamp", "")
                out["sample_snapshots"] = [
                    {"timestamp": s.get("timestamp"),
                     "url": f"https://web.archive.org/web/{s.get('timestamp')}/{s.get('original')}"}
                    for s in snaps[:10]
                ]
    except Exception as e:
        out["error"] = str(e)[:80]
    return out

def collect_external(content_data):
    out = {"checked": now_iso(), "source": "HTML analysis", "confidence": "Medium"}
    ext = content_data.get("external_domains", [])
    categories = {"analytics": [], "ads": [], "social": [], "payment": [],
                  "cdn": [], "other": []}
    for d in ext:
        dl = d.lower()
        if any(x in dl for x in ["google-analytics", "googletagmanager", "hotjar",
                                  "clarity", "mixpanel", "segment"]):
            categories["analytics"].append(d)
        elif any(x in dl for x in ["doubleclick", "googlead", "facebook.net",
                                    "adsystem", "adservice"]):
            categories["ads"].append(d)
        elif any(x in dl for x in ["facebook", "instagram", "twitter", "x.com",
                                    "linkedin", "youtube", "tiktok", "t.me",
                                    "telegram", "whatsapp", "wa.me"]):
            categories["social"].append(d)
        elif any(x in dl for x in ["stripe", "paypal", "razorpay", "braintree",
                                    "square", "adyen"]):
            categories["payment"].append(d)
        elif any(x in dl for x in ["cloudflare", "cloudfront", "fastly",
                                    "akamai", "jsdelivr", "unpkg", "cdnjs"]):
            categories["cdn"].append(d)
        else:
            categories["other"].append(d)
    out["categories"] = categories
    return out

def collect_search_index(domain):
    out = {"checked": now_iso(), "source": "DuckDuckGo HTML", "confidence": "Low"}
    try:
        q = quote(f"site:{domain}")
        r = requests.get(f"https://html.duckduckgo.com/html/?q={q}",
                         headers=HEADERS, timeout=12)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, BS_PARSER)
            results = []
            for res in soup.select(".result")[:10]:
                title = res.select_one(".result__title")
                snippet = res.select_one(".result__snippet")
                link = res.select_one(".result__url")
                results.append({
                    "title": title.get_text(strip=True) if title else "",
                    "url": link.get_text(strip=True) if link else "",
                    "snippet": snippet.get_text(strip=True)[:200] if snippet else "",
                })
            out["results"] = results
    except Exception as e:
        out["error"] = str(e)[:80]
    return out

# ==================== INTEL ORCHESTRATOR ====================
def full_report(domain, progress=None):
    def prog(msg):
        if progress: progress(msg)
    domain = normalize_domain(domain)
    base_url = f"https://{domain}"

    report = {"meta": {"domain": domain, "generated_at": now_iso(),
                       "tool": "Site Bot v991"}}

    prog("📋 Domain (RDAP/WHOIS)...")
    report["domain_info"] = collect_domain_info(domain)

    prog("🌐 DNS...")
    dns_data = collect_dns(domain)
    report["dns"] = dns_data

    prog("📍 IP/Network...")
    ip_info = collect_ip_network(domain, dns_data)
    report["ip_network"] = ip_info

    prog("📄 HTTP/HTTPS...")
    http_data = collect_http(base_url)
    report["http"] = http_data

    prog("🏢 Hosting/CDN...")
    report["hosting"] = collect_hosting(http_data.get("headers", {}), dns_data, ip_info)

    prog("🔒 SSL/TLS + CT...")
    report["ssl"] = collect_ssl(domain)

    prog("📥 HTML লোড (tech/content এর জন্য)...")
    try:
        r = requests.get(base_url, headers=HEADERS, timeout=12, allow_redirects=True)
        body = r.text if r.status_code < 400 else ""
    except Exception:
        body = ""

    prog("🧬 Tech Stack...")
    report["technology"] = collect_tech(body, http_data.get("headers", {}), domain)

    prog("📧 Email Infra...")
    email_data = collect_email(domain, dns_data)
    report["email"] = email_data

    prog("🛡️ Security...")
    report["security"] = collect_security(domain, http_data, report["ssl"],
                                          dns_data, email_data, report["domain_info"])

    prog("🤖 Robots/Sitemap/Meta...")
    report["robots_meta"] = collect_robots_meta(base_url, domain)

    prog("📑 Content Metadata...")
    content = collect_content(body, base_url)
    report["content"] = content

    prog("🕰️ Wayback...")
    report["historical"] = collect_historical(domain)

    prog("🔗 External Services...")
    report["external"] = collect_external(content)

    prog("🔎 Search Index...")
    report["search_index"] = collect_search_index(domain)

    prog("📚 Subdomains (crt.sh)...")
    report["subdomains"] = collect_subdomains(domain)

    report["timeline"] = build_timeline(report)
    return report

def build_timeline(report):
    events = []
    di = report.get("domain_info", {})
    for k, label in [("registration_date", "Registration"),
                     ("updated_date", "Domain updated"),
                     ("expiration_date", "Domain expires")]:
        if di.get(k):
            events.append({"date": str(di[k]), "event": label, "source": "RDAP/WHOIS"})
    ssl_d = report.get("ssl", {})
    if ssl_d.get("not_before"):
        events.append({"date": ssl_d["not_before"], "event": "Current SSL issued",
                       "source": "TLS"})
    if ssl_d.get("not_after"):
        events.append({"date": ssl_d["not_after"], "event": "Current SSL expires",
                       "source": "TLS"})
    hist = report.get("historical", {})
    if hist.get("first_snapshot"):
        events.append({"date": hist["first_snapshot"], "event": "First Wayback snapshot",
                       "source": "Wayback"})
    if hist.get("last_snapshot"):
        events.append({"date": hist["last_snapshot"], "event": "Latest Wayback snapshot",
                       "source": "Wayback"})
    events.sort(key=lambda x: str(x["date"]))
    return events

# ==================== RENDER INTEL ====================
def render_text_report(report):
    d = report
    meta = d.get("meta", {})
    di = d.get("domain_info", {})
    dns_ = d.get("dns", {})
    ip = d.get("ip_network", {})
    host = d.get("hosting", {})
    ssl_ = d.get("ssl", {})
    http = d.get("http", {})
    tech = d.get("technology", {})
    email = d.get("email", {})
    sec = d.get("security", {})
    rm = d.get("robots_meta", {})
    ct = d.get("content", {})
    hist = d.get("historical", {})
    ext = d.get("external", {})
    si = d.get("search_index", {})
    subs = d.get("subdomains", {})
    tl = d.get("timeline", [])

    L = []
    L.append("=" * 60)
    L.append("A–Z WEBSITE INTELLIGENCE REPORT")
    L.append("=" * 60)
    L.append(f"Domain: {meta.get('domain','')}")
    L.append(f"Generated: {meta.get('generated_at','')}")
    L.append("")

    L.append("## A. EXECUTIVE SUMMARY")
    L.append(f"- Domain: {di.get('domain','N/A')} ({di.get('tld','N/A')})")
    L.append(f"- Registrar: {di.get('registrar','Not publicly available')}")
    L.append(f"- Primary IP: {ip.get('ip','N/A')} ({ip.get('country','N/A')})")
    L.append(f"- ASN: {ip.get('asn','N/A')} — {ip.get('asn_org','N/A')}")
    L.append(f"- Hosting: {host.get('hosting', host.get('cdn', 'N/A'))}")
    L.append(f"- SSL: {'Valid' if ssl_.get('valid') else 'Invalid/unknown'}")
    L.append(f"- Server: {http.get('security_headers',{}).get('Server','N/A')}")
    L.append(f"- Tech count: {len(tech.get('items',[]))}")
    L.append(f"- Security score: {sec.get('score','N/A')}")
    L.append(f"- Wayback snapshots: {hist.get('total_snapshots','N/A')}")
    L.append(f"- Subdomains (CT): {subs.get('total_found','0')} found")
    L.append("")

    L.append("## B. DOMAIN INFORMATION")
    for k in ["domain", "tld", "sld", "registrar", "registration_date",
              "updated_date", "expiration_date", "status", "rdap_available",
              "whois_available", "nameservers", "dnssec", "org", "country",
              "abuse_email", "abuse_phone"]:
        v = di.get(k, "Not publicly available")
        if isinstance(v, list): v = ", ".join(map(str, v))
        L.append(f"- {k}: {v}")
    L.append(f"- Source: {', '.join(di.get('sources',[])) or 'RDAP/WHOIS'}")
    L.append(f"- Confidence: {di.get('confidence','Medium')}")
    L.append("")

    L.append("## C. WHOIS/RDAP")
    L.append(f"- RDAP available: {di.get('rdap_available','N/A')}")
    L.append(f"- WHOIS available: {di.get('whois_available','N/A')}")
    L.append("")

    L.append("## D. DNS")
    for t, recs in dns_.get("records", {}).items():
        L.append(f"### {t}")
        for r in recs[:10]:
            L.append(f"- {r['value']} (TTL: {r['ttl']})")
    L.append(f"Source: {dns_.get('source','')}")
    L.append("")

    L.append("## E. IP / NETWORK")
    for k in ["ip", "ip_version", "asn", "asn_org", "network", "isp",
              "country", "region", "city", "timezone", "reverse_dns",
              "latitude", "longitude"]:
        L.append(f"- {k}: {ip.get(k,'N/A')}")
    L.append("")

    L.append("## F. HOSTING")
    for k in ["hosting", "cloud", "cdn", "server", "reverse_proxy",
              "dns_provider", "email_provider", "hosting_country", "asn_org"]:
        L.append(f"- {k}: {host.get(k,'Not detected')}")
    L.append("")

    L.append("## G. CDN / PROXY")
    L.append(f"- CDN: {host.get('cdn','Not detected')}")
    L.append(f"- Reverse proxy: {host.get('reverse_proxy','Not detected')}")
    L.append("")

    L.append("## H. SSL/TLS")
    for k in ["valid", "tls_version", "cipher", "subject", "issuer",
              "not_before", "not_after", "days_until_expiry", "serial", "san"]:
        v = ssl_.get(k, "N/A")
        if isinstance(v, list): v = ", ".join(map(str, v[:15]))
        elif isinstance(v, dict): v = json.dumps(v, ensure_ascii=False)
        L.append(f"- {k}: {v}")
    L.append(f"- CT records found: {ssl_.get('ct_total','0')}")
    if ssl_.get("ct_records"):
        L.append("### Certificate Transparency (sample)")
        for r in ssl_["ct_records"][:10]:
            L.append(f"- {r['names']} | {r['not_before'][:10]} → {r['not_after'][:10]} | {r['issuer'][:60]}")
    L.append("")

    L.append("## I. HTTP / HTTPS")
    L.append(f"- Status code: {http.get('status_code','N/A')}")
    L.append(f"- Final URL: {http.get('final_url','N/A')}")
    L.append(f"- HTTPS available: {http.get('https_available','N/A')}")
    L.append(f"- HTTP→HTTPS redirect: {http.get('http_to_https_redirect','N/A')}")
    L.append(f"- Redirect chain: {len(http.get('redirects',[]))} step(s)")
    L.append("### Security headers")
    for k, v in (http.get("security_headers") or {}).items():
        L.append(f"- {k}: {str(v)[:120]}")
    L.append("")

    L.append("## J. TECHNOLOGY STACK")
    for item in tech.get("items", []):
        L.append(f"- {item['name']} [{item['confidence']}] via {item['source']}")
    L.append("")

    L.append("## K. SUBDOMAINS (Passive - crt.sh)")
    L.append(f"- Total found: {subs.get('total_found','0')}")
    for s in subs.get("subdomains", [])[:25]:
        L.append(f"- {s['name']} → {', '.join(s.get('A',[])) or 'no A record'}")
    L.append("")

    L.append("## L. EMAIL INFRASTRUCTURE")
    L.append(f"- MX records: {', '.join(email.get('mx_records',[])) or 'None'}")
    L.append(f"- SPF: {email.get('spf','Not configured')[:200]}")
    L.append(f"- DMARC: {email.get('dmarc','Not configured')[:200]}")
    L.append(f"- DMARC policy: {email.get('dmarc_policy','N/A')}")
    L.append(f"- DKIM selectors: {email.get('dkim_selectors_found',[])}")
    L.append(f"- MTA-STS: {email.get('mta_sts','Not present')[:100]}")
    L.append(f"- TLS-RPT: {email.get('tls_rpt','Not present')[:100]}")
    L.append("")

    L.append("## M. SECURITY CONFIGURATION")
    L.append(f"Score: {sec.get('score','N/A')}")
    for c in sec.get("checks", []):
        mark = "✅" if c["ok"] else "❌"
        L.append(f"- {mark} {c['name']}  {c.get('detail','')[:80]}")
    L.append("")

    L.append("## N. ROBOTS / SITEMAP / METADATA")
    L.append(f"- robots.txt: {'✅' if rm.get('robots_txt') else '❌'}")
    if rm.get("robots_txt"):
        L.append("```")
        L.append(rm["robots_txt"][:600])
        L.append("```")
    if rm.get("sitemap"):
        L.append(f"- sitemap: {rm['sitemap']['path']} ({rm['sitemap']['urls']} URLs)")
    if rm.get("security_txt"): L.append(f"- security.txt: {rm['security_txt']['path']}")
    if rm.get("manifest"): L.append(f"- manifest: {rm['manifest']}")
    if rm.get("favicon"): L.append(f"- favicon: {rm['favicon']}")
    L.append("")

    L.append("## O. HISTORICAL")
    L.append(f"- Wayback snapshots: {hist.get('total_snapshots','N/A')}")
    L.append(f"- First: {hist.get('first_snapshot','N/A')}")
    L.append(f"- Last: {hist.get('last_snapshot','N/A')}")
    L.append("")

    L.append("## P. EXTERNAL SERVICES")
    for cat, items in ext.get("categories", {}).items():
        if items:
            L.append(f"### {cat}")
            for i in items[:15]: L.append(f"- {i}")
    L.append("")

    L.append("## Q. TIMELINE")
    for e in tl:
        L.append(f"- {e['date']}: {e['event']} ({e['source']})")
    L.append("")

    L.append("## R. CONTENT METADATA")
    L.append(f"- Title: {ct.get('title','N/A')}")
    L.append(f"- Description: {ct.get('description','N/A')[:200]}")
    L.append(f"- Canonical: {ct.get('canonical','N/A')}")
    L.append(f"- Language: {ct.get('language','N/A')}")
    L.append(f"- Charset: {ct.get('charset','N/A')}")
    L.append(f"- External domains: {len(ct.get('external_domains',[]))}")
    L.append("")

    L.append("## S. PUBLIC SEARCH INDEX")
    for r in si.get("results", [])[:10]:
        L.append(f"- {r['title']}")
        L.append(f"  {r['url']} — {r['snippet'][:120]}")
    L.append("")

    L.append("## T. SOURCES & UNAVAILABLE")
    L.append("- RDAP/WHOIS, DNS, TLS handshake, crt.sh, Wayback CDX,")
    L.append("  HTTP headers, DuckDuckGo HTML")
    L.append("- 'Not publicly available' লেখা তথ্য public sources এ পাওয়া যায়নি।")
    L.append("")
    L.append("=" * 60)
    L.append("REPORT END")
    L.append("=" * 60)
    return "\n".join(L)

# ==================== KEYBOARDS ====================
def main_kb(uid):
    rows = [
        ["🌐 স্ক্র্যাপ সাইট", "🔎 ইন্টেল রিপোর্ট"],
        ["📊 স্ট্যাটস", "👤 প্রোফাইল"],
        ["❓ সাহায্য"],
    ]
    if is_admin(uid): rows.append(["🛡️ অ্যাডমিন"])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

def cancel_kb():
    return ReplyKeyboardMarkup([["❌ বাতিল"]], resize_keyboard=True)

def post_scrape_kb(token):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📦 ZIP", callback_data=f"zip:{token}")],
        [InlineKeyboardButton("📄 index.html", callback_data=f"html:{token}"),
         InlineKeyboardButton("📄 original", callback_data=f"orig:{token}")],
        [InlineKeyboardButton("🎨 CSS", callback_data=f"css:{token}"),
         InlineKeyboardButton("⚙️ JS", callback_data=f"js:{token}")],
        [InlineKeyboardButton("🖼️ ছবি", callback_data=f"img:{token}"),
         InlineKeyboardButton("🔤 ফন্ট", callback_data=f"fnt:{token}")],
        [InlineKeyboardButton("🎬 ভিডিও", callback_data=f"vid:{token}"),
         InlineKeyboardButton("📋 JSON", callback_data=f"rep:{token}")],
    ])

def post_report_kb(token):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📄 TXT", callback_data=f"txt:{token}")],
        [InlineKeyboardButton("📋 JSON", callback_data=f"json:{token}"),
         InlineKeyboardButton("📦 ZIP", callback_data=f"rzip:{token}")],
    ])

# ==================== SESSIONS ====================
SESSIONS = {}

# ==================== HANDLERS ====================
async def start(update, context):
    u = update.effective_user
    upsert_user(str(u.id), u.first_name, u.username)
    context.user_data["pending"] = None
    await safe_reply(update,
        f"🖤 **Site Bot v991**\n\n"
        f"🌐 **স্ক্র্যাপ সাইট** — index.html, CSS, JS, ছবি, ফন্ট, ভিডিও, ZIP\n"
        f"🔎 **ইন্টেল রিপোর্ট** — DNS, WHOIS, SSL, Tech Stack, Subdomains,\n"
        f"   Security, Email, Wayback, Timeline — Full A-Z\n\n"
        f"বাটন চাপো বা সরাসরি লিংক দাও 👇",
        reply_markup=main_kb(u.id), parse_mode="Markdown")

async def cancel_cmd(update, context):
    context.user_data["pending"] = None
    await safe_reply(update, "❌ বাতিল", reply_markup=main_kb(update.effective_user.id))

async def cmd_myid(update, context):
    await safe_reply(update, f"🆔 `{update.effective_user.id}`", parse_mode="Markdown")

async def cmd_stats(update, context):
    s = stats_db()
    await safe_reply(update,
        f"**📊 স্ট্যাটস**\n\n⏱️ {fmt_uptime(time.time()-START_TIME)}\n"
        f"🔁 বুট: {s.get('boots',0)}\n👥 ইউজার: {len(users())}\n"
        f"🌐 স্ক্র্যাপ: {s.get('total_scrapes',0)}\n"
        f"🔎 রিপোর্ট: {s.get('total_reports',0)}",
        parse_mode="Markdown", reply_markup=main_kb(update.effective_user.id))

async def cmd_admin(update, context):
    if not is_admin(update.effective_user.id):
        await safe_reply(update, "⛔"); return
    s = stats_db()
    await safe_reply(update,
        f"🛡️ **অ্যাডমিন**\n\n⏱️ {fmt_uptime(time.time()-START_TIME)}\n"
        f"👥 ইউজার: {len(users())}\n🔁 বুট: {s.get('boots',0)}\n"
        f"🌐 স্ক্র্যাপ: {s.get('total_scrapes',0)}\n"
        f"🔎 রিপোর্ট: {s.get('total_reports',0)}",
        parse_mode="Markdown", reply_markup=main_kb(update.effective_user.id))

async def master_router(update, context):
    text = (update.message.text or "").strip()
    u = update.effective_user; uid = str(u.id)
    upsert_user(uid, u.first_name, u.username)

    if text in ("❌ বাতিল", "/cancel"):
        return await cancel_cmd(update, context)

    pending = context.user_data.get("pending")
    if pending == "scrape":
        context.user_data["pending"] = None
        return await handle_scrape(update, context, direct=text)
    if pending == "report":
        context.user_data["pending"] = None
        return await handle_report(update, context, direct=text)

    if text == "🌐 স্ক্র্যাপ সাইট":
        context.user_data["pending"] = "scrape"
        await safe_reply(update, "🌐 সাইটের লিংক দাও (যেমন example.com):",
                         reply_markup=cancel_kb())
        return
    if text == "🔎 ইন্টেল রিপোর্ট":
        context.user_data["pending"] = "report"
        await safe_reply(update, "🔎 ডোমেইন দাও (যেমন example.com):",
                         reply_markup=cancel_kb())
        return
    if text == "📊 স্ট্যাটস":
        return await cmd_stats(update, context)
    if text == "👤 প্রোফাইল":
        user = users().get(uid, {})
        await safe_reply(update,
            f"**👤 প্রোফাইল**\n\n🆔 `{uid}`\nনাম: {esc(user.get('name','N/A'))}",
            parse_mode="Markdown", reply_markup=main_kb(u.id))
        return
    if text == "❓ সাহায্য":
        await safe_reply(update,
            "🌐 **স্ক্র্যাপ** — HTML/CSS/JS/ছবি/ফন্ট/ভিডিও + ZIP\n"
            "🔎 **ইন্টেল** — DNS, WHOIS, SSL, tech, subdomains, security,\n"
            "   email, robots, wayback, timeline — A-Z\n\n"
            "শুধু public/passive তথ্য।",
            reply_markup=main_kb(u.id), parse_mode="Markdown")
        return
    if text == "🛡️ অ্যাডমিন":
        return await cmd_admin(update, context)

    # Direct domain — ডিফল্টে স্ক্র্যাপ
    if re.match(r"^[a-zA-Z0-9\-\.]+\.[a-zA-Z]{2,}$", text) or \
       text.startswith(("http://", "https://")):
        return await handle_scrape(update, context, direct=text)

    await safe_reply(update, "বুঝিনি — মেনু ব্যবহার করো 👇", reply_markup=main_kb(u.id))

# ==================== SCRAPE ====================
async def handle_scrape(update, context, direct=None):
    text = direct or (update.message.text or "").strip()
    u = update.effective_user; uid = str(u.id)
    url = normalize_url(text)
    if not is_valid_url(url):
        await safe_reply(update, "❌ ভ্যালিড URL দাও", reply_markup=cancel_kb())
        return

    token = hashlib.md5(f"{uid}:{url}:{time.time()}".encode()).hexdigest()[:12]
    workdir = os.path.join(DOWNLOAD_DIR, token)
    os.makedirs(workdir, exist_ok=True)

    prog = await safe_reply(update, f"🚀 স্ক্র্যাপ...\n`{esc(url)}`", parse_mode="Markdown")

    loop = asyncio.get_event_loop()
    progress_q = asyncio.Queue()
    def progress_cb(msg):
        try: loop.call_soon_threadsafe(progress_q.put_nowait, msg)
        except Exception: pass

    async def run():
        return await loop.run_in_executor(None, scrape_site, url, workdir, progress_cb)

    task = asyncio.create_task(run())
    last_edit = time.time()
    while not task.done():
        try:
            msg = await asyncio.wait_for(progress_q.get(), timeout=1.0)
            if time.time() - last_edit > 1.2:
                await safe_edit(prog, f"⏳ {msg}", parse_mode="Markdown")
                last_edit = time.time()
        except asyncio.TimeoutError: pass

    try: result = await task
    except Exception as e:
        logging.exception("scrape")
        await safe_edit(prog, f"❌ {esc(str(e)[:200])}", parse_mode="Markdown")
        return

    if result.get("error"):
        await safe_edit(prog, f"❌ {esc(result['error'])}", parse_mode="Markdown")
        return

    await safe_edit(prog, "📦 ZIP...", parse_mode="Markdown")
    zip_path = os.path.join(DOWNLOAD_DIR, f"{token}.zip")
    zip_ok = await loop.run_in_executor(None, make_zip, workdir, zip_path)

    SESSIONS[token] = {"kind": "scrape", "workdir": workdir, "result": result,
                       "url": url, "uid": uid,
                       "zip": zip_path if zip_ok else None, "created": time.time()}

    s = stats_db(); s["total_scrapes"] = s.get("total_scrapes", 0) + 1; save_stats(s)

    saved = len(result["saved_files"])
    failed = len(result["failed"])
    counts = {k: len(v) for k, v in result["assets"].items()}
    total_size = 0
    for f in os.listdir(workdir):
        fp = os.path.join(workdir, f)
        if os.path.isfile(fp): total_size += os.path.getsize(fp)
    zip_size = round(os.path.getsize(zip_path) / 1024, 1) if zip_ok else 0

    summary = (
        f"✅ **স্ক্র্যাপ সম্পন্ন**\n\n"
        f"🌐 `{esc(url)}`\n"
        f"📄 {esc(result['title'][:80] or 'N/A')}\n"
        f"📏 HTML: {result['html_len']:,} bytes\n\n"
        f"**ফাইল ({saved}):**\n"
        f"🎨 CSS: {counts['css']}\n⚙️ JS: {counts['js']}\n"
        f"🖼️ ছবি: {counts['img']}\n🔤 ফন্ট: {counts['fonts']}\n"
        f"🎬 ভিডিও: {counts['videos']}\n"
        f"❌ fail: {failed}\n"
        f"💾 {total_size/1024:.1f} KB\n"
        f"📦 ZIP: {'✅ ' + str(zip_size) + ' KB' if zip_ok else '❌ বেশি বড়'}"
    )
    await safe_edit(prog, summary, parse_mode="Markdown",
                    reply_markup=post_scrape_kb(token))

# ==================== REPORT ====================
async def handle_report(update, context, direct=None):
    text = direct or (update.message.text or "").strip()
    u = update.effective_user; uid = str(u.id)
    domain = normalize_domain(text)
    if not domain or "." not in domain:
        await safe_reply(update, "❌ ভ্যালিড ডোমেইন দাও", reply_markup=cancel_kb())
        return

    token = hashlib.md5(f"{uid}:{domain}:rpt:{time.time()}".encode()).hexdigest()[:12]
    prog = await safe_reply(update, f"🚀 ইন্টেল কালেক্ট...\n`{esc(domain)}`",
                            parse_mode="Markdown")

    loop = asyncio.get_event_loop()
    progress_q = asyncio.Queue()
    def progress_cb(msg):
        try: loop.call_soon_threadsafe(progress_q.put_nowait, msg)
        except Exception: pass

    async def run():
        return await loop.run_in_executor(None, full_report, domain, progress_cb)

    task = asyncio.create_task(run())
    last_edit = time.time()
    while not task.done():
        try:
            msg = await asyncio.wait_for(progress_q.get(), timeout=1.0)
            if time.time() - last_edit > 1.2:
                await safe_edit(prog, f"⏳ {msg}", parse_mode="Markdown")
                last_edit = time.time()
        except asyncio.TimeoutError: pass

    try: report = await task
    except Exception as e:
        logging.exception("report")
        await safe_edit(prog, f"❌ {esc(str(e)[:200])}", parse_mode="Markdown")
        return

    await safe_edit(prog, "📝 রিপোর্ট তৈরি...", parse_mode="Markdown")
    try:
        txt = await loop.run_in_executor(None, render_text_report, report)
    except Exception as e:
        txt = f"Render fail: {e}\n\n" + json.dumps(report, indent=2, default=str)[:2000]

    os.makedirs(REPORT_DIR, exist_ok=True)
    txt_path = os.path.join(REPORT_DIR, f"{token}.txt")
    json_path = os.path.join(REPORT_DIR, f"{token}.json")
    with open(txt_path, "w", encoding="utf-8") as f: f.write(txt)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)

    SESSIONS[token] = {"kind": "report", "domain": domain, "uid": uid,
                       "txt": txt_path, "json": json_path,
                       "report": report, "created": time.time()}

    s = stats_db(); s["total_reports"] = s.get("total_reports", 0) + 1; save_stats(s)

    di = report.get("domain_info", {})
    ip = report.get("ip_network", {})
    ssl_ = report.get("ssl", {})
    tech = report.get("technology", {})
    sec = report.get("security", {})
    subs = report.get("subdomains", {})
    hist = report.get("historical", {})
    email = report.get("email", {})

    summary = (
        f"✅ **ইন্টেল রিপোর্ট সম্পন্ন**\n\n"
        f"🌐 `{esc(domain)}`\n"
        f"📋 Registrar: {esc((di.get('registrar') or 'N/A')[:50])}\n"
        f"📍 IP: `{ip.get('ip','N/A')}` | {esc(ip.get('country','N/A'))}\n"
        f"🌍 ASN: {esc(ip.get('asn','N/A'))}\n"
        f"🔒 SSL: {'✅ Valid' if ssl_.get('valid') else '❌'}\n"
        f"🧬 Tech: **{len(tech.get('items',[]))}**\n"
        f"🛡️ Security: **{sec.get('score','N/A')}**\n"
        f"📧 SPF {'✅' if email.get('spf') else '❌'} | "
        f"DMARC {'✅' if email.get('dmarc') else '❌'}\n"
        f"🔎 Subdomains: **{subs.get('total_found','0')}**\n"
        f"🕰️ Wayback: **{hist.get('total_snapshots','0')}**\n\n"
        f"📄 TXT ({len(txt):,} chars)"
    )
    await safe_edit(prog, summary, parse_mode="Markdown",
                    reply_markup=post_report_kb(token))

# ==================== CALLBACK ====================
async def callback_handler(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    if ":" not in data: return
    action, token = data.split(":", 1)
    sess = SESSIONS.get(token)
    if not sess:
        await safe_edit(q, "❌ সেশন এক্সপায়ার।"); return
    if str(q.from_user.id) != sess["uid"] and not is_admin(q.from_user.id):
        await safe_edit(q, "⛔ এটা তোমার সেশন না।"); return

    try:
        # ---- SCRAPE actions ----
        if sess.get("kind") == "scrape":
            wd = sess["workdir"]
            if action == "zip":
                z = sess.get("zip")
                if not z or not os.path.exists(z):
                    await safe_send(q.get_bot(), q.message.chat_id, "❌ ZIP নেই"); return
                with open(z, "rb") as f:
                    await q.get_bot().send_document(
                        chat_id=q.message.chat_id, document=f,
                        filename=f"{urlparse(sess['url']).netloc}_{token}.zip",
                        caption=f"📦 {sess['url']}")
                return
            if action == "html":
                p = os.path.join(wd, "index.html")
                if not os.path.exists(p):
                    await safe_send(q.get_bot(), q.message.chat_id, "❌ নেই"); return
                with open(p, "rb") as f:
                    await q.get_bot().send_document(chat_id=q.message.chat_id,
                        document=f, filename="index.html")
                return
            if action == "orig":
                p = os.path.join(wd, "index.original.html")
                if not os.path.exists(p):
                    await safe_send(q.get_bot(), q.message.chat_id, "❌ নেই"); return
                with open(p, "rb") as f:
                    await q.get_bot().send_document(chat_id=q.message.chat_id,
                        document=f, filename="index.original.html")
                return
            ext_map = {"css": [".css"], "js": [".js"],
                       "img": [".png",".jpg",".jpeg",".gif",".webp",
                               ".svg",".ico",".bmp",".avif"],
                       "fnt": [".woff",".woff2",".ttf",".otf",".eot"],
                       "vid": [".mp4",".webm",".mkv",".mov",".m4v"]}
            if action in ext_map:
                allowed = ext_map[action]
                buf = io.BytesIO(); count = 0
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for f in os.listdir(wd):
                        fp = os.path.join(wd, f)
                        if os.path.isfile(fp) and any(f.lower().endswith(e) for e in allowed):
                            zf.write(fp, f); count += 1
                if count == 0:
                    await safe_send(q.get_bot(), q.message.chat_id, "❌ ফাইল নেই"); return
                buf.seek(0)
                await q.get_bot().send_document(chat_id=q.message.chat_id,
                    document=buf, filename=f"{action}_{token}.zip",
                    caption=f"📦 {count} টা {action}")
                return
            if action == "rep":
                rep = json.dumps(sess.get("result", {}), ensure_ascii=False,
                                 indent=2, default=str)
                buf = io.BytesIO(rep.encode("utf-8"))
                await q.get_bot().send_document(chat_id=q.message.chat_id,
                    document=buf, filename=f"scrape_{token}.json")
                return

        # ---- REPORT actions ----
        if sess.get("kind") == "report":
            if action == "txt":
                with open(sess["txt"], "rb") as f:
                    await q.get_bot().send_document(chat_id=q.message.chat_id,
                        document=f, filename=f"intel_{sess['domain']}.txt",
                        caption=f"📄 A-Z report — {sess['domain']}")
                return
            if action == "json":
                with open(sess["json"], "rb") as f:
                    await q.get_bot().send_document(chat_id=q.message.chat_id,
                        document=f, filename=f"intel_{sess['domain']}.json")
                return
            if action == "rzip":
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.write(sess["txt"], f"report_{sess['domain']}.txt")
                    zf.write(sess["json"], f"report_{sess['domain']}.json")
                buf.seek(0)
                await q.get_bot().send_document(chat_id=q.message.chat_id,
                    document=buf, filename=f"intel_{sess['domain']}.zip")
                return
    except Exception as e:
        logging.exception("cb")
        await safe_send(q.get_bot(), q.message.chat_id, f"❌ {esc(str(e)[:200])}",
                        parse_mode="Markdown")

# ==================== CLEANUP ====================
async def cleanup_old_sessions():
    now = time.time()
    for t in [t for t, s in SESSIONS.items() if now - s["created"] > SESSION_TTL]:
        s = SESSIONS.pop(t, None)
        if not s: continue
        try:
            if s.get("workdir"):
                shutil.rmtree(s["workdir"], ignore_errors=True)
            if s.get("zip") and os.path.exists(s["zip"]):
                os.remove(s["zip"])
            for p in (s.get("txt"), s.get("json")):
                if p and os.path.exists(p): os.remove(p)
        except Exception: pass

async def periodic_cleanup(app):
    while True:
        await asyncio.sleep(900)
        try: await cleanup_old_sessions()
        except Exception as e: logging.warning("cleanup: %s", e)

# ==================== MAIN ====================
def main():
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logging.error("BOT_TOKEN সেট করো।"); return
    os.makedirs(DB_DIR, exist_ok=True)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, master_router))

    async def post_init(application):
        application.create_task(periodic_cleanup(application))
    app.post_init = post_init

    logging.info("বট v991 চালু...")
    app.run_polling()

if __name__ == "__main__":
    main()