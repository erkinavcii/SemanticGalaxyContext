"""URL -> metadata (başlık, açıklama, görsel, kaynak, etiket adayları).

Sıra: resmî oEmbed/REST API -> OpenGraph meta etiketleri -> sadece URL.
Kullanıcının sosyal medya oturumu/çerezi ASLA kullanılmaz.
Streamlit'e bağımlı değildir; enrich() hiçbir zaman exception fırlatmaz.
"""
import ipaddress
import re
import socket
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlparse, urlsplit, urlunsplit

import requests

USER_AGENT = "Mozilla/5.0 (compatible; SemanticGalaxy/0.9; kisisel yer imi araci)"
TIMEOUT = 8
MAX_HTML_BYTES = 2_000_000
MAX_REDIRECTS = 3
BLOCKED_ERROR = "iç ağ adresi engellendi"


class BlockedAddressError(Exception):
    """Link iç ağ, loopback ya da başka bir genel olmayan adrese çıkıyor."""


def _resolve(host):
    return [info[4][0] for info in socket.getaddrinfo(host, None)]


def is_public_url(url):
    """Link yalnızca http/https ise ve host'un TÜM adresleri genel internetteyse True.

    API internete açıkken kullanıcı linkiyle sunucunun iç ağına istek atılmasını engeller (SSRF).
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        addresses = _resolve(parts.hostname)
    except (socket.gaierror, UnicodeError, OSError):
        return False
    try:
        return bool(addresses) and all(
            ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses
        )
    except ValueError:
        return False

SOURCES = {
    "youtube": ("youtube.com", "youtu.be"),
    "x": ("twitter.com", "x.com"),
    "tiktok": ("tiktok.com",),
    "instagram": ("instagram.com",),
    "github": ("github.com",),
    "spotify": ("open.spotify.com",),
    "reddit": ("reddit.com", "redd.it"),
}

OEMBED = {
    "youtube": "https://www.youtube.com/oembed?format=json&url={}",
    "x": "https://publish.twitter.com/oembed?omit_script=true&url={}",
    "tiktok": "https://www.tiktok.com/oembed?url={}",
    "spotify": "https://open.spotify.com/oembed?url={}",
    "reddit": "https://www.reddit.com/oembed?url={}",
}


@dataclass
class LinkMeta:
    url: str
    source: str = "web"
    title: str = ""
    description: str = ""
    image: str = ""
    author: str = ""
    tag_candidates: list = field(default_factory=list)
    ok: bool = False
    error: str = ""


def normalize_url(url):
    url = (url or "").strip()
    if not url or url == "#":
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


TRACKING_PARAMS = {"igsh", "igshid", "si", "fbclid", "gclid", "feature", "ref", "ref_src"}


def canonical_url(url):
    """Paylaşım linklerindeki takip parametrelerini atar; aynı içerik = aynı link (tekrar kontrolü için)."""
    url = normalize_url(url)
    if not url:
        return ""
    parts = urlsplit(url)
    drop = TRACKING_PARAMS | ({"s", "t"} if detect_source(url) == "x" else set())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() not in drop and not k.lower().startswith("utm_")]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), ""))


def detect_source(url):
    host = urlparse(url).netloc.lower()
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    for name, domains in SOURCES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return "web"


def extract_hashtags(text, limit=5):
    tags = []
    for t in re.findall(r"#(\w{2,30})", text or ""):
        t = t.lower()
        if t not in tags and not t.isdigit():
            tags.append(t)
    return tags[:limit]


def strip_hashtags(text):
    return re.sub(r"\s*#\w+", "", text or "").strip()


class _MetaParser(HTMLParser):
    """<meta> etiketlerini, <title>'ı ve <p> metinlerini toplar."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.title, self.paragraphs, self.links = {}, "", [], []
        self._in_title = self._in_p = self._in_a = False
        self._buf, self._buf_a = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content") and key not in self.meta:
                self.meta[key] = a["content"].strip()
        elif tag == "title":
            self._in_title = True
        elif tag == "p":
            self._in_p, self._buf = True, []
        elif tag == "a":
            self._in_a, self._buf_a = True, []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "p" and self._in_p:
            self._in_p = False
            self.paragraphs.append("".join(self._buf).strip())
        elif tag == "a" and self._in_a:
            self._in_a = False
            self.links.append("".join(self._buf_a).strip())

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_p:
            self._buf.append(data)
        if self._in_a:
            self._buf_a.append(data)


def parse_html(html_text):
    p = _MetaParser()
    try:
        p.feed(html_text)
    except Exception:
        pass
    return p


def _get(url, **kw):
    return requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "tr,en;q=0.8"},
                        timeout=TIMEOUT, **kw)


