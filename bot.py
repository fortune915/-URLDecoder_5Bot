import logging
import os
import uuid
from urllib.parse import unquote, unquote_plus, quote, quote_plus

from telegram import Update, InlineQueryResultArticle, InputTextMessageContent
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    InlineQueryHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN")

MAX_MESSAGE_LEN = 4000  # Telegram limit is 4096, leave headroom for formatting


def smart_decode(text: str) -> str:
    """
    Fully decode a percent-encoded (URL-encoded) string.
    Repeats decoding until the string stops changing, so it also
    handles double/triple-encoded text (e.g. %2520 -> %20 -> space).
    """
    current = text
    for _ in range(10):  # safety cap against pathological input
        decoded = unquote_plus(current)
        if decoded == current:
            break
        current = decoded
    return current


def smart_encode(text: str, plus_for_space: bool = True) -> str:
    """Percent-encode a plain string."""
    if plus_for_space:
        return quote_plus(text)
    return quote(text)


def truncate(text: str) -> str:
    if len(text) > MAX_MESSAGE_LEN:
        return text[:MAX_MESSAGE_LEN] + "\n\n… (truncated)"
    return text


def looks_encoded(text: str) -> bool:
    """Heuristic: does this text contain percent-encoding worth decoding?"""
    return "%" in text and any(
        text[i] == "%" and text[i + 1 : i + 3].isalnum() and len(text[i + 1 : i + 3]) == 2
        for i in range(len(text) - 2)
    )


# ---------- Command handlers ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Hi! I'm a URL Decoder/Encoder bot.\n\n"
        "• Send me any percent-encoded (URL-encoded) text or link and "
        "I'll decode it automatically.\n"
        "• Use /decode <text> or /encode <text> for explicit control.\n"
        "• You can also use me inline: type @URLDecoder_5Bot <text> "
        "in any chat.\n\n"
        "Send /help for more."
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*Commands*\n"
        "/decode `<text>` — decode percent-encoded text\n"
        "/encode `<text>` — percent-encode plain text\n"
        "/start — welcome message\n"
        "/help — this message\n\n"
        "You can also just paste any URL-encoded text or link directly "
        "and I'll decode it without a command. "
        "Inline mode: `@URLDecoder_5Bot your text here`",
        parse_mode=ParseMode.MARKDOWN,
    )


async def decode_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /decode <text>")
        return
    text = update.message.text.split(maxsplit=1)[1]
    result = smart_decode(text)
    await update.message.reply_text(truncate(result))


async def encode_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /encode <text>")
        return
    text = update.message.text.split(maxsplit=1)[1]
    result = smart_encode(text)
    await update.message.reply_text(truncate(result))


async def auto_handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle plain messages: auto-decode if they contain percent-encoding."""
    text = update.message.text
    if not text:
        return
    if looks_encoded(text):
        result = smart_decode(text)
        await update.message.reply_text(truncate(result))
    else:
        # Not encoded — offer to encode it instead, so the bot is always useful.
        result = smart_encode(text)
        await update.message.reply_text(
            f"No URL-encoding detected, so here's the encoded version:\n\n{truncate(result)}"
        )


# ---------- Inline mode ----------

async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.inline_query.query
    if not query:
        return

    decoded = smart_decode(query) if looks_encoded(query) else None
    encoded = smart_encode(query)

    results = []

    if decoded and decoded != query:
        results.append(
            InlineQueryResultArticle(
                id=str(uuid.uuid4()),
                title="Decoded",
                description=decoded[:100],
                input_message_content=InputTextMessageContent(truncate(decoded)),
            )
        )

    results.append(
        InlineQueryResultArticle(
            id=str(uuid.uuid4()),
            title="Encoded",
            description=encoded[:100],
            input_message_content=InputTextMessageContent(truncate(encoded)),
        )
    )

    await update.inline_query.answer(results, cache_time=1)


def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN environment variable is not set. "
            "Set it in your Railway project variables (or a local .env)."
        )

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("decode", decode_cmd))
    app.add_handler(CommandHandler("encode", encode_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_handle))
    app.add_handler(InlineQueryHandler(inline_query))

    logger.info("Bot starting (polling mode)...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
