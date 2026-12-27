"""Kayıt eklerken tekrar kontrolü: aynı link ve çok yüksek semantik benzerlik."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import numpy as np

from src.enrich import canonical_url

SIMILARITY_THRESHOLD = 0.90

# Aynı gönderi /p/KOD, /reel/KOD, /reels/KOD, /tv/KOD ya da /kullanici/p/KOD olarak gelebilir;
# paylaş menüsü ile Instagram'ın veri dosyası farklı biçim kullanır. /reels/audio/... ses sayfasıdır.
_INSTAGRAM_POST_RE = re.compile(r"^/(?:[^/]+/)?(?:p|reels?|tv)/(?!audio(?:/|$))([A-Za-z0-9_-]+)", re.I)


def link_key(url) -> str:
    """Aynı içeriği gösteren linkleri tek anahtara indirger (takip parametresi, www., sondaki /)."""
    canon = canonical_url(url if isinstance(url, str) else "")
    if not canon:
        return ""
    parts = urlsplit(canon)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host in ("instagram.com", "m.instagram.com"):
        post = _INSTAGRAM_POST_RE.match(parts.path)
        if post:
            return f"instagram.com/p/{post.group(1)}"
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    return f"{host}{path}{query}"


def find_duplicate_link(existing_links, new_link) -> int | None:
    """Yeni link mevcut kayıtlardan birinde varsa o kaydın sırasını (0 tabanlı) döndürür."""
    key = link_key(new_link)
    if not key:
        return None
    for pos, link in enumerate(existing_links):
        if link_key(link) == key:
            return pos
    return None


def find_similar(
    embeddings: np.ndarray,
    query_vec: np.ndarray,
    threshold: float = SIMILARITY_THRESHOLD,
    limit: int = 3,
) -> list[tuple[int, float]]:
    """Normalize embedding'ler arasında eşiği aşan en benzer kayıtları (sıra, skor) olarak döndürür."""
    emb = np.asarray(embeddings, dtype=np.float32)
    if emb.ndim != 2 or emb.shape[0] == 0:
        return []
    qv = np.asarray(query_vec, dtype=np.float32).reshape(-1)
    if qv.shape[0] != emb.shape[1]:
        return []
    sims = emb @ qv
    order = np.argsort(sims)[::-1]
    return [(int(i), float(sims[i])) for i in order[:limit] if sims[i] >= threshold]
