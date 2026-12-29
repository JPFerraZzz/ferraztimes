import html
import re
import time
import unicodedata
import urllib.request

UA = "Mozilla/5.0 (compatible; FerrazTimes/1.0; self-hosted)"


def log(*args):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *args, flush=True)


def http_get(url, headers=None, timeout=15, max_bytes=3_000_000, data=None, method=None):
    """Simple GET (or POST/DELETE with method=). Raises on HTTP errors.

    The urllib timeout applies per socket operation: a server sending one
    byte at a time never exhausts it. So there is also a total deadline (2 x timeout)."""
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h, data=data, method=method)
    deadline = time.monotonic() + 2 * timeout
    chunks, size = [], 0
    with urllib.request.urlopen(req, timeout=timeout) as r:
        while size < max_bytes:
            chunk = r.read1(min(65536, max_bytes - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if time.monotonic() > deadline:
                raise TimeoutError(f"response too slow (more than {2 * timeout} s)")
    return b"".join(chunks)


_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)
_BREAKS = re.compile(r"<br\s*/?>|</p>", re.I)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def strip_html(s):
    if not s:
        return ""
    s = _SCRIPT.sub(" ", s)
    s = _BREAKS.sub(" ", s)
    s = _TAG.sub("", s)
    return _WS.sub(" ", html.unescape(s)).strip()


def no_dashes(s):
    """The paper uses no dashes: they become commas."""
    return re.sub(r"\s*\u2014\s*|\s+\u2013\s+", ", ", s or "")


def clip(s, n):
    """Cuts to n characters, preferably at the end of a sentence."""
    s = (s or "").strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    for sep in (". ", "? ", "! "):
        i = cut.rfind(sep)
        if i >= n * 0.5:
            return cut[: i + 1]
    i = cut.rfind(" ")
    return (cut[:i] if i > 0 else cut).rstrip(",;:") + "..."


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()
