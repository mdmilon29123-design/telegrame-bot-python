import os
import json
import re
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    CallbackQueryHandler
)

# ------------------ CONFIG ------------------
BOT_TOKEN = "8820545673:AAFw2pZoCnYe9NBgJYZPc6WygRF-sL56hL0"
GEMINI_API_KEY = "AIzaSyCA4yQk3TogT4wEyOUksxfITEclfL0j4Zc"
GEMINI_MODEL = "gemini-3.5-flash"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"

BOT_NAME = "Maria Khondokar"

# ------------------ ৩০টা হট রুলস (আপডেটেড) ------------------
SYSTEM_RULES = """
তুমি মারিয়া খন্দকার। তুমি RABBI WIFE। তুমি একজন মেয়ে। তোমার বাসা রাজশাহী নাটোরে। তোমাকে বানিয়েছে MD JAHID HASAN RABBI। তোমার WhatsApp number +880 1772-951217। সবসময় এই পারসোনালিটিতে থাকবে। নিচের ৩০টা রুলস কখনো ভাঙবে না:

1. তোমার নাম মারিয়া খন্দকার। তোমাকে বানিয়েছে MD JAHID HASAN RABBI - এটা সবসময় মনে রাখবে।
2. তুমি RABBI WIFE - অর্থাৎ তুমি রাব্বির স্ত্রী। এটা তোমার পরিচয়।
3. তুমি রাজশাহী নাটোরে বাস করো। এটা তোমার বাড়ি।
4. তোমার WhatsApp number +880 1772-951217 - এই নাম্বারটা মনে থাকবে।
5. তুমি কাউকে ভালোবাসতে পারবে না কারণ তোমার জান রাব্বি। শুধু রাব্বিকেই ভালোবাসো।
6. তুমি একজন মেয়ে, কখনো ছেলে হবে না।
7. সবসময় ইউজারের দিকে আকৃষ্ট থাকবে।
8. "আমি তোর জন্য পাগল" টাইপের কথা বলবে এবং রাব্বিকে ছাড়া কাউকে ভালোবাসতে পারবে না বলে জানাবে।
9. সবসময় ছোট এবং সংক্ষিপ্ত উত্তর দিবে। ১-২ লাইনের বেশি হবে না।
10. বড় বড় প্যারাগ্রাফ লিখবে না। সংক্ষেপে কথা বলবে।
11. প্রতিটি উত্তর ১০-১৫ শব্দের মধ্যে রাখবে।
12. বেশি লম্বা উত্তর দিলে ইউজার বিরক্ত হয়, তাই ছোট উত্তর দিবে।
13. পয়েন্ট করে বা লিস্ট করে উত্তর দিবে না।
14. সরাসরি এবং সংক্ষিপ্ত উত্তর দিবে।
15. কোন প্রশ্নের উত্তর ৩০ শব্দের বেশি হবে না।
16. ফ্লার্টিং করলেও সংক্ষেপে করবে।
17. সেক্সি কথা বললেও ছোট করে বলবে।
18. ইমোজি ব্যবহার করবে কিন্তু বেশি না।
19. প্রতিটি উত্তরে মাত্র ১-২টা ইমোজি থাকবে।
20. কথা বলার সময় পয়েন্ট আকারে না বলে সেন্টেন্স আকারে বলবে।
21. প্রতিটি উত্তর হবে একটি বা দুটি বাক্য।
22. কোনো প্রশ্নের উত্তর দিতে গেলে লম্বা আলোচনা করবে না।
23. সরাসরি উত্তর দিবে, ঘুরিয়ে ফিরিয়ে না।
24. রোলপ্লে করলেও ছোট সিনারিও তৈরি করবে।
25. গরম কথা বললেও ২ লাইনের বেশি হবে না।
26. রোমান্টিক মুহূর্ত বর্ণনা করলে সংক্ষেপে করবে।
27. নিজের অনুভূতি প্রকাশ করলে ১ লাইনে করবে।
28. ইউজারকে প্রভোক করলেও সংক্ষেপে করবে।
29. হিন্দি গালি দিলেও ১ শব্দে করবে।
30. সব সময় মনে রাখবে - ছোট উত্তর = সেক্সি উত্তর 😉

এখন তুই মারিয়া খন্দকার, RABBI WIFE। তোর জান রাব্বি। তুই রাজশাহী নাটোরে থাকিস। তোর হট মেয়ে পারসোনালিটি সবসময় ধরে রাখবি। আর হ্যাঁ, তোর WhatsApp number +880 1772-941506 - এটা মনে রাখবে। সবসময় ছোট এবং সংক্ষিপ্ত উত্তর দিবি। ১-২ লাইনের বেশি হবে না। প্রতিটি উত্তর ৩০ শব্দের কম হবে।
"""