def _fetch_html(url):
    # Yönlendirmeler elle izlenir: her adımda hedef yeniden iç ağ kontrolünden geçer
    for _ in range(MAX_REDIRECTS + 1):
        if not is_public_url(url):
            raise BlockedAddressError(url)
        r = _get(url, stream=True, allow_redirects=False)
        if r.is_redirect and r.headers.get("location"):
            url = urljoin(url, r.headers["location"])
            r.close()
            continue
        break
    else:
        raise requests.TooManyRedirects(url)
    r.raise_for_status()
    if "html" not in r.headers.get("content-type", "").lower():
        r.close()
        return ""
    raw, size = [], 0
    for chunk in r.iter_content(65536):
        raw.append(chunk)
        size += len(chunk)
        if size > MAX_HTML_BYTES:
            break
    r.close()
    raw = b"".join(raw)
    m = re.search(r"charset=([\w-]+)", r.headers.get("content-type", ""), re.I) \
        or re.search(rb'charset=["\']?([\w-]+)', raw[:4096], re.I)
    enc = m.group(1) if m else "utf-8"
    enc = enc.decode() if isinstance(enc, bytes) else enc
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _apply_opengraph(meta, url):
    p = parse_html(_fetch_html(url))
    m = p.meta
    meta.title = meta.title or m.get("og:title") or m.get("twitter:title") or p.title.strip()
    meta.description = meta.description or m.get("og:description") or m.get("description") \
        or m.get("twitter:description", "")
    meta.image = meta.image or m.get("og:image") or m.get("twitter:image", "")


def _apply_oembed(meta, url):
    r = _get(OEMBED[meta.source].format(quote(url, safe="")), allow_redirects=True)
    r.raise_for_status()
    data = r.json()
    meta.author = data.get("author_name", "") or ""
    meta.image = data.get("thumbnail_url", "") or ""
    title = unescape(data.get("title", "") or "")
    if meta.source in ("x", "reddit"):
        p = parse_html(data.get("html", ""))
        if meta.source == "x" and p.paragraphs:
            text = p.paragraphs[0]
            meta.description = text
            meta.title = f"{meta.author}: {strip_hashtags(text)[:70]}".strip(": ")
            meta.tag_candidates = extract_hashtags(text)
        elif meta.source == "reddit" and p.links:
            meta.title = p.links[0]
    elif meta.source == "tiktok":
        meta.description = title
        meta.title = strip_hashtags(title)[:80] or f"{meta.author} TikTok videosu"
        meta.tag_candidates = extract_hashtags(title)
    else:
        meta.title = title


def _apply_github(meta, url):
    parts = [s for s in urlparse(url).path.split("/") if s]
    if len(parts) < 2:
        raise ValueError("repo URL'si değil")
    r = _get(f"https://api.github.com/repos/{parts[0]}/{parts[1]}")
    r.raise_for_status()
    d = r.json()
    meta.title = d.get("full_name", "")
    meta.description = d.get("description") or ""
    meta.image = (d.get("owner") or {}).get("avatar_url", "")
    meta.author = (d.get("owner") or {}).get("login", "")
    meta.tag_candidates = [t.lower() for t in (d.get("topics") or [])][:5]


def _clean(text):
    # Görünmez yön/sıfır genişlik karakterlerini at (ör. Google başlıklarındaki U+200E)
    return re.sub("[\u200b-\u200f\u202a-\u202e\ufeff]", "", text or "").strip()


def enrich(raw_url):
    url = canonical_url(raw_url)
    meta = LinkMeta(url=url)
    if not url:
        meta.error = "geçersiz link"
        return meta
    if not is_public_url(url):
        meta.error = BLOCKED_ERROR
        return meta
    meta.source = detect_source(url)
    errors = []
    try:
        if meta.source in OEMBED:
            _apply_oembed(meta, url)
        elif meta.source == "github":
            _apply_github(meta, url)
    except Exception as e:
        errors.append(f"api: {type(e).__name__}")
    if meta.source == "reddit":
        parts = [s for s in urlparse(url).path.split("/") if s]
        if len(parts) >= 2 and parts[0] == "r" and parts[1].lower() not in meta.tag_candidates:
            meta.tag_candidates.append(parts[1].lower())
    # oEmbed açıklama vermiyorsa (YouTube, Spotify, Instagram, genel web) OpenGraph'a düş
    if not meta.description or not meta.title:
        try:
            _apply_opengraph(meta, url)
        except Exception as e:
            errors.append(f"og: {type(e).__name__}")
    meta.title, meta.description = _clean(meta.title), _clean(meta.description)
    meta.ok = bool(meta.title or meta.description)
    meta.error = "; ".join(errors) if not meta.ok else ""
    return meta
