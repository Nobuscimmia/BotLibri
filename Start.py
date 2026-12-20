"""Entry point — Bot Libri (manga · comics · libri/ebook).
Bot autonomo, indipendente dal bot film/serie.
Run: python Start.py
"""

import os
import sys
import subprocess


def _python_is_runnable(exe_path: str) -> bool:
    try:
        proc = subprocess.run(
            [exe_path, "-c", "import sys; print(sys.version_info[0])"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=5, check=False)
        return proc.returncode == 0
    except Exception:
        return False


def _ensure_venv():
    base       = os.path.dirname(__file__)
    cur_python = os.path.abspath(sys.executable)
    if sys.platform.startswith("win"):
        candidates = [
            os.path.abspath(os.path.join(base, ".venv",   "Scripts", "python.exe")),
            os.path.abspath(os.path.join(base, "testenv", "Scripts", "python.exe")),
        ]
    else:
        candidates = [
            os.path.abspath(os.path.join(base, ".venv",   "bin", "python")),
            os.path.abspath(os.path.join(base, "testenv", "bin", "python")),
        ]
    for venv_python in candidates:
        try:
            if not os.path.exists(venv_python):
                continue
            if os.path.normcase(cur_python) == os.path.normcase(venv_python):
                return
            if _python_is_runnable(venv_python):
                os.execv(venv_python, [venv_python] + sys.argv)
        except Exception:
            continue


_ensure_venv()


def _pause(msg="Press Enter to exit..."):
    try:
        if not sys.stdin or not sys.stdin.isatty():
            input(msg)
    except Exception:
        pass


def _write_traceback_file(filename="error.log"):
    try:
        import traceback, datetime
        tb   = traceback.format_exc()
        path = os.path.join(os.path.dirname(__file__), filename)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"=== {datetime.datetime.now().isoformat()} ===\n")
            f.write(tb)
            f.write("\n")
    except Exception:
        pass


import logging
from telegram.ext import (
    ApplicationBuilder, MessageHandler, CallbackQueryHandler,
    CommandHandler, ConversationHandler, filters,
)

import config
import db
import book_manager
import book_requests_manager

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
# httpx scrive nel log gli indirizzi completi, token del bot compreso
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


async def global_catch_all(update, ctx):
    msg = update.effective_message
    if not msg:
        return

    logger.info("catch_all: chat_id=%s doc=%s vid=%s txt=%s",
                msg.chat_id,
                bool(getattr(msg, "document", None)),
                bool(getattr(msg, "video", None)),
                (msg.text or "")[:40])

    txt = (msg.text or "").strip().lower()

    # /cerca in book channels
    if txt.startswith("/cerca") and msg.chat_id in config.BOOK_CHANNELS:
        await book_requests_manager.book_search_cmd(update, ctx)
        return

    # file uploads in book channels
    if msg.chat_id in config.BOOK_CHANNELS:
        await book_manager.handle_file_message(ctx, msg)


def main():
    conn = db.db_connect(config.DB_PATH)

    builder = ApplicationBuilder().token(config.TOKEN)
    try:
        from telegram.ext import AIORateLimiter
        builder = builder.rate_limiter(AIORateLimiter())
        logger.info("Rate limiter enabled")
    except Exception:
        pass

    async def post_init(app_obj):
        try:
            import httpx
            app_obj.bot_data["http"] = httpx.AsyncClient(
                headers={"User-Agent": "bot-libri/1.0"},
                timeout=httpx.Timeout(15.0))
            logger.info("httpx client started")
        except Exception:
            app_obj.bot_data["http"] = None

    builder = builder.post_init(post_init)
    app     = builder.build()
    app.bot_data["db"] = conn

    # Vote callbacks
    app.add_handler(CallbackQueryHandler(
        book_manager.on_book_vote, pattern=r"^(?:BVOTE_|BVINFO_)"))

    # Admin action callbacks
    app.add_handler(CallbackQueryHandler(
        book_requests_manager.on_book_admin_action,
        pattern=r"^(?:BAPPROVE_|BREJECT_|BAVAILABLE_)"))

    # /book_request ConversationHandler
    # (prima di /cerca: usano gli stessi prefissi BREQ_/BRPAGE_/BRCANCEL_)
    conv_book = ConversationHandler(
        entry_points=[CommandHandler("book_request", book_requests_manager.book_request_start)],
        states={
            book_requests_manager.CHOOSE_SOURCE: [
                CallbackQueryHandler(
                    book_requests_manager.book_choose_source,
                    pattern=r"^BTYPE_(manga|comic|book)$")],
            book_requests_manager.REQUEST_TITLE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    book_requests_manager.book_request_title)],
            book_requests_manager.REQUEST_PICK: [
                CallbackQueryHandler(
                    book_requests_manager.book_request_pick,
                    pattern=r"^(BREQ_|BRPAGE_|BRCANCEL_)")],
        },
        fallbacks=[CommandHandler("cancel", book_requests_manager.cancel)],
        per_message=False,
    )
    app.add_handler(conv_book)

    # /cerca callback (selezione manuale)
    app.add_handler(CallbackQueryHandler(
        book_requests_manager.on_book_search_callback,
        pattern=r"^(?:BREQ_|BRPAGE_|BRCANCEL_)"))

    # Comandi base
    async def start_cmd(update, ctx):
        msg = update.message
        if not msg:
            return
        await msg.reply_text(
            "👋 Benvenuto nel Bot Libri!\n\n"
            "📖 /book_request — Richiedi manga, fumetto o libro\n"
            "📋 /mie_richieste — Le tue richieste\n"
            "❓ /help — Lista comandi")

    async def help_cmd(update, ctx):
        chat = update.effective_chat
        if not chat:
            return
        text = (
            "📚 *Bot Libri — Comandi*\n\n"
            "*Utente (DM):*\n"
            "/book\\_request — Richiedi manga, fumetto o libro\n"
            "/mie\\_richieste — Le tue richieste\n\n"
            "*Canale (reply a un file):*\n"
            "/cerca — Ricerca automatica dal nome file\n"
            "/cerca <titolo> — Ricerca manuale\n\n"
            "*Admin:*\n"
            "/admin — Gestione richieste in attesa\n"
            "/stats — Statistiche database\n"
            "/cleanup — Pulizia richieste vecchie"
        )
        await ctx.bot.send_message(chat.id, text, parse_mode="Markdown")

    async def my_requests_cmd(update, ctx):
        user = update.effective_user
        msg  = update.message
        if not user or not msg:
            return
        conn2 = ctx.application.bot_data["db"]
        rows  = db.db_user_requests(conn2, user.id)
        if not rows:
            await msg.reply_text("Non hai ancora fatto nessuna richiesta.")
            return
        status_emoji = {
            "pending": "⏳", "approved": "✅",
            "available": "📦", "rejected": "❌", "not_found": "❌"
        }
        lines = ["📋 *Le tue richieste:*\n"]
        for r in rows:
            e  = status_emoji.get(r["status"], "❓")
            mt = r["media_type"] or "–"
            lines.append(f"{e} *{r['title']}* ({r['year'] or '–'}) — {mt.upper()}")
        await msg.reply_text("\n".join(lines), parse_mode="Markdown")

    async def stats_cmd(update, ctx):
        msg   = update.effective_message or update.message
        conn2 = ctx.application.bot_data["db"]
        book_manager.db_ensure_books_table(conn2)
        total   = conn2.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        manga   = conn2.execute("SELECT COUNT(*) FROM books WHERE source='manga'").fetchone()[0]
        comics  = conn2.execute("SELECT COUNT(*) FROM books WHERE source='comic'").fetchone()[0]
        libri   = conn2.execute("SELECT COUNT(*) FROM books WHERE source='book'").fetchone()[0]
        req_tot = conn2.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        req_pnd = conn2.execute("SELECT COUNT(*) FROM requests WHERE status='pending'").fetchone()[0]
        if msg:
            await msg.reply_text(
                f"📊 *Statistiche Bot Libri*\n\n"
                f"📦 Totale contenuti: {total}\n"
                f"  📖 Manga: {manga}\n"
                f"  🦸 Comics: {comics}\n"
                f"  📚 Libri: {libri}\n\n"
                f"📨 Richieste totali: {req_tot}\n"
                f"  ⏳ In attesa: {req_pnd}",
                parse_mode="Markdown")

    async def cleanup_cmd(update, ctx):
        msg   = update.effective_message or update.message
        user  = update.effective_user
        if not user or int(user.id) != int(config.ADMIN_ID):
            if msg:
                await msg.reply_text("Solo per admin.")
            return
        conn2   = ctx.application.bot_data["db"]
        deleted = db.db_cleanup_old(conn2, days=180)
        if msg:
            await msg.reply_text(f"Pulizia completata: {deleted} richieste eliminate.")

    async def admin_cmd(update, ctx):
        msg   = update.effective_message or update.message
        user  = update.effective_user
        if not user or int(user.id) != int(config.ADMIN_ID):
            if msg:
                await msg.reply_text("Solo per admin.")
            return
        conn2 = ctx.application.bot_data["db"]
        rows  = db.db_pending(conn2)
        if not rows:
            if msg:
                await msg.reply_text("Nessuna richiesta in attesa.")
            return
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        src_emoji = {"manga": "📖", "comic": "🦸", "book": "📚"}
        kb_rows = [
            [InlineKeyboardButton(
                f"{src_emoji.get(r['media_type'], '📄')} #{r['id']} {r['title']} ({r['year'] or '–'})",
                callback_data=f"BAPPROVE_{r['id']}")]
            for r in rows
        ]
        if msg:
            await msg.reply_text(
                "📋 Richieste in attesa:",
                reply_markup=InlineKeyboardMarkup(kb_rows))

    app.add_handler(CommandHandler("start",         start_cmd))
    app.add_handler(CommandHandler("help",          help_cmd))
    app.add_handler(CommandHandler("mie_richieste", my_requests_cmd))
    app.add_handler(CommandHandler("stats",         stats_cmd))
    app.add_handler(CommandHandler("cleanup",       cleanup_cmd))
    app.add_handler(CommandHandler("admin",         admin_cmd))
    app.add_handler(CommandHandler("cerca",         book_requests_manager.book_search_cmd))

    # Catch-all (deve essere ultimo)
    app.add_handler(MessageHandler(filters.ALL, global_catch_all))

    logger.info("Bot Libri avviato — canali: manga=%s comics=%s libri=%s",
                config.CHANNEL_MANGA, config.CHANNEL_COMICS, config.CHANNEL_LIBRI)
    try:
        app.run_polling()
    except Exception as e:
        logger.exception("Errore non gestito: %s", e)
        _write_traceback_file()
        _pause("Bot fermato per errore. Premi Enter per uscire...")
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        _write_traceback_file()
        _pause("Bot fermato per errore. Premi Enter per uscire...")
        raise
    else:
        _pause("Bot fermato. Premi Enter per uscire...")
