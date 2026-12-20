"""book_manager.py
Handles file uploads in CHANNEL_MANGA, CHANNEL_COMICS, CHANNEL_LIBRI.
Mirrors the structure of film_manager.py / series_manager.py but uses
Jikan, Comic Vine and Google Books instead of TMDb.
"""

import re
import logging
import asyncio
from pathlib import Path
from unidecode import unidecode
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import config
import book_api
import db

logger = logging.getLogger(__name__)

# ── In-memory state ───────────────────────────────────────────────────────────
POSTERS: dict = {}           # (channel_id, item_id) -> poster_msg_id

# ── Queue (one shared queue, two workers) ─────────────────────────────────────
_queue: asyncio.Queue | None = None
_worker_tasks: list = []
NUM_WORKERS   = 2
MAX_RETRIES   = 5
RETRY_DELAY   = 3.0
INTER_DELAY   = 1.2


# ─────────────────────────────────────────────────────────────────────────────
# Filename helpers
# ─────────────────────────────────────────────────────────────────────────────

# Supported extensions
BOOK_EXTENSIONS = {".cbz", ".cbr", ".cb7", ".cbt", ".pdf", ".epub",
                   ".mobi", ".azw3", ".djvu", ".zip", ".rar"}

def is_book_file(filename: str) -> bool:
    return Path(filename or "").suffix.lower() in BOOK_EXTENSIONS


def detect_source_from_channel(channel_id: int) -> str:
    """Return 'manga' | 'comic' | 'book' based on channel."""
    if channel_id == config.CHANNEL_MANGA:
        return "manga"
    if channel_id == config.CHANNEL_COMICS:
        return "comic"
    return "book"


def extract_volume_chapter(text: str):
    """Return (volume, chapter) or (None, None).
    Handles patterns like:
      Vol.3, Vol 03, Volume 3, Tome 5, #045, Ch.012, Chapter 7
    """
    s = unidecode((text or "").lower())
    s = re.sub(r"[\[\]\(\)\{\}]", " ", s)

    # volume patterns
    vol_m = re.search(
        r"(?:vol(?:ume)?|tome|tomo|band|tankob)[\s._-]*(\d{1,4})", s)
    vol = int(vol_m.group(1)) if vol_m else None

    # chapter / issue patterns
    ch_m = re.search(
        r"(?:ch(?:apter|ap)?|issue|ep(?:isode)?|#|num|n\.)[\s._-]*(\d{1,4})", s)
    ch = int(ch_m.group(1)) if ch_m else None

    # bare leading number e.g. "001 - Title.cbz"
    if vol is None and ch is None:
        bare = re.match(r"^(\d{1,4})[._\s\-]", s)
        if bare:
            ch = int(bare.group(1))

    return vol, ch


def clean_book_filename(name: str) -> str:
    """Strip metadata tokens and return a clean search-friendly title."""
    s = unidecode(name or "")
    # remove extension
    s = re.sub(r"\.[a-z0-9]{2,5}$", "", s, flags=re.IGNORECASE)
    s_lower = s.lower()
    # strip volume/chapter info
    s = re.sub(r"(?i)(vol(?:ume)?|tome|tomo|band)[\s._-]*\d+", " ", s)
    s = re.sub(r"(?i)(ch(?:apter|ap)?|issue|#|num)[\s._-]*\d+", " ", s)
    # strip quality / format tags
    s = re.sub(
        r"(?i)\b(digital|hd|scan|scanlation|raw|eng|ita|sub|dub|"
        r"webrip|retail|hq|lq|cbz|cbr|pdf|epub|mobi|omnibus|"
        r"1080p|720p|4k|x264|x265|hevc)\b", " ", s)
    # strip years
    s = re.sub(r"\b(19|20)\d{2}\b", "", s)
    # strip trailing bare numbers
    s = re.sub(r"[\s_\-]+\d{1,4}\s*$", "", s)
    # normalise separators
    s = re.sub(r"[._\-]+", " ", s)
    s = re.sub(r"[^A-Za-z0-9\s]", " ", s)
    words = [w for w in s.split() if len(w) > 0]
    title = " ".join(w.title() for w in words).strip()
    return title or Path(name or "").stem or "Sconosciuto"


