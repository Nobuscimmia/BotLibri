import sqlite3
import os
from datetime import datetime, timezone, timedelta
import config


def db_connect(path: str = None):
    path = path or config.DB_PATH

    db_dir = os.path.dirname(path) or "."
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    try:
        conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
    except sqlite3.OperationalError as e:
        if "unable to open database file" in str(e):
            for suffix in ["-shm", "-wal"]:
                wal_file = path + suffix
                if os.path.exists(wal_file):
                    try:
                        os.remove(wal_file)
                    except Exception:
                        pass
            conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
        else:
            raise

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")

    # ── Film ─────────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS movies (
            tmdb_id INTEGER PRIMARY KEY,
            title TEXT, year TEXT, imdb_id TEXT,
            poster_msg_id INTEGER, created_at TEXT
        )""")

    # ── Votes (film + serie) ──────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            tmdb_id INTEGER, season INTEGER,
            star1 INTEGER DEFAULT 0, star2 INTEGER DEFAULT 0,
            star3 INTEGER DEFAULT 0, star4 INTEGER DEFAULT 0,
            star5 INTEGER DEFAULT 0, updated_at TEXT,
            PRIMARY KEY (tmdb_id, season)
        )""")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_votes (
            tmdb_id INTEGER, season INTEGER, user_id INTEGER,
            stars INTEGER, voted_at TEXT,
            PRIMARY KEY (tmdb_id, season, user_id)
        )""")

    # ── Season posters ────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS season_posters (
            tmdb_id INTEGER, season INTEGER, poster_msg_id INTEGER,
            PRIMARY KEY (tmdb_id, season)
        )""")

    # ── Episodes ──────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tmdb_id INTEGER, season INTEGER, episode INTEGER,
            title TEXT, poster_msg_id INTEGER, file_msg_id INTEGER,
            created_at TEXT
        )""")

    # ── Requests ──────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, user_name TEXT,
            media_type TEXT DEFAULT 'movie',
            tmdb_id INTEGER, title TEXT, year TEXT,
            season TEXT, imdb_id TEXT,
            requested_at TEXT, status TEXT DEFAULT 'pending',
            processed_by INTEGER, processed_at TEXT
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_requests_user   ON requests(user_id)")

    # ── Books (manga / comics / libri) ────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            source      TEXT,
            external_id TEXT,
            channel_id  INTEGER,
            title       TEXT,
            author      TEXT,
            year        TEXT,
            volume      INTEGER DEFAULT 0,
            chapter     INTEGER,
            poster_msg_id INTEGER,
            file_msg_id   INTEGER,
            created_at  TEXT,
            UNIQUE(source, external_id, channel_id, volume)
        )""")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS book_votes (
            external_id TEXT,
            volume      INTEGER DEFAULT 0,
            star1 INTEGER DEFAULT 0, star2 INTEGER DEFAULT 0,
            star3 INTEGER DEFAULT 0, star4 INTEGER DEFAULT 0,
            star5 INTEGER DEFAULT 0,
            updated_at TEXT,
            PRIMARY KEY (external_id, volume)
        )""")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS book_user_votes (
            external_id TEXT,
            volume      INTEGER DEFAULT 0,
            user_id     INTEGER,
            stars       INTEGER,
            voted_at    TEXT,
            PRIMARY KEY (external_id, volume, user_id)
        )""")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_books_source ON books(source, external_id)")

    conn.commit()
    return conn


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ── Film helpers ──────────────────────────────────────────────────────────────

def db_upsert_movie(conn, tmdb_id, title, year, imdb_id, poster_msg_id):
    conn.execute(
        "INSERT INTO movies (tmdb_id,title,year,imdb_id,poster_msg_id,created_at) VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(tmdb_id) DO UPDATE SET title=excluded.title, year=excluded.year,"
        " imdb_id=excluded.imdb_id, poster_msg_id=excluded.poster_msg_id, created_at=excluded.created_at",
        (tmdb_id, title, year, imdb_id, poster_msg_id, now_iso()))
    conn.commit()


