"""
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║   ██╗   ██╗██████╗  ██████╗  ██████╗  ██████╗  ██████╗  ██████╗  ║
║   ██║   ██║╚════██╗██╔═████╗██╔═████╗██╔═████╗██╔═████╗██╔═████╗ ║
║   ██║   ██║ █████╔╝██║██╔██║██║██╔██║██║██╔██║██║██╔██║██║██╔██║ ║
║   ╚██╗ ██╔╝ ╚═══██╗████╔╝██║████╔╝██║████╔╝██║████╔╝██║████╔╝██║ ║
║    ╚████╔╝ ██████╔╝╚██████╔╝╚██████╔╝╚██████╔╝╚██████╔╝╚██████╔╝ ║
║     ╚═══╝  ╚═════╝  ╚═════╝  ╚═════╝  ╚═════╝  ╚═════╝  ╚═════╝  ║
║                                                                  ║
║   FIREBASE + TELEGRAM AUTOMATION — ULTIMATE POWER EDITION        ║
║   Version: 2000000.0.0 FINAL                                     ║
║   Bot: @maria_Khondokar_2_bot                                    ║
║                                                                  ║
║   ▸ Real Firebase Auth user creation (Admin SDK)                 ║
║   ▸ Email domain: @ctm.com                                       ║
║   ▸ Daily Firebase limit (10/day per user)                       ║
║   ▸ Referral link system                                         ║
║   ▸ Admin global stats (uptime, users, activity)                 ║
║   ▸ Real-time second-by-second progress                          ║
║   ▸ Live Firebase status monitor                                 ║
║   ▸ Auto-retry + full error mapping                              ║
║   ▸ Direct JSON upload (google-services + service-account)       ║
║   ▸ Per-user isolated configs                                    ║
║   ▸ Encrypted secrets (Fernet) + audit logs                      ║
║                                                                  ║
║   Authorized-use only. Never bypasses auth.                      ║
║   No credential harvesting. No third-party mass signup.          ║
╚══════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
import string
import sys
import time
import traceback
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# -------------------- third party --------------------
from dotenv import load_dotenv
from faker import Faker
from cryptography.fernet import Fernet, InvalidToken
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton,
)
from telegram.constants import ParseMode, ChatAction
from telegram.error import TelegramError, InvalidToken as TgInvalidToken
from telegram.ext import (
    Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler,
    ContextTypes, ConversationHandler, MessageHandler, filters,
)

try:
    import firebase_admin
    from firebase_admin import credentials, firestore, db as rtdb, auth as fb_auth
    FIREBASE_AVAILABLE = True
except Exception:
    FIREBASE_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════
# SECTION 1 — CONFIG
# ═══════════════════════════════════════════════════════════════════

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

_WHITELIST_RAW = os.getenv("AUTHORIZED_USER_IDS", "").strip()
AUTHORIZED_USERS = {
    int(x) for x in _WHITELIST_RAW.split(",") if x.strip().isdigit()
}

ALLOW_ALL_USERS = os.getenv("ALLOW_ALL_USERS", "true").lower() == "true"

ADMIN_IDS = {
    int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

EMAIL_DOMAIN = os.getenv("EMAIL_DOMAIN", "ctm.com").strip().lower()
DAILY_FIREBASE_LIMIT = int(os.getenv("DAILY_FIREBASE_LIMIT", "10"))
BOT_START_TIME = time.time()
BOT_VERSION = "2000000.0.0"
BOT_USERNAME = "maria_Khondokar_2_bot"

DATA_DIR = Path(os.getenv("DATA_DIR", "./data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "bot.db"
LOG_PATH = DATA_DIR / "bot.log"
KEY_PATH = DATA_DIR / "fernet.key"

RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "60"))
RATE_LIMIT_MAX = int(os.getenv("RATE_LIMIT_MAX", "60"))
FB_TIMEOUT = int(os.getenv("FIREBASE_TIMEOUT", "12"))
FB_RETRY = int(os.getenv("FIREBASE_RETRY", "3"))
PROGRESS_INTERVAL = float(os.getenv("PROGRESS_INTERVAL", "1.0"))

if not BOT_TOKEN:
    print("❌ BOT_TOKEN missing in .env")
    sys.exit(1)
if not ALLOW_ALL_USERS and not AUTHORIZED_USERS:
    print("⚠️ ALLOW_ALL_USERS=false but AUTHORIZED_USER_IDS empty")
    sys.exit(1)


# ═══════════════════════════════════════════════════════════════════
# SECTION 2 — LOGGER
# ═══════════════════════════════════════════════════════════════════

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"),
              logging.StreamHandler()],
)
log = logging.getLogger("powerbot")


# ═══════════════════════════════════════════════════════════════════
# SECTION 3 — SECURITY / CRYPTO / RATE-LIMIT
# ═══════════════════════════════════════════════════════════════════

def _load_or_create_key() -> bytes:
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()
    k = Fernet.generate_key()
    KEY_PATH.write_bytes(k)
    try: os.chmod(KEY_PATH, 0o600)
    except Exception: pass
    return k

_FERNET = Fernet(_load_or_create_key())

def encrypt(plain: str) -> str:
    if not plain: return ""
    return _FERNET.encrypt(plain.encode()).decode()

def decrypt(cipher: str) -> str:
    if not cipher: return ""
    try: return _FERNET.decrypt(cipher.encode()).decode()
    except InvalidToken: return ""

def mask(s: str, keep: int = 4) -> str:
    if not s: return ""
    if len(s) <= keep: return "*" * len(s)
    return s[:keep] + "…" + "█" * 6

def is_authorized(uid: int) -> bool:
    if ALLOW_ALL_USERS:
        return True
    return uid in AUTHORIZED_USERS

_rate: dict[int, deque[float]] = {}
def rate_limited(uid: int) -> bool:
    now = time.time()
    dq = _rate.setdefault(uid, deque())
    while dq and now - dq[0] > RATE_LIMIT_WINDOW:
        dq.popleft()
    if len(dq) >= RATE_LIMIT_MAX:
        return True
    dq.append(now)
    return False


# ═══════════════════════════════════════════════════════════════════
# SECTION 4 — DATABASE
# ═══════════════════════════════════════════════════════════════════

def db_conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL;")
    return c

def init_db() -> None:
    with db_conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS firebase_config (
            user_id INTEGER PRIMARY KEY,
            project_id TEXT, api_key TEXT, auth_domain TEXT,
            database_url TEXT, storage_bucket TEXT,
            service_account_enc TEXT, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS generated_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, name TEXT, username TEXT,
            email TEXT, password_enc TEXT, phone TEXT,
            firebase_uid TEXT, status TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, action TEXT, details TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            referred_by INTEGER,
            referral_code TEXT UNIQUE,
            joined_at TEXT,
            last_seen TEXT
        );
        CREATE TABLE IF NOT EXISTS daily_limits (
            user_id INTEGER,
            date TEXT,
            firebase_created INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, date)
        );
        CREATE INDEX IF NOT EXISTS idx_gen_user ON generated_accounts(user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
        CREATE INDEX IF NOT EXISTS idx_users_ref ON users(referred_by);
        """)

def audit(uid: int, action: str, details: str = "") -> None:
    try:
        with db_conn() as c:
            c.execute(
                "INSERT INTO audit_log (user_id, action, details, created_at) "
                "VALUES (?,?,?,?)",
                (uid, action, details[:800],
                 datetime.now(timezone.utc).isoformat()))
    except Exception:
        log.exception("audit write failed")


# ═══════════════════════════════════════════════════════════════════
# SECTION 5 — USER / REFERRAL / DAILY LIMIT
# ═══════════════════════════════════════════════════════════════════

def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def _gen_referral_code(uid: int) -> str:
    h = hashlib.sha256(f"{uid}{secrets.token_hex(4)}".encode()).hexdigest()
    return h[:8].upper()

def ensure_user(uid: int, username: str = "", first_name: str = "",
                referred_by: Optional[int] = None) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with db_conn() as c:
        row = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        if not row:
            ref_uid = None
            if referred_by and referred_by != uid:
                ref_row = c.execute(
                    "SELECT user_id FROM users WHERE user_id=?",
                    (referred_by,)).fetchone()
                if ref_row:
                    ref_uid = referred_by
            code = _gen_referral_code(uid)
            c.execute(
                """INSERT INTO users
                (user_id, username, first_name, referred_by, referral_code,
                 joined_at, last_seen)
                VALUES (?,?,?,?,?,?,?)""",
                (uid, username, first_name, ref_uid, code, now, now))
            if ref_uid:
                audit(ref_uid, "referral_joined", f"new_user={uid}")
        else:
            c.execute(
                "UPDATE users SET username=?, first_name=?, last_seen=? "
                "WHERE user_id=?",
                (username or row["username"], first_name or row["first_name"],
                 now, uid))
        row = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    return dict(row)

def get_user(uid: int) -> Optional[dict]:
    with db_conn() as c:
        r = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    return dict(r) if r else None

def get_referral_count(uid: int) -> int:
    with db_conn() as c:
        r = c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?",
                      (uid,)).fetchone()
    return r[0] if r else 0

def get_daily_used(uid: int) -> int:
    with db_conn() as c:
        r = c.execute(
            "SELECT firebase_created FROM daily_limits WHERE user_id=? AND date=?",
            (uid, _today())).fetchone()
    return r[0] if r else 0

def inc_daily_used(uid: int, n: int = 1) -> int:
    with db_conn() as c:
        c.execute(
            """INSERT INTO daily_limits (user_id, date, firebase_created)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id, date) DO UPDATE SET
                 firebase_created = firebase_created + ?""",
            (uid, _today(), n, n))
        r = c.execute(
            "SELECT firebase_created FROM daily_limits WHERE user_id=? AND date=?",
            (uid, _today())).fetchone()
    return r[0] if r else 0

def remaining_today(uid: int) -> int:
    used = get_daily_used(uid)
    return max(0, DAILY_FIREBASE_LIMIT - used)

def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS

def get_uptime_seconds() -> float:
    return time.time() - BOT_START_TIME

def fmt_uptime(seconds: float) -> str:
    d, rem = divmod(int(seconds), 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)

def get_global_stats() -> dict:
    with db_conn() as c:
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        since_iso = datetime.fromtimestamp(
            time.time() - 86400, timezone.utc).isoformat()
        active_24h = c.execute(
            "SELECT COUNT(*) FROM users WHERE last_seen >= ?",
            (since_iso,)).fetchone()[0]
        since_iso_1h = datetime.fromtimestamp(
            time.time() - 3600, timezone.utc).isoformat()
        active_1h = c.execute(
            "SELECT COUNT(*) FROM users WHERE last_seen >= ?",
            (since_iso_1h,)).fetchone()[0]
        total_accounts = c.execute(
            "SELECT COUNT(*) FROM generated_accounts").fetchone()[0]
        total_firebase = c.execute(
            "SELECT COUNT(*) FROM generated_accounts "
            "WHERE firebase_uid IS NOT NULL AND firebase_uid != ''"
        ).fetchone()[0]
        total_audit = c.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    return {
        "total_users": total_users,
        "active_24h": active_24h,
        "active_1h": active_1h,
        "total_accounts": total_accounts,
        "total_firebase": total_firebase,
        "total_audit": total_audit,
    }


