"""'Bugün Hatırla' döngüsü: uzun süredir görülmeyen ve az hatırlanan kayıtları öne çıkarır.

Skor = son görülmeden bu yana gün / (1 + hatırlama sayısı). Seçim skorla ağırlıklı rastgeledir
(Efraimidis-Spirakis anahtarlarıyla, tekrarsız). `seed` verildiğinde her kaydın anahtarı
(tohum, kayıt kimliği) özetinden türetilir: aynı gün aynı kayıtlar seçilir ve bir kayıt ele
alınıp havuzdan çıkınca diğer seçimler yerinde kalır, boşalan yere sıradaki gelir.

k slotun 1'i (varsa) açıklaması kısa bir kayda ayrılır: kullanıcıdan "bu neydi?" notu istenir.
Arşivdeki kayıtlar hiç seçilmez.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

KISA_ACIKLAMA = 20
DURUM_HAZIR = "hazir"
DURUM_ARSIV = "arsiv"
DURUMLAR = (DURUM_HAZIR, DURUM_ARSIV)
VARSAYILAN_EKLENME = pd.Timestamp("2025-01-01", tz="UTC")


def ensure_recall_columns(df: pd.DataFrame) -> pd.DataFrame:
    """SonGosterim / HatirlamaSayisi / Durum kolonlarını ekler ve geçerli değerlere çeker."""
    out = df.copy()
    if "SonGosterim" not in out.columns:
        out["SonGosterim"] = ""
    out["SonGosterim"] = out["SonGosterim"].fillna("").astype(str).replace("nan", "")

    if "HatirlamaSayisi" not in out.columns:
        out["HatirlamaSayisi"] = 0
    out["HatirlamaSayisi"] = (
        pd.to_numeric(out["HatirlamaSayisi"], errors="coerce").fillna(0).clip(lower=0).astype(int)
    )

    if "Durum" not in out.columns:
        out["Durum"] = DURUM_HAZIR
    durum = out["Durum"].fillna("").astype(str).str.strip().str.lower()
    out["Durum"] = durum.where(durum.isin(DURUMLAR), DURUM_HAZIR)
    return out


def recall_id(baslik, link) -> str:
    """Kaydın sırası değişse de sabit kalan kimlik (başlık + link özeti)."""
    raw = f"{'' if baslik is None else baslik}\x1f{'' if link is None else link}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_recall_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Uygulama verisinden pick_for_recall'un beklediği çerçeveyi üretir (index korunur)."""
    data = ensure_recall_columns(df)
    created = pd.to_datetime(
        data.get("EklenmeTarihi", pd.Series("", index=data.index)), utc=True, errors="coerce"
    ).fillna(VARSAYILAN_EKLENME)
    son = pd.to_datetime(data["SonGosterim"].replace("", None), utc=True, errors="coerce")
    return pd.DataFrame(
        {
            "id": [recall_id(b, lk) for b, lk in zip(data["Baslik"], data["Link"])],
            "aciklama": data["Aciklama"].fillna("").astype(str),
            "created_at": created,
            "son_gosterim": son,
            "gosterim_sayisi": data["HatirlamaSayisi"],
            "durum": data["Durum"],
        },
        index=data.index,
    )


def _uniform_keys(ids, seed: int | None, rng: np.random.Generator) -> np.ndarray:
    if seed is None:
        return rng.random(len(ids))
    keys = []
    for rid in ids:
        digest = hashlib.sha256(f"{seed}:{rid}".encode("utf-8")).hexdigest()
        keys.append((int(digest[:13], 16) + 0.5) / 16**13)
    return np.asarray(keys, dtype=np.float64)


def pick_for_recall(df, k=3, now=None, rng=None, seed=None):
    """df kolonları: id, aciklama, created_at, son_gosterim, gosterim_sayisi, durum.

    Seçilen satırları (orijinal index ile, `skor` kolonu eklenmiş) seçim sırasıyla döndürür.
    """
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    rng = rng if rng is not None else np.random.default_rng()
    pool = df[df["durum"] == DURUM_HAZIR].copy()
    if pool.empty or k <= 0:
        return pool.iloc[0:0]

    created = pd.to_datetime(pool["created_at"], utc=True)
    last = pd.to_datetime(pool["son_gosterim"], utc=True).fillna(created)
    days = ((now - last).dt.total_seconds() / 86400).clip(lower=0.5)
    pool["skor"] = days / (1 + pd.to_numeric(pool["gosterim_sayisi"], errors="coerce").fillna(0))

    u = _uniform_keys(pool["id"].tolist(), seed, rng)
    # Efraimidis-Spirakis: anahtar = log(u) / ağırlık; büyük anahtar önce seçilir
    pool["_anahtar"] = np.log(u) / pool["skor"].to_numpy(dtype=np.float64)

    chosen: list = []
    eksik = pool[pool["aciklama"].fillna("").astype(str).str.strip().str.len() < KISA_ACIKLAMA]
    if not eksik.empty:
        chosen.append(eksik["_anahtar"].idxmax())
    rest = pool.drop(index=chosen).sort_values("_anahtar", ascending=False)
    chosen += list(rest.index[: max(0, k - len(chosen))])
    return pool.loc[chosen].drop(columns="_anahtar")
