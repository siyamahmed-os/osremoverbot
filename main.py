import logging
import os
import threading
from telegram import Update, MessageEntity
from telegram.ext import ApplicationBuilder, ContextTypes, TypeHandler
from urllib.parse import urlparse
from flask import Flask

# --- কনফিগারেশন ---
# টোকেনটি আমরা Render এর Environment Variable থেকে নেব।
# যদি লোকাল কম্পিউটারে রান করেন তবে এখানে সরাসরি টোকেন দিতে পারেন, 
# কিন্তু গিটহাবে আপলোড করার সময় ভেরিয়েবল ব্যবহার করাই উত্তম।
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8386489282:AAFaCRCmi05GPXEn9l0oYBzda3-VQg0YdGk")

WARNING_LIMIT = 2  # ২ মানে: ১ম বার ওয়ার্নিং, ২য় বার ব্যান

# অনুমোদিত ডোমেইন
ALLOWED_DOMAINS = [
    "osmanikhelafot.com",
    "osmanikhelafot.net",
    "premium.osmanikhelafot.com",
]

# অনুমোদিত টেলিগ্রাম চ্যানেল বা গ্রুপ
ALLOWED_TELEGRAM_CHANNELS = [
    "osmanikhelafott",
    "osmanikhelafotcom",
    "bangla_subtitlee"
]

# নিষিদ্ধ শব্দ
BAD_WORDS = [
    "মাদারচোদ", "মাদারবোর্ড", "কুত্তার বাচ্ছা", 
    "খানকির পোলা", "খনিকের ছেলে", "বাইনচোদ"
]

# এডমিনদের ইউজারনেম লিস্ট
ADMIN_USERNAMES = [
    "lalinhossain", "arif98101", "Siyam_Ahmed_OS", 
    "Ibne_sheikh01", "Rayhan_Patwari", "Asifjoarder2"
]

user_warnings = {}

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# --- Render Keep Alive (Web Server) ---
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running!"

def run_web_server():
    # Render env variable PORT বা ডিফল্ট 8080 ব্যবহার করবে
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# --- Bot Logic ---

async def check_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    
    if not message:
        return

    if message.is_automatic_forward:
        return

    user = message.from_user
    if not user:
        return

    chat_id = message.chat_id
    user_id = user.id
    user_mention = f'<a href="tg://user?id={user_id}">{user.first_name}</a>'

    is_admin = False
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
        if member.status in ['administrator', 'creator']:
            is_admin = True
    except Exception:
        pass

    full_text = (message.text or "") + " " + (message.caption or "")
    full_text_lower = full_text.lower()
    
    bot_username = context.bot.username.lower() if context.bot.username else ""
    
    admin_triggers = ["@admin", "এডমিন ভাই কি আছেন"]
    is_bot_mentioned = f"@{bot_username}" in full_text_lower
    
    if any(trigger in full_text_lower for trigger in admin_triggers) or is_bot_mentioned:
        admin_tags = " ".join([f"@{u}" for u in ADMIN_USERNAMES])
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"🔔 <b>Admin Alert!</b>\nUser: {user_mention} is calling for help.\n\nCC: {admin_tags}",
            parse_mode='HTML'
        )
        return

    if is_admin:
        return
        
    if message.text and message.text.startswith('/'):
        return

    violation_reason = None

    if not violation_reason:
        for word in BAD_WORDS:
            if word in full_text_lower:
                violation_reason = "Abusive Language (Gali)"
                break

    if not violation_reason and message.forward_origin:
        is_allowed_forward = False
        origin = message.forward_origin
        
        if origin.type == 'channel':
            if origin.chat and origin.chat.username:
                origin_username = origin.chat.username.lower()
                if origin_username in [ch.lower() for ch in ALLOWED_TELEGRAM_CHANNELS]:
                    is_allowed_forward = True
        
        if not is_allowed_forward:
            violation_reason = "Unauthorized Forward"

    if not violation_reason:
        entities_dict = message.parse_entities([MessageEntity.URL, MessageEntity.TEXT_LINK])
        caption_dict = message.parse_caption_entities([MessageEntity.URL, MessageEntity.TEXT_LINK])
        entities_dict.update(caption_dict)

        if entities_dict:
            for entity, text in entities_dict.items():
                url_to_check = text
                if entity.type == MessageEntity.TEXT_LINK:
                    url_to_check = entity.url

                if not url_to_check.startswith(('http://', 'https://')):
                    url_to_check = 'http://' + url_to_check
                
                try:
                    parsed_url = urlparse(url_to_check)
                    domain = parsed_url.netloc.lower()
                    path = parsed_url.path.lower()

                    if domain.startswith('www.'):
                        domain = domain[4:]

                    is_allowed = False
                    
                    if domain in ALLOWED_DOMAINS:
                        is_allowed = True
                    
                    if "telegram.me" in domain or "t.me" in domain:
                        clean_path = path.strip('/').lower()
                        for allowed_channel in ALLOWED_TELEGRAM_CHANNELS:
                            allowed_channel = allowed_channel.lower()
                            if clean_path == allowed_channel or clean_path.startswith(allowed_channel + "/"):
                                is_allowed = True
                                break

                    if not is_allowed:
                        violation_reason = "Unauthorized Link"
                        break
                except:
                    continue

    if violation_reason:
        print(f"Violation: {violation_reason} by {user.first_name}")
        
        try:
            await message.delete()
        except Exception as e:
            print(f"Delete Failed: {e}")

        current_warnings = user_warnings.get(user_id, 0) + 1
        user_warnings[user_id] = current_warnings

        if current_warnings >= WARNING_LIMIT:
            try:
                await context.bot.ban_chat_member(chat_id, user_id)
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"⛔ <b>BANNED:</b> {user_mention} has been banned due to repeated violations ({violation_reason}).",
                    parse_mode='HTML'
                )
                if user_id in user_warnings:
                    del user_warnings[user_id]
            except Exception:
                await context.bot.send_message(chat_id, text="Error: Bot needs Admin rights to BAN users.")
        else:
            msg_text = (
                f"❌ <b>{violation_reason} Removed!</b>\n"
                f"⚠️ Warning {current_warnings}/{WARNING_LIMIT} issued to {user_mention}\n"
                f"⛔ Next violation = BAN."
            )
            await context.bot.send_message(chat_id=chat_id, text=msg_text, parse_mode='HTML')

def main():
    # ওয়েব সার্ভার আলাদা থ্রেডে রান করা হচ্ছে
    threading.Thread(target=run_web_server).start()

    application = ApplicationBuilder().token(BOT_TOKEN).build()
    global_handler = TypeHandler(Update, check_content)
    application.add_handler(global_handler)
    print("Bot started polling...")
    application.run_polling()

if __name__ == '__main__':
    main()