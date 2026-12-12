# Runs with mcp/web/.venv/bin/python (launched directly by llama-server, no wrapper,
# so it exits cleanly with the server). Dependencies:
# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx==0.28.1", "trafilatura==2.3.1", "pypdf==6.20.0", "playwright==1.65.2"]
# ///
"""Minimal stdio MCP server with three research tools, modelled on Claude's WebSearch/WebFetch.

  search(query, ...)  -> numbered results (title, URL, snippet) from local SearXNG,
                         falling back to DuckDuckGo Lite if SearXNG is down
  fetch(url, ...)     -> the page's main text as compact markdown, paged with offset,
                         falling back to a headless browser when blocked or JS-only
  docs(library, query) -> current library docs and code examples from Context7. One call instead of
                         the two tools of Context7's own MCP server, at a tenth of the prompt tokens

llama-server prefixes tools with the server name, so with server "web" the model sees
web_search, web_fetch and web_docs.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import sys
import time
from html import unescape
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urljoin, urlparse, quote

import httpx
import trafilatura

SEARXNG = "http://127.0.0.1:8888/search"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/155.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
MAX_BYTES = 8_000_000
CACHE_TTL = 15 * 60
DEFAULT_CHARS = 10_000
_cache: dict[str, tuple[float, dict]] = {}
_not_found: dict[str, int] = {}  # 404s per host, to stop URL-guessing loops

TOOLS = [
    {
        "name": "search",
        "description": (
            "Search the web. Returns a numbered list of results with title, URL and a short snippet.\n"
            "- Use this FIRST whenever you need current information or don't know the exact URL. "
            "Never guess URLs; take them from search results.\n"
            "- The top results include an Extract: the passages of that page that best match the query. "
            "If the extracts answer the question, answer directly and cite those URLs; only call "
            "web_fetch when you need more of a page or the extracts are missing or insufficient.\n"
            "- Don't add a year to queries unless the user asked about a specific year; each result "
            "list shows today's date.\n"
            "- Keep queries short and specific (3-8 words). If results are poor, rephrase rather than "
            "repeating the same query. Use time_range for recent events.\n"
            "- For live data (prices, weather, scores, exchange rates) use the default general category "
            "(its extracts usually contain the live value); use category=news "
            "only for news events.\n"
            "- To list items on an index page (blog posts, releases, trending repos), web_fetch it and "
            "use its 'Links on this page' list.\n"
            "- For 'latest version' questions, do not trust your own memory: versions change after "
            "training. Confirm from an official source (release notes, download page, PyPI, crates.io, "
            "npm, GitHub releases) and check that the release date is close to today's date.\n"
            "- When you answer, cite the URLs you used."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "max_results": {"type": "integer", "description": "Number of results (default 8, max 20)"},
                "time_range": {"type": "string", "enum": ["day", "week", "month", "year"],
                               "description": "Only results from this period"},
                "category": {"type": "string", "enum": ["general", "news"],
                             "description": "general (default; docs, release notes, prices, facts) "
                                            "or news (news events only)"},
                "extracts": {"type": "integer",
                             "description": "How many top results to read and extract (default 2, 0-4)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch",
        "description": (
            "Fetch a web page and return its main content as readable markdown (navigation, ads and "
            "cookie banners removed). Also reads PDFs and plain text.\n"
            "- Use for URLs from web_search results or URLs the user gave you.\n"
            "- Long pages are returned in chunks: if the result says more content remains, call again "
            "with the given offset only if you need more.\n"
            "- On an error, read the hint: for 404 search for the right page instead of guessing; "
            "if a site blocks access, try a different result.\n"
            "- Results are cached for 15 minutes, so re-fetching the same URL is cheap."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full URL (https://...)"},
                "offset": {"type": "integer", "description": "Character offset to continue from (default 0)"},
                "max_chars": {"type": "integer",
                              "description": f"Max characters to return (default {DEFAULT_CHARS}, max 30000)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "docs",
        "description": (
            "Current documentation and code examples for a programming library, framework or CLI tool. "
            "Use it before writing code against an API you are not sure about, and when a compiler or "
            "runtime error says an API does not exist. One topic per call."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "library": {"type": "string",
                            "description": "Library name (\"wgpu\"), or an ID from an earlier result (\"/gfx-rs/wgpu\")"},
                "query": {"type": "string", "description": "What to look up, e.g. \"create a surface from a canvas\""},
            },
            "required": ["library", "query"],
        },
    },
]


# ---------------------------------------------------------------- helpers
class ToolError(Exception):
    pass


def _is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise ToolError(f"Could not resolve domain '{host}'. Check the spelling, or use web_search "
                        "to find the right site.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def _check_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    p = urlparse(url)
    if not p.hostname:
        raise ToolError(f"Invalid URL: {url}")
    if not _is_public_host(p.hostname):
        raise ToolError("Refusing to fetch local or private network addresses.")
    return url


def _client(timeout: float = 20.0) -> httpx.Client:
    def guard(request: httpx.Request):  # re-check every redirect hop
        if not _is_public_host(request.url.host):
            raise ToolError("Redirected to a local/private address; refusing.")
    return httpx.Client(headers=HEADERS, follow_redirects=True, max_redirects=6,
                        timeout=httpx.Timeout(timeout, connect=min(8.0, timeout)), event_hooks={"request": [guard]},
                        http2=False)


HINTS = {
    400: "The server rejected the request. Check the URL.",
    401: "This page needs a login. Try a different source.",
    403: "The site is blocking automated access. Try a different result from web_search.",
    404: "Page not found. Do not guess URLs: use web_search to find the correct page.",
    410: "The page was removed. Use web_search to find a current source.",
    429: "Rate limited by the site. Try a different source.",
    451: "Unavailable for legal reasons. Try a different source.",
}


def _hint(status: int) -> str:
    if status in HINTS:
        return HINTS[status]
    if status >= 500:
        return "The site has a server error. Try again later or use a different source."
    if status >= 400:
        return "The site refused the request (possibly rate limiting or bot protection). Try a different source."
    return ""


def _extract_html(html: str, url: str) -> tuple[str, str]:
    meta = trafilatura.extract_metadata(html)
    title = (meta.title if meta and meta.title else "") or ""
    text = trafilatura.extract(html, url=url, output_format="markdown", include_tables=True,
                               include_links=False, include_comments=False, favor_recall=True) or ""
    if len(text) < 200:  # fallback: visible text of the whole body
        body = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        alt = re.sub(r"\s+", " ", unescape(body)).strip()
        if len(alt) > len(text):
            text = alt
    return title, _tidy(text)


def _tidy(text: str) -> str:
    """Join fragment-per-line output (table layouts like Hacker News) into readable lines."""
    lines = [l.strip() for l in text.splitlines()]
    nonempty = [l for l in lines if l]
    if nonempty and sum(map(len, nonempty)) / len(nonempty) < 30:
        text = re.sub(r"(?<!\n)\n(?!\n)", " ", "\n".join(lines))
        text = re.sub(r" *\( *([^()\n]{1,60}?) *\) *", r" (\1) ", text)
    text = re.sub(r"<sup>.*?</sup>", "", text)              # citation markers like [1]
    text = re.sub(r"(?m)^\s*\\?\[edit\\?\]\s*$\n?", "", text)  # wiki [edit] links
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


_A_TAG = re.compile(r"(?is)<a\b[^>]*?href\s*=\s*[\"']([^\"'#][^\"']*)[\"'][^>]*>(.*?)</a>")
_JUNK_LINK = re.compile(r"(?i)(login|log-in|signin|sign-in|signup|sign-up|register|password_reset|"
                        r"privacy|terms|cookie|legal|/help/?$|javascript:|mailto:|tel:)")
_JUNK_TEXT = {"skip to content", "sign in", "sign up", "log in", "home", "menu", "more", "close",
              "next", "previous", "share", "subscribe", "contact", "about", "careers", "pricing"}
MAX_LINKS = 30


def _extract_links(html: str, base_url: str) -> list[tuple[str, str]]:
    """Meaningful links (text, absolute URL), same-site first, so the model can follow real links
    instead of guessing URLs on index pages (blogs, release lists, trending pages)."""
    base_host = urlparse(base_url).hostname or ""
    # Site menus and footers aren't content: drop them so the list shows the page's own items
    body = re.sub(r"(?is)<(header|nav|footer|aside)\b[^>]*>.*?</\1>", " ", html)
    # Items in <article> blocks (repo rows, blog posts, news items) come first
    articles = " ".join(re.findall(r"(?is)<article\b[^>]*>.*?</article>", body))
    base_path = urlparse(base_url).path.rstrip("/")
    seen, same, other = set(), [], []
    for href, inner in _A_TAG.findall(articles) + _A_TAG.findall(body):
        text = re.sub(r"\s+", " ", unescape(re.sub(r"(?s)<[^>]+>", " ", inner))).strip()
        url = urljoin(base_url, unescape(href.strip()))
        if not url.startswith(("http://", "https://")) or _JUNK_LINK.search(url):
            continue
        parsed = urlparse(url)
        if parsed.query and parsed.hostname == urlparse(base_url).hostname \
                and parsed.path.rstrip("/") == base_path:
            continue  # filter/sort variants of this same page (?lang=..., ?since=...)
        if len(text) < 2 or len(text) > 120 or text.lower() in _JUNK_TEXT \
                or re.fullmatch(r"[\d.,kKmM+ ]+", text):  # star/fork/comment counts
            continue
        key = url.split("#")[0].rstrip("/")
        if key in seen or key == base_url.split("#")[0].rstrip("/"):
            continue
        seen.add(key)
        (same if (urlparse(url).hostname or "").endswith(base_host) else other).append((text, url))
    return (same + other)[:MAX_LINKS]


def _looks_blocked(status: int, text: str) -> bool:
    if status in (401, 403, 429, 503):
        return True
    if status >= 400:  # real errors like 404: a browser won't help
        return False
    low = text[:3000].lower()
    signals = ("enable javascript", "verify you are human", "are you a robot", "captcha",
               "checking your browser", "access denied", "just a moment")
    return len(text) < 300 or any(s in low for s in signals)


# Common cookie/consent buttons; clicking one usually reveals the real content.
CONSENT = (
    'button:has-text("Accept all")', 'button:has-text("Accept All")', 'button:has-text("I agree")',
    'button:has-text("Agree")', 'button:has-text("Accept")', 'button:has-text("Allow all")',
    'button:has-text("Got it")', "#onetrust-accept-btn-handler", '[aria-label*="accept" i]',
)


def _render(url: str, timeout_ms: int = 25000) -> dict | None:
    """Render in headless Chromium (Python Playwright); {url, status, title, html} or None."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
            try:
                ctx = browser.new_context(user_agent=UA, locale="en-US",
                                          viewport={"width": 1280, "height": 900})
                ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                page = ctx.new_page()
                resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                try:
                    page.wait_for_load_state("networkidle", timeout=5000)
                except Exception:
                    pass
                for sel in CONSENT:
                    el = page.locator(sel).first
                    try:
                        if el.is_visible():
                            el.click(timeout=1500)
                            page.wait_for_timeout(800)
                            break
                    except Exception:
                        pass
                html = page.content()
                return {"url": page.url, "status": resp.status if resp else 0,
                        "title": page.title(), "html": html} if html else None
            finally:
                browser.close()
    except Exception:
        return None