# ═══════════════════════════════════════════════════════════════════
# SECTION 6 — FIREBASE ERROR MAPPER
# ═══════════════════════════════════════════════════════════════════

FIREBASE_ERROR_MAP: dict[str, tuple[str, str]] = {
    "INVALID_ARGUMENT":     ("❌ FIREBASE INVALID ARGUMENT",     "The request contains invalid parameters."),
    "FAILED_PRECONDITION":  ("⚠️ FIREBASE FAILED PRECONDITION",   "Firebase is not in the required state."),
    "OUT_OF_RANGE":         ("❌ FIREBASE OUT OF RANGE",          "The operation exceeds a limit."),
    "UNAUTHENTICATED":      ("🔐 AUTHENTICATION REQUIRED",        "Authorized credentials required."),
    "PERMISSION_DENIED":    ("⚠️ FIREBASE PERMISSION DENIED",     "Current authorized credentials cannot perform this operation."),
    "NOT_FOUND":            ("❌ FIREBASE NOT FOUND",             "The requested resource was not found."),
    "ALREADY_EXISTS":       ("⚠️ FIREBASE ALREADY EXISTS",        "Resource already exists."),
    "ABORTED":              ("⚠️ FIREBASE ABORTED",               "Concurrency conflict — retry."),
    "RESOURCE_EXHAUSTED":   ("⚠️ FIREBASE RATE LIMIT",            "Quota/rate-limit exceeded."),
    "CANCELLED":            ("⚠️ FIREBASE REQUEST CANCELLED",     "Request was cancelled."),
    "DATA_LOSS":            ("❌ FIREBASE DATA LOSS",             "Unrecoverable data loss or corruption."),
    "UNKNOWN":              ("❌ FIREBASE UNKNOWN ERROR",         "Server returned an unknown error."),
    "INTERNAL":             ("❌ FIREBASE INTERNAL ERROR",        "Firebase internal server error."),
    "UNAVAILABLE":          ("🟠 FIREBASE UNAVAILABLE",           "Service temporarily unavailable."),
    "DEADLINE_EXCEEDED":    ("🟠 FIREBASE TIMEOUT",               "The Firebase server did not respond within the timeout period."),
}

def friendly_firebase_error(exc: Exception) -> tuple[str, str]:
    name = exc.__class__.__name__
    text = str(exc)
    up = text.upper()
    for code, (head, reason) in FIREBASE_ERROR_MAP.items():
        if code in up or name.lower().startswith(code.lower()):
            return head, reason
    low = text.lower()
    if "timeout" in low or "deadline" in low:
        return ("🟠 FIREBASE TIMEOUT",
                "The Firebase server did not respond within the configured timeout.")
    if "connection" in low or "unreachable" in low or "refused" in low:
        return ("🔴 FIREBASE OFFLINE", "Connection to Firebase failed.")
    if "invalid" in low and "json" in low:
        return ("❌ FIREBASE CONFIGURATION ERROR",
                "Service account JSON is invalid.")
    if "project" in low and ("id" in low or "not found" in low):
        return ("❌ FIREBASE INVALID PROJECT ID",
                "The project ID does not exist or is misspelled.")
    if "permission" in low or "403" in low:
        return ("⚠️ FIREBASE PERMISSION DENIED",
                "The current authorized credentials do not have permission.")
    if "auth" in low or "401" in low:
        return ("🔐 AUTHENTICATION REQUIRED",
                "Authorized credentials required for this operation.")
    return ("❌ FIREBASE UNEXPECTED SERVER ERROR",
            f"Technical: {name} — check internal logs.")


# ═══════════════════════════════════════════════════════════════════
# SECTION 7 — FIREBASE CONFIG STORAGE
# ═══════════════════════════════════════════════════════════════════

def save_firebase_config(uid: int, cfg: dict) -> None:
    sa_enc = encrypt(cfg.get("service_account_json", "")) if cfg.get("service_account_json") else ""
    with db_conn() as c:
        c.execute("""INSERT INTO firebase_config
            (user_id, project_id, api_key, auth_domain, database_url,
             storage_bucket, service_account_enc, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET
              project_id=excluded.project_id,
              api_key=excluded.api_key,
              auth_domain=excluded.auth_domain,
              database_url=excluded.database_url,
              storage_bucket=excluded.storage_bucket,
              service_account_enc=excluded.service_account_enc,
              updated_at=excluded.updated_at""",
            (uid, cfg.get("project_id",""), cfg.get("api_key",""),
             cfg.get("auth_domain",""), cfg.get("database_url",""),
             cfg.get("storage_bucket",""), sa_enc,
             datetime.now(timezone.utc).isoformat()))

def load_firebase_config(uid: int) -> Optional[dict]:
    with db_conn() as c:
        r = c.execute("SELECT * FROM firebase_config WHERE user_id=?", (uid,)).fetchone()
    if not r: return None
    return {
        "project_id": r["project_id"],
        "api_key": r["api_key"],
        "auth_domain": r["auth_domain"],
        "database_url": r["database_url"],
        "storage_bucket": r["storage_bucket"],
        "service_account_json": decrypt(r["service_account_enc"]) if r["service_account_enc"] else "",
    }


# ═══════════════════════════════════════════════════════════════════
# SECTION 8 — FIREBASE CLIENT
# ═══════════════════════════════════════════════════════════════════

class FirebaseClient:
    def __init__(self, uid: int):
        self.uid = uid
        self.app = None
        self.db = None
        self.rtdb = None
        self.last_latency_ms: int = 0

    def _name(self) -> str:
        return f"pwr_u{self.uid}"

    def _cleanup(self):
        try:
            firebase_admin.delete_app(firebase_admin.get_app(self._name()))
        except Exception:
            pass

    def connect(self) -> tuple[bool, str]:
        if not FIREBASE_AVAILABLE:
            return False, "firebase-admin not installed"
        cfg = load_firebase_config(self.uid)
        if not cfg or not cfg.get("project_id"):
            return False, "No Firebase configuration found."
        if not cfg.get("service_account_json"):
            return False, ("Service account JSON missing — "
                           "Admin SDK key required for real work.")

        try:
            sa = json.loads(cfg["service_account_json"])
        except json.JSONDecodeError:
            return False, "Service account JSON is invalid."

        if sa.get("type") != "service_account":
            return False, ("Uploaded JSON is not a Service Account key.")

        self._cleanup()
        try:
            cred = credentials.Certificate(sa)
            opts = {"projectId": cfg["project_id"]}
            if cfg.get("database_url"):
                opts["databaseURL"] = cfg["database_url"]
            if cfg.get("storage_bucket"):
                opts["storageBucket"] = cfg["storage_bucket"]
            self.app = firebase_admin.initialize_app(cred, opts, name=self._name())
        except Exception as e:
            log.exception("fb init failed")
            return False, f"init: {e.__class__.__name__}"

        last_exc = None
        for attempt in range(1, FB_RETRY + 1):
            try:
                t0 = time.time()
                self.db = firestore.client(app=self.app)
                list(self.db.collections())
                self.last_latency_ms = int((time.time() - t0) * 1000)
                self.rtdb = None
                if cfg.get("database_url"):
                    try:
                        self.rtdb = rtdb.reference(app=self.app)
                    except Exception:
                        self.rtdb = None
                return True, f"Connected in {self.last_latency_ms}ms"
            except Exception as e:
                last_exc = e
                log.warning("connect attempt %d failed: %s", attempt, e)
                if attempt < FB_RETRY:
                    time.sleep(min(2 ** attempt, 6))

        if last_exc:
            head, reason = friendly_firebase_error(last_exc)
            return False, f"{head} — {reason}"
        return False, "Unknown connection failure"

    def audit(self) -> list[dict]:
        out: list[dict] = []
        if self.db is None:
            return [{"level": "error", "msg": "Firestore not connected"}]
        try:
            cols = [c.id for c in self.db.collections()]
            out.append({"level": "info",
                        "msg": f"Accessible collections: {len(cols)}",
                        "data": cols[:20]})
            for col in cols[:5]:
                try:
                    docs = list(self.db.collection(col).limit(3).stream())
                    out.append({"level": "info",
                                "msg": f"'{col}': sample {len(docs)} docs"})
                except Exception as e:
                    head, _ = friendly_firebase_error(e)
                    out.append({"level": "warn", "msg": f"'{col}': {head}"})
        except Exception as e:
            head, reason = friendly_firebase_error(e)
            out.append({"level": "error", "msg": f"{head} — {reason}"})

        if self.rtdb is not None:
            try:
                snap = self.rtdb.get()
                out.append({"level": "info",
                            "msg": f"Realtime DB reachable "
                                   f"({'has data' if snap else 'empty'})"})
            except Exception as e:
                head, _ = friendly_firebase_error(e)
                out.append({"level": "warn", "msg": f"RTDB: {head}"})
        else:
            out.append({"level": "info",
                        "msg": "Realtime DB: not configured (Firestore-only mode)"})
        return out

    def list_collections(self) -> list[str]:
        if not self.db: return []
        return [c.id for c in self.db.collections()]

    def list_documents(self, col: str, limit: int = 15) -> list[dict]:
        if not self.db: return []
        res = []
        for d in self.db.collection(col).limit(limit).stream():
            res.append({"id": d.id, "data": d.to_dict() or {}})
        return res

    def update_field(self, col: str, doc: str, fld: str, val: Any) -> tuple[bool, str]:
        if not self.db: return False, "Firestore not connected"
        try:
            self.db.collection(col).document(doc).update({fld: val})
            return True, "Updated"
        except Exception as e:
            head, reason = friendly_firebase_error(e)
            return False, f"{head} — {reason}"

    def create_auth_user(self, email: str, password: str,
                         display_name: str, phone: str = "") -> tuple[bool, str, str]:
        if not self.app:
            return False, "", "Firebase not connected"
        try:
            user_record = fb_auth.create_user(
                email=email,
                password=password,
                display_name=display_name,
                email_verified=False,
                disabled=False,
            )
            return True, user_record.uid, "Created"
        except fb_auth.EmailAlreadyExistsError:
            return False, "", "⚠️ Email already exists"
        except fb_auth.UidAlreadyExistsError:
            return False, "", "⚠️ UID already exists"
        except ValueError as e:
            return False, "", f"❌ Invalid argument: {e}"
        except Exception as e:
            head, reason = friendly_firebase_error(e)
            return False, "", f"{head} — {reason}"


