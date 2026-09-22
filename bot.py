#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🤖 All-in-One Telegram Temp Email Bot
- GuerrillaMail API (Bangladesh-friendly)
- Auto verification code extraction
- Multi-inbox management
- Inline buttons + Reply keyboard
- JSON persistence
- Admin-only access
"""

import telebot
from telebot import types
import requests
import re
import time
import json
import os
import sys
import threading
import traceback
from datetime import datetime
from typing import Optional, List, Dict


# ============================================================
# ⚙️ CONFIG — শুধু এই দুটো লাইন পরিবর্তন করুন
# ============================================================

BOT_TOKEN = "8820545673:AAHdLBxWuQP1qOcM0TO14Bwzi8oHZxUfKxA"        # ← BotFather থেকে পাওয়া token
ADMIN_IDS = [7095102499, 6320178048]                  # ← আপনার Telegram numeric ID

# ============================================================

STORAGE_FILE = "bot_data.json"
GM_BASE = "https://api.guerrillamail.com/ajax.php"
POLL_INTERVAL = 4          # সেকেন্ড
MAX_TIMEOUT = 900          # ১৫ মিনিট
DEFAULT_TIMEOUT = 300      # ৫ মিনিট
MAX_MESSAGES_SHOW = 10     # শেষ কত মেইল দেখাবে


# ============================================================
# Logging
# ============================================================

def log(*args):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}]", *args, flush=True)


# ============================================================
# Bot init
# ============================================================

if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
    print("❌ BOT_TOKEN সেট করুন bot.py এর উপরে।")
    sys.exit(1)

if not ADMIN_IDS or ADMIN_IDS == [123456789]:
    print("⚠️  সতর্কতা: ADMIN_IDS এখনো default। আপনার নিজের Telegram ID দিন।")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="Markdown")


# ============================================================
# Code Extractor
# ============================================================

class CodeExtractor:
    PATTERNS = [
        r'code[:\s]+([A-Z0-9]{4,8})',
        r'OTP[:\s]+(\d{4,8})',
        r'verification[:\s]+([A-Z0-9]{4,8})',
        r'pin[:\s]+(\d{4,8})',
        r'\b(\d{6})\b',
        r'\b(\d{5})\b',
        r'\b(\d{4})\b',
        r'\b([A-Z0-9]{6})\b',
    ]

    @classmethod
    def extract(cls, text: str) -> Optional[str]:
        if not text:
            return None
        for p in cls.PATTERNS:
            m = re.search(p, text, re.IGNORECASE)
            if m:
                return m.group(1)
        return None


# ============================================================
# HTML helper
# ============================================================

def html_to_text(html: str) -> str:
    if not html:
        return ""
    t = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.I)
    t = re.sub(r'<script[^>]*>.*?</script>', '', t, flags=re.DOTALL | re.I)
    t = re.sub(r'<br\s*/?>', '\n', t, flags=re.I)
    t = re.sub(r'</p>', '\n', t, flags=re.I)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'\n\s*\n', '\n', t)
    return t.strip()


def escape_md(s: str) -> str:
    """Telegram MarkdownV1 এ escape করা — _, *, `, [ ]"""
    if not s:
        return ""
    for ch in ['_', '*', '`', '[', ']']:
        s = s.replace(ch, '')
    return s


# ============================================================
# Storage
# ============================================================