# ---------------------------------------------------------------- fetch
def _load(url: str, render: bool = True, timeout: float = 20.0) -> dict:
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]

    status, final_url, title, text, via = 0, url, "", "", "http"
    links: list[tuple[str, str]] = []
    err = None
    try:
        with _client(timeout) as c, c.stream("GET", url) as r:
            status, final_url = r.status_code, str(r.url)
            ctype = r.headers.get("content-type", "").lower()
            chunks, size = [], 0
            for chunk in r.iter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    break
                chunks.append(chunk)
            raw = b"".join(chunks)
        if "pdf" in ctype or final_url.lower().endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            title = (reader.metadata.title if reader.metadata and reader.metadata.title else "")
            text = "\n\n".join(f"[page {i + 1}]\n{(p.extract_text() or '').strip()}"
                               for i, p in enumerate(reader.pages))
        elif "html" in ctype or "xml" in ctype or not ctype:
            html_doc = raw.decode(r.encoding or "utf-8", errors="replace")
            title, text = _extract_html(html_doc, final_url)
            links = _extract_links(html_doc, final_url)
        elif ctype.startswith("text/") or "json" in ctype:
            text = raw.decode(r.encoding or "utf-8", errors="replace")
        else:
            raise ToolError(f"Unsupported content type '{ctype}' (not a web page, PDF or text).")
    except ToolError:
        raise
    except httpx.TimeoutException:
        err = "timed out"
    except httpx.HTTPError as e:
        err = type(e).__name__

    if render and (err or _looks_blocked(status, text)):
        rendered = _render(url)
        if rendered:
            r_title, r_text = _extract_html(rendered["html"], rendered["url"])
            if len(r_text) > len(text):
                status, final_url, title, text, via = (rendered["status"] or status, rendered["url"],
                                                       r_title or rendered.get("title", ""), r_text,
                                                       "headless browser")
                links = _extract_links(rendered["html"], rendered["url"])
    if err and not text:
        raise ToolError(f"Request failed ({err}). The site may be down or slow; try a different source.")

    doc = {"status": status, "url": final_url, "title": title, "text": text, "via": via,
           "links": links}
    if 200 <= status < 400 and text:
        _cache[url] = (time.time(), doc)
    return doc