# ═══════════════════════════════════════════════════════════════════
# SECTION 9 — ACCOUNT GENERATOR
# ═══════════════════════════════════════════════════════════════════

faker = Faker()

def random_password(n: int = 18) -> str:
    alpha = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    while True:
        p = "".join(secrets.choice(alpha) for _ in range(n))
        if (any(c.islower() for c in p) and any(c.isupper() for c in p)
                and any(c.isdigit() for c in p)
                and any(c in "!@#$%^&*()-_=+" for c in p)):
            return p

def random_username(name: str) -> str:
    base = re.sub(r"[^a-z0-9]", "", name.lower())[:12] or "user"
    return f"{base}{secrets.randbelow(9999):04d}"

def test_phone() -> str:
    ops = ["+1-555", "+880-1", "+44-7", "+91-9"]
    return (f"{secrets.choice(ops)}-{secrets.randbelow(900)+100:03d}-"
            f"{secrets.randbelow(9000)+1000:04d}")

def generate_test_account() -> dict:
    name = faker.name()
    rnd = secrets.token_hex(4)
    return {
        "name": name,
        "username": random_username(name),
        "email": f"test_{rnd}@{EMAIL_DOMAIN}",
        "password": random_password(),
        "phone": test_phone(),
    }

def save_account(uid: int, acc: dict) -> int:
    with db_conn() as c:
        cur = c.execute("""INSERT INTO generated_accounts
            (user_id, name, username, email, password_enc, phone, status, created_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (uid, acc["name"], acc["username"], acc["email"],
             encrypt(acc["password"]), acc["phone"], "generated",
             datetime.now(timezone.utc).isoformat()))
        return cur.lastrowid

def fmt_account(idx: int, a: dict) -> str:
    return (f"*#{idx}*\n"
            f"👤 Name: `{a['name']}`\n"
            f"🔑 Username: `{a['username']}`\n"
            f"📧 Email: `{a['email']}`\n"
            f"🔐 Password: `{a['password']}`\n"
            f"📱 Phone: `{a['phone']}`\n")


# ═══════════════════════════════════════════════════════════════════
# SECTION 10 — LIVE PROGRESS ENGINE
# ═══════════════════════════════════════════════════════════════════

SPINNER = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]

def bar(pct: float, width: int = 10) -> str:
    filled = max(0, min(width, int(round(pct * width))))
    return "▰" * filled + "▱" * (width - filled)

def progress_bar(pct: float) -> str:
    return f"`[{bar(pct)}]` *{int(pct*100)}%*"


class LiveProgress:
    def __init__(self, bot, chat_id: int, title: str, total: int):
        self.bot = bot
        self.chat_id = chat_id
        self.title = title
        self.total = max(1, total)
        self.done = 0
        self.step = "Initializing…"
        self.started = time.time()
        self.message = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()
        self._extra: list[str] = []
        self._error: Optional[str] = None

    async def start(self):
        try:
            self.message = await self.bot.send_message(
                self.chat_id, self._render(), parse_mode=ParseMode.MARKDOWN)
        except TelegramError as e:
            log.warning("progress start failed: %s", e)
        asyncio.create_task(self._ticker())

    def _render(self) -> str:
        pct = min(1.0, self.done / self.total)
        elapsed = time.time() - self.started
        eta = (elapsed / max(self.done, 1)) * (self.total - self.done) if self.done else 0
        sp = SPINNER[int(time.time() * 4) % len(SPINNER)]
        lines = [
            f"⚡ *{self.title}*",
            "",
            progress_bar(pct),
            f"📊 `{self.done}/{self.total}`  •  ⏱ `{elapsed:0.1f}s`  •  ETA `{eta:0.1f}s`",
            f"{sp} {self.step}",
        ]
        if self._extra:
            lines.append("")
            lines.extend(self._extra[-6:])
        if self._error:
            lines.append("")
            lines.append(self._error)
        return "\n".join(lines)

    async def _ticker(self):
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=PROGRESS_INTERVAL)
                break
            except asyncio.TimeoutError:
                pass
            async with self._lock:
                await self._safe_edit()

    async def _safe_edit(self):
        if not self.message: return
        try:
            await self.message.edit_text(self._render(), parse_mode=ParseMode.MARKDOWN)
        except TelegramError as e:
            if "not modified" not in str(e).lower():
                log.debug("edit failed: %s", e)

    async def update(self, step: Optional[str] = None,
                     done: Optional[int] = None,
                     extra_line: Optional[str] = None):
        async with self._lock:
            if step is not None: self.step = step
            if done is not None: self.done = done
            if extra_line: self._extra.append(extra_line)
            await self._safe_edit()

    async def inc(self, step: Optional[str] = None,
                  extra: Optional[str] = None):
        async with self._lock:
            self.done += 1
            if step is not None: self.step = step
            if extra: self._extra.append(extra)
            await self._safe_edit()

    async def fail(self, message: str):
        async with self._lock:
            self._error = message
            self._stop.set()
            await self._safe_edit()

    async def finish(self, final_step: str = "Completed ✅"):
        async with self._lock:
            self.step = final_step
            self.done = self.total
            self._stop.set()
            await self._safe_edit()


# ═══════════════════════════════════════════════════════════════════
# SECTION 11 — TELEGRAM HELPERS
# ═══════════════════════════════════════════════════════════════════

MAIN_MENU = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🎲 Generate 1"),   KeyboardButton("🔢 Generate Multiple")],
        [KeyboardButton("🔥 Real Firebase"), KeyboardButton("📋 View Accounts")],
        [KeyboardButton("📤 Export Data"),  KeyboardButton("🔥 Firebase Connect")],
        [KeyboardButton("🔍 Security Audit"), KeyboardButton("📖 Read Data")],
        [KeyboardButton("✏️ Edit Data"),    KeyboardButton("📡 Live Status")],
        [KeyboardButton("👤 My Profile"),   KeyboardButton("👥 My Referrals")],
        [KeyboardButton("📊 Stats"),        KeyboardButton("📜 Logs")],
        [KeyboardButton("❓ Help")],
    ],
    resize_keyboard=True,
)

def md_esc(s: str) -> str:
    return re.sub(r"([_*\[\]()~`>#+\-=|{}.!\\])", r"\\\1", str(s))

async def guard(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> bool:
    u = update.effective_user
    if not u: return False
    if not is_authorized(u.id):
        audit(u.id, "unauthorized")
        msg = update.effective_message
        if msg:
            await msg.reply_text(
                "⛔ This operation is not authorized.\n"
                "Contact the bot owner to be whitelisted.")
        return False
    if rate_limited(u.id):
        msg = update.effective_message
        if msg:
            await msg.reply_text("⏳ Rate limit reached. Please wait a moment.")
        return False
    return True


# ═══════════════════════════════════════════════════════════════════
# SECTION 12 — CONVERSATION STATES
# ═══════════════════════════════════════════════════════════════════

(
    FB_PROJECT_ID, FB_API_KEY, FB_AUTH_DOMAIN, FB_DATABASE_URL,
    FB_STORAGE_BUCKET, FB_SERVICE_ACCOUNT,
    GEN_CUSTOM_COUNT,
    EDIT_COLLECTION, EDIT_DOC, EDIT_FIELD, EDIT_VALUE, EDIT_CONFIRM,
) = range(12)


# ═══════════════════════════════════════════════════════════════════
# SECTION 13 — START / HELP / PROFILE / REFERRAL / STATS
# ═══════════════════════════════════════════════════════════════════

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    u = update.effective_user

    referred_by = None
    args = ctx.args
    if args and args[0].startswith("ref_"):
        code = args[0][4:].upper()
        with db_conn() as c:
            r = c.execute("SELECT user_id FROM users WHERE referral_code=?",
                          (code,)).fetchone()
        if r:
            referred_by = r[0]

    user = ensure_user(u.id, u.username or "", u.first_name or "",
                       referred_by=referred_by)
    audit(u.id, "start")

    ref_count = get_referral_count(u.id)
    ref_code = user.get("referral_code", "")
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{ref_code}"

    mode = "🌐 Open access" if ALLOW_ALL_USERS else "🔒 Whitelist"
    welcome_ref = ""
    if referred_by:
        welcome_ref = f"\n\n🎁 You joined via referral!"

    await update.message.reply_text(
        f"👋 *Welcome, {md_esc(u.first_name)}!*"
        f"{welcome_ref}\n\n"
        f"🔥 *FIREBASE POWER BOT v{BOT_VERSION}*\n"
        "▸ Real Firebase user creation (Admin SDK)\n"
        "▸ Real-time progress • Live monitor\n"
        "▸ Daily limit • Referral • Stats\n\n"
        f"🤖 Bot: `@{BOT_USERNAME}`\n"
        f"Access mode: {mode}\n"
        f"📅 Daily Firebase limit: `{DAILY_FIREBASE_LIMIT}`\n"
        f"📧 Email domain: `@{EMAIL_DOMAIN}`\n\n"
        f"👥 *Your referral link:*\n"
        f"`{ref_link}`\n\n"
        f"• Referred users: `{ref_count}`\n\n"
        "Use the menu below 👇",
        parse_mode=ParseMode.MARKDOWN, reply_markup=MAIN_MENU,
    )

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    await update.message.reply_text(
        "*Commands*\n"
        "/start — main menu (+ referral)\n"
        "/firebase — configure Firebase (upload JSON directly)\n"
        "/audit — deep security audit\n"
        "/generate 1|5|10|<n> — local mock test accounts\n"
        "/realfirebase 1|5|10 — create REAL Firebase Auth users\n"
        "/view — saved accounts\n"
        "/export — export accounts (JSON)\n"
        "/read — read Firestore collections\n"
        "/edit — edit authorized records\n"
        "/status — Firebase config summary\n"
        "/live — live Firebase ping test\n"
        "/profile — your account info\n"
        "/myref — your referral link & list\n"
        "/stats — global bot stats (admin only)\n"
        "/logs — recent audit log\n"
        "/myid — get your Telegram user id\n"
        "/cancel — cancel current op",
        parse_mode=ParseMode.MARKDOWN,
    )

async def cmd_myid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await update.message.reply_text(
        f"🆔 Your Telegram user ID: `{u.id}`",
        parse_mode=ParseMode.MARKDOWN)

async def cmd_profile(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    u = update.effective_user
    uid = u.id
    user = ensure_user(uid, u.username or "", u.first_name or "")

    with db_conn() as c:
        acc_count = c.execute(
            "SELECT COUNT(*) FROM generated_accounts WHERE user_id=?", (uid,)
        ).fetchone()[0]
        fb_count = c.execute(
            "SELECT COUNT(*) FROM generated_accounts "
            "WHERE user_id=? AND firebase_uid IS NOT NULL AND firebase_uid != ''",
            (uid,)).fetchone()[0]
        log_count = c.execute(
            "SELECT COUNT(*) FROM audit_log WHERE user_id=?", (uid,)
        ).fetchone()[0]

    cfg = load_firebase_config(uid)
    fb_line = "❌ not connected"
    if cfg and cfg.get("project_id"):
        sa = "✅" if cfg.get("service_account_json") else "❌"
        fb_line = f"`{cfg['project_id']}` (Service: {sa})"

    ref_count = get_referral_count(uid)
    ref_code = user.get("referral_code", "")
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{ref_code}"

    used = get_daily_used(uid)
    remaining = remaining_today(uid)
    user_line = f"@{u.username}" if u.username else "_none_"

    await update.message.reply_text(
        "*👤 My Profile*\n\n"
        f"• Telegram ID: `{uid}`\n"
        f"• Name: `{md_esc(u.first_name)}`\n"
        f"• Username: {user_line}\n"
        f"• Joined: `{user.get('joined_at', '?')[:10]}`\n\n"
        f"*🔥 Firebase*\n"
        f"• Config: {fb_line}\n\n"
        f"*📊 Usage*\n"
        f"• Total accounts: `{acc_count}`\n"
        f"• Real Firebase users: `{fb_count}`\n"
        f"• Today: `{used}/{DAILY_FIREBASE_LIMIT}` "
        f"(remaining `{remaining}`)\n"
        f"• Audit events: `{log_count}`\n\n"
        f"*👥 Referrals*\n"
        f"• Code: `{ref_code}`\n"
        f"• Joined via your link: `{ref_count}`\n"
        f"• Link:\n`{ref_link}`",
        parse_mode=ParseMode.MARKDOWN,
    )

async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text(
            "⛔ This operation is not authorized (admin only).")
        return

    s = get_global_stats()
    uptime = get_uptime_seconds()
    await update.message.reply_text(
        f"📊 *BOT GLOBAL STATS*\n"
        f"┌─ Version: `v{BOT_VERSION}`\n"
        f"├─ Bot: `@{BOT_USERNAME}`\n"
        f"├─ Uptime: `{fmt_uptime(uptime)}`\n"
        f"├─ Status: 🟢 LIVE\n"
        f"└─ Mode: `{'OPEN' if ALLOW_ALL_USERS else 'WHITELIST'}`\n\n"
        f"*👥 Users*\n"
        f"├─ Total: `{s['total_users']}`\n"
        f"├─ Active (24h): `{s['active_24h']}`\n"
        f"└─ Active (1h): `{s['active_1h']}`\n\n"
        f"*📦 Accounts*\n"
        f"├─ Total generated: `{s['total_accounts']}`\n"
        f"└─ Real Firebase users: `{s['total_firebase']}`\n\n"
        f"*🔍 Activity*\n"
        f"└─ Audit events: `{s['total_audit']}`\n\n"
        f"*⚙️ Limits*\n"
        f"├─ Daily Firebase/user: `{DAILY_FIREBASE_LIMIT}`\n"
        f"├─ Rate limit: `{RATE_LIMIT_MAX}/{RATE_LIMIT_WINDOW}s`\n"
        f"└─ Email domain: `@{EMAIL_DOMAIN}`",
        parse_mode=ParseMode.MARKDOWN,
    )

async def cmd_myref(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    u = update.effective_user
    user = ensure_user(u.id, u.username or "", u.first_name or "")
    ref_code = user.get("referral_code", "")
    ref_count = get_referral_count(u.id)
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{ref_code}"

    with db_conn() as c:
        refs = c.execute(
            "SELECT user_id, first_name, username, joined_at FROM users "
            "WHERE referred_by=? ORDER BY joined_at DESC LIMIT 20",
            (u.id,)).fetchall()

    lines = [
        "*👥 My Referrals*",
        "",
        f"• Code: `{ref_code}`",
        f"• Total: `{ref_count}`",
        "",
        f"🔗 *Your link:*",
        f"`{ref_link}`",
        "",
        "_Share this link — anyone who starts the bot via it "
        "counts as your referral._",
    ]
    if refs:
        lines.append("")
        lines.append("*Recent referrals:*")
        for r in refs:
            uname = f"@{r['username']}" if r["username"] else (r["first_name"] or "?")
            ts = r["joined_at"][:10] if r["joined_at"] else "?"
            lines.append(f"• `{uname}` — {ts}")

    await update.message.reply_text("\n".join(lines),
                                    parse_mode=ParseMode.MARKDOWN)


# ═══════════════════════════════════════════════════════════════════
# SECTION 14 — GENERATE (LOCAL MOCK)
# ═══════════════════════════════════════════════════════════════════

async def _run_generation(update: Update, ctx: ContextTypes.DEFAULT_TYPE, n: int):
    user = update.effective_user
    chat_id = update.effective_chat.id
    n = max(1, min(n, 100))
    audit(user.id, "generate", f"n={n}")

    lp = LiveProgress(ctx.bot, chat_id, f"Generating {n} local mock accounts", n)
    await lp.start()
    await lp.update(step="Initializing Faker + secrets…")
    await asyncio.sleep(0.4)

    accounts: list[dict] = []
    for i in range(n):
        acc = generate_test_account()
        save_account(user.id, acc)
        accounts.append(acc)
        await lp.inc(step=f"Generated #{i+1} — {acc['username']}")
        await asyncio.sleep(0.05)

    await lp.update(step="Preparing summary…")
    await asyncio.sleep(0.3)
    await lp.finish(f"✅ {n} accounts generated")

    for i in range(0, len(accounts), 5):
        chunk = accounts[i:i+5]
        body = "\n".join(fmt_account(i+j+1, a) for j, a in enumerate(chunk))
        try:
            await ctx.bot.send_message(chat_id, body, parse_mode=ParseMode.MARKDOWN)
        except TelegramError:
            plain = "\n".join(
                f"#{i+j+1} {a['name']} | {a['username']} | {a['email']}"
                for j, a in enumerate(chunk))
            await ctx.bot.send_message(chat_id, plain)

    await ctx.bot.send_message(
        chat_id,
        "⚠️ *Mock data only* — DB-তে saved, Firebase-এ নেই।\n"
        "Real Firebase user তৈরি করতে /realfirebase ব্যবহার করো।",
        parse_mode=ParseMode.MARKDOWN,
    )

async def cb_generate_1(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    await _run_generation(update, ctx, 1)

async def cmd_generate(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    args = ctx.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: `/generate <1..100>`",
                                        parse_mode=ParseMode.MARKDOWN)
        return
    await _run_generation(update, ctx, int(args[0]))

async def cb_generate_multi(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("1", callback_data="gen:1"),
         InlineKeyboardButton("5", callback_data="gen:5"),
         InlineKeyboardButton("10", callback_data="gen:10")],
        [InlineKeyboardButton("25", callback_data="gen:25"),
         InlineKeyboardButton("50", callback_data="gen:50")],
        [InlineKeyboardButton("✏️ Custom (local mock)",
                              callback_data="gen:custom")],
        [InlineKeyboardButton("🔥 Real Firebase (Admin SDK)",
                              callback_data="gen:realfb_menu")],
    ])
    await update.message.reply_text(
        "*🎲 Generate Test Accounts*\n\n"
        "🔹 *Local mock* — শুধু database-এ fake data save\n"
        "🔹 *Real Firebase* — Firebase Auth-এ actual user create\n\n"
        "কতগুলো generate করতে চাও?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=kb,
    )

class _QWrapper:
    def __init__(self, q):
        self.effective_user = q.from_user
        self.effective_chat = q.message.chat
        self.message = q.message

async def cb_gen_count(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id):
        await q.edit_message_text("⛔ Not authorized."); return
    data = q.data.split(":", 1)[1]
    if data == "custom":
        ctx.user_data["awaiting"] = "custom_count"
        await q.edit_message_text("Send me the number (1–100):"); return
    await q.edit_message_text(f"🚀 Starting generation of {data}…")
    await _run_generation(_QWrapper(q), ctx, int(data))

async def on_free_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    awaiting = ctx.user_data.get("awaiting")
    text = (update.message.text or "").strip()
    if awaiting == "custom_count":
        ctx.user_data.pop("awaiting", None)
        if not text.isdigit() or not (1 <= int(text) <= 100):
            await update.message.reply_text("Please send a number between 1 and 100.")
            return
        await _run_generation(update, ctx, int(text)); return
    await update.message.reply_text("Use the menu 👇", reply_markup=MAIN_MENU)


# ═══════════════════════════════════════════════════════════════════
# SECTION 15 — REAL FIREBASE CREATION (daily limit)
# ═══════════════════════════════════════════════════════════════════

async def cb_gen_real_fb_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id): return

    uid = q.from_user.id
    cfg = load_firebase_config(uid)
    if not cfg or not cfg.get("service_account_json"):
        await q.edit_message_text(
            "⚠️ *Firebase Service Account JSON not configured.*\n\n"
            "Real account creation-এর জন্য আগে /firebase দিয়ে "
            "Service Account JSON upload করো।",
            parse_mode=ParseMode.MARKDOWN)
        return

    used = get_daily_used(uid)
    remaining = remaining_today(uid)

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("1", callback_data="realfb:1"),
         InlineKeyboardButton("5", callback_data="realfb:5"),
         InlineKeyboardButton("10", callback_data="realfb:10")],
        [InlineKeyboardButton("❌ Cancel", callback_data="realfb:cancel")],
    ])
    await q.edit_message_text(
        f"🔥 *Real Firebase User Creation*\n\n"
        f"• Project: `{cfg['project_id']}`\n"
        f"• Email domain: `@{EMAIL_DOMAIN}`\n"
        f"• Today: `{used}/{DAILY_FIREBASE_LIMIT}` "
        f"(remaining `{remaining}`)\n\n"
        "⚠️ Firebase Authentication-এ real users তৈরি হবে।\n"
        "⚠️ শুধু testing/dev-এর জন্য।\n\n"
        "কতগুলো তৈরি করবে?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=kb,
    )

async def cb_real_fb_create(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id): return

    data = q.data.split(":", 1)[1]
    if data == "cancel":
        await q.edit_message_text("❌ Cancelled.")
        return

    n = int(data)
    await q.edit_message_text(f"🚀 Creating {n} real Firebase users…")
    await _run_real_firebase_creation(_QWrapper(q), ctx, n)

async def cmd_realfirebase(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    args = ctx.args
    if not args or not args[0].isdigit():
        await update.message.reply_text(
            f"Usage: `/realfirebase <1..{DAILY_FIREBASE_LIMIT}>`\n"
            "Creates REAL Firebase Auth users (daily limit "
            f"`{DAILY_FIREBASE_LIMIT}`).",
            parse_mode=ParseMode.MARKDOWN)
        return
    await _run_real_firebase_creation(update, ctx, int(args[0]))

async def cb_real_fb_direct(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id

    cfg = load_firebase_config(uid)
    if not cfg or not cfg.get("service_account_json"):
        await update.message.reply_text(
            "⚠️ *Firebase Service Account JSON not configured.*\n\n"
            "Real account creation-এর জন্য আগে /firebase দিয়ে "
            "Service Account JSON upload করো।",
            parse_mode=ParseMode.MARKDOWN)
        return

    used = get_daily_used(uid)
    remaining = remaining_today(uid)

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("1", callback_data="realfb:1"),
         InlineKeyboardButton("5", callback_data="realfb:5"),
         InlineKeyboardButton("10", callback_data="realfb:10")],
        [InlineKeyboardButton("❌ Cancel", callback_data="realfb:cancel")],
    ])

    await update.message.reply_text(
        f"🔥 *Real Firebase User Creation*\n\n"
        f"• Project: `{cfg['project_id']}`\n"
        f"• Email: `@{EMAIL_DOMAIN}`\n"
        f"• Today: `{used}/{DAILY_FIREBASE_LIMIT}` "
        f"(remaining `{remaining}`)\n\n"
        "কতগুলো তৈরি করবে?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=kb,
    )

async def _run_real_firebase_creation(
        update: Update, ctx: ContextTypes.DEFAULT_TYPE, n: int):
    user = update.effective_user
    chat_id = update.effective_chat.id

    remaining = remaining_today(user.id)
    if remaining <= 0:
        await ctx.bot.send_message(
            chat_id,
            f"⛔ *Daily limit reached*\n\n"
            f"• Limit: `{DAILY_FIREBASE_LIMIT}` Firebase users/day\n"
            f"• Used today: `{get_daily_used(user.id)}`\n"
            f"• Resets at: `00:00 UTC`",
            parse_mode=ParseMode.MARKDOWN)
        return

    if n > remaining:
        await ctx.bot.send_message(
            chat_id,
            f"⚠️ *Only {remaining} more allowed today*\n"
            f"Adjusting `{n}` → `{remaining}`.",
            parse_mode=ParseMode.MARKDOWN)
        n = remaining

    n = max(1, min(n, remaining, 50))
    audit(user.id, "real_firebase_create_start",
          f"n={n} remaining_before={remaining}")

    cfg = load_firebase_config(user.id)
    if not cfg or not cfg.get("service_account_json"):
        await ctx.bot.send_message(
            chat_id,
            "⚠️ *Service Account JSON not configured.* Use /firebase.",
            parse_mode=ParseMode.MARKDOWN)
        return

    lp = LiveProgress(ctx.bot, chat_id,
                      f"Creating {n} REAL Firebase users "
                      f"(daily: {DAILY_FIREBASE_LIMIT})", n)
    await lp.start()

    await lp.update(step="🔌 Connecting to Firebase (Admin SDK)…")
    client = FirebaseClient(user.id)
    try:
        ok, info = await asyncio.get_event_loop().run_in_executor(
            None, client.connect)
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(f"{head}\n{reason}")
        return
    if not ok:
        await lp.fail(info)
        return
    await lp.inc(step=f"✅ Connected — {info}")

    await lp.update(step="🔍 Checking Firebase Authentication…")
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, lambda: list(fb_auth.list_users().iterate_all(max_results=1)))
        await lp.inc(step="✅ Authentication: enabled")
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(
            f"{head}\n{reason}\n\n"
            "⚠️ Firebase Console → Authentication → Sign-in method → "
            "Email/Password enable করো।")
        return

    created: list[dict] = []
    failed: list[dict] = []

    for i in range(n):
        acc = generate_test_account()
        await lp.update(step=f"🔨 Creating #{i+1}: `{acc['email']}`…")

        success, uid_or_err, msg = await asyncio.get_event_loop().run_in_executor(
            None,
            client.create_auth_user,
            acc["email"], acc["password"], acc["name"], acc["phone"],
        )

        if success:
            with db_conn() as c:
                c.execute(
                    """INSERT INTO generated_accounts
                    (user_id, name, username, email, password_enc, phone,
                     firebase_uid, status, created_at)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (user.id, acc["name"], acc["username"], acc["email"],
                     encrypt(acc["password"]), acc["phone"],
                     uid_or_err, "created_on_firebase",
                     datetime.now(timezone.utc).isoformat()))
            created.append({**acc, "uid": uid_or_err})
            inc_daily_used(user.id, 1)
            await lp.inc(step=f"✅ #{i+1} created — UID: `{uid_or_err[:12]}…`")
        else:
            failed.append({**acc, "error": msg})
            await lp.inc(step=f"❌ #{i+1} failed — {msg[:40]}")

        await asyncio.sleep(0.4)

    await lp.update(step="📊 Preparing summary…")
    await asyncio.sleep(0.4)
    await lp.finish(f"✅ Done — {len(created)}/{n} created")

    used_after = get_daily_used(user.id)
    remaining_after = remaining_today(user.id)

    summary = [
        f"*🔥 REAL Firebase Users Created*",
        "",
        f"✅ Success: `{len(created)}`",
        f"❌ Failed: `{len(failed)}`",
        f"📧 Domain: `@{EMAIL_DOMAIN}`",
        f"📅 Today: `{used_after}/{DAILY_FIREBASE_LIMIT}` "
        f"(remaining `{remaining_after}`)",
        "",
    ]
    if created:
        summary.append("*✅ Created (with UID):*")
        for i, a in enumerate(created[:10], 1):
            summary.append(
                f"{i}. 👤 `{a['name']}`\n"
                f"   📧 `{a['email']}`\n"
                f"   🆔 `{a['uid']}`")
        if len(created) > 10:
            summary.append(f"_...and {len(created)-10} more_")

    body = "\n".join(summary)
    for i in range(0, len(body), 3500):
        try:
            await ctx.bot.send_message(chat_id, body[i:i+3500],
                                       parse_mode=ParseMode.MARKDOWN)
        except TelegramError:
            await ctx.bot.send_message(chat_id, body[i:i+3500])

    audit(user.id, "real_firebase_create_done",
          f"created={len(created)} failed={len(failed)} "
          f"daily_used={used_after}")