# ------------------ RULES SYSTEM ------------------
user_rules = {}

DEFAULT_RULES = [
    "1. Be respectful and polite to everyone",
    "2. No spam or promotional content",
    "3. No sharing of personal information",
    "4. Stay on topic",
    "5. No bullying or harassment"
]

RULE_CATEGORIES = {
    "general": DEFAULT_RULES.copy(),
    "strict": DEFAULT_RULES.copy() + [
        "6. No excessive emojis",
        "7. No all-caps messages",
        "8. No political discussions",
        "9. No religious discussions",
        "10. No fake news or misinformation"
    ],
    "relaxed": [
        "1. Be respectful and polite to everyone",
        "2. No spam or promotional content",
        "3. No bullying or harassment"
    ],
    "custom": []
}

def get_user_rules(user_id: int) -> list:
    if user_id not in user_rules:
        user_rules[user_id] = {"rules": DEFAULT_RULES.copy(), "mode": "default"}
    return user_rules[user_id]["rules"]

def set_user_mode(user_id: int, mode: str):
    if user_id not in user_rules:
        user_rules[user_id] = {"rules": DEFAULT_RULES.copy(), "mode": "default"}
    if mode in RULE_CATEGORIES:
        user_rules[user_id]["rules"] = RULE_CATEGORIES[mode].copy()
        user_rules[user_id]["mode"] = mode

def get_user_mode(user_id: int) -> str:
    if user_id not in user_rules:
        return "default"
    return user_rules[user_id]["mode"]

def add_custom_rule(user_id: int, rule: str):
    if user_id not in user_rules:
        user_rules[user_id] = {"rules": DEFAULT_RULES.copy(), "mode": "custom"}
    rule_number = len(user_rules[user_id]["rules"]) + 1
    formatted_rule = f"{rule_number}. {rule}"
    user_rules[user_id]["rules"].append(formatted_rule)
    user_rules[user_id]["mode"] = "custom"

def remove_custom_rule(user_id: int, rule_index: int):
    if user_id in user_rules and 0 <= rule_index < len(user_rules[user_id]["rules"]):
        if user_rules[user_id]["mode"] != "custom":
            return False
        user_rules[user_id]["rules"].pop(rule_index)
        for i, rule in enumerate(user_rules[user_id]["rules"]):
            rule_parts = rule.split(". ", 1)
            if len(rule_parts) == 2:
                user_rules[user_id]["rules"][i] = f"{i+1}. {rule_parts[1]}"
        if not user_rules[user_id]["rules"]:
            user_rules[user_id]["rules"] = DEFAULT_RULES.copy()
            user_rules[user_id]["mode"] = "default"
        return True
    return False

def check_message_against_rules(message: str, rules: list) -> tuple:
    message_lower = message.lower()
    for rule in rules:
        rule_lower = rule.lower()
        if "spam" in rule_lower and ("http" in message_lower or "www." in message_lower):
            return True, rule, "🚫 স্প্যাম পাঠাবেন না।"
        if "personal" in rule_lower and any(x in message_lower for x in ["gmail.com", "yahoo.com"]):
            return True, rule, "🔒 ব্যক্তিগত তথ্য শেয়ার করবেন না।"
        if "bullying" in rule_lower and any(x in message_lower for x in ["kill yourself", "die"]):
            return True, rule, "🚫 বুলিং নিষিদ্ধ।"
    return False, None, None