def fetch(url: str, offset: int = 0, max_chars: int = DEFAULT_CHARS) -> str:
    url = _check_url(url)
    max_chars = max(1000, min(int(max_chars or DEFAULT_CHARS), 30_000))
    offset = max(0, int(offset or 0))
    doc = _load(url)
    status, text = doc["status"], doc["text"]
    head = [f"URL: {doc['url']}", f"Status: {status}"]
    if doc["title"]:
        head.insert(0, f"Title: {doc['title']}")
    if doc["via"] != "http":
        head.append(f"Fetched via: {doc['via']}")
    if status in (404, 410):
        host = urlparse(url).hostname or ""
        _not_found[host] = _not_found.get(host, 0) + 1
        if _not_found[host] >= 2:
            root = f"{urlparse(url).scheme}://{host}/"
            return "\n".join(head + [
                f"Error: HTTP {status}. This is not-found #{_not_found[host]} on {host}: STOP guessing "
                f"URLs on this site. Fetch an index page (e.g. {root}) and pick a real link from its "
                "'Links on this page' list, or use web_search to find the exact URL."])
    if status >= 400:
        hint = _hint(status)
        preview = text[:500]
        return "\n".join(head + [f"Error: HTTP {status}. {hint}"] +
                         ([f"Page text preview:\n{preview}"] if preview else []))
    if not text:
        return "\n".join(head + ["The page has no readable text (it may be an app that needs a "
                                 "login, or mostly images). Try a different source."])
    chunk = text[offset:offset + max_chars]
    if not chunk:
        return "\n".join(head + [f"Offset {offset} is past the end of the page ({len(text)} chars)."])
    end = offset + len(chunk)
    head.append(f"Content: chars {offset}-{end} of {len(text)}")
    out = "\n".join(head) + "\n\n" + chunk
    if end < len(text):
        out += (f"\n\n[... {len(text) - end} more characters. Call web_fetch with offset={end} "
                "to continue, only if needed.]")
    if offset == 0 and doc.get("links"):
        out += "\n\nLinks on this page (follow these instead of guessing URLs):\n" + "\n".join(
            f"- {t} -> {u}" for t, u in doc["links"])
    return out