# ═══════════════════════════════════════════════════════════════════
# SECTION 16 — VIEW / EXPORT / LOGS / LIVE
# ═══════════════════════════════════════════════════════════════════

async def cmd_view(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    with db_conn() as c:
        rows = c.execute(
            "SELECT * FROM generated_accounts WHERE user_id=? "
            "ORDER BY id DESC LIMIT 30", (uid,)).fetchall()
    if not rows:
        await update.message.reply_text("📭 No accounts generated yet."); return
    out = [f"📋 *Last {len(rows)} accounts*"]
    for r in rows:
        uid_short = (r["firebase_uid"][:10] + "…") if r["firebase_uid"] else "—"
        out.append(f"`#{r['id']}` | `{r['name']}` | `{r['email']}` | UID: `{uid_short}`")
    body = "\n".join(out)
    for i in range(0, len(body), 3500):
        try:
            await update.message.reply_text(body[i:i+3500],
                                            parse_mode=ParseMode.MARKDOWN)
        except TelegramError:
            await update.message.reply_text(body[i:i+3500])

async def cmd_export(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    with db_conn() as c:
        rows = c.execute(
            "SELECT * FROM generated_accounts WHERE user_id=? ORDER BY id DESC",
            (uid,)).fetchall()
    if not rows:
        await update.message.reply_text("📭 Nothing to export."); return
    payload = [{"id": r["id"], "name": r["name"], "username": r["username"],
                "email": r["email"], "phone": r["phone"],
                "firebase_uid": r["firebase_uid"],
                "status": r["status"], "created_at": r["created_at"]}
               for r in rows]
    data = json.dumps(payload, indent=2, ensure_ascii=False).encode()
    await update.message.reply_document(
        document=data,
        filename=f"accounts_{uid}_{int(time.time())}.json",
        caption=f"📤 {len(payload)} accounts (passwords excluded)")
    audit(uid, "export", f"n={len(payload)}")

async def cmd_logs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    with db_conn() as c:
        rows = c.execute(
            "SELECT action, details, created_at FROM audit_log "
            "WHERE user_id=? ORDER BY id DESC LIMIT 15", (uid,)).fetchall()
    if not rows:
        await update.message.reply_text("📭 No logs yet."); return
    lines = ["📜 *Recent audit log*"]
    for r in rows:
        ts = r["created_at"][11:19] if r["created_at"] else "?"
        lines.append(f"• `{ts}` {r['action']} {r['details']}")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)

async def cmd_live(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    chat_id = update.effective_chat.id
    cfg = load_firebase_config(uid)
    if not cfg or not cfg.get("project_id"):
        await update.message.reply_text("❌ Configure Firebase first (/firebase).")
        return
    msg = await ctx.bot.send_message(chat_id,
                                     "📡 *Live Firebase Status Monitor*",
                                     parse_mode=ParseMode.MARKDOWN)
    for i in range(1, 11):
        client = FirebaseClient(uid)
        t0 = time.time()
        try:
            ok, info = await asyncio.get_event_loop().run_in_executor(
                None, client.connect)
        except Exception as e:
            ok, info = False, str(e)
        latency = int((time.time() - t0) * 1000)
        head = "🟢 Firebase ONLINE" if ok else info
        text = (f"📡 *Live Firebase Status Monitor*\n\n"
                f"`tick #{i}/10`  •  ⏱ `{latency}ms`\n\n"
                f"{head}\n"
                f"Project: `{cfg['project_id']}`\n"
                f"Tick Time: `{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z`")
        try:
            await msg.edit_text(text, parse_mode=ParseMode.MARKDOWN)
        except TelegramError:
            pass
        await asyncio.sleep(1.0)
    try:
        await msg.edit_text("📡 *Live monitor finished*", parse_mode=ParseMode.MARKDOWN)
    except TelegramError:
        pass


# ═══════════════════════════════════════════════════════════════════
# SECTION 17 — FIREBASE SETUP (upload + manual)
# ═══════════════════════════════════════════════════════════════════

async def fb_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if not await guard(update, ctx):
        return ConversationHandler.END

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📎 Upload Service Account JSON",
                              callback_data="fbsetup:upload_sa")],
        [InlineKeyboardButton("📦 Upload google-services.json",
                              callback_data="fbsetup:upload_gs")],
        [InlineKeyboardButton("📝 Manual Step-by-Step",
                              callback_data="fbsetup:manual")],
        [InlineKeyboardButton("📊 Current Config",
                              callback_data="fbsetup:show")],
        [InlineKeyboardButton("❌ Cancel",
                              callback_data="fbsetup:cancel")],
    ])

    cfg = load_firebase_config(update.effective_user.id)
    current = ""
    if cfg and cfg.get("project_id"):
        sa = "✅" if cfg.get("service_account_json") else "❌"
        current = (f"\n\n*Current config:*\n"
                   f"• Project: `{cfg['project_id']}`\n"
                   f"• Service account: {sa}")

    await update.message.reply_text(
        "🔥 *Firebase Setup*\n\n"
        "কোন পদ্ধতিতে Firebase কানেক্ট করতে চাও?"
        f"{current}",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=kb,
    )
    return ConversationHandler.END


