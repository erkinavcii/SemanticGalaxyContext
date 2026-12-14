"""Streamlit'ten bağımsız metin normalizasyonu, analiz, URL güvenliği ve hibrit arama çekirdeği."""
from __future__ import annotations

import math
import os
import re
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from src.enrich import canonical_url

DEFAULT_TURKISH_STOPWORDS: set[str] = {
    "ve",
    "ile",
    "bir",
    "bu",
    "için",
    "ama",
    "fakat",
    "o",
    "şu",
    "da",
    "de",
}

DEFAULT_ENGLISH_STOPWORDS: set[str] = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "are",
    "was",
    "were",
    "has",
    "have",
    "can",
    "just",
    "like",
    "such",
    "into",
    "your",
    "about",
    "more",
    "some",
    "also",
    "its",
    "not",
    "but",
    "you",
    "all",
    "any",
    "how",
    "what",
    "when",
    "where",
    "who",
    "which",
    "will",
    "would",
    "could",
    "should",
    "been",
    "being",
    "than",
    "then",
    "them",
    "they",
    "their",
    "there",
    "these",
    "those",
    "very",
    "only",
    "other",
    "over",
    "after",
    "before",
    "between",
    "through",
    "during",
    "without",
    "within",
}

_TOKEN_RE = re.compile(r"[a-zçğıöşü0-9]+")
_DANGEROUS_SCHEME_RE = re.compile(r"^\s*(javascript|data|vbscript)\s*:", re.I)


def _is_null_or_nan(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        res = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return isinstance(res, (bool, np.bool_)) and bool(res)


def _column_texts(df: pd.DataFrame, col: str) -> list[str]:
    if col not in df.columns:
        return [""] * len(df)
    return df[col].fillna("").astype(str).tolist()


def turkish_lower(text: str) -> str:
    """Türkçe büyük İ / birleşik İ karakterlerini bozmadan küçük harfe çevirir."""
    return str(text).replace("İ", "i").replace("I\u0307", "i").lower().replace("i\u0307", "i")


def clean_tags(tag_input) -> str:
    """Virgülle ayrılmış etiketleri temizler, küçük harfe çevirir, tekilleştirir ve sıralar."""
    if _is_null_or_nan(tag_input):
        return "genel"
    tag_str = str(tag_input).strip()
    if not tag_str or tag_str.lower() == "nan":
        return "genel"
    tags = sorted({t for t in (turkish_lower(p.strip()) for p in tag_str.split(",")) if t})
    if not tags:
        return "genel"
    return ", ".join(tags)


def load_stopwords(path: str = "stopwords.txt") -> set[str]:
    """Türkçe stopword dosyasını (varsa) ve temel İngilizce stopword kümesini birleştirir."""
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                file_stops: set[str] = set()
                for line in f:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    file_stops.add(turkish_lower(stripped))
            return file_stops | DEFAULT_ENGLISH_STOPWORDS
        except OSError:
            return DEFAULT_TURKISH_STOPWORDS | DEFAULT_ENGLISH_STOPWORDS
    return DEFAULT_TURKISH_STOPWORDS | DEFAULT_ENGLISH_STOPWORDS


def extract_words_for_analytics(
    df: pd.DataFrame, analysis_type: str, stopwords: set[str]
) -> list[str]:
    """Analiz sekmesi ve kelime bulutu için etiket veya açıklama token listesi üretir."""
    if df.empty:
        return []
    if analysis_type == "Etiketler":
        words: list[str] = []
        for raw_tags in _column_texts(df, "Tags"):
            for item in raw_tags.split(","):
                stripped = item.strip()
                if stripped:
                    words.append(stripped)
        return words

    full_text = turkish_lower(" ".join(_column_texts(df, "Aciklama")))
    tokens = _TOKEN_RE.findall(full_text)
    return [w for w in tokens if len(w) > 2 and not w.isdigit() and w not in stopwords]


def safe_display_url(link: str) -> str:
    """Tehlikeli şemaları ve geçersiz değerleri ayıklayıp güvenli http/https URL'si döndürür."""
    if _is_null_or_nan(link):
        return ""
    raw = str(link).strip()
    if not raw or raw == "#" or raw.lower() == "nan":
        return ""
    compact = re.sub(r"[\x00-\x20]+", "", raw)
    if _DANGEROUS_SCHEME_RE.match(compact):
        return ""
    url = canonical_url(raw)
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https") and bool(parsed.netloc):
        return url
    return ""


def build_embedding_texts(df: pd.DataFrame) -> list[str]:
    """Her satır için Başlık, Açıklama ve Etiketleri içeren embedding metni üretir."""
    if df.empty:
        return []
    return [
        f"{baslik}. {aciklama}. Etiketler: {tags}"
        for baslik, aciklama, tags in zip(
            _column_texts(df, "Baslik"),
            _column_texts(df, "Aciklama"),
            _column_texts(df, "Tags"),
        )
    ]


_PREFIX_MIN_LEN = 4


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(turkish_lower(text))


def _token_matches(query_token: str, field_tokens: list[str]) -> bool:
    """Kelime sınırına göre eşleşme.

    4+ harfli sorgu kelimeleri Türkçe ekler için önek olarak da eşleşir ("müzik" -> "müzikler").
    Kısa kelimeler (ör. "ai") yalnızca birebir eşleşir; "detail" veya "mail" içinde yakalanmaz.
    """
    if len(query_token) < _PREFIX_MIN_LEN:
        return query_token in field_tokens
    return any(ft.startswith(query_token) for ft in field_tokens)


def _contains_phrase(query_tokens: list[str], field_tokens: list[str]) -> bool:
    """Sorgu kelimeleri alanda aynı sırayla ve bitişik geçiyorsa True."""
    n = len(query_tokens)
    if n == 0 or n > len(field_tokens):
        return False
    for start in range(len(field_tokens) - n + 1):
        window = field_tokens[start : start + n]
        if all(_token_matches(q, [f]) for q, f in zip(query_tokens, window)):
            return True
    return False


def compute_lexical_scores(df: pd.DataFrame, query: str) -> np.ndarray:
    """Başlık (%50), etiket (%30) ve açıklama (%20) eşleşmesine göre leksikal skor hesaplar.

    Eşleşme kelime sınırına göredir; alt dize eşleşmesi kullanılmaz.
    """
    if df.empty or query is None or not str(query).strip():
        return np.zeros(len(df), dtype=np.float32)

    all_tokens = _tokenize(str(query))
    tokens = [t for t in all_tokens if len(t) >= 2] or all_tokens
    if not tokens:
        return np.zeros(len(df), dtype=np.float32)

    n_tokens = len(tokens)
    scores = np.zeros(len(df), dtype=np.float32)
    for idx, (baslik, tags, desc) in enumerate(
        zip(
            _column_texts(df, "Baslik"),
            _column_texts(df, "Tags"),
            _column_texts(df, "Aciklama"),
        )
    ):
        title_tokens = _tokenize(baslik)
        tags_tokens = _tokenize(tags)
        desc_tokens = _tokenize(desc)

        title_score = (
            1.0
            if _contains_phrase(all_tokens, title_tokens)
            else sum(1 for t in tokens if _token_matches(t, title_tokens)) / n_tokens
        )
        tags_score = sum(1 for t in tokens if _token_matches(t, tags_tokens)) / n_tokens
        desc_score = sum(1 for t in tokens if _token_matches(t, desc_tokens)) / n_tokens
        scores[idx] = 0.50 * title_score + 0.30 * tags_score + 0.20 * desc_score

    return np.clip(scores, 0.0, 1.0).astype(np.float32)


def compute_hybrid_scores(
    embeddings: np.ndarray,
    query_vec: np.ndarray,
    df: pd.DataFrame,
    query: str,
    lexical_boost: float = 0.25,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Semantik kosinüs benzerliği ile leksikal skoru birleştirir."""
    emb_arr = np.asarray(embeddings, dtype=np.float32)
    if df.empty or emb_arr.size == 0:
        empty = np.zeros(0, dtype=np.float32)
        return empty, empty.copy(), empty.copy()

    if emb_arr.ndim == 1 and len(df) == 1:
        emb_arr = emb_arr.reshape(1, -1)

    qv = np.asarray(query_vec, dtype=np.float32).reshape(-1)
    sem = np.dot(emb_arr, qv).astype(np.float32)
    lex = compute_lexical_scores(df, query)
    hybrid = np.clip(np.clip(sem, 0.0, 1.0) + lexical_boost * lex, 0.0, 1.0).astype(np.float32)
    return hybrid, sem, lex


def relevance_badge(score: float) -> str:
    """Alaka düzeyine göre arayüz rozeti döndürür."""
    if score >= 0.55:
        return "🟢 Çok İlgili"
    if score >= 0.35:
        return "🟡 İlgili"
    return "⚪ Zayıf"
