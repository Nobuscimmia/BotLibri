"""book_requests_manager.py
/request flow for manga, comics and books.
Mirrors requests_manager.py but uses book_api instead of tmdb.
"""
import logging
import uuid
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

import config
import book_api
import book_manager
import db

logger = logging.getLogger(__name__)

# ConversationHandler states
CHOOSE_SOURCE, REQUEST_TITLE, REQUEST_PICK = range(10, 13)

_SEARCH_CTX: dict = {}   # token -> context dict


# ── Helpers ───────────────────────────────────────────────────────────────────

def _source_label(source: str) -> str:
    return {"manga": "📖 Manga", "comic": "🦸 Fumetto/Comic", "book": "📚 Libro"}.get(source, source)


def _is_admin(update: Update) -> bool:
    user = update.effective_user
    if user and int(user.id) == int(config.ADMIN_ID):
        return True
    msg = update.effective_message or update.message
    if not msg:
        return False
    chat_id = getattr(msg, "chat_id", None)
    if chat_id == config.ADMIN_ID:
        return True
    if chat_id == config.ADMIN_CHAT_ID and getattr(msg, "sender_chat", None) is not None:
        return True
    return False


def _schedule_delete(ctx, chat_id: int, message_id: int, delay: float = 0.0):
    async def _do():
        if delay > 0:
            await asyncio.sleep(delay)
        try:
            await ctx.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception:
            pass
    try:
        asyncio.create_task(_do())
    except Exception:
        pass


def _build_search_keyboard(token: str, source: str, page: int, total_pages: int, results: list):
    rows = []
    for item in results:
        label = f"{book_manager._source_emoji(source)} {item['title']} ({item['year']})"
        rows.append([InlineKeyboardButton(label[:60], callback_data=f"BREQ_{token}_{item['id']}")])
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"BRPAGE_{token}_{page - 1}"))
    if page < total_pages:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"BRPAGE_{token}_{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("❌ Annulla", callback_data=f"BRCANCEL_{token}")])
    return InlineKeyboardMarkup(rows)


def _build_admin_kb(req_id: int):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Approva",     callback_data=f"BAPPROVE_{req_id}"),
        InlineKeyboardButton("❌ Rifiuta",     callback_data=f"BREJECT_{req_id}"),
        InlineKeyboardButton("📦 Disponibile", callback_data=f"BAVAILABLE_{req_id}"),
    ]])


# ── /book_request entry ───────────────────────────────────────────────────────

async def book_request_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return -1
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📖 Manga",           callback_data="BTYPE_manga")],
        [InlineKeyboardButton("🦸 Fumetto / Comic", callback_data="BTYPE_comic")],
        [InlineKeyboardButton("📚 Libro",           callback_data="BTYPE_book")],
    ])
    await msg.reply_text("Cosa vuoi richiedere?", reply_markup=kb)
    return CHOOSE_SOURCE


async def book_choose_source(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    cq = update.callback_query
    if not cq:
        return -1
    await cq.answer()
    source = (cq.data or "").replace("BTYPE_", "")
    if source not in ("manga", "comic", "book"):
        return -1
    if ctx.user_data is None:
        ctx.user_data = {}
    ctx.user_data["book_source"] = source
    await cq.edit_message_text(f"Hai scelto: {_source_label(source)}\n\nScrivi il titolo da cercare:")
    return REQUEST_TITLE


async def book_request_title(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return REQUEST_TITLE
    query = (getattr(msg, "text", "") or "").strip()
    if not query:
        await msg.reply_text("Inserisci un titolo.")
        return REQUEST_TITLE
    source = (ctx.user_data or {}).get("book_source", "book")
    results, total_pages = await book_api.search_books_unified(ctx, query, source, page=1, per_page=5)
    if not results:
        await msg.reply_text("❌ Nessun risultato trovato. Riprova con un altro titolo.")
        return REQUEST_TITLE
    token = uuid.uuid4().hex[:8]
    _SEARCH_CTX[token] = {"query": query, "source": source, "page": 1, "total_pages": total_pages}
    kb = _build_search_keyboard(token, source, 1, total_pages, results)
    await msg.reply_text(f"Risultati per *{query}*:", reply_markup=kb, parse_mode="Markdown")
    return REQUEST_PICK


async def book_request_pick(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    cq = update.callback_query
    if not cq:
        return -1
    await cq.answer()
    data = cq.data or ""

    if data.startswith("BRCANCEL_"):
        token = data[9:]
        _SEARCH_CTX.pop(token, None)
        await cq.edit_message_text("❌ Richiesta annullata.")
        return -1

    if data.startswith("BRPAGE_"):
        parts = data.split("_")
        if len(parts) < 3:
            return REQUEST_PICK
        token = parts[1]
        page  = int(parts[2])
        sctx  = _SEARCH_CTX.get(token)
        if not sctx:
            await cq.edit_message_text("Sessione scaduta. Riavvia /book_request.")
            return -1
        results, total_pages = await book_api.search_books_unified(
            ctx, sctx["query"], sctx["source"], page=page, per_page=5)
        _SEARCH_CTX[token]["page"] = page
        kb = _build_search_keyboard(token, sctx["source"], page, total_pages, results)
        await cq.edit_message_reply_markup(reply_markup=kb)
        return REQUEST_PICK

    if data.startswith("BREQ_"):
        # format: BREQ_<token>_<item_id>
        rest   = data[5:]
        token  = rest[:8]
        item_id = rest[9:]   # skip token + underscore
        sctx   = _SEARCH_CTX.pop(token, {})
        source = sctx.get("source", "book")

        # Fetch details to get cover etc.
        item = await book_api.get_details_unified(ctx, item_id)
        if not item:
            await cq.edit_message_text("❌ Impossibile recuperare i dettagli.")
            return -1

        user   = cq.from_user
        conn   = ctx.application.bot_data["db"]
        book_manager.db_ensure_books_table(conn)

        # Save request in the shared requests table
        req_id = db.db_add_request(
            conn,
            user.id,
            user.full_name or user.username or "Anon",
            source,          # media_type field reused
            None,            # tmdb_id
            item["title"],
            item["year"],
            None,            # season
            None,            # imdb_id
        )

        await cq.edit_message_text(
            f"✅ Richiesta #{req_id} inviata!\n\n"
            f"{book_manager._source_emoji(source)} *{item['title']}* ({item['year']})",
            parse_mode="Markdown")

        # Notify admin
        caption = (
            f"🆕 Richiesta #{req_id}\n\n"
            f"{book_manager._source_emoji(source)} {item['title']} ({item['year']})\n"
            f"Tipo: {_source_label(source)}\n"
            f"Autore: {item.get('author', '–')}\n"
            f"Da: {user.full_name or user.username} (ID: {user.id})"
        )
        cover = item.get("cover_url")
        try:
            if cover:
                await ctx.bot.send_photo(
                    config.ADMIN_CHAT_ID, cover,
                    caption=caption, reply_markup=_build_admin_kb(req_id))
            else:
                await ctx.bot.send_message(
                    config.ADMIN_CHAT_ID, caption, reply_markup=_build_admin_kb(req_id))
        except Exception as e:
            logger.warning("Could not notify admin: %s", e)
        return -1

    return REQUEST_PICK


async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if msg:
        await msg.reply_text("Richiesta annullata.")
    return -1


# ── Admin callbacks: BAPPROVE_ / BREJECT_ / BAVAILABLE_ ──────────────────────

async def on_book_admin_action(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    cq = update.callback_query
    if not cq:
        return
    if not _is_admin(update):
        await cq.answer("Solo per admin.", show_alert=True)
        return
    await cq.answer()

    data   = cq.data or ""
    conn   = ctx.application.bot_data["db"]

    if data.startswith("BAPPROVE_"):
        req_id = int(data[9:])
        db.db_set_request_status(conn, req_id, "approved", cq.from_user.id)
        req = db.db_get_request(conn, req_id)
        if req:
            try:
                await ctx.bot.send_message(
                    req["user_id"],
                    f"✅ La tua richiesta #{req_id} *{req['title']}* è stata approvata!",
                    parse_mode="Markdown")
            except Exception:
                pass
        await cq.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("📦 Disponibile", callback_data=f"BAVAILABLE_{req_id}"),
        ]]))

    elif data.startswith("BREJECT_"):
        req_id = int(data[8:])
        db.db_set_request_status(conn, req_id, "rejected", cq.from_user.id)
        req = db.db_get_request(conn, req_id)
        if req:
            try:
                await ctx.bot.send_message(
                    req["user_id"],
                    f"❌ La tua richiesta #{req_id} *{req['title']}* è stata rifiutata.",
                    parse_mode="Markdown")
            except Exception:
                pass
        await cq.edit_message_reply_markup(reply_markup=None)

    elif data.startswith("BAVAILABLE_"):
        req_id = int(data[11:])
        db.db_set_request_status(conn, req_id, "available", cq.from_user.id)
        req = db.db_get_request(conn, req_id)
        if req:
            try:
                await ctx.bot.send_message(
                    req["user_id"],
                    f"📦 La tua richiesta #{req_id} *{req['title']}* è ora disponibile!",
                    parse_mode="Markdown")
            except Exception:
                pass
        await cq.edit_message_reply_markup(reply_markup=None)


# ── /cerca in book channels ───────────────────────────────────────────────────

async def book_search_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Manual /cerca reply in book channels."""
    msg = update.effective_message or update.message
    if not msg:
        return

    _schedule_delete(ctx, msg.chat_id, msg.message_id, delay=0.6)

    rep = getattr(msg, "reply_to_message", None)
    if not rep or msg.chat_id not in config.BOOK_CHANNELS:
        sent = await msg.reply_text("Usa /cerca in reply a un file nei canali manga/comic/libri.")
        _schedule_delete(ctx, sent.chat_id, sent.message_id, delay=8.0)
        return

    has_media = bool(getattr(rep, "document", None) or getattr(rep, "video", None))
    if not has_media:
        sent = await msg.reply_text("Rispondi a un file.")
        _schedule_delete(ctx, sent.chat_id, sent.message_id, delay=6.0)
        return

    fn = (getattr(rep.document, "file_name", None) if rep.document else None) or ""
    raw = (getattr(msg, "text", "") or "").split(" ", 1)
    term = raw[1].strip() if len(raw) >= 2 else ""
    if not term and fn:
        term = book_manager.clean_book_filename(fn)

    source = book_manager.detect_source_from_channel(msg.chat_id)
    volume, chapter = book_manager.extract_volume_chapter(fn)
    results, total_pages = await book_api.search_books_unified(ctx, term, source, page=1, per_page=5)

    if not results:
        sent = await msg.reply_text(f"❌ Nessun risultato per *{term}*", parse_mode="Markdown")
        _schedule_delete(ctx, sent.chat_id, sent.message_id, delay=8.0)
        return

    token = uuid.uuid4().hex[:8]
    _SEARCH_CTX[token] = {
        "query": term, "source": source, "page": 1, "total_pages": total_pages,
        "chat_id": msg.chat_id, "file_msg_id": rep.message_id,
        "volume": volume, "chapter": chapter,
        "requester_id": update.effective_user.id if update.effective_user else None,
    }
    kb = _build_search_keyboard(token, source, 1, total_pages, results)
    await msg.reply_text(f"Seleziona *{term}*:", reply_markup=kb, parse_mode="Markdown")


async def on_book_search_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Handle book /cerca selection (SCB_ prefix)."""
    cq = update.callback_query
    if not cq:
        return
    await cq.answer()
    data = cq.data or ""

    if data.startswith("BRCANCEL_"):
        token = data[9:]
        _SEARCH_CTX.pop(token, None)
        try:
            await cq.message.edit_text("❌ Ricerca annullata.")
            _schedule_delete(ctx, cq.message.chat_id, cq.message.message_id, delay=2.0)
        except Exception:
            pass
        return

    if data.startswith("BRPAGE_"):
        parts = data.split("_")
        if len(parts) < 3:
            return
        token = parts[1]
        page  = int(parts[2])
        sctx  = _SEARCH_CTX.get(token)
        if not sctx:
            await cq.message.edit_text("Sessione scaduta.")
            return
        results, tp = await book_api.search_books_unified(ctx, sctx["query"], sctx["source"], page=page, per_page=5)
        _SEARCH_CTX[token]["page"] = page
        kb = _build_search_keyboard(token, sctx["source"], page, tp, results)
        await cq.message.edit_reply_markup(reply_markup=kb)
        return

    if data.startswith("BREQ_"):
        rest    = data[5:]
        token   = rest[:8]
        item_id = rest[9:]
        sctx    = _SEARCH_CTX.pop(token, None)
        if not sctx or "file_msg_id" not in sctx:
            # This is a /book_request pick, not a /cerca pick — ignore here
            return

        req_uid = sctx.get("requester_id")
        if req_uid and cq.from_user and cq.from_user.id != req_uid and cq.from_user.id != config.ADMIN_ID:
            await cq.answer("Solo chi ha avviato /cerca può selezionare.", show_alert=True)
            return

        item = await book_api.get_details_unified(ctx, item_id)
        if not item:
            await cq.message.edit_text("❌ Dettagli non disponibili.")
            return

        channel_id  = sctx["chat_id"]
        file_msg_id = sctx["file_msg_id"]
        volume      = sctx.get("volume")
        chapter     = sctx.get("chapter")
        conn        = ctx.application.bot_data["db"]
        book_manager.db_ensure_books_table(conn)

        try:
            poster_msg_id = await book_manager.send_book_card(
                ctx, conn, channel_id, file_msg_id, item, volume, chapter)
            if poster_msg_id:
                await asyncio.sleep(2.0)
                vol_label = f"Vol.{volume:02d}" if volume else ""
                ch_label  = f" Ch.{chapter:03d}" if chapter else ""
                fc = f"{book_manager._source_emoji(item['source'])} *{item['title']}* {vol_label}{ch_label}".strip()
                await book_manager.link_file_under_poster(ctx, channel_id, file_msg_id, poster_msg_id, fc)
                book_manager.db_upsert_book(
                    conn, item["source"], str(item["raw_id"]), channel_id,
                    item["title"], item["author"], item["year"],
                    volume, chapter, poster_msg_id, file_msg_id)

            await cq.message.edit_text("✅ Associazione completata.")
            _schedule_delete(ctx, cq.message.chat_id, cq.message.message_id, delay=2.0)
        except Exception as e:
            logger.exception("book /cerca association error: %s", e)
            try:
                await cq.message.reply_text(f"⚠️ Errore: {e}")
            except Exception:
                pass