def db_get_poster_by_tmdb(conn, tmdb_id):
    row = conn.execute("SELECT poster_msg_id FROM movies WHERE tmdb_id=?", (tmdb_id,)).fetchone()
    return int(row[0]) if row and row[0] else None


def db_upsert_season_poster(conn, tmdb_id, season, poster_msg_id, channel_id=0):
    conn.execute(
        "INSERT OR REPLACE INTO season_posters (channel_id, tmdb_id, season, poster_msg_id) VALUES (?,?,?,?)",
        (channel_id, tmdb_id, season, poster_msg_id))
    conn.commit()


def db_get_season_poster(conn, tmdb_id, season, channel_id=0):
    row = conn.execute(
        "SELECT poster_msg_id FROM season_posters WHERE tmdb_id=? AND season=? AND channel_id=?",
        (tmdb_id, season, channel_id)).fetchone()
    return int(row[0]) if row and row[0] else None


def db_delete_season_poster(conn, tmdb_id, season):
    conn.execute("DELETE FROM season_posters WHERE tmdb_id=? AND season=?", (tmdb_id, season))
    conn.commit()


def db_add_episode(conn, tmdb_id, season, episode, title, poster_msg_id, file_msg_id):
    cur = conn.execute(
        "INSERT INTO episodes (tmdb_id,season,episode,title,poster_msg_id,file_msg_id,created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (tmdb_id, season, episode, title, poster_msg_id, file_msg_id, now_iso()))
    conn.commit()
    return cur.lastrowid


# ── Book helpers ──────────────────────────────────────────────────────────────

def db_upsert_book(conn, source, external_id, channel_id, title, author, year,
                   volume, chapter, poster_msg_id, file_msg_id):
    conn.execute("""
        INSERT INTO books
            (source, external_id, channel_id, title, author, year, volume, chapter,
             poster_msg_id, file_msg_id, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(source, external_id, channel_id, volume)
        DO UPDATE SET title=excluded.title, poster_msg_id=excluded.poster_msg_id,
                      file_msg_id=excluded.file_msg_id, chapter=excluded.chapter
    """, (source, str(external_id), channel_id, title, author, year,
          volume or 0, chapter, poster_msg_id, file_msg_id, now_iso()))
    conn.commit()


def db_get_book_poster(conn, source, external_id, channel_id, volume=0):
    row = conn.execute(
        "SELECT poster_msg_id FROM books WHERE source=? AND external_id=? AND channel_id=? AND volume=?",
        (source, str(external_id), channel_id, volume or 0)).fetchone()
    return int(row[0]) if row and row[0] else None


# ── Requests helpers ──────────────────────────────────────────────────────────

def db_add_request(conn, user_id, user_name, media_type, tmdb_id, title, year,
                   season=None, imdb_id=None):
    cur = conn.execute(
        "INSERT INTO requests (user_id,user_name,media_type,tmdb_id,title,year,season,imdb_id,requested_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (user_id, user_name, media_type, tmdb_id, title, year, season, imdb_id, now_iso()))
    conn.commit()
    return cur.lastrowid


def db_set_request_status(conn, req_id, status, processed_by=None):
    conn.execute(
        "UPDATE requests SET status=?, processed_by=?, processed_at=? WHERE id=?",
        (status, processed_by, now_iso(), req_id))
    conn.commit()


def db_get_request(conn, req_id):
    row = conn.execute("SELECT * FROM requests WHERE id=?", (req_id,)).fetchone()
    return dict(row) if row else None


def db_pending(conn, limit=15):
    return conn.execute(
        "SELECT * FROM requests WHERE status='pending' ORDER BY requested_at ASC LIMIT ?",
        (limit,)).fetchall()


def db_user_requests(conn, user_id):
    return conn.execute(
        "SELECT * FROM requests WHERE user_id=? ORDER BY requested_at DESC",
        (user_id,)).fetchall()


def db_cleanup_old(conn, days=180):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    cur = conn.execute("DELETE FROM requests WHERE requested_at < ?", (cutoff,))
    deleted = cur.rowcount
    conn.commit()
    return deleted