class Storage:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()
        self.data = {"inboxes": {}, "user_state": {}}
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
                self.data.setdefault("inboxes", {})
                self.data.setdefault("user_state", {})
                log(f"✓ Loaded {len(self.data['inboxes'])} inbox(es)")
            except Exception as e:
                log(f"✗ Load error: {e}")

    def save(self):
        with self.lock:
            try:
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2, ensure_ascii=False)
            except Exception as e:
                log(f"✗ Save error: {e}")

    # Inbox ops
    def add_inbox(self, email: str, info: dict):
        self.data["inboxes"][email] = info
        self.save()

    def get_inbox(self, email: str) -> Optional[dict]:
        return self.data["inboxes"].get(email)

    def update_inbox(self, email: str, info: dict):
        self.data["inboxes"][email] = info
        self.save()

    def delete_inbox(self, email: str):
        self.data["inboxes"].pop(email, None)
        self.save()

    def list_inboxes(self) -> Dict:
        return self.data["inboxes"]

    # User state
    def set_state(self, user_id: int, key: str, value):
        uid = str(user_id)
        self.data["user_state"].setdefault(uid, {})[key] = value
        self.save()

    def get_state(self, user_id: int, key: str, default=None):
        return self.data["user_state"].get(str(user_id), {}).get(key, default)

    def clear_state(self, user_id: int):
        self.data["user_state"].pop(str(user_id), None)
        self.save()


storage = Storage(STORAGE_FILE)


# ============================================================
# GuerrillaMail API
# ============================================================

def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (TelegramBot)",
        "Accept": "application/json",
    })
    return s


def gm_create(username: Optional[str] = None) -> Optional[dict]:
    s = _session()
    try:
        r = s.get(GM_BASE, params={"f": "get_email_address", "lang": "en"}, timeout=20)
        r.raise_for_status()
        d = r.json()
    except Exception as e:
        return {"error": repr(e)}

    sid = d.get("sid_token")
    if not sid:
        return {"error": "No sid_token returned"}

    random_email = d.get("email_addr", "")
    final_email = random_email
    customized = False

    if username:
        clean = re.sub(r'[^a-z0-9]', '', username.lower())[:16]
        if clean:
            try:
                r = s.get(GM_BASE, params={
                    "f": "set_email_user",
                    "sid_token": sid,
                    "email_user": clean,
                    "lang": "en",
                }, timeout=20)
                d2 = r.json()
                final_email = d2.get("email_addr", random_email)
                customized = True
            except Exception as e:
                log(f"set_email_user failed: {e}")

    return {
        "email": final_email,
        "sid_token": sid,
        "random_email": random_email,
        "customized": customized,
        "requested": username,
    }


def gm_check(sid: str) -> list:
    try:
        s = _session()
        r = s.get(GM_BASE, params={
            "f": "check_email",
            "sid_token": sid,
            "seq": 0,
        }, timeout=20)
        return r.json().get("list", [])
    except Exception:
        return []


def gm_fetch(sid: str, mail_id: str) -> Optional[dict]:
    try:
        s = _session()
        r = s.get(GM_BASE, params={
            "f": "fetch_email",
            "sid_token": sid,
            "email_id": mail_id,
        }, timeout=20)
        return r.json()
    except Exception:
        return None


# ============================================================
# Access control
# ============================================================

def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def admin_only(handler):
    def wrapper(message, *args, **kwargs):
        if not is_admin(message.from_user.id):
            bot.reply_to(
                message,
                f"❌ Access denied.\nYour ID: `{message.from_user.id}`",
            )
            return
        return handler(message, *args, **kwargs)
    wrapper.__name__ = handler.__name__
    return wrapper


# ============================================================
# Keyboards
# ============================================================

BTN_NEW = "📧 নতুন ইনবক্স"
BTN_LIST = "📁 আমার ইনবক্স"
BTN_CHECK = "🔍 চেক"
BTN_WAIT = "🎯 কোডের জন্য অপেক্ষা"
BTN_STATS = "📊 স্ট্যাটাস"
BTN_DEL = "🗑️ ডিলিট"
BTN_HELP = "❓ সাহায্য"
BTN_CANCEL = "❌ বাতিল"


def main_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(types.KeyboardButton(BTN_NEW), types.KeyboardButton(BTN_LIST))
    kb.add(types.KeyboardButton(BTN_CHECK), types.KeyboardButton(BTN_WAIT))
    kb.add(types.KeyboardButton(BTN_STATS), types.KeyboardButton(BTN_DEL))
    kb.add(types.KeyboardButton(BTN_HELP), types.KeyboardButton(BTN_CANCEL))
    return kb