# ---------------------------------------------------------------- search
def _searxng(query: str, n: int, time_range: str | None, category: str | None) -> list[dict]:
    params = {"q": query, "format": "json", "categories": category or "general", "language": "en"}
    if time_range:
        params["time_range"] = time_range
    r = httpx.get(SEARXNG, params=params, timeout=15)
    r.raise_for_status()
    out = []
    for item in r.json().get("results", []):
        out.append({"title": item.get("title", ""), "url": item.get("url", ""),
                    "snippet": item.get("content", ""), "date": item.get("publishedDate") or "",
                    "engines": ",".join(item.get("engines", []))})
        if len(out) >= n:
            break
    return out


def _ddg_lite(query: str, n: int) -> list[dict]:
    r = httpx.post("https://lite.duckduckgo.com/lite/", data={"q": query}, headers=HEADERS,
                   timeout=15, follow_redirects=True)
    r.raise_for_status()
    html = r.text
    links = re.findall(r'<a[^>]+href="([^"]+)"[^>]*class=.result-link.[^>]*>(.*?)</a>', html, re.S)
    snippets = re.findall(r"<td[^>]*class=.result-snippet.[^>]*>(.*?)</td>", html, re.S)
    clean = lambda s: re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", s))).strip()
    out = []
    for i, (href, title) in enumerate(links[:n]):
        m = re.search(r"uddg=([^&]+)", href)
        url = httpx.URL("http://x/?u=" + m.group(1)).params["u"] if m else href
        out.append({"title": clean(title), "url": url,
                    "snippet": clean(snippets[i]) if i < len(snippets) else "", "date": "",
                    "engines": "duckduckgo-lite"})
    return out


