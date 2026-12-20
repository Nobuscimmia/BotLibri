# Copy this file to config.py (ignored by git) and fill in your own values.
import os

# ── Telegram tokens ──────────────────────────────────────────────────────────
TOKEN              = os.getenv("TOKEN",              "")
LEGACY_VOTE_TOKEN  = os.getenv("LEGACY_VOTE_TOKEN",  "0")

# ── TMDb (film/serie) ─────────────────────────────────────────────────────────
TMDB_KEYS = [
    os.getenv("TMDB_KEY",   ""),
    os.getenv("TMDB_KEY_2", ""),
]
TMDB_KEY = TMDB_KEYS[0]

# ── Book/Manga APIs ───────────────────────────────────────────────────────────
# Comic Vine: free key from https://comicvine.gamespot.com/api/
COMICVINE_KEY      = os.getenv("COMICVINE_KEY",      "")
# Google Books: optional key (works without, higher quota with)
GOOGLE_BOOKS_KEY   = os.getenv("GOOGLE_BOOKS_KEY",   "")
# Jikan (MyAnimeList wrapper) is keyless

# ── Channels ──────────────────────────────────────────────────────────────────
CHANNEL_FILM      = int(os.getenv("CHANNEL_FILM",      "0"))
CHANNEL_SERIE     = int(os.getenv("CHANNEL_SERIE",     "0"))
CHANNEL_ANIMATED  = int(os.getenv("CHANNEL_ANIMATED",  "0"))
CHANNEL_ANIME     = int(os.getenv("CHANNEL_ANIME",     "0"))

# Book channels — set these to your real channel IDs
CHANNEL_MANGA     = int(os.getenv("CHANNEL_MANGA",    "0"))
CHANNEL_COMICS    = int(os.getenv("CHANNEL_COMICS",   "0"))
CHANNEL_LIBRI     = int(os.getenv("CHANNEL_LIBRI",    "0"))

SERIES_CHANNELS   = {CHANNEL_SERIE, CHANNEL_ANIMATED, CHANNEL_ANIME}
BOOK_CHANNELS     = {CHANNEL_MANGA, CHANNEL_COMICS, CHANNEL_LIBRI}

# ── Admin ─────────────────────────────────────────────────────────────────────
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0"))
ADMIN_ID      = int(os.getenv("ADMIN_ID",      "0"))

DB_PATH = os.getenv("DB_PATH", "bot.db")

# ── Misc ──────────────────────────────────────────────────────────────────────
SEARCH_PER_PAGE          = int(os.getenv("SEARCH_PER_PAGE",          "5"))
CACHE_TMDB_SEARCH_TTL    = int(os.getenv("CACHE_TMDB_SEARCH_TTL",    "60"))
CACHE_TMDB_DETAILS_TTL   = int(os.getenv("CACHE_TMDB_DETAILS_TTL",   str(7 * 24 * 3600)))
CACHE_BOOK_SEARCH_TTL    = int(os.getenv("CACHE_BOOK_SEARCH_TTL",    "120"))
CACHE_BOOK_DETAILS_TTL   = int(os.getenv("CACHE_BOOK_DETAILS_TTL",   str(7 * 24 * 3600)))
