import os
import logging
from anthropic import Anthropic
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# إعداد السجلات
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# قراءة المفاتيح من متغيرات البيئة
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ALLOWED_USERS = os.environ.get("ALLOWED_USERS", "")  # أرقام آيدي مفصولة بفاصلة

# تحويل قائمة المستخدمين المسموح لهم
ALLOWED_IDS = set()
if ALLOWED_USERS:
    ALLOWED_IDS = {int(uid.strip()) for uid in ALLOWED_USERS.split(",") if uid.strip()}

# إنشاء عميل Anthropic
client = Anthropic(api_key=ANTHROPIC_API_KEY)

# حفظ سياق المحادثة لكل مستخدم
conversations = {}

SYSTEM_PROMPT = "أنت مساعد ذكي ومفيد. أجب بإيجاز ووضوح باللغة التي يستخدمها المستخدم."


def is_authorized(user_id: int) -> bool:
    """تحقق إذا كان المستخدم مسموح له"""
    if not ALLOWED_IDS:
        return True  # إذا لم تحدد قائمة، الكل مسموح
    return user_id in ALLOWED_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return
    conversations[user_id] = []
    await update.message.reply_text("مرحباً! أنا بوت مدعوم بـ Claude. أرسل أي سؤال.")


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    conversations[user_id] = []
    await update.message.reply_text("تم مسح سياق المحادثة.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_message = update.message.text

    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return

    # أظهر "جاري الكتابة..."
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    # أضف الرسالة إلى السياق
    if user_id not in conversations:
        conversations[user_id] = []
    conversations[user_id].append({"role": "user", "content": user_message})

    try:
        response = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=conversations[user_id]
        )
        reply = response.content[0].text
        conversations[user_id].append({"role": "assistant", "content": reply})

        # حد أقصى 20 رسالة في السياق لتوفير التكلفة
        if len(conversations[user_id]) > 20:
            conversations[user_id] = conversations[user_id][-20:]

        # تيليجرام يحد الرسالة بـ 4096 حرف
        for i in range(0, len(reply), 4000):
            await update.message.reply_text(reply[i:i+4000])

    except Exception as e:
        logger.error(f"خطأ: {e}")
        await update.message.reply_text(f"حدث خطأ: {str(e)[:200]}")


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("البوت يعمل...")
    app.run_polling()


if __name__ == "__main__":
    main()

