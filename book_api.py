"""book_api.py — API layer for manga (Jikan/MAL), comics (Comic Vine) and books (Google Books).

Each search function returns (results, total_pages) where results is a list of
normalised dicts with keys:
    id, title, author, year, cover_url, description, source
so that book_manager.py can handle them uniformly.
"""

import time
import logging
import asyncio
import requests
from typing import Tuple, List, Dict, Any

import config

logger = logging.getLogger(__name__)

# ── Simple in-process caches ──────────────────────────────────────────────────
_SEARCH_CACHE: Dict[tuple, Any] = {}
_DETAIL_CACHE: Dict[tuple, Any] = {}

JIKAN_BASE = "https://api.jikan.moe/v4"
COMICVINE_BASE = "https://comicvine.gamespot.com/api"
GOOGLE_BOOKS_BASE = "https://www.googleapis.com/books/v1"

# Jikan rate-limit: 3 req/sec, 60/min — add a small sleep between calls
_JIKAN_LOCK = asyncio.Lock()
_JIKAN_LAST_CALL = 0.0
JIKAN_MIN_INTERVAL = 0.4   # seconds


async def _safe_get(ctx, url: str, params: dict, timeout: int = 12) -> dict | list | None:
    """Shared async GET using httpx if available, otherwise requests via executor."""
    client = ctx.application.bot_data.get("http")
    if client is not None:
        try:
            r = await client.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.warning("httpx GET %s error: %s", url, e)
            return None

    def _do():
        rr = requests.get(url, params=params, timeout=timeout)
        rr.raise_for_status()
        return rr.json()

    try:
        return await ctx.application.loop.run_in_executor(None, _do)
    except Exception as e:
        logger.warning("requests GET %s error: %s", url, e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# MANGA  (Jikan → MyAnimeList)
# ─────────────────────────────────────────────────────────────────────────────

def _norm_manga(item: dict) -> dict:
    authors = ", ".join(
        a.get("name", "") for a in (item.get("authors") or []) if a.get("name")
    ) or "–"
    year = str(item.get("published", {}).get("prop", {}).get("from", {}).get("year") or
                (item.get("published", {}).get("string") or "")[:4] or "–")
    images = item.get("images", {})
    cover = (
        (images.get("jpg") or {}).get("large_image_url")
        or (images.get("jpg") or {}).get("image_url")
        or None
    )
    return {
        "id":          f"manga_{item['mal_id']}",
        "raw_id":      item["mal_id"],
        "source":      "manga",
        "title":       item.get("title") or item.get("title_english") or "–",
        "title_orig":  item.get("title_japanese") or "",
        "author":      authors,
        "year":        year,
        "cover_url":   cover,
        "description": (item.get("synopsis") or "").replace("[Written by MAL Rewrite]", "").strip(),
        "volumes":     item.get("volumes"),
        "chapters":    item.get("chapters"),
        "status":      item.get("status") or "–",
        "score":       item.get("score"),
        "genres":      ", ".join(g.get("name", "") for g in (item.get("genres") or [])),
        "url":         item.get("url") or "",
    }


async def search_manga(ctx, query: str, page: int = 1, per_page: int = 5) -> Tuple[List[dict], int]:
    key = ("manga_search", query, page, per_page)
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    # Jikan rate-limit guard
    global _JIKAN_LAST_CALL
    async with _JIKAN_LOCK:
        elapsed = time.monotonic() - _JIKAN_LAST_CALL
        if elapsed < JIKAN_MIN_INTERVAL:
            await asyncio.sleep(JIKAN_MIN_INTERVAL - elapsed)
        _JIKAN_LAST_CALL = time.monotonic()

    data = await _safe_get(ctx, f"{JIKAN_BASE}/manga", {
        "q": query,
        "page": page,
        "limit": per_page,
        "order_by": "popularity",
    })
    if not data:
        return [], 1

    items = data.get("data") or []
    pagination = data.get("pagination") or {}
    total_pages = pagination.get("last_visible_page") or 1

    results = [_norm_manga(i) for i in items[:per_page]]
    out = (results, int(total_pages))
    _SEARCH_CACHE[key] = (now + config.CACHE_BOOK_SEARCH_TTL, out)
    return out


async def get_manga_details(ctx, mal_id: int) -> dict:
    key = ("manga_detail", mal_id)
    now = time.monotonic()
    cached = _DETAIL_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    global _JIKAN_LAST_CALL
    async with _JIKAN_LOCK:
        elapsed = time.monotonic() - _JIKAN_LAST_CALL
        if elapsed < JIKAN_MIN_INTERVAL:
            await asyncio.sleep(JIKAN_MIN_INTERVAL - elapsed)
        _JIKAN_LAST_CALL = time.monotonic()

    data = await _safe_get(ctx, f"{JIKAN_BASE}/manga/{mal_id}", {})
    if not data or not data.get("data"):
        return {}
    out = _norm_manga(data["data"])
    _DETAIL_CACHE[key] = (now + config.CACHE_BOOK_DETAILS_TTL, out)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# COMICS  (Comic Vine)
# ─────────────────────────────────────────────────────────────────────────────

def _norm_comic(item: dict) -> dict:
    publisher = (item.get("publisher") or {}).get("name") or "–"
    year = (item.get("start_year") or "–")
    cover = item.get("image", {}).get("medium_url") or item.get("image", {}).get("small_url") or None
    desc = item.get("deck") or item.get("description") or ""
    # Strip HTML tags
    import re
    desc = re.sub(r"<[^>]+>", "", desc).strip()
    return {
        "id":          f"comic_{item['id']}",
        "raw_id":      item["id"],
        "source":      "comic",
        "title":       item.get("name") or "–",
        "title_orig":  "",
        "author":      publisher,
        "year":        str(year),
        "cover_url":   cover,
        "description": desc[:600],
        "volumes":     item.get("count_of_issues"),
        "chapters":    None,
        "status":      "–",
        "score":       None,
        "genres":      "",
        "url":         item.get("site_detail_url") or "",
    }




async def _search_comics_google_books(ctx, query: str, page: int = 1, per_page: int = 5) -> Tuple[List[dict], int]:
    """Fallback per comics quando COMICVINE_KEY non e' impostata.
    Usa Google Books con filtro subject:comics+graphic+novels.
    """
    enriched_query = f"{query} fumetto comic"
    key = ("comic_gb_search", query, page, per_page)
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    start_index = (page - 1) * per_page
    params = {
        "q":          enriched_query,
        "startIndex": start_index,
        "maxResults": per_page,
        "printType":  "books",
    }
    if config.GOOGLE_BOOKS_KEY:
        params["key"] = config.GOOGLE_BOOKS_KEY

    data = await _safe_get(ctx, f"{GOOGLE_BOOKS_BASE}/volumes", params)
    if not data or not data.get("items"):
        # second attempt: plain query without enrichment
        params["q"] = query
        data = await _safe_get(ctx, f"{GOOGLE_BOOKS_BASE}/volumes", params)

    if not data:
        return [], 1

    items = data.get("items") or []
    total_items = int(data.get("totalItems") or 0)
    total_pages = max(1, min((total_items + per_page - 1) // per_page, 40))

    # Normalise as comic-flavoured book items
    results = []
    for item in items[:per_page]:
        norm = _norm_book(item)
        norm["source"] = "comic"
        norm["id"]     = f"comic_gb_{item['id']}"
        norm["raw_id"] = item["id"]
        results.append(norm)

    out = (results, total_pages)
    _SEARCH_CACHE[key] = (now + config.CACHE_BOOK_SEARCH_TTL, out)
    return out

async def search_comics(ctx, query: str, page: int = 1, per_page: int = 5) -> Tuple[List[dict], int]:
    if not config.COMICVINE_KEY:
        logger.info("COMICVINE_KEY non impostata — uso Google Books come fallback per comics")
        return await _search_comics_google_books(ctx, query, page, per_page)

    key = ("comic_search", query, page, per_page)
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    offset = (page - 1) * per_page
    data = await _safe_get(ctx, f"{COMICVINE_BASE}/search/", {
        "api_key":   config.COMICVINE_KEY,
        "format":    "json",
        "query":     query,
        "resources": "volume",
        "limit":     per_page,
        "offset":    offset,
        "field_list": "id,name,start_year,publisher,image,deck,description,count_of_issues,site_detail_url",
    })
    if not data:
        return [], 1

    items = data.get("results") or []
    total_results = int(data.get("number_of_total_results") or 0)
    total_pages = max(1, (total_results + per_page - 1) // per_page)

    results = [_norm_comic(i) for i in items[:per_page]]
    out = (results, total_pages)
    _SEARCH_CACHE[key] = (now + config.CACHE_BOOK_SEARCH_TTL, out)
    return out


async def get_comic_details(ctx, cv_id: int) -> dict:
    if not config.COMICVINE_KEY:
        # No key: cv_id is actually a Google Books ID string
        return await get_book_details(ctx, str(cv_id))
    key = ("comic_detail", cv_id)
    now = time.monotonic()
    cached = _DETAIL_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    data = await _safe_get(ctx, f"{COMICVINE_BASE}/volume/{cv_id}/", {
        "api_key": config.COMICVINE_KEY,
        "format":  "json",
    })
    if not data or not data.get("results"):
        return {}
    out = _norm_comic(data["results"])
    _DETAIL_CACHE[key] = (now + config.CACHE_BOOK_DETAILS_TTL, out)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# LIBRI  (Google Books)
# ─────────────────────────────────────────────────────────────────────────────

def _norm_book(item: dict) -> dict:
    vi = item.get("volumeInfo") or {}
    authors = ", ".join(vi.get("authors") or []) or "–"
    year = (vi.get("publishedDate") or "")[:4] or "–"
    images = vi.get("imageLinks") or {}
    cover = images.get("thumbnail") or images.get("smallThumbnail") or None
    # Google Books returns http links — upgrade to https
    if cover:
        cover = cover.replace("http://", "https://")
    genres = ", ".join(vi.get("categories") or [])
    return {
        "id":          f"book_{item['id']}",
        "raw_id":      item["id"],
        "source":      "book",
        "title":       vi.get("title") or "–",
        "title_orig":  vi.get("subtitle") or "",
        "author":      authors,
        "year":        year,
        "cover_url":   cover,
        "description": (vi.get("description") or "").strip()[:600],
        "volumes":     None,
        "chapters":    vi.get("pageCount"),
        "status":      "–",
        "score":       vi.get("averageRating"),
        "genres":      genres,
        "url":         vi.get("canonicalVolumeLink") or vi.get("infoLink") or "",
    }


async def search_books(ctx, query: str, page: int = 1, per_page: int = 5) -> Tuple[List[dict], int]:
    key = ("book_search", query, page, per_page)
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    start_index = (page - 1) * per_page
    params = {
        "q":          query,
        "startIndex": start_index,
        "maxResults": per_page,
        "langRestrict": "it",
        "printType":  "books",
    }
    if config.GOOGLE_BOOKS_KEY:
        params["key"] = config.GOOGLE_BOOKS_KEY

    data = await _safe_get(ctx, f"{GOOGLE_BOOKS_BASE}/volumes", params)

    # retry without langRestrict if no results
    if not data or not data.get("items"):
        params.pop("langRestrict", None)
        data = await _safe_get(ctx, f"{GOOGLE_BOOKS_BASE}/volumes", params)

    if not data:
        return [], 1

    items = data.get("items") or []
    total_items = int(data.get("totalItems") or 0)
    total_pages = max(1, min((total_items + per_page - 1) // per_page, 40))

    results = [_norm_book(i) for i in items[:per_page]]
    out = (results, total_pages)
    _SEARCH_CACHE[key] = (now + config.CACHE_BOOK_SEARCH_TTL, out)
    return out


async def get_book_details(ctx, gb_id: str) -> dict:
    key = ("book_detail", gb_id)
    now = time.monotonic()
    cached = _DETAIL_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]

    params = {}
    if config.GOOGLE_BOOKS_KEY:
        params["key"] = config.GOOGLE_BOOKS_KEY

    data = await _safe_get(ctx, f"{GOOGLE_BOOKS_BASE}/volumes/{gb_id}", params)
    if not data:
        return {}
    out = _norm_book(data)
    _DETAIL_CACHE[key] = (now + config.CACHE_BOOK_DETAILS_TTL, out)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Unified search dispatcher
# ─────────────────────────────────────────────────────────────────────────────

async def search_books_unified(ctx, query: str, source: str, page: int = 1, per_page: int = 5) -> Tuple[List[dict], int]:
    """source: 'manga' | 'comic' | 'book'"""
    if source == "manga":
        return await search_manga(ctx, query, page, per_page)
    if source == "comic":
        return await search_comics(ctx, query, page, per_page)
    return await search_books(ctx, query, page, per_page)


async def get_details_unified(ctx, item_id: str) -> dict:
    """item_id: 'manga_N' | 'comic_N' | 'comic_gb_XYZ' | 'book_XYZ'"""
    if item_id.startswith("manga_"):
        return await get_manga_details(ctx, int(item_id[6:]))
    if item_id.startswith("comic_gb_"):
        # Google Books fallback comic
        gb_id = item_id[9:]
        item = await get_book_details(ctx, gb_id)
        if item:
            item["source"] = "comic"
            item["id"]     = item_id
        return item
    if item_id.startswith("comic_"):
        return await get_comic_details(ctx, int(item_id[6:]))
    if item_id.startswith("book_"):
        return await get_book_details(ctx, item_id[5:])
    return {}