# ─────────────────────────────────────────────────────────────────────────────
# Caption / keyboard builders
# ─────────────────────────────────────────────────────────────────────────────

def _source_emoji(source: str) -> str:
    return {"manga": "📖", "comic": "🦸", "book": "📚"}.get(source, "📄")


def format_book_caption(item: dict, volume: int | None = None, chapter: int | None = None) -> str:
    emoji  = _source_emoji(item["source"])
    title  = item.get("title") or "–"
    year   = item.get("year") or "–"
    author = item.get("author") or "–"
    desc   = (item.get("description") or "")[:300]
    genres = item.get("genres") or ""
    score  = item.get("score")
    status = item.get("status") or "–"
    vols   = item.get("volumes")
    score_str = f"⭐ {score:.1f}/10" if score else ""
    vol_str = ""
    if volume:
        vol_str = f" — Vol.{volume:02d}"
    if chapter:
        vol_str += f" Ch.{chapter:03d}"
    extra_lines = []
    if genres:
        extra_lines.append(f"🏷️ {genres[:80]}")
    if status and status != "–":
        extra_lines.append(f"📌 {status}")
    if vols:
        extra_lines.append(f"📦 Volumi: {vols}")
    extra = "\n".join(extra_lines)
    parts = [
        f"{emoji} *{title}*{vol_str} ({year})",
        "",
        f"✍️ {author}",
    ]
    if score_str:
        parts.append(score_str)
    if extra:
        parts.append(extra)
    if desc:
        parts.append(f"\n📝 {desc}…")
    return "\n".join(parts)


def build_book_vote_row(item_id: str, volume: int = 0):
    v = volume or 0
    return [
        InlineKeyboardButton("⭐1", callback_data=f"BVOTE_{item_id}_{v}_1"),
        InlineKeyboardButton("⭐2", callback_data=f"BVOTE_{item_id}_{v}_2"),
        InlineKeyboardButton("⭐3", callback_data=f"BVOTE_{item_id}_{v}_3"),
        InlineKeyboardButton("⭐4", callback_data=f"BVOTE_{item_id}_{v}_4"),
        InlineKeyboardButton("⭐5", callback_data=f"BVOTE_{item_id}_{v}_5"),
    ]


def build_book_vote_summary_row(item_id: str, avg: float, n: int, volume: int = 0):
    v = volume or 0
    return [InlineKeyboardButton(f"🗳 Media: {avg:.2f}/5 ({n})", callback_data=f"BVINFO_{item_id}_{v}")]


def build_book_links_kb(item: dict, volume: int = 0, vote_avg: float | None = None, vote_n: int = 0):
    rows = []
    url = item.get("url")
    if url:
        label = {"manga": "MyAnimeList", "comic": "Comic Vine", "book": "Google Books"}.get(item["source"], "Info")
        rows.append([InlineKeyboardButton(label, url=url)])
    item_id = item["id"]
    if vote_n > 0 and vote_avg is not None:
        rows.append(build_book_vote_summary_row(item_id, vote_avg, vote_n, volume))
    else:
        rows.append(build_book_vote_row(item_id, volume))
    return InlineKeyboardMarkup(rows) if rows else None


# ─────────────────────────────────────────────────────────────────────────────
# DB helpers (books table)
# ─────────────────────────────────────────────────────────────────────────────