def cancel_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton(BTN_CANCEL))
    return kb


def inbox_kb(email: str):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🔍 চেক", callback_data=f"check:{email}"),
        types.InlineKeyboardButton("🎯 অপেক্ষা", callback_data=f"wait:{email}"),
    )
    kb.add(
        types.InlineKeyboardButton("📄 দেখান", callback_data=f"view:{email}"),
        types.InlineKeyboardButton("🗑️ ডিলিট", callback_data=f"del:{email}"),
    )
    return kb


def picker_kb(action: str):
    inboxes = storage.list_inboxes()
    kb = types.InlineKeyboardMarkup(row_width=1)
    for email in inboxes.keys():
        kb.add(types.InlineKeyboardButton(f"{email}", callback_data=f"{action}:{email}"))
    return kb


# ============================================================
# Text builders
# ============================================================

def inbox_summary_text(email: str, info: dict) -> str:
    msgs = info.get("messages", [])
    codes = info.get("verification_codes", [])
    text = (
        f"📬 *{escape_md(email)}*\n\n"
        f"📨 মেইল: {len(msgs)}\n"
        f"🎯 কোড: {len(codes)}\n"
    )
    if codes:
        text += f"\n🔑 শেষ কোড: `{codes[-1]}`"
    return text


# ============================================================
# Commands
# ============================================================

@bot.message_handler(commands=["start"])
def cmd_start(m):
    if not is_admin(m.from_user.id):
        bot.send_message(
            m.chat.id,
            f"❌ Access denied.\nYour ID: `{m.from_user.id}`",
            parse_mode="Markdown",
        )
        return

    bot.send_message(
        m.chat.id,
        "🔥 *Temp Email Bot*\n\n"
        "আমি temporary email বানিয়ে দেব, এবং ওই email-এ আসা "
        "verification code অটো ধরব।\n\n"
        "শুরু করতে নিচের button চাপুন 👇",
        parse_mode="Markdown",
        reply_markup=main_kb(),
    )


@bot.message_handler(commands=["help"])
@admin_only
def cmd_help(m):
    text = (
        "📖 *সাহায্য*\n\n"
        "*ধাপ ১:* 📧 নতুন ইনবক্স → username দিন\n"
        "*ধাপ ২:* Bot একটা email দেবে → সেটা copy করুন\n"
        "*ধাপ ৩:* যেকোনো সাইটে signup এ paste করুন\n"
        "*ধাপ ৪:* 🎯 কোডের জন্য অপেক্ষা → timeout দিন\n"
        "*ধাপ ৫:* Bot অটো কোড ধরবে\n\n"
        "*Commands:*\n"
        "/start — মূল মেনু\n"
        "/new — নতুন inbox\n"
        "/list — সব inbox\n"
        "/help — এই সাহায্য\n"
        "/cancel — বাতিল"
    )
    bot.send_message(m.chat.id, text, parse_mode="Markdown", reply_markup=main_kb())


@bot.message_handler(commands=["cancel"])
@admin_only
def cmd_cancel(m):
    storage.clear_state(m.from_user.id)
    bot.send_message(m.chat.id, "✅ বাতিল।", reply_markup=main_kb())


@bot.message_handler(commands=["new"])
@admin_only
def cmd_new(m):
    start_new_flow(m)


@bot.message_handler(commands=["list"])
@admin_only
def cmd_list(m):
    show_list(m)


# ============================================================
# Flows
# ============================================================

def start_new_flow(m):
    uid = m.from_user.id
    storage.set_state(uid, "flow", "new")
    bot.send_message(
        m.chat.id,
        "✏️ *Username দিন* (a-z, 0-9, max 16)\n"
        "উদাহরণ: `rakib999`\n\n"
        "🎲 random চাইলে `random` লিখুন।",
        parse_mode="Markdown",
        reply_markup=cancel_kb(),
    )