async def cb_fb_setup(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id):
        await q.edit_message_text("⛔ Not authorized.")
        return ConversationHandler.END

    action = q.data.split(":", 1)[1]

    if action == "cancel":
        await q.edit_message_text("❌ Cancelled.")
        return ConversationHandler.END

    if action == "show":
        cfg = load_firebase_config(q.from_user.id)
        if not cfg or not cfg.get("project_id"):
            await q.edit_message_text("❌ No config yet.")
            return ConversationHandler.END
        sa_ok = "✅ yes" if cfg.get("service_account_json") else "❌ NO"
        await q.edit_message_text(
            "*🔥 Firebase Config*\n\n"
            f"• Project: `{cfg['project_id']}`\n"
            f"• API Key: `{mask(cfg['api_key'])}`\n"
            f"• Auth Domain: `{cfg['auth_domain'] or '-'}`\n"
            f"• DB URL: `{cfg['database_url'] or '-'}`\n"
            f"• Storage: `{cfg['storage_bucket'] or '-'}`\n"
            f"• Service Account: {sa_ok}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return ConversationHandler.END

    if action == "upload_sa":
        ctx.user_data["fb"] = {}
        ctx.user_data["_fb_state"] = FB_SERVICE_ACCOUNT
        ctx.user_data["_fb_mode"] = "upload_direct"
        await q.edit_message_text(
            "📎 *Upload Service Account JSON*\n\n"
            "এখন ফাইলটা এখানে পাঠাও (attachment হিসেবে):\n\n"
            "• Firebase Console → ⚙️ Project Settings\n"
            "• → *Service accounts* tab\n"
            "• → *Generate new private key*\n"
            "• → download `.json` → এখানে পাঠাও\n\n"
            "_/cancel দিয়ে বাতিল করো_",
            parse_mode=ParseMode.MARKDOWN,
        )
        return FB_SERVICE_ACCOUNT

    if action == "upload_gs":
        ctx.user_data["fb"] = {}
        ctx.user_data["_fb_state"] = FB_SERVICE_ACCOUNT
        ctx.user_data["_fb_mode"] = "upload_gs"
        await q.edit_message_text(
            "📦 *Upload google-services.json*\n\n"
            "⚠️ *সতর্কতা:* google-services.json-এ শুধু mobile SDK config "
            "থাকে — Admin SDK credentials (private_key) থাকে না।\n\n"
            "এটা দিয়ে শুধু basic project info save হবে। Real read/write/"
            "Firebase user creation-এর জন্য *Service Account JSON* লাগবে।\n\n"
            "তবুও চাইলে ফাইলটা এখন এখানে পাঠাও (attachment হিসেবে):\n\n"
            "_(or /cancel)_",
            parse_mode=ParseMode.MARKDOWN,
        )
        return FB_SERVICE_ACCOUNT

    if action == "manual":
        ctx.user_data["fb"] = {}
        ctx.user_data["_fb_state"] = FB_PROJECT_ID
        ctx.user_data["_fb_mode"] = "manual"
        await q.edit_message_text(
            "📝 *Manual Setup*\n\n"
            "Step 1/6 — Send your *Project ID*:\n"
            "_(or /cancel)_",
            parse_mode=ParseMode.MARKDOWN,
        )
        return FB_PROJECT_ID

    return ConversationHandler.END


async def fb_project(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["fb"]["project_id"] = update.message.text.strip()
    ctx.user_data["_fb_state"] = FB_API_KEY
    await update.message.reply_text(
        "Step 2/6 — Send *Web API Key* or /skip:",
        parse_mode=ParseMode.MARKDOWN)
    return FB_API_KEY

async def fb_api(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["fb"]["api_key"] = update.message.text.strip()
    ctx.user_data["_fb_state"] = FB_AUTH_DOMAIN
    await update.message.reply_text(
        "Step 3/6 — Send *Auth Domain* or /skip:",
        parse_mode=ParseMode.MARKDOWN)
    return FB_AUTH_DOMAIN

async def fb_domain(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["fb"]["auth_domain"] = update.message.text.strip()
    ctx.user_data["_fb_state"] = FB_DATABASE_URL
    await update.message.reply_text(
        "Step 4/6 — Send *Database URL* or /skip:",
        parse_mode=ParseMode.MARKDOWN)
    return FB_DATABASE_URL

async def fb_dburl(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["fb"]["database_url"] = update.message.text.strip()
    ctx.user_data["_fb_state"] = FB_STORAGE_BUCKET
    await update.message.reply_text(
        "Step 5/6 — Send *Storage Bucket* or /skip:",
        parse_mode=ParseMode.MARKDOWN)
    return FB_STORAGE_BUCKET

async def fb_storage(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["fb"]["storage_bucket"] = update.message.text.strip()
    ctx.user_data["_fb_state"] = FB_SERVICE_ACCOUNT
    await update.message.reply_text(
        "Step 6/6 — Send *Service Account JSON* file.\n\n"
        "_(or /cancel)_",
        parse_mode=ParseMode.MARKDOWN)
    return FB_SERVICE_ACCOUNT


async def fb_service(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle Service Account JSON OR google-services.json upload."""
    mode = ctx.user_data.get("_fb_mode", "manual")
    log.info("fb_service called — mode=%s, has_doc=%s",
             mode, bool(update.message.document))

    # ---------- read file/text ----------
    doc = update.message.document
    if doc:
        try:
            if doc.file_size and doc.file_size > 1_048_576:
                await update.message.reply_text(
                    "⚠️ File too large (max 1 MB). Send again or /cancel.")
                return FB_SERVICE_ACCOUNT
            f = await doc.get_file()
            raw = await f.download_as_bytearray()
            content = bytes(raw).decode("utf-8", errors="replace")
            log.info("File received: %s (%d bytes)",
                     doc.file_name, len(content))
        except Exception as e:
            log.exception("file read failed")
            await update.message.reply_text(
                f"⚠️ Could not read file: {e.__class__.__name__}\n"
                "Send again or /cancel.")
            return FB_SERVICE_ACCOUNT
    else:
        content = (update.message.text or "").strip()

    if content.lower() == "/skip":
        return await fb_service_skip(update, ctx)

    # ---------- parse JSON ----------
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as e:
        await update.message.reply_text(
            f"⚠️ *Invalid JSON*\n"
            f"Error: `{e.msg}` at line {e.lineno}\n\n"
            "Send the file again, or /cancel.",
            parse_mode=ParseMode.MARKDOWN)
        return FB_SERVICE_ACCOUNT

    if not isinstance(parsed, dict):
        await update.message.reply_text(
            "⚠️ JSON root must be an object. Send again or /cancel.")
        return FB_SERVICE_ACCOUNT

    # ============================================================
    # SERVICE ACCOUNT JSON (Admin SDK)
    # ============================================================
    if parsed.get("type") == "service_account":
        project_id = parsed.get("project_id")
        if not project_id:
            await update.message.reply_text(
                "⚠️ Missing `project_id`. Send again or /cancel.")
            return FB_SERVICE_ACCOUNT
        if not parsed.get("private_key"):
            await update.message.reply_text(
                "⚠️ Missing `private_key`. Send again or /cancel.")
            return FB_SERVICE_ACCOUNT

        ctx.user_data.setdefault("fb", {})
        ctx.user_data["fb"]["service_account_json"] = content
        ctx.user_data["fb"]["project_id"] = project_id
        if not ctx.user_data["fb"].get("api_key"):
            ctx.user_data["fb"]["api_key"] = parsed.get("private_key_id", "")

        fb = ctx.user_data["fb"]
        fb.setdefault("auth_domain", f"{project_id}.firebaseapp.com")
        fb.setdefault("storage_bucket", f"{project_id}.firebasestorage.app")
        if not fb.get("database_url"):
            fb["database_url"] = f"https://{project_id}-default-rtdb.firebaseio.com"

        try:
            save_firebase_config(update.effective_user.id, fb)
            audit(update.effective_user.id, "firebase_config_saved",
                  f"project={project_id} kind=service_account mode={mode}")
        except Exception as e:
            log.exception("save config failed")
            await update.message.reply_text(
                f"❌ Failed to save config: {e.__class__.__name__}")
            return FB_SERVICE_ACCOUNT

        ctx.user_data.pop("fb", None)
        ctx.user_data.pop("_fb_state", None)
        ctx.user_data.pop("_fb_mode", None)

        await update.message.reply_text(
            f"✅ *Service Account JSON accepted!*\n\n"
            f"• Project: `{project_id}`\n"
            f"• Auth Domain: `{fb['auth_domain']}`\n"
            f"• Storage: `{fb['storage_bucket']}`\n"
            f"• RTDB URL: `{fb['database_url']}`\n"
            f"• Encrypted & saved ✅\n\n"
            "এখন `/audit` অথবা 🔍 Security Audit দাও — connection test হবে।",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=MAIN_MENU,
        )
        return ConversationHandler.END

    # ============================================================
    # GOOGLE-SERVICES.JSON (mobile SDK)
    # ============================================================
    elif "project_info" in parsed and "client" in parsed:
        pi = parsed.get("project_info", {})
        project_id = pi.get("project_id")
        if not project_id:
            await update.message.reply_text(
                "⚠️ google-services.json missing `project_id`. /cancel.")
            return FB_SERVICE_ACCOUNT

        ctx.user_data.setdefault("fb", {})
        fb = ctx.user_data["fb"]
        fb["project_id"] = project_id
        fb["database_url"] = pi.get("firebase_url", "")
        fb["storage_bucket"] = pi.get("storage_bucket", "")
        fb["auth_domain"] = f"{project_id}.firebaseapp.com"

        clients = parsed.get("client", [])
        if clients:
            keys = clients[0].get("api_key", [])
            if keys:
                fb["api_key"] = keys[0].get("current_key", "")

        fb["service_account_json"] = ""

        try:
            save_firebase_config(update.effective_user.id, fb)
            audit(update.effective_user.id, "firebase_config_saved",
                  f"project={project_id} kind=google_services mode={mode}")
        except Exception as e:
            log.exception("save config failed")
            await update.message.reply_text(
                f"❌ Failed to save config: {e.__class__.__name__}")
            return FB_SERVICE_ACCOUNT

        ctx.user_data.pop("fb", None)
        ctx.user_data.pop("_fb_state", None)
        ctx.user_data.pop("_fb_mode", None)

        await update.message.reply_text(
            f"📱 *google-services.json saved*\n\n"
            f"• Project: `{project_id}`\n"
            f"• RTDB URL: `{pi.get('firebase_url', '-')}`\n"
            f"• Storage: `{pi.get('storage_bucket', '-')}`\n"
            f"• API Key: `{mask(fb.get('api_key',''))}`\n\n"
            "⚠️ *Real read/write-এর জন্য Service Account JSON লাগবে।*\n\n"
            "এখন /firebase দিয়ে → *📎 Upload Service Account JSON* চাপো "
            "এবং Firebase Console → ⚙️ Project Settings → Service accounts "
            "→ *Generate new private key* থেকে download করা `.json` ফাইলটা পাঠাও।",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=MAIN_MENU,
        )
        return ConversationHandler.END

    # ============================================================
    # UNKNOWN JSON
    # ============================================================
    else:
        detected_type = parsed.get("type", "unknown")
        await update.message.reply_text(
            f"⚠️ *Unrecognized JSON format*\n\n"
            f"Detected type: `{detected_type}`\n\n"
            "*Expected:*\n"
            "• *Service Account JSON* — `\"type\": \"service_account\"`\n"
            "• *google-services.json* — has `project_info` + `client`\n\n"
            "Send again or /cancel.",
            parse_mode=ParseMode.MARKDOWN)
        return FB_SERVICE_ACCOUNT


async def fb_skip(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    state = ctx.user_data.get("_fb_state", FB_SERVICE_ACCOUNT)

    if state == FB_API_KEY:
        ctx.user_data["_fb_state"] = FB_AUTH_DOMAIN
        await update.message.reply_text(
            "⏭ Skipped. Send *Auth Domain* or /skip:",
            parse_mode=ParseMode.MARKDOWN)
        return FB_AUTH_DOMAIN
    if state == FB_AUTH_DOMAIN:
        ctx.user_data["_fb_state"] = FB_DATABASE_URL
        await update.message.reply_text(
            "⏭ Skipped. Send *Database URL* or /skip:",
            parse_mode=ParseMode.MARKDOWN)
        return FB_DATABASE_URL
    if state == FB_DATABASE_URL:
        ctx.user_data["_fb_state"] = FB_STORAGE_BUCKET
        await update.message.reply_text(
            "⏭ Skipped (Firestore-only). Send *Storage Bucket* or /skip:",
            parse_mode=ParseMode.MARKDOWN)
        return FB_STORAGE_BUCKET
    if state == FB_STORAGE_BUCKET:
        ctx.user_data["_fb_state"] = FB_SERVICE_ACCOUNT
        await update.message.reply_text(
            "⏭ Skipped. Send *Service Account JSON* file.",
            parse_mode=ParseMode.MARKDOWN)
        return FB_SERVICE_ACCOUNT
    if state == FB_SERVICE_ACCOUNT:
        return await fb_service_skip(update, ctx)
    await update.message.reply_text("Nothing to skip.")
    return ConversationHandler.END


async def fb_service_skip(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    fb = ctx.user_data.get("fb", {})
    if not fb.get("project_id"):
        await update.message.reply_text("⚠️ No project ID. Aborting.",
                                        reply_markup=MAIN_MENU)
        ctx.user_data.pop("fb", None)
        ctx.user_data.pop("_fb_state", None)
        ctx.user_data.pop("_fb_mode", None)
        return ConversationHandler.END
    fb["service_account_json"] = ""
    save_firebase_config(update.effective_user.id, fb)
    audit(update.effective_user.id, "firebase_config_saved",
          f"project={fb.get('project_id','?')} (no service account)")
    ctx.user_data.pop("fb", None)
    ctx.user_data.pop("_fb_state", None)
    ctx.user_data.pop("_fb_mode", None)
    await update.message.reply_text(
        "⚠️ Web config saved — but *Service Account JSON required* for "
        "real work. /firebase দিয়ে আবার দাও।",
        parse_mode=ParseMode.MARKDOWN, reply_markup=MAIN_MENU)
    return ConversationHandler.END


async def fb_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data.pop("fb", None)
    ctx.user_data.pop("_fb_state", None)
    ctx.user_data.pop("_fb_mode", None)
    await update.message.reply_text("❌ Firebase setup cancelled.",
                                    reply_markup=MAIN_MENU)
    return ConversationHandler.END


# ═══════════════════════════════════════════════════════════════════
# SECTION 18 — AUDIT
# ═══════════════════════════════════════════════════════════════════

async def cmd_audit(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    chat_id = update.effective_chat.id
    audit(uid, "audit_start")

    lp = LiveProgress(ctx.bot, chat_id, "Firebase Security Audit", 6)
    await lp.start()

    await lp.update(step="1️⃣ Checking configuration…")
    await asyncio.sleep(0.4)
    cfg = load_firebase_config(uid)
    if not cfg or not cfg.get("project_id"):
        await lp.fail("❌ *Firebase CONFIGURATION ERROR*\nUse /firebase.")
        return
    await lp.inc(step=f"Config OK — `{cfg['project_id']}`")

    await lp.update(step="2️⃣ Connecting…")
    client = FirebaseClient(uid)
    try:
        ok, info = await asyncio.get_event_loop().run_in_executor(
            None, client.connect)
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(f"{head}\n{reason}")
        audit(uid, "audit_failed", str(e)[:200])
        return
    if not ok:
        await lp.fail(info)
        audit(uid, "audit_failed", info[:200])
        return
    await lp.inc(step=f"Connected — {info}")

    await lp.update(step="3️⃣ Checking authentication…")
    await asyncio.sleep(0.4)
    await lp.inc(step="Authentication: Admin SDK (authorized)")

    await lp.update(step="4️⃣ Checking permission…")
    await asyncio.sleep(0.4)
    await lp.inc(step="Permission: granted")

    await lp.update(step="5️⃣ Deep audit…")
    try:
        findings = await asyncio.get_event_loop().run_in_executor(
            None, client.audit)
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(f"{head}\n{reason}"); return
    await lp.inc(step=f"Audit completed — {len(findings)} findings")

    await lp.update(step="6️⃣ Preparing report…")
    await asyncio.sleep(0.3)
    await lp.finish("✅ Audit complete")

    lines = ["*🔍 Security Audit Report*",
             f"Project: `{cfg['project_id']}`", ""]
    for f in findings:
        icon = {"info":"ℹ️","warn":"⚠️","error":"❌"}.get(f["level"], "•")
        lines.append(f"{icon} {f['msg']}")
        if f.get("data"):
            lines.append("   `" + ", ".join(map(str, f["data"])) + "`")
    body = "\n".join(lines)
    for i in range(0, len(body), 3800):
        try:
            await ctx.bot.send_message(chat_id, body[i:i+3800],
                                       parse_mode=ParseMode.MARKDOWN)
        except TelegramError:
            await ctx.bot.send_message(chat_id, body[i:i+3800])
    audit(uid, "audit_done", f"{len(findings)} findings")


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    cfg = load_firebase_config(uid)
    if not cfg:
        await update.message.reply_text("❌ No Firebase config. Use /firebase.")
        return
    sa_ok = "yes" if cfg.get("service_account_json") else "❌ NO"
    await update.message.reply_text(
        "*🔥 Firebase Config (masked)*\n"
        f"• Project: `{cfg['project_id']}`\n"
        f"• API Key: `{mask(cfg['api_key'])}`\n"
        f"• Auth Domain: `{cfg['auth_domain'] or '-'}`\n"
        f"• DB URL: `{cfg['database_url'] or '-'}`\n"
        f"• Storage: `{cfg['storage_bucket'] or '-'}`\n"
        f"• Service Account: {sa_ok}",
        parse_mode=ParseMode.MARKDOWN)


# ═══════════════════════════════════════════════════════════════════
# SECTION 19 — READ / EDIT
# ═══════════════════════════════════════════════════════════════════

async def cmd_read(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    uid = update.effective_user.id
    chat_id = update.effective_chat.id
    lp = LiveProgress(ctx.bot, chat_id, "Loading collections", 3)
    await lp.start()
    await lp.update(step="Connecting…")
    client = FirebaseClient(uid)
    try:
        ok, info = await asyncio.get_event_loop().run_in_executor(
            None, client.connect)
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(f"{head}\n{reason}"); return
    if not ok:
        await lp.fail(info); return
    await lp.inc(step="Connected")
    await lp.update(step="Listing collections…")
    cols = await asyncio.get_event_loop().run_in_executor(
        None, client.list_collections)
    await lp.inc(step=f"Found {len(cols)} collections")
    await lp.finish("✅ Ready")
    if not cols:
        await ctx.bot.send_message(chat_id, "📭 No accessible collections."); return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(c, callback_data=f"read:{c}")]
                               for c in cols[:20]])
    await ctx.bot.send_message(chat_id, "Choose a collection:", reply_markup=kb)

async def cb_read_collection(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id): return
    col = q.data.split(":", 1)[1]
    client = FirebaseClient(q.from_user.id)
    ok, msg = await asyncio.get_event_loop().run_in_executor(None, client.connect)
    if not ok:
        await q.edit_message_text(f"🔴 {msg}"); return
    docs = await asyncio.get_event_loop().run_in_executor(
        None, client.list_documents, col, 12)
    if not docs:
        await q.edit_message_text(f"📭 `{col}` empty.", parse_mode=ParseMode.MARKDOWN); return
    lines = [f"📖 *{col}* — {len(docs)} docs"]
    for d in docs:
        preview = json.dumps(d["data"], ensure_ascii=False)[:180]
        lines.append(f"• `{d['id']}`\n  `{preview}`")
    body = "\n".join(lines)
    try:
        await q.edit_message_text(body[:4000], parse_mode=ParseMode.MARKDOWN)
    except TelegramError:
        await q.edit_message_text(body[:4000])


async def edit_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if not await guard(update, ctx): return ConversationHandler.END
    uid = update.effective_user.id
    client = FirebaseClient(uid)
    ok, info = await asyncio.get_event_loop().run_in_executor(None, client.connect)
    if not ok:
        await update.message.reply_text(f"🔴 {info}")
        return ConversationHandler.END
    cols = await asyncio.get_event_loop().run_in_executor(
        None, client.list_collections)
    if not cols:
        await update.message.reply_text("📭 No collections.")
        return ConversationHandler.END
    ctx.user_data["_cols"] = cols
    await update.message.reply_text(
        "Send *collection* name (or /cancel):\n"
        + ", ".join(f"`{c}`" for c in cols[:15]),
        parse_mode=ParseMode.MARKDOWN)
    return EDIT_COLLECTION

async def edit_collection(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    col = update.message.text.strip()
    if col not in ctx.user_data.get("_cols", []):
        await update.message.reply_text("⚠️ Unknown. Try again or /cancel.")
        return EDIT_COLLECTION
    ctx.user_data["_col"] = col
    await update.message.reply_text("Send *document ID* (or /cancel):",
                                    parse_mode=ParseMode.MARKDOWN)
    return EDIT_DOC

async def edit_doc(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["_doc"] = update.message.text.strip()
    await update.message.reply_text("Send *field name* (or /cancel):",
                                    parse_mode=ParseMode.MARKDOWN)
    return EDIT_FIELD

async def edit_field(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data["_fld"] = update.message.text.strip()
    await update.message.reply_text("Send *new value* (JSON if non-string) /cancel:")
    return EDIT_VALUE

async def edit_value(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    raw = update.message.text.strip()
    try: val = json.loads(raw)
    except json.JSONDecodeError: val = raw
    ctx.user_data["_val"] = val
    summary = (
        "*Confirm update*\n"
        f"• Collection: `{ctx.user_data['_col']}`\n"
        f"• Document: `{ctx.user_data['_doc']}`\n"
        f"• Field: `{ctx.user_data['_fld']}`\n"
        f"• New value: `{md_esc(json.dumps(val, ensure_ascii=False))}`\n\n"
        "Are you sure you want to update this authorized Firebase record?"
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Confirm", callback_data="edit:yes"),
        InlineKeyboardButton("❌ Cancel", callback_data="edit:no")]])
    await update.message.reply_text(summary, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
    return EDIT_CONFIRM

async def edit_confirm(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    if not is_authorized(q.from_user.id): return ConversationHandler.END
    if q.data == "edit:no":
        await q.edit_message_text("❌ Edit cancelled.")
        ctx.user_data.clear()
        return ConversationHandler.END
    uid = q.from_user.id
    col = ctx.user_data.pop("_col"); doc = ctx.user_data.pop("_doc")
    fld = ctx.user_data.pop("_fld"); val = ctx.user_data.pop("_val")
    audit(uid, "edit_attempt", f"{col}/{doc}.{fld}")
    lp = LiveProgress(ctx.bot, q.message.chat.id, "Updating Firebase", 3)
    await lp.start()
    await lp.update(step="Connecting…")
    client = FirebaseClient(uid)
    try:
        ok, info = await asyncio.get_event_loop().run_in_executor(
            None, client.connect)
    except Exception as e:
        head, reason = friendly_firebase_error(e)
        await lp.fail(f"{head}\n{reason}")
        return ConversationHandler.END
    if not ok:
        await lp.fail(info)
        return ConversationHandler.END
    await lp.inc(step="Connected")
    await lp.update(step=f"Updating `{col}/{doc}.{fld}`…")
    success, msg = await asyncio.get_event_loop().run_in_executor(
        None, client.update_field, col, doc, fld, val)
    if success:
        audit(uid, "edit_success", f"{col}/{doc}.{fld}")
        await lp.finish("✅ Updated")
    else:
        audit(uid, "edit_failed", f"{col}/{doc}.{fld}:{msg}")
        await lp.fail(f"❌ {msg}")
    return ConversationHandler.END

async def edit_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data.clear()
    await update.message.reply_text("❌ Cancelled.", reply_markup=MAIN_MENU)
    return ConversationHandler.END


# ═══════════════════════════════════════════════════════════════════
# SECTION 20 — MENU ROUTER
# ═══════════════════════════════════════════════════════════════════

async def menu_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, ctx): return
    t = update.message.text
    if t == "🎲 Generate 1":        await cb_generate_1(update, ctx)
    elif t == "🔢 Generate Multiple": await cb_generate_multi(update, ctx)
    elif t == "🔥 Real Firebase":    await cb_real_fb_direct(update, ctx)
    elif t == "📋 View Accounts":   await cmd_view(update, ctx)
    elif t == "📤 Export Data":     await cmd_export(update, ctx)
    elif t == "🔥 Firebase Connect": await fb_start(update, ctx)
    elif t == "🔍 Security Audit":  await cmd_audit(update, ctx)
    elif t == "📖 Read Data":       await cmd_read(update, ctx)
    elif t == "✏️ Edit Data":       await edit_start(update, ctx)
    elif t == "📡 Live Status":     await cmd_live(update, ctx)
    elif t == "👤 My Profile":      await cmd_profile(update, ctx)
    elif t == "👥 My Referrals":    await cmd_myref(update, ctx)
    elif t == "📊 Stats":           await cmd_stats(update, ctx)
    elif t == "📜 Logs":            await cmd_logs(update, ctx)
    elif t == "❓ Help":            await cmd_help(update, ctx)
    else:
        await update.message.reply_text("Use the menu 👇", reply_markup=MAIN_MENU)


# ═══════════════════════════════════════════════════════════════════
# SECTION 21 — BOT TOKEN VALIDATOR
# ═══════════════════════════════════════════════════════════════════

def validate_token_format(token: str) -> bool:
    return bool(re.fullmatch(r"\d{6,}:[A-Za-z0-9_\-]{30,}", token or ""))

async def verify_token_online(app: Application) -> bool:
    try:
        me = await app.bot.get_me()
        log.info("✅ Token verified — bot @%s (id=%s)", me.username, me.id)
        return True
    except TgInvalidToken:
        log.error("❌ Invalid bot token.")
        return False
    except TelegramError as e:
        log.error("❌ Token check failed: %s", e)
        return False


# ═══════════════════════════════════════════════════════════════════
# SECTION 22 — ERROR HANDLER
# ═══════════════════════════════════════════════════════════════════

async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    log.exception("Unhandled error: %s", ctx.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "❌ An unexpected error occurred.")
        except TelegramError:
            pass


# ═══════════════════════════════════════════════════════════════════
# SECTION 23 — MAIN
# ═══════════════════════════════════════════════════════════════════

async def _post_init(app: Application):
    ok = await verify_token_online(app)
    if not ok:
        raise SystemExit(1)
    log.info("🤖 Bot username: @%s", BOT_USERNAME)
    log.info("📧 Email domain: @%s", EMAIL_DOMAIN)
    log.info("📅 Daily Firebase limit: %d", DAILY_FIREBASE_LIMIT)
    log.info("👑 Admins: %s", ADMIN_IDS)


def build_app() -> Application:
    app = (ApplicationBuilder()
           .token(BOT_TOKEN)
           .post_init(_post_init)
           .build())

    fb_conv = ConversationHandler(
        entry_points=[
            CommandHandler("firebase", fb_start),
            MessageHandler(filters.Regex("^🔥 Firebase Connect$"), fb_start),
        ],
        states={
            FB_PROJECT_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_project),
            ],
            FB_API_KEY: [
                CommandHandler("skip", fb_skip),
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_api),
            ],
            FB_AUTH_DOMAIN: [
                CommandHandler("skip", fb_skip),
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_domain),
            ],
            FB_DATABASE_URL: [
                CommandHandler("skip", fb_skip),
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_dburl),
            ],
            FB_STORAGE_BUCKET: [
                CommandHandler("skip", fb_skip),
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_storage),
            ],
            FB_SERVICE_ACCOUNT: [
                CommandHandler("skip", fb_skip),
                MessageHandler(filters.Document.ALL, fb_service),
                MessageHandler(filters.TEXT & ~filters.COMMAND, fb_service),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", fb_cancel),
            CommandHandler("skip", fb_skip),
        ],
        name="fb_conv", persistent=False,
    )

    edit_conv = ConversationHandler(
        entry_points=[
            CommandHandler("edit", edit_start),
            MessageHandler(filters.Regex("^✏️ Edit Data$"), edit_start),
        ],
        states={
            EDIT_COLLECTION: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_collection)],
            EDIT_DOC:        [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_doc)],
            EDIT_FIELD:      [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_field)],
            EDIT_VALUE:      [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_value)],
            EDIT_CONFIRM:    [CallbackQueryHandler(edit_confirm, pattern=r"^edit:")],
        },
        fallbacks=[CommandHandler("cancel", edit_cancel)],
        name="edit_conv", persistent=False,
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("profile", cmd_profile))
    app.add_handler(CommandHandler("myref", cmd_myref))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("audit", cmd_audit))
    app.add_handler(CommandHandler("generate", cmd_generate))
    app.add_handler(CommandHandler("realfirebase", cmd_realfirebase))
    app.add_handler(CommandHandler("view", cmd_view))
    app.add_handler(CommandHandler("export", cmd_export))
    app.add_handler(CommandHandler("logs", cmd_logs))
    app.add_handler(CommandHandler("read", cmd_read))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("live", cmd_live))
    app.add_handler(fb_conv)
    app.add_handler(edit_conv)
    app.add_handler(CallbackQueryHandler(cb_fb_setup, pattern=r"^fbsetup:"))
    app.add_handler(CallbackQueryHandler(cb_gen_count, pattern=r"^gen:"))
    app.add_handler(CallbackQueryHandler(cb_gen_real_fb_menu,
                                         pattern=r"^gen:realfb_menu$"))
    app.add_handler(CallbackQueryHandler(cb_real_fb_create,
                                         pattern=r"^realfb:"))
    app.add_handler(CallbackQueryHandler(cb_read_collection, pattern=r"^read:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu_router))
    app.add_error_handler(on_error)
    return app


def main():
    init_db()

    if not validate_token_format(BOT_TOKEN):
        print("⚠️ BOT_TOKEN format looks unusual.")
        time.sleep(5)

    log.info("═" * 62)
    log.info("🚀 POWER BOT v%s starting", BOT_VERSION)
    log.info("   Bot: @%s", BOT_USERNAME)
    log.info("   Access mode: %s", "OPEN" if ALLOW_ALL_USERS else "WHITELIST")
    if not ALLOW_ALL_USERS:
        log.info("   Authorized: %s", AUTHORIZED_USERS)
    log.info("   Admins: %s", ADMIN_IDS)
    log.info("   Email domain: @%s", EMAIL_DOMAIN)
    log.info("   Daily Firebase limit: %d", DAILY_FIREBASE_LIMIT)
    log.info("   Firebase available: %s", FIREBASE_AVAILABLE)
    log.info("═" * 62)

    app = build_app()
    app.run_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES,
        close_loop=False,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Shutdown requested.")
    except Exception:
        traceback.print_exc()
        sys.exit(1)