SKIP_EXTRACT = ("youtube.com", "youtu.be", "x.com", "twitter.com", "instagram.com", "facebook.com",
                "tiktok.com", "reddit.com/gallery")
EXTRACT_CHARS = 900
EXTRACT_TIMEOUT = 6.0
_WORD = re.compile(r"[a-z0-9][a-z0-9.\-]*")


def _best_passages(text: str, query: str, limit: int = EXTRACT_CHARS) -> str:
    """The paragraphs that share the most words with the query, in page order."""
    terms = {w for w in _WORD.findall(query.lower()) if len(w) > 2}
    paras = []
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        # Long blocks (tables, lists, run-on text) are scored line by line so a matching row
        # like "| 3.14 | stable |" isn't lost behind the block's first 500 characters
        parts = block.splitlines() if len(block) > 400 else [block]
        paras += [p.strip() for p in parts if len(p.strip()) > 20]
    if not paras:
        return text[:limit]
    scored = []
    for i, p in enumerate(paras):
        words = set(_WORD.findall(p.lower()))
        hits = len(terms & words)
        has_number = bool(re.search(r"\d", p))  # prices, dates, versions, scores
        scored.append((hits + 0.5 * has_number - i * 0.01, i))
    picked, total = [], 0
    for _score, i in sorted(scored, reverse=True):
        p = re.sub(r"\s+", " ", paras[i])[:500]
        if total + len(p) > limit and picked:
            break
        picked.append(i)
        total += len(p)
    return " … ".join(re.sub(r"\s+", " ", paras[i])[:500] for i in sorted(picked))


def _extract(url: str, query: str) -> str:
    try:
        doc = _load(_check_url(url), render=False, timeout=EXTRACT_TIMEOUT)
    except Exception:
        return ""
    if doc["status"] >= 400 or len(doc["text"]) < 200 or _looks_blocked(doc["status"], doc["text"]):
        return ""
    return _best_passages(doc["text"], query)


def search(query: str, max_results: int = 8, time_range: str | None = None,
           category: str | None = None, extracts: int = 2) -> str:
    query = (query or "").strip()
    if not query:
        raise ToolError("Empty query.")
    n = max(1, min(int(max_results or 8), 20))
    note = ""
    try:
        results = _searxng(query, n, time_range, category)
    except Exception:
        note = "(local search engine unavailable, used DuckDuckGo Lite fallback)\n"
        try:
            results = _ddg_lite(query, n)
        except Exception as e:
            raise ToolError(f"Search failed: {type(e).__name__}. Try again in a moment.")
    if not results:
        return note + f"No results for '{query}'. Try fewer or different keywords."
    # Read the top results in parallel (plain download only, short timeout) and attach the
    # passages that best match the query, so simple questions need no separate fetch.
    want = max(0, min(int(extracts if extracts is not None else 2), 4))
    targets = [r["url"] for r in results if not any(d in r["url"] for d in SKIP_EXTRACT)][:want]
    found: dict[str, str] = {}
    if targets:
        with ThreadPoolExecutor(max_workers=len(targets)) as pool:
            futures = {pool.submit(_extract, u, query): u for u in targets}
            done, _ = wait(futures, timeout=EXTRACT_TIMEOUT + 2)
            for f in done:
                found[futures[f]] = f.result() or ""

    lines = [note + f"Results for '{query}' (today is {time.strftime('%A %Y-%m-%d')}):"]
    for i, r in enumerate(results, 1):
        date = f" ({r['date'][:10]})" if r["date"] else ""
        lines.append(f"\n{i}. {r['title']}{date}\n   {r['url']}\n   {r['snippet'][:300]}")
        if found.get(r["url"]):
            lines.append(f"   Extract: {found[r['url']]}")
    if found and any(found.values()):
        lines.append("\nIf the extracts answer the question, answer now (cite the URLs). Otherwise "
                     "web_fetch the most relevant URL.")
    else:
        lines.append("\nNext: web_fetch the most relevant URLs to read the full pages.")
    return "\n".join(lines)