def handle_new_username(m, username_text: str):
    uid = m.from_user.id
    storage.clear_state(uid)

    bot.send_message(m.chat.id, "⏳ ইনবক্স তৈরি করছি...")

    uname = None if username_text.lower() == "random" else username_text
    result = gm_create(uname)

    if not result or "error" in result:
        err = result.get("error") if result else "unknown"
        bot.send_message(
            m.chat.id,
            f"❌ ইনবক্স তৈরি ব্যর্থ\n`{err}`",
            parse_mode="Markdown",
            reply_markup=main_kb(),
        )
        return

    email = result["email"]
    info = {
        "email": email,
        "sid_token": result["sid_token"],
        "provider": "guerrillamail",
        "created_at": datetime.now().isoformat(),
        "messages": [],
        "verification_codes": [],
    }
    storage.add_inbox(email, info)

    note = ""
    if result.get("customized") and result.get("requested"):
        req = re.sub(r'[^a-z0-9]', '', result["requested"].lower())[:16]
        if email.split("@")[0] != req:
            note = f"\n⚠️ `{req}` taken ছিল, তাই অন্য নাম।"

    text = (
        f"✅ *নতুন ইনবক্স তৈরি!*\n\n"
        f"📧 `{email}`{note}\n\n"
        f"👉 email টা tap করে copy করুন\n"
        f"👉 signup এ paste করুন\n\n"
        f"তারপর 🎯 কোডের জন্য অপেক্ষা চাপুন।"
    )
    bot.send_message(m.chat.id, text, parse_mode="Markdown", reply_markup=main_kb())
    bot.send_message(m.chat.id, "Quick actions:", reply_markup=inbox_kb(email))


def show_list(m):
    inboxes = storage.list_inboxes()
    if not inboxes:
        bot.send_message(
            m.chat.id,
            "📭 এখনো কোনো inbox নেই।\nপ্রথমে 📧 নতুন ইনবক্স চাপুন।",
            reply_markup=main_kb(),
        )
        return

    text = f"📁 *আপনার ইনবক্স* ({len(inboxes)} টা)\n\n"
    for i, (email, info) in enumerate(inboxes.items(), 1):
        text += f"*{i}.* `{email}`  —  {len(info.get('messages', []))} msgs\n"

    kb = types.InlineKeyboardMarkup(row_width=1)
    for email in inboxes.keys():
        kb.add(types.InlineKeyboardButton(f"📬 {email}", callback_data=f"view:{email}"))

    bot.send_message(m.chat.id, text, parse_mode="Markdown", reply_markup=kb)


