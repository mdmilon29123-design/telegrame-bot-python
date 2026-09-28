import os
import requests
from flask import Flask, request

app = Flask(__name__)

# =========================================================
# CONFIG — Railway Variables থেকে নেওয়া হবে
# =========================================================

VERIFY_TOKEN = os.environ["ctmtools999"]
PAGE_ACCESS_TOKEN = os.environ["EAAPzCchXRRIBSo0wBZCdZBpWWaMZAIatc8YA2rQVMqh5NP2M5RxQzqN6OSXjtdd3SJfeD95YHi3K44XG0umYBOYfBGsPHazMpOJlYgF0DPyOlsHNog4ChytnQzKseKCWJqKEchTub8kZAf1vaiXXXbVeouyEvNVQCmGTt9gOvzw9CefIfonQ7MSKpZBY873KmIr11pAZDZD"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

# Meta বর্তমানে যে Graph API version তোমার App-এর জন্য ব্যবহার করে
GRAPH_API_VERSION = os.environ.get(
    "GRAPH_API_VERSION",
    "v25.0"
)

GEMINI_MODEL = os.environ.get(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)


# =========================================================
# HOME
# =========================================================

@app.route("/", methods=["GET"])
def home():
    return "Facebook Messenger AI Bot is running!", 200


# =========================================================
# META WEBHOOK VERIFICATION
# =========================================================

@app.route("/webhook", methods=["GET"])
def verify_webhook():

    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200

    return "Verification failed", 403


# =========================================================
# RECEIVE FACEBOOK MESSENGER EVENT
# =========================================================

@app.route("/webhook", methods=["POST"])
def webhook():

    data = request.get_json(silent=True)

    if not data:
        return "No JSON", 400

    print("META EVENT:")
    print(data)

    if data.get("object") != "page":
        return "Not a Page event", 404

    for entry in data.get("entry", []):

        for event in entry.get("messaging", []):

            sender_id = event.get("sender", {}).get("id")
            message = event.get("message", {})

            text = message.get("text")

            if not sender_id or not text:
                continue

            print(f"USER {sender_id}: {text}")

            # -----------------------------
            # Generate Gemini AI response
            # -----------------------------

            reply = ask_gemini(text)

            # -----------------------------
            # Send Facebook reply
            # -----------------------------

            send_message(
                sender_id,
                reply
            )

    return "EVENT_RECEIVED", 200


# =========================================================
# GEMINI AI
# =========================================================

def ask_gemini(user_message):

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_MODEL}:generateContent"
    )

    params = {
        "key": GEMINI_API_KEY
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "You are a helpful Facebook Messenger chatbot. "
                            "Reply naturally and concisely.\n\n"
                            f"User message:\n{user_message}"
                        )
                    }
                ]
            }
        ]
    }

    try:

        response = requests.post(
            url,
            params=params,
            json=payload,
            timeout=30
        )

        print(
            "GEMINI:",
            response.status_code,
            response.text
        )

        response.raise_for_status()

        data = response.json()

        candidates = data.get("candidates", [])

        if not candidates:
            return "দুঃখিত, এখন উত্তর তৈরি করতে পারছি না।"

        parts = (
            candidates[0]
            .get("content", {})
            .get("parts", [])
        )

        if not parts:
            return "দুঃখিত, এখন উত্তর তৈরি করতে পারছি না।"

        return parts[0].get(
            "text",
            "দুঃখিত, উত্তর পাওয়া যায়নি।"
        )

    except Exception as e:

        print("GEMINI ERROR:", e)

        return (
            "দুঃখিত, AI service-এ এখন সমস্যা হচ্ছে। "
            "কিছুক্ষণ পরে আবার চেষ্টা করুন।"
        )


# =========================================================
# SEND MESSAGE TO FACEBOOK MESSENGER
# =========================================================

def send_message(recipient_id, message):

    url = (
        f"https://graph.facebook.com/"
        f"{GRAPH_API_VERSION}/me/messages"
    )

    params = {
        "access_token": PAGE_ACCESS_TOKEN
    }

    payload = {
        "recipient": {
            "id": recipient_id
        },
        "messaging_type": "RESPONSE",
        "message": {
            "text": message[:2000]
        }
    }

    try:

        response = requests.post(
            url,
            params=params,
            json=payload,
            timeout=20
        )

        print(
            "FACEBOOK SEND:",
            response.status_code,
            response.text
        )

    except Exception as e:

        print("FACEBOOK ERROR:", e)


# =========================================================
# RUN
# =========================================================

if __name__ == "__main__":

    port = int(
        os.environ.get("PORT", "8080")
    )

    print(
        f"Starting server on 0.0.0.0:{port}"
    )

    app.run(
        host="0.0.0.0",
        port=port
    )