# ---------------------------------------------------------------- docs (Context7)
CONTEXT7 = "https://context7.com/api/v2/"
DOCS_CHARS = 8_000


def _context7(path: str, params: dict):
    key = os.environ.get("CONTEXT7_API_KEY")  # optional: higher rate limits
    try:
        r = httpx.get(CONTEXT7 + path, params=params, timeout=20, follow_redirects=True,
                      headers={"Authorization": f"Bearer {key}"} if key else {})
    except httpx.HTTPError as e:
        raise ToolError(f"The docs service did not answer ({type(e).__name__}). Use web_search instead.")
    if r.status_code == 429:
        raise ToolError("The docs service is rate limited. Use web_search instead.")
    if r.status_code >= 400:
        raise ToolError(f"The docs service returned HTTP {r.status_code}. Use web_search instead.")
    return r.json() if path == "libs/search" else r.text


def docs(library: str, query: str) -> str:
    library, others = library.strip(), []
    if not library.startswith("/"):
        libs = _context7("libs/search", {"libraryName": library, "query": query}).get("results", [])
        if not libs:
            raise ToolError(f"No docs found for '{library}'. Check the name, or use web_search.")
        # An exact name wins; otherwise the service's own order (relevance) decides
        libs.sort(key=lambda l: (l.get("title", "").lower() != library.lower()))
        library, others = libs[0]["id"], [l["id"] for l in libs[1:4]]
    text = _context7("context", {"libraryId": library, "query": query, "type": "txt"}).strip()
    if not text:
        raise ToolError(f"{library} has nothing on '{query}'. Rephrase, or use web_search.")
    if len(text) > DOCS_CHARS:
        text = text[:DOCS_CHARS].rsplit("\n", 1)[0] + "\n[... cut; ask a narrower question for more]"
    head = f"Docs: {library}" + (f" (other matches: {', '.join(others)})" if others else "")
    return f"{head}\n\n{text}"


# ---------------------------------------------------------------- MCP stdio loop
def _reply(msg_id, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": msg_id}
    msg["error" if error else "result"] = error or result
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main() -> None:
    handlers = {"search": search, "fetch": fetch, "docs": docs}
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, msg_id = msg.get("method"), msg.get("id")
        if msg_id is None:
            continue  # notification
        if method == "initialize":
            _reply(msg_id, {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "web-tools", "version": "1.0"}})
        elif method == "tools/list":
            _reply(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params", {})
            fn = handlers.get(params.get("name"))
            if not fn:
                _reply(msg_id, error={"code": -32601, "message": f"unknown tool {params.get('name')}"})
                continue
            try:
                text, is_err = fn(**(params.get("arguments") or {})), False
            except ToolError as e:
                text, is_err = f"Error: {e}", True
            except TypeError as e:
                text, is_err = f"Error: bad arguments ({e})", True
            except Exception as e:  # never crash the server on one bad page
                text, is_err = f"Error: {type(e).__name__}: {e}", True
            _reply(msg_id, {"content": [{"type": "text", "text": text}], "isError": is_err})
        elif method == "ping":
            _reply(msg_id, {})
        else:
            _reply(msg_id, error={"code": -32601, "message": f"method not found: {method}"})


if __name__ == "__main__":
    main()