def show_stats(m):
    inboxes = storage.list_inboxes()
    total_msgs = sum(len(i.get("messages", [])) for i in inboxes.values())
    total_codes = sum(len(i.get("verification_codes", [])) for i in inboxes.values())
    text = (
        f"📊 *Bot Status*\n\n"
        f"📁 Inbox: *{len(inboxes)}*\n"
        f"📨 মেইল: *{total_msgs}*\n"
        f"🎯 কোড: *{total_codes}*\n"
        f"🕒 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    bot.send_message(m.chat.id, text, parse_mode="Markdown", reply_markup=main_kb())


# ============================================================
# Wait for code (background thread)
# ============================================================

def do_wait_for_code(chat_id: int, email: str, timeout: int):
    info = storage.get_inbox(email)
    if not info:
        bot.send_message(chat_id, f"❌ Inbox নেই: {email}")
        return

    bot.send_message(
        chat_id,
        f"🎯 *অপেক্ষা শুরু*\n\n"
        f"📧 `{email}`\n"
        f"⏱️ {timeout}s\n\n"
        f"এখন ভেরিফিকেশন মেইল পাঠান — আমি ধরব।",
        parse_mode="Markdown",
    )

    sid = info["sid_token"]
    seen = {m.get("message_id") for m in info.get("messages", [])}
    start = time.time()
    found_code = None
    found_msg = None
    last_status = 0

    while time.time() - start < timeout:
        try:
            emails = gm_check(sid)
            for item in emails:
                mid = str(item.get("mail_id"))
                if mid in seen:
                    continue
                seen.add(mid)

                full = gm_fetch(sid, mid)
                if not full:
                    continue

                body = html_to_text(full.get("mail_body", ""))
                code = (CodeExtractor.extract(body)
                        or CodeExtractor.extract(full.get("mail_subject", "")))

                msg_data = {
                    "subject": full.get("mail_subject", ""),
                    "sender": full.get("mail_from", ""),
                    "body": body,
                    "received_at": str(full.get("mail_timestamp", "")),
                    "message_id": mid,
                    "verification_code": code,
                }

                info = storage.get_inbox(email)
                info["messages"].append(msg_data)
                if code:
                    info["verification_codes"].append(code)
                storage.update_inbox(email, info)

                if code:
                    found_code = code
                    found_msg = msg_data
                    break

            if found_code:
                break

        except Exception as e:
            log(f"wait error: {e}")

        elapsed = int(time.time() - start)
        if elapsed - last_status >= 30:
            last_status = elapsed
            try:
                bot.send_message(
                    chat_id,
                    f"⏳ এখনো কিছু আসেনি... ({elapsed}s / {timeout}s)",
                )
            except Exception:
                pass

        time.sleep(POLL_INTERVAL)

    # Result
    if found_code:
        text = (
            f"🎯 *VERIFICATION CODE*\n\n"
            f"`{found_code}`\n\n"
            f"📧 From: {escape_md(found_msg.get('sender', ''))}\n"
            f"📝 {escape_md(found_msg.get('subject', ''))}\n\n"
            f"📄 Body:\n`{escape_md(found_msg.get('body', '')[:300])}`"
        )
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=inbox_kb(email))
    else:
        info = storage.get_inbox(email)
        total = len(info.get("messages", [])) if info else 0
        bot.send_message(
            chat_id,
            f"⏰ *সময় শেষ*\n\n{timeout}s এ কোনো নতুন কোড আসেনি।\n"
            f"📨 মোট মেইল: {total}",
            parse_mode="Markdown",
            reply_markup=inbox_kb(email),
        )


# ============================================================
# Text handler
# ============================================================

@bot.message_handler(func=lambda m: True, content_types=["text"])
def on_text(m):
    uid = m.from_user.id
    if not is_admin(uid):
        bot.reply_to(m, f"❌ Access denied. ID: `{uid}`")
        return

    text = (m.text or "").strip()

    # Cancel
    if text == BTN_CANCEL:
        storage.clear_state(uid)
        bot.send_message(m.chat.id, "✅ বাতিল।", reply_markup=main_kb())
        return

    # Menu buttons
    if text == BTN_NEW:
        start_new_flow(m)
        return
    if text == BTN_LIST:
        show_list(m)
        return
    if text == BTN_STATS:
        show_stats(m)
        return
    if text == BTN_HELP:
        cmd_help(m)
        return

    if text == BTN_CHECK:
        storage.set_state(uid, "flow", "check_which")
        inboxes = storage.list_inboxes()
        if not inboxes:
            bot.send_message(m.chat.id, "📭 কোনো inbox নেই।", reply_markup=main_kb())
            return
        bot.send_message(m.chat.id, "🔍 কোন inbox চেক করব?", reply_markup=picker_kb("check"))
        return

    if text == BTN_WAIT:
        storage.set_state(uid, "flow", "wait_which")
        inboxes = storage.list_inboxes()
        if not inboxes:
            bot.send_message(m.chat.id, "📭 কোনো inbox নেই।", reply_markup=main_kb())
            return
        bot.send_message(m.chat.id, "🎯 কোন inbox এ অপেক্ষা করব?", reply_markup=picker_kb("wait"))
        return

    if text == BTN_DEL:
        storage.set_state(uid, "flow", "del_which")
        inboxes = storage.list_inboxes()
        if not inboxes:
            bot.send_message(m.chat.id, "📭 কোনো inbox নেই।", reply_markup=main_kb())
            return
        bot.send_message(m.chat.id, "🗑️ কোন inbox ডিলিট?", reply_markup=picker_kb("del"))
        return

    # Flow states
    flow = storage.get_state(uid, "flow")

    if flow == "new":
        handle_new_username(m, text)
        return

    if flow == "wait_timeout":
        email = storage.get_state(uid, "wait_email")
        storage.clear_state(uid)
        if not email:
            bot.send_message(m.chat.id, "❌ Email হারিয়ে গেছে।", reply_markup=main_kb())
            return
        try:
            t = int(text)
            t = min(max(t, 30), MAX_TIMEOUT)
        except ValueError:
            t = DEFAULT_TIMEOUT
        threading.Thread(
            target=do_wait_for_code,
            args=(m.chat.id, email, t),
            daemon=True,
        ).start()
        return

    # Unknown
    bot.send_message(
        m.chat.id,
        "🤔 বুঝিনি। নিচের button ব্যবহার করুন।",
        reply_markup=main_kb(),
    )


# ============================================================
# Callback handler (inline buttons)
# ============================================================

@bot.callback_query_handler(func=lambda c: True)
def on_callback(c):
    uid = c.from_user.id
    if not is_admin(uid):
        bot.answer_callback_query(c.id, "Access denied")
        return

    data = c.data or ""
    if ":" not in data:
        bot.answer_callback_query(c.id, "Bad data")
        return

    action, email = data.split(":", 1)

    if action == "check":
        cb_check(c, email)
    elif action == "wait":
        cb_wait(c, email)
    elif action == "view":
        cb_view(c, email)
    elif action == "del":
        cb_del(c, email)
    elif action == "confirm_del":
        storage.delete_inbox(email)
        bot.answer_callback_query(c.id, "Deleted")
        try:
            bot.edit_message_text(
                f"🗑️ `{email}` ডিলিট হয়েছে।",
                c.message.chat.id,
                c.message.message_id,
                parse_mode="Markdown",
            )
        except Exception:
            pass
    elif action == "cancel_del":
        bot.answer_callback_query(c.id, "Cancelled")
        try:
            bot.edit_message_text(
                f"✅ বাতিল। `{email}` থাকছে।",
                c.message.chat.id,
                c.message.message_id,
                parse_mode="Markdown",
            )
        except Exception:
            pass


def cb_check(c, email):
    bot.answer_callback_query(c.id, "চেক করছি...")
    info = storage.get_inbox(email)
    if not info:
        bot.send_message(c.message.chat.id, f"❌ Inbox নেই: `{email}`", parse_mode="Markdown")
        return

    emails = gm_check(info["sid_token"])
    existing = {m.get("message_id") for m in info.get("messages", [])}
    new_msgs = []

    for item in emails:
        mid = str(item.get("mail_id"))
        if mid in existing:
            continue
        full = gm_fetch(info["sid_token"], mid)
        if not full:
            continue

        body = html_to_text(full.get("mail_body", ""))
        code = (CodeExtractor.extract(body)
                or CodeExtractor.extract(full.get("mail_subject", "")))

        msg_data = {
            "subject": full.get("mail_subject", ""),
            "sender": full.get("mail_from", ""),
            "body": body,
            "received_at": str(full.get("mail_timestamp", "")),
            "message_id": mid,
            "verification_code": code,
        }
        new_msgs.append(msg_data)
        info["messages"].append(msg_data)
        if code:
            info["verification_codes"].append(code)

    storage.update_inbox(email, info)

    if not new_msgs:
        bot.send_message(
            c.message.chat.id,
            f"📭 `{email}` এ নতুন মেইল নেই।",
            parse_mode="Markdown",
        )
        return

    text = f"📨 *{len(new_msgs)} টা নতুন মেইল*\n\n"
    for i, msg in enumerate(new_msgs, 1):
        text += (
            f"*{i}.* {escape_md(msg.get('subject', '(no subj)'))}\n"
            f"   From: {escape_md(msg.get('sender', ''))}\n"
        )
        if msg.get("verification_code"):
            text += f"   🎯 `{msg['verification_code']}`\n"
        text += "\n"
    bot.send_message(c.message.chat.id, text, parse_mode="Markdown", reply_markup=inbox_kb(email))


def cb_wait(c, email):
    bot.answer_callback_query(c.id)
    uid = c.from_user.id
    storage.set_state(uid, "flow", "wait_timeout")
    storage.set_state(uid, "wait_email", email)
    bot.send_message(
        c.message.chat.id,
        f"⏱️ কত সেকেন্ড অপেক্ষা করব?\n\n"
        f"📧 `{email}`\n\n"
        f"সংখ্যা পাঠান (30-900). যেমন: `120`\n"
        f"অথবা Enter দিলে {DEFAULT_TIMEOUT}s।",
        parse_mode="Markdown",
        reply_markup=cancel_kb(),
    )


def cb_view(c, email):
    bot.answer_callback_query(c.id)
    info = storage.get_inbox(email)
    if not info:
        bot.send_message(c.message.chat.id, f"❌ Inbox নেই")
        return

    msgs = info.get("messages", [])
    header = inbox_summary_text(email, info)

    if not msgs:
        bot.send_message(
            c.message.chat.id,
            header + "\n\n_এখনো কোনো মেইল আসেনি।_",
            parse_mode="Markdown",
            reply_markup=inbox_kb(email),
        )
        return

    recent = msgs[-MAX_MESSAGES_SHOW:]
    body = header + f"\n\n_শেষ {len(recent)} টা মেইল:_\n\n"

    for i, msg in enumerate(recent, 1):
        body += (
            f"*{i}.* {escape_md(msg.get('subject', ''))}\n"
            f"   From: {escape_md(msg.get('sender', ''))}\n"
        )
        if msg.get("verification_code"):
            body += f"   🎯 `{msg['verification_code']}`\n"
        body += f"   📄 {escape_md(msg.get('body', '')[:120])}\n\n"

    if len(body) > 4000:
        body = body[:4000] + "\n\n_(সংক্ষিপ্ত)_"

    bot.send_message(c.message.chat.id, body, parse_mode="Markdown", reply_markup=inbox_kb(email))


def cb_del(c, email):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ হ্যাঁ", callback_data=f"confirm_del:{email}"),
        types.InlineKeyboardButton("❌ না", callback_data=f"cancel_del:{email}"),
    )
    try:
        bot.edit_message_text(
            f"🗑️ *ডিলিট করবেন?*\n\n`{email}`",
            c.message.chat.id,
            c.message.message_id,
            parse_mode="Markdown",
            reply_markup=kb,
        )
    except Exception:
        bot.send_message(
            c.message.chat.id,
            f"🗑️ *ডিলিট করবেন?*\n\n`{email}`",
            parse_mode="Markdown",
            reply_markup=kb,
        )


# ============================================================
# Main
# ============================================================

def main():
    print("=" * 60)
    print("🤖 All-in-One Telegram Temp Email Bot")
    print(f"👤 Admin IDs: {ADMIN_IDS}")
    print(f"💾 Storage: {STORAGE_FILE}")
    print("=" * 60)

    try:
        bot.remove_webhook()
    except Exception:
        pass

    while True:
        try:
            log("Starting polling...")
            bot.infinity_polling(timeout=30, long_polling_timeout=30)
        except KeyboardInterrupt:
            log("Stopped by user")
            break
        except Exception as e:
            log(f"Polling crashed: {e}")
            traceback.print_exc()
            log("Restarting in 5 seconds...")
            time.sleep(5)


if __name__ == "__main__":
    main()