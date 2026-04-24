import os
import logging
from anthropic import Anthropic
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# إعدادات السجلات
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# قراءة المتغيرات من البيئة
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ALLOWED_USERS = os.environ.get("ALLOWED_USERS", "")
AGENT_ID = os.environ.get("AGENT_ID", "agent_011CaBznD5yVuiMNEXqRCftQ")

# قائمة المسموح لهم
ALLOWED_IDS = set()
if ALLOWED_USERS:
    ALLOWED_IDS = {int(uid.strip()) for uid in ALLOWED_USERS.split(",") if uid.strip()}

# عميل Anthropic
client = Anthropic(api_key=ANTHROPIC_API_KEY)

# حفظ sessions لكل مستخدم (session مستقلة لكل محادثة)
user_sessions = {}


def is_authorized(user_id: int) -> bool:
    if not ALLOWED_IDS:
        return True
    return user_id in ALLOWED_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return
    user_sessions.pop(user_id, None)
    await update.message.reply_text(
        "مرحباً! أنا مساعدك (Orchestrator) من فريق Twenty Eight.\n"
        "أرسل لي أي طلب وسأنسّقه مع الفريق المناسب."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_sessions.pop(user_id, None)
    await update.message.reply_text("تم بدء جلسة جديدة.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_message = update.message.text

    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="typing"
    )

    try:
        # إذا فيه session قديمة نستخدمها، وإلا ننشئ جديدة
        session_id = user_sessions.get(user_id)

        if session_id:
            # أرسل رسالة داخل session موجودة
            response = client.beta.agents.sessions.messages.create(
                session_id=session_id,
                agent_id=AGENT_ID,
                input=[{"type": "text", "text": user_message}],
            )
        else:
            # أنشئ session جديدة
            session = client.beta.agents.sessions.create(agent_id=AGENT_ID)
            session_id = session.id
            user_sessions[user_id] = session_id
            response = client.beta.agents.sessions.messages.create(
                session_id=session_id,
                agent_id=AGENT_ID,
                input=[{"type": "text", "text": user_message}],
            )

        # استخراج النص من الرد
        reply_text = ""
        for block in response.output:
            if hasattr(block, "text"):
                reply_text += block.text
            elif isinstance(block, dict) and block.get("type") == "text":
                reply_text += block.get("text", "")

        if not reply_text.strip():
            reply_text = "(الوكيل لم يرد بنص — ربما استدعى أداة داخلية فقط.)"

        # إرسال الرد (تيليجرام يحد 4096 حرف)
        for i in range(0, len(reply_text), 4000):
            await update.message.reply_text(reply_text[i:i + 4000])

    except Exception as e:
        logger.error(f"خطأ: {e}")
        await update.message.reply_text(f"حدث خطأ:\n{str(e)[:500]}")


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("البوت (Orchestrator) يعمل...")
    app.run_polling()


if __name__ == "__main__":
    main()