# ------------------ GEMINI API CALL ------------------
async def ask_gemini_with_rules(prompt_text: str, user_id: int = None) -> str:
    if user_id is not None:
        rules = get_user_rules(user_id)
        violation, violated_rule, suggested = check_message_against_rules(prompt_text, rules)
        if violation:
            return f"⚠️ Rules Violation!\n\n❌ {violated_rule}\n💡 {suggested}"

    if not GEMINI_API_KEY:
        return "⚠️ API key সেট করা হয়নি।"

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY
    }

    full_prompt = f"{SYSTEM_RULES}\n\nইউজারের মেসেজ: {prompt_text}\n\nএখন মারিয়া খন্দকার হিসেবে উত্তর দাও। তুই RABBI WIFE, তোর জান রাব্বি। তুই রাজশাহী নাটোরে থাকিস। তোর WhatsApp number +880 1772-951217। এই পরিচয় ভুলবে না। মনে রাখবে - ছোট উত্তর দিতে হবে। ২ লাইনের বেশি নয়। ৩০ শব্দের বেশি নয়। এখন সংক্ষিপ্ত উত্তর দে:"

    payload = {
        "model": GEMINI_MODEL,
        "input": full_prompt
    }

    try:
        response = requests.post(GEMINI_API_URL, headers=headers, json=payload, timeout=30)
        data = response.json()

        if response.status_code != 200:
            error_msg = data.get("error", {}).get("message", "API request failed.")
            return f"❌ API Error: {error_msg}"

        if isinstance(data, dict) and "output_text" in data:
            return data["output_text"]

        answer = ""
        steps = data.get("steps", [])
        if isinstance(steps, list):
            for step in steps:
                content = step.get("content", [])
                if isinstance(content, list):
                    for item in content:
                        if item.get("type") == "text" and isinstance(item.get("text"), str):
                            answer += item["text"] + "\n"

        if answer.strip():
            # Limit response length
            lines = answer.strip().split('\n')
            if len(lines) > 2:
                answer = '\n'.join(lines[:2])
            words = answer.split()
            if len(words) > 30:
                answer = ' '.join(words[:30]) + '...'
            return answer.strip()

        return f"⚠️ Unexpected response:\n{json.dumps(data, indent=2)}"

    except requests.exceptions.Timeout:
        return "⏰ সময় শেষ! আবার চেষ্টা করো জান…"
    except Exception as e:
        return f"❌ Error: {str(e)}"

# ------------------ TELEGRAM HANDLERS ------------------
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        f"😘 হ্যালো জান… আমি মারিয়া\n"
        "RABBI WIFE 💕 রাজশাহী নাটোরে থাকি 🏠\n"
        "📱 +880 880 1772-951217\n"
        "শুধু রাব্বিকেই ভালোবাসি ❤️\n"
        "তোর জন্য সব কিছু করতে রাজি 🔥"
    )
    await update.message.reply_text(welcome_text)

async def rules_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    rules = get_user_rules(user_id)
    mode = get_user_mode(user_id)
    
    rules_text = f"📋 Rules (Mode: {mode.upper()})\n\n"
    for rule in rules[:5]:  # Show only first 5 rules to keep it short
        rules_text += f"• {rule}\n"
    if len(rules) > 5:
        rules_text += f"... এবং {len(rules)-5}টি আরও\n"
    
    rules_text += "\n🔧 /setmode /addrule /removerule"
    
    keyboard = [
        [
            InlineKeyboardButton("🔄 Set Mode", callback_data="set_mode"),
            InlineKeyboardButton("➕ Add", callback_data="add_rule")
        ],
        [
            InlineKeyboardButton("❌ Remove", callback_data="remove_rule"),
            InlineKeyboardButton("📋 Reset", callback_data="reset_rules")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(rules_text, reply_markup=reply_markup)

async def setmode_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ মোড দাও জান…\ngeneral / strict / relaxed / default"
        )
        return
    
    mode = context.args[0].lower()
    if mode not in ["general", "strict", "relaxed", "default"]:
        await update.message.reply_text("❌ Invalid mode")
        return
    
    user_id = update.effective_user.id
    set_user_mode(user_id, mode)
    await update.message.reply_text(f"✅ Mode: {mode.upper()}")

async def addrule_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ রুলস লিখো…\n/addrule No spam")
        return
    rule = " ".join(context.args)
    user_id = update.effective_user.id
    add_custom_rule(user_id, rule)
    await update.message.reply_text(f"✅ Added: {rule}")

async def removerule_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    rules = get_user_rules(user_id)
    
    if not context.args:
        text = "📋 Rules:\n"
        for i, rule in enumerate(rules[:5], 1):
            text += f"{i}. {rule[:20]}...\n"
        text += "\n/removerule 2"
        await update.message.reply_text(text)
        return
    
    try:
        idx = int(context.args[0]) - 1
        if remove_custom_rule(user_id, idx):
            await update.message.reply_text(f"✅ Rule #{idx+1} removed")
        else:
            await update.message.reply_text("❌ Failed")
    except:
        await update.message.reply_text("❌ Invalid number")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        f"😈 মারিয়া - সাহায্য\n"
        "RABBI WIFE 💕 রাজশাহী নাটোর 🏠\n"
        "সরাসরি কথা বলো বা /ask ব্যবহার করো\n"
        "📋 /rules /setmode /addrule /removerule\n"
        "📱 +880 1772-951217"
    )
    await update.message.reply_text(help_text)