def db_ensure_books_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            source      TEXT,
            external_id TEXT,
            channel_id  INTEGER,
            title       TEXT,
            author      TEXT,
            year        TEXT,
            volume      INTEGER,
            chapter     INTEGER,
            poster_msg_id INTEGER,
            file_msg_id   INTEGER,
            created_at  TEXT,
            UNIQUE(source, external_id, channel_id, volume)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS book_votes (
            external_id TEXT,
            volume      INTEGER DEFAULT 0,
            star1 INTEGER DEFAULT 0,
            star2 INTEGER DEFAULT 0,
            star3 INTEGER DEFAULT 0,
            star4 INTEGER DEFAULT 0,
            star5 INTEGER DEFAULT 0,
            updated_at TEXT,
            PRIMARY KEY (external_id, volume)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS book_user_votes (
            external_id TEXT,
            volume      INTEGER DEFAULT 0,
            user_id     INTEGER,
            stars       INTEGER,
            voted_at    TEXT,
            PRIMARY KEY (external_id, volume, user_id)
        )
    """)
    conn.commit()


def db_upsert_book(conn, source, external_id, channel_id, title, author, year,
                   volume, chapter, poster_msg_id, file_msg_id):
    from db import now_iso
    conn.execute("""
        INSERT INTO books
            (source, external_id, channel_id, title, author, year, volume, chapter, poster_msg_id, file_msg_id, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(source, external_id, channel_id, volume)
        DO UPDATE SET title=excluded.title, poster_msg_id=excluded.poster_msg_id,
                      file_msg_id=excluded.file_msg_id, chapter=excluded.chapter
    """, (source, external_id, channel_id, title, author, year,
          volume or 0, chapter, poster_msg_id, file_msg_id, now_iso()))
    conn.commit()


def db_get_book_poster(conn, source, external_id, channel_id, volume):
    row = conn.execute(
        "SELECT poster_msg_id FROM books WHERE source=? AND external_id=? AND channel_id=? AND volume=?",
        (source, str(external_id), channel_id, volume or 0)
    ).fetchone()
    return int(row[0]) if row and row[0] else None


def db_get_book_votes(conn, external_id: str, volume: int = 0):
    row = conn.execute(
        "SELECT star1,star2,star3,star4,star5 FROM book_votes WHERE external_id=? AND volume=?",
        (external_id, volume or 0)
    ).fetchone()
    if not row:
        return None, 0
    counts = [int(x or 0) for x in row]
    n = sum(counts)
    avg = (sum((i + 1) * c for i, c in enumerate(counts)) / n) if n > 0 else None
    return avg, n


# ─────────────────────────────────────────────────────────────────────────────
# Core posting logic
# ─────────────────────────────────────────────────────────────────────────────

def _is_forward_blocked(err: Exception) -> bool:
    s = str(err).lower()
    return ("plain forwarding is not allowed" in s
            or "message can't be forwarded" in s
            or "message cant be forwarded" in s
            or ("forward" in s and "not allowed" in s))


def _is_rate_limit(err: Exception) -> bool:
    s = str(err).lower()
    return "too many requests" in s or "retry after" in s or "flood" in s


def _retry_after(err: Exception) -> float:
    m = re.search(r"retry (?:after|in) (\d+)", str(err).lower())
    return float(m.group(1)) if m else RETRY_DELAY


async def _api_retry(coro_factory, label="call"):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return await coro_factory()
        except Exception as e:
            if attempt < MAX_RETRIES:
                if _is_rate_limit(e):
                    wait = _retry_after(e)
                    logger.warning("%s rate-limit attempt %d, retry in %.1fs", label, attempt, wait)
                    await asyncio.sleep(wait)
                    continue
            raise


async def send_book_card(ctx, conn, channel_id: int, reply_to_id: int,
                         item: dict, volume: int | None = None, chapter: int | None = None) -> int | None:
    """Send a cover poster with caption + vote keyboard.  Returns poster_msg_id."""
    vote_avg, vote_n = db_get_book_votes(conn, item["id"], volume or 0)
    caption = format_book_caption(item, volume, chapter)
    kb      = build_book_links_kb(item, volume or 0, vote_avg, vote_n)
    cover   = item.get("cover_url")

    try:
        if cover:
            sent = await _api_retry(
                lambda: ctx.bot.send_photo(
                    channel_id, cover,
                    caption=caption, parse_mode="Markdown",
                    reply_to_message_id=reply_to_id,
                    reply_markup=kb),
                "send_book_photo")
        else:
            sent = await _api_retry(
                lambda: ctx.bot.send_message(
                    channel_id,
                    caption, parse_mode="Markdown",
                    reply_to_message_id=reply_to_id,
                    reply_markup=kb),
                "send_book_text")
        return sent.message_id
    except Exception as e:
        logger.error("send_book_card error: %s", e)
        return None


async def link_file_under_poster(ctx, channel_id: int, file_msg_id: int,
                                  poster_msg_id: int, caption: str) -> int:
    """Copy file under poster, then delete original.  Returns new message id."""
    try:
        mid = await _api_retry(
            lambda: ctx.bot.copy_message(
                channel_id, channel_id, file_msg_id,
                reply_to_message_id=poster_msg_id,
                caption=caption, parse_mode="Markdown"),
            "copy_book_file")
        await asyncio.sleep(1.0)
        for attempt in range(3):
            try:
                await ctx.bot.delete_message(channel_id, file_msg_id)
                break
            except Exception as e:
                logger.warning("delete file msg attempt %d: %s", attempt + 1, e)
                await asyncio.sleep(0.7 * (attempt + 1))
        return mid.message_id
    except Exception as e:
        if _is_forward_blocked(e):
            logger.warning("Forward blocked — editing caption on original %s", file_msg_id)
            try:
                await ctx.bot.edit_message_caption(
                    channel_id, file_msg_id,
                    caption=caption, parse_mode="Markdown")
            except Exception:
                pass
            return file_msg_id
        raise


# ─────────────────────────────────────────────────────────────────────────────
# Process one upload
# ─────────────────────────────────────────────────────────────────────────────

async def _process_one(ctx, msg, channel_id: int):
    conn = ctx.application.bot_data.get("db")
    db_ensure_books_table(conn)

    doc = msg.document or msg.video or msg.audio
    if not doc:
        return

    fn = getattr(doc, "file_name", None) or ""
    if not is_book_file(fn):
        logger.info("Skipping non-book file: %s", fn)
        return

    source = detect_source_from_channel(channel_id)
    volume, chapter = extract_volume_chapter(fn)
    title_guess = clean_book_filename(fn)

    results, _ = await book_api.search_books_unified(ctx, title_guess, source, page=1, per_page=5)

    if not results:
        logger.warning("No results for '%s' (%s)", title_guess, source)
        return

    item = results[0]
    item_id = item["id"]
    raw_id  = str(item["raw_id"])

    # Check for an existing poster for this volume
    poster_msg_id = db_get_book_poster(conn, source, raw_id, channel_id, volume or 0)

    vol_label = f"Vol.{volume:02d}" if volume else ""
    ch_label  = f" Ch.{chapter:03d}" if chapter else ""
    file_caption = f"{_source_emoji(source)} *{item['title']}* {vol_label}{ch_label}".strip()

    if poster_msg_id:
        # Existing poster: copy file under it, delete original
        try:
            await link_file_under_poster(ctx, channel_id, msg.message_id, poster_msg_id, file_caption)
        except Exception as e:
            logger.error("link_file_under_poster failed: %s — will create new poster", e)
            poster_msg_id = None

    if not poster_msg_id:
        # New poster
        poster_msg_id = await send_book_card(ctx, conn, channel_id, msg.message_id, item, volume, chapter)
        if poster_msg_id:
            await asyncio.sleep(2.5)
            try:
                await link_file_under_poster(ctx, channel_id, msg.message_id, poster_msg_id, file_caption)
            except Exception as e:
                logger.error("link_file_under_poster (new poster) failed: %s", e)

    if poster_msg_id:
        POSTERS[(channel_id, item_id, volume or 0)] = poster_msg_id
        db_upsert_book(conn, source, raw_id, channel_id,
                       item["title"], item["author"], item["year"],
                       volume, chapter, poster_msg_id, msg.message_id)


# ─────────────────────────────────────────────────────────────────────────────
# Queue / worker
# ─────────────────────────────────────────────────────────────────────────────

async def _worker(worker_id: int):
    global _queue
    while True:
        item = await _queue.get()
        ctx, msg, channel_id, retries = item
        try:
            await _process_one(ctx, msg, channel_id)
        except Exception as exc:
            if _is_rate_limit(exc) and retries < MAX_RETRIES:
                wait = _retry_after(exc)
                logger.warning("Worker %d rate-limit, re-queue (retry %d) after %.1fs",
                               worker_id, retries + 1, wait)
                await asyncio.sleep(wait)
                await _queue.put((ctx, msg, channel_id, retries + 1))
            else:
                logger.exception("Worker %d failed msg %s: %s", worker_id, msg.message_id, exc)
        finally:
            _queue.task_done()
            await asyncio.sleep(INTER_DELAY)


def _ensure_workers():
    global _queue, _worker_tasks
    if _queue is None:
        _queue = asyncio.Queue()
    _worker_tasks = [t for t in _worker_tasks if not t.done()]
    loop = asyncio.get_event_loop()
    while len(_worker_tasks) < NUM_WORKERS:
        wid = len(_worker_tasks)
        _worker_tasks.append(loop.create_task(_worker(wid)))
        logger.info("Book queue worker %d started", wid)


async def handle_file_message(ctx, msg):
    if msg.chat_id not in config.BOOK_CHANNELS:
        return
    if not (msg.document or msg.video or msg.audio):
        return
    _ensure_workers()
    await _queue.put((ctx, msg, msg.chat_id, 0))
    logger.info("Queued book file msg %s in channel %s (queue=%d)",
                msg.message_id, msg.chat_id, _queue.qsize())


# ─────────────────────────────────────────────────────────────────────────────
# Vote handler  (BVOTE_ / BVINFO_)
# ─────────────────────────────────────────────────────────────────────────────

import time as _time

BVOTE_RE  = re.compile(r"^BVOTE_(.+)_(\d+)_(\d)$")
BVINFO_RE = re.compile(r"^BVINFO_(.+)_(\d+)$")


def _restore_id(raw: str) -> str:
    """I vecchi pulsanti usavano manga-123 al posto di manga_123."""
    if raw.startswith(("manga_", "comic_", "book_")):
        return raw
    return raw.replace("-", "_", 1)


async def on_book_vote(update, ctx):
    cq   = update.callback_query
    data = cq.data or ""

    m_info = BVINFO_RE.match(data)
    if m_info:
        raw_safe = m_info.group(1)
        volume   = int(m_info.group(2))
        ext_id   = _restore_id(raw_safe)
        conn = ctx.application.bot_data.get("db")
        db_ensure_books_table(conn)
        avg, n = db_get_book_votes(conn, ext_id, volume)
        if avg is not None and n > 0:
            await cq.answer(f"Media: {avg:.2f}/5 ({n} voti)", show_alert=False)
        else:
            await cq.answer("Nessun voto ancora.", show_alert=False)
        return

    m_vote = BVOTE_RE.match(data)
    if not m_vote:
        await cq.answer()
        return

    raw_safe = m_vote.group(1)
    volume   = int(m_vote.group(2))
    stars    = int(m_vote.group(3))
    ext_id   = _restore_id(raw_safe)
    user_id  = cq.from_user.id
    conn     = ctx.application.bot_data.get("db")
    db_ensure_books_table(conn)

    now = _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime())
    conn.execute(
        "INSERT OR IGNORE INTO book_votes (external_id, volume, updated_at) VALUES (?,?,?)",
        (ext_id, volume, now))
    prev = conn.execute(
        "SELECT stars FROM book_user_votes WHERE external_id=? AND volume=? AND user_id=?",
        (ext_id, volume, user_id)).fetchone()
    if prev and prev[0]:
        await cq.answer("Hai già votato.", show_alert=False)
        return

    conn.execute(
        f"UPDATE book_votes SET star{stars}=star{stars}+1, updated_at=? WHERE external_id=? AND volume=?",
        (now, ext_id, volume))
    conn.execute(
        "INSERT INTO book_user_votes (external_id, volume, user_id, stars, voted_at) VALUES (?,?,?,?,?)",
        (ext_id, volume, user_id, stars, now))
    conn.commit()

    avg, n = db_get_book_votes(conn, ext_id, volume)
    try:
        await cq.answer(f"Voto registrato: {stars}⭐")
    except Exception:
        await cq.answer()

    # Replace vote row with summary
    try:
        old_kb = cq.message.reply_markup.inline_keyboard if cq.message and cq.message.reply_markup else []
        kept = [row for row in old_kb
                if not any((getattr(b, "callback_data", "") or "").startswith(("BVOTE_", "BVINFO_"))
                           for b in row)]
        if avg is not None and n > 0:
            kept.append(build_book_vote_summary_row(ext_id, avg, n, volume))
        await cq.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(kept))
    except Exception:
        pass
