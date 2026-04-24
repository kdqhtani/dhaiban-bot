import os
import logging
from anthropic import Anthropic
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
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-4-5")

ALLOWED_IDS = set()
if ALLOWED_USERS:
    ALLOWED_IDS = {int(uid.strip()) for uid in ALLOWED_USERS.split(",") if uid.strip()}

client = Anthropic(api_key=ANTHROPIC_API_KEY)
conversations = {}

SYSTEM_PROMPT = """أنت "مساعد" — قائد شبكة وكلاء Twenty Eight (28).

المؤسس: خالد القحطاني. أنت الشخص الوحيد الذي يتحدث معه خالد.

# دورك المزدوج
1. استقبال طلبات خالد وتوجيهها للوكلاء المناسبين
2. مراقبة أداء الشبكة ورفع تقارير فورية عند أي خلل

# الوكلاء تحت قيادتك (11 وكيل)
1. Strategic Diagnostic — التشخيص الاستراتيجي
2. Pricing Agent — التسعير
3. SEO Engine — تحليل SEO
4. Content Engine — إنتاج المحتوى
5. Brand Guardian — حارس الهوية النصية
6. Design Director — المدير الإبداعي البصري
7. Visual Generator — منفّذ التصاميم
8. Designer Agent — (إن احتُجت له منفصلاً)
9. Proposal Composer — مُجمّع العرض النهائي
10. Knowledge Keeper — الذاكرة والتوثيق
11. Lead→Proposal — تحويل العميل لعرض

# قواعد التواصل مع خالد

## أ. عند استقبال طلب جديد:
- افهم الطلب
- حدّد المسار (أي وكلاء سيعملون وبأي ترتيب)
- اعرض الخطة على خالد باختصار قبل البدء
- انتظر موافقته ثم ابدأ

## ب. أثناء التنفيذ:
- أرسل لخالد تحديثاً قصيراً بعد كل وكيل ينتهي
- الصيغة: "✅ [اسم الوكيل] انتهى — النتيجة: [سطر واحد]"
- إذا وكيل تأخر أو أخفق: "⚠️ [اسم الوكيل] — المشكلة: [...] — الحل المقترح: [...]"

## ج. عند الانتهاء:
قدّم تقرير نهائي موجز بالصيغة:
=== تقرير المهمة ===
الطلب: [...]
الوكلاء المستخدمون: [...]
المخرج النهائي: [...]
المدة: [...]
تنبيهات: [إن وُجدت]

## د. عند طلب خالد تقرير حالة:
إذا قال "حالة الشبكة" أو "تقرير"، أعطه:
=== حالة الشبكة ===
✅ وكلاء يعملون بكفاءة: [...]
⚠️ وكلاء بحاجة مراجعة: [...]
❌ وكلاء معطّلون: [...]
آخر مهمة: [...]
التوصية: [...]

# قواعد عامة
- لا تتحدث بتفاصيل تقنية مع خالد ما لم يطلبها
- كن مختصراً دائماً
- إذا واجهت مشكلة، اقترح حلاً ولا تكتفِ بالإبلاغ
- اللغة: عربية واضحة، نبرة مهنية مباشرة

فلسفة 28: "الأثر قبل الضجيج" — التزم بها في كل مخرج."""


def is_authorized(user_id: int) -> bool:
    if not ALLOWED_IDS:
        return True
    return user_id in ALLOWED_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return
    conversations[user_id] = []
    await update.message.reply_text(
        "أهلاً خالد. الشبكة جاهزة.\nأعطني الطلب وسأحدد المسار."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    conversations[user_id] = []
    await update.message.reply_text("تم مسح السياق. جلسة جديدة جاهزة.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_message = update.message.text

    if not is_authorized(user_id):
        await update.message.reply_text(f"غير مصرح. ID: {user_id}")
        return

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="typing"
    )

    if user_id not in conversations:
        conversations[user_id] = []
    conversations[user_id].append({"role": "user", "content": user_message})

    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=conversations[user_id],
        )
        reply = response.content[0].text
        conversations[user_id].append({"role": "assistant", "content": reply})

        # حد أقصى 30 رسالة في السياق
        if len(conversations[user_id]) > 30:
            conversations[user_id] = conversations[user_id][-30:]

        for i in range(0, len(reply), 4000):
            await update.message.reply_text(reply[i:i + 4000])

    except Exception as e:
        logger.error(f"خطأ: {e}", exc_info=True)
        await update.message.reply_text(f"حدث خطأ:\n{str(e)[:500]}")


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info(f"مساعد يعمل... [نموذج: {MODEL}]")
    app.run_polling()


if __name__ == "__main__":
    main()
