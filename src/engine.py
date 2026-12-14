"""Model yükleme, etiket önerisi ve 'Bugün Hatırla' eylemleri.

Streamlit'e bağımlı değildir; `app.py` önbellek sarmalayıcılarıyla, `api/` doğrudan kullanır.
"""
from __future__ import annotations

import logging

import numpy as np

from src.recall import DURUM_ARSIV

logger = logging.getLogger(__name__)

PRIMARY_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
FALLBACK_MODEL = "all-MiniLM-L6-v2"
TAG_SUGGEST_THRESHOLD = 0.25
TAG_SUGGEST_LIMIT = 5

RECALL_ACTIONS = ("hatirladim", "arsivle", "not")


def load_sentence_transformer():
    """(model, model_adı, yedeğe_düştü_mü). Çok dilli model indirilemezse cache'teki İngilizce modele düşer."""
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(PRIMARY_MODEL), PRIMARY_MODEL, False
    except Exception:
        logger.warning("Çok dilli model indirilemedi; cache'teki %s kullanılıyor.", FALLBACK_MODEL)
        # local_files_only: ağa hiç çıkmadan HF cache'inden yükler (SSL/proxy kısıtlarında da çalışır)
        return SentenceTransformer(FALLBACK_MODEL, local_files_only=True), FALLBACK_MODEL, True


def suggest_tags(
    text_vec: np.ndarray,
    tag_vecs: np.ndarray,
    tags: list[str],
    limit: int = TAG_SUGGEST_LIMIT,
    threshold: float = TAG_SUGGEST_THRESHOLD,
) -> list[str]:
    """Metin vektörüne en yakın mevcut etiketler (normalize vektörler, kosinüs > eşik)."""
    tv = np.asarray(tag_vecs, dtype=np.float32)
    if not tags or tv.ndim != 2 or tv.shape[0] != len(tags):
        return []
    sims = tv @ np.asarray(text_vec, dtype=np.float32).reshape(-1)
    top = np.argsort(sims)[::-1][:limit]
    return [tags[i] for i in top if sims[i] > threshold]


def recall_updates(row, action: str, today: str, note: str = "") -> dict:
    """'Bugün Hatırla' eyleminin kayda uygulanacak alanları. Geçersiz eylem/boş notta ValueError."""
    if action == "hatirladim":
        return {"HatirlamaSayisi": int(row["HatirlamaSayisi"]) + 1, "SonGosterim": today}
    if action == "arsivle":
        return {"Durum": DURUM_ARSIV, "SonGosterim": today}
    if action == "not":
        note = (note or "").strip()
        if not note:
            raise ValueError("boş not")
        current = str(row["Aciklama"]).strip()
        return {"Aciklama": f"{current} {note}".strip(), "SonGosterim": today}
    raise ValueError(f"bilinmeyen eylem: {action}")
