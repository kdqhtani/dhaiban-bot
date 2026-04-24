import os
import logging
import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ALLOWED_USERS = os.environ.get("ALLOWED_USERS", "")
AGENT_ID = os.environ.get("AGENT_ID", "agent_011CaBznD5yVuiMNEXqRCftQ")

ALLOWED_IDS = set()
if ALLOWED_USERS:
    ALLOWED_IDS = {int(uid.strip()) for uid in ALLOWED_USERS.split(",") if uid.strip()}

# جلسات المستخدمين
user_sessions = {}

# API base
API_BASE = "https://api.anthropic.com/v1"
HEADERS = {
    "x-api-key": ANTHROPIC_API_KEY,
    "anthropic-version": "2023-06-01",
    "anthropic-beta": "agents-2025-06-01",
    "content-type": "application/json",
}


def is_authorized(user_id: int) -> bool:
    if not ALLOWED_IDS:
        return True
    return user_id in ALLOWED_IDS


async def create_session():
    """أنشئ جلسة جديدة مع Agent"""
    async with httpx.AsyncClient(timeout=60.0) as http:
        r = await http.post(
            f"{API_BASE}/agents/{AGENT_ID}/sessions",
            headers=HEADERS,
            json={},
        )
        r.raise_for_status()
        return r.json()


async def send_to_agent(session_id: str, message: str):
    """أرسل رسالة داخل جلسة"""
    async with httpx.AsyncClient(timeout=180.0) as http:
        r = await http.post(
            f"{API_BASE}/agents/{AGENT_ID}/sessions/{session_id}/messages",
            headers=HEADERS,
            json={
                "input": [{"type": "text", "text": message}],
            },
        )
        r.raise_for_status()
        return r.json()


def extract_text(response: dict) -> str:
    """استخراج النص من رد الوكيل"""
    text = ""
    output = response.get("output") or response.get("content") or []
    for block in output:
        if isinstance(block, dict):
            if block.get("type") == "text":
                text += block.get("text", "")
            elif "text" in block:
                text += block["text"]
    # محاولة إضافية إذا كانت البنية مختلفة
    if not text and "messages" in response:
        for m in response["messages"]:
            for c in m.get("content", []):
                if isinstance(c, dict) and c.get("type") == "text":
                    text += c.get("text", "")
    return text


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
        session_id = user_sessions.get(user_id)
        if not session_id:
            session = await create_session()
            session_id = session.get("id") or session.get("session_id")
            if not session_id:
                raise RuntimeError(f"لم يتم إنشاء جلسة. الرد: {session}")
            user_sessions[user_id] = session_id
            logger.info(f"جلسة جديدة للمستخدم {user_id}: {session_id}")

        response = await send_to_agent(session_id, user_message)
        logger.info(f"رد الوكيل: {str(response)[:500]}")

        reply_text = extract_text(response)
        if not reply_text.strip():
            reply_text = "(الوكيل رد لكن بدون نص مرئي. قد يكون استدعى أداة داخلية.)"

        for i in range(0, len(reply_text), 4000):
            await update.message.reply_text(reply_text[i:i + 4000])

    except httpx.HTTPStatusError as e:
        err = f"HTTP {e.response.status_code}: {e.response.text[:400]}"
        logger.error(err)
        await update.message.reply_text(f"خطأ من API:\n{err[:500]}")
        # إعادة الجلسة إذا كان الخطأ بسببها
        user_sessions.pop(user_id, None)
    except Exception as e:
        logger.error(f"خطأ: {e}", exc_info=True)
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