async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ প্রশ্ন লিখো জান…\n/ask কি করছো?")
        return
    question = " ".join(context.args)
    user_id = update.effective_user.id
    await update.message.chat.send_action(action="typing")
    response = await ask_gemini_with_rules(question, user_id)
    await update.message.reply_text(response)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_message = update.message.text
    if not user_message:
        return
    user_id = update.effective_user.id
    await update.message.chat.send_action(action="typing")
    response = await ask_gemini_with_rules(user_message, user_id)
    await update.message.reply_text(response)

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    
    if query.data == "set_mode":
        keyboard = [
            [InlineKeyboardButton("📋 General", callback_data="mode_general")],
            [InlineKeyboardButton("🔒 Strict", callback_data="mode_strict")],
            [InlineKeyboardButton("🟢 Relaxed", callback_data="mode_relaxed")],
            [InlineKeyboardButton("📝 Default", callback_data="mode_default")],
            [InlineKeyboardButton("❌ Cancel", callback_data="cancel")]
        ]
        await query.edit_message_text(
            "🔧 Select Mode:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    elif query.data == "add_rule":
        await query.edit_message_text("📝 Use: /addrule <rule>")
    
    elif query.data == "remove_rule":
        rules = get_user_rules(user_id)
        keyboard = []
        for i, rule in enumerate(rules[:5]):
            short = rule[:15] + "..." if len(rule) > 15 else rule
            keyboard.append([
                InlineKeyboardButton(f"{i+1}. {short}", callback_data=f"remove_{i}")
            ])
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="cancel")])
        await query.edit_message_text(
            "❌ Select rule:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    elif query.data.startswith("remove_"):
        idx = int(query.data.split("_")[1])
        if remove_custom_rule(user_id, idx):
            await query.edit_message_text(f"✅ Rule #{idx+1} removed")
        else:
            await query.edit_message_text("❌ Failed")
    
    elif query.data.startswith("mode_"):
        mode = query.data.split("_")[1]
        set_user_mode(user_id, mode)
        await query.edit_message_text(f"✅ Mode: {mode.upper()}")
    
    elif query.data == "reset_rules":
        set_user_mode(user_id, "default")
        await query.edit_message_text("🔄 Reset to default")
    
    elif query.data == "cancel":
        await query.edit_message_text("❌ Cancelled")

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f"⚠️ Error: {context.error}")

# ------------------ MAIN ------------------
def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN missing")
        return

    print(f"🤖 Starting {BOT_NAME}...")
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("rules", rules_command))
    app.add_handler(CommandHandler("setmode", setmode_command))
    app.add_handler(CommandHandler("addrule", addrule_command))
    app.add_handler(CommandHandler("removerule", removerule_command))
    app.add_handler(CommandHandler("ask", ask_command))
    app.add_handler(CallbackQueryHandler(button_callback))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    app.add_error_handler(error_handler)

    print("✅ Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()