"""Otomatik kategori: gönderi açıklamasını örnek cümlelerle karşılaştırır (ücretli servis yok).

Her kategorinin Türkçe ve İngilizce örnek cümleleri ve anahtar kelimeleri vardır (`assets/kategoriler.json`).
Puan = açıklamanın embedding'inin en yakın örneklere benzerliği + geçen anahtar kelimeler. Puan `ESIK`in
altındaysa ya da ikinci kategoriyle arası `FARK`tan azsa kategori ATANMAZ: yanlış kategori, boş kategoriden
daha can sıkıcıdır. "Link bio'da", "günaydın" gibi konu taşımayan metinler `konusuz` örnekleriyle elenir.
Ölçüm: `scripts/kategori_olc.py`.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.search_core import turkish_lower

_VERI = json.loads((Path(__file__).resolve().parent / "assets" / "kategoriler.json").read_text(encoding="utf-8"))
KATEGORILER: dict[str, list[str]] = {ad: v["ornekler"] for ad, v in _VERI["kategoriler"].items()}
# "tarif*" bu harflerle başlayan her kelimeyi, yıldızsız yazılan yalnızca o kelimeyi (ya da emojiyi) sayar
KELIMELER: dict[str, list[str]] = {ad: v["kelimeler"] for ad, v in _VERI["kategoriler"].items()}
# Konu taşımayan metinler: bunlara yakın açıklamaya kategori atanmaz
KONUSUZ: list[str] = _VERI["konusuz"]

_URL = re.compile(r"https?://\S+|www\.\S+")
_MENTION = re.compile(r"@[\w.]+")
_HASHTAG = re.compile(r"#(\w+)")
_HARF = re.compile(r"[^\W\d_]")
_KELIME = re.compile(r"\w+")
EN_AZ_HARF = 8  # emoji, "Part 2?" gibi metinlerde tahmin edilecek bir şey yok
EN_COK_ETIKET = 8


def metin_hazirla(aciklama: str) -> str:
    """Kategori için okunan metin: link ve @hesap atılır, hashtag'ler sona kelime olarak eklenir.

    Model ilk 128 parçayı okur; uzun hashtag yığını konuyu anlatan cümlelerin yerini almasın diye sayısı sınırlıdır.
    """
    ham = _MENTION.sub(" ", _URL.sub(" ", str(aciklama or "")))
    etiketler = list(dict.fromkeys(_HASHTAG.findall(ham)))[:EN_COK_ETIKET]
    govde = " ".join(_HASHTAG.sub(" ", ham).split())
    return " ".join(p for p in (govde, " ".join(etiketler)) if p)


def konu_var_mi(metin: str) -> bool:
    return len(_HARF.findall(metin)) >= EN_AZ_HARF


def kelime_sayilari(metin: str) -> np.ndarray:
    """Her kategorinin (ve en sonda konusuzun) metinde geçen anahtar kelime sayısı."""
    kucuk = turkish_lower(metin)
    kelimeler = set(_KELIME.findall(kucuk))

    def geciyor(k: str) -> bool:
        if k.endswith("*"):
            return any(t.startswith(k[:-1]) for t in kelimeler)
        return k in kelimeler if k.isalnum() else k in kucuk

    return np.array([*(sum(map(geciyor, liste)) for liste in KELIMELER.values()), 0], dtype=np.float32)


# Yöntem ve eşikler 253 uydurma açıklamayla seçildi (`ayar` kümesi); yeni açıklamalarla ölçüm: kategori_olc.py
YAKIN_ORNEK = 3  # puan: kategorinin en yakın 3 örneğine ortalama benzerlik
KELIME_PUANI = 0.15  # anahtar kelime varsa eklenir (1 kelime 0.15, 2 kelime 0.21, en çok 0.26)
ESIK = 0.36
FARK = 0.10


@dataclass(frozen=True)
class Tahmin:
    kategori: str  # boşsa emin olunamadı
    puan: float
    fark: float
    en_yakin: str  # eşik geçilmese de en yüksek puanlı kategori


class Kategorici:
    """Örnek cümleleri bir kez encode eder, sonra açıklamaları onlarla karşılaştırır."""

    def __init__(self, encode_fn: Callable[[list[str]], np.ndarray]):
        self._encode = encode_fn
        self._adlar = [*KATEGORILER, ""]
        self._ornek_emb: np.ndarray | None = None

    def _ornekler(self) -> np.ndarray:
        if self._ornek_emb is None:
            self._ornek_emb = self._encode([o for liste in (*KATEGORILER.values(), KONUSUZ) for o in liste])
        return self._ornek_emb

    def puanla(self, emb: np.ndarray) -> np.ndarray:
        """(metin, kategori + konusuz) puan tablosu."""
        benzerlik = emb @ self._ornekler().T
        puanlar, bas = [], 0
        for liste in (*KATEGORILER.values(), KONUSUZ):
            dilim = np.sort(benzerlik[:, bas : bas + len(liste)], axis=1)
            puanlar.append(dilim[:, -YAKIN_ORNEK:].mean(axis=1))
            bas += len(liste)
        return np.stack(puanlar, axis=1)

    def tahmin(self, aciklamalar: list[str]) -> list[Tahmin]:
        metinler = [metin_hazirla(a) for a in aciklamalar]
        dolu = [i for i, m in enumerate(metinler) if konu_var_mi(m)]
        sonuc = [Tahmin("", 0.0, 0.0, "")] * len(metinler)
        if not dolu:
            return sonuc
        puanlar = self.puanla(self._encode([metinler[i] for i in dolu]))
        puanlar += KELIME_PUANI * np.sqrt(np.minimum([kelime_sayilari(metinler[i]) for i in dolu], 3))
        for i, p in zip(dolu, puanlar):
            ilk, ikinci = np.argsort(p)[::-1][:2]
            ad, puan, fark = self._adlar[ilk], float(p[ilk]), float(p[ilk] - p[ikinci])
            emin = ad and puan >= ESIK and fark >= FARK
            sonuc[i] = Tahmin(ad if emin else "", puan, fark, ad)
        return sonuc


# --- kayıtlardaki kategori alanı ---
# KategoriKaynak: otomatik kategori kullanıcınınkinden ayırt edilsin, sonraki aktarım onun seçimini ezmesin
KAYNAK_OTO = "oto"
KAYNAK_KOLEKSIYON = "koleksiyon"
KAYNAK_ELLE = "elle"
# Kategorisi boş kayıtların kendi grupları; dosyaya yazılmaz, listede ve süzgeçte hesaplanır
GRUP_KATEGORISIZ = "Kategorisiz"
GRUP_ACIKLAMASIZ = "Açıklamasız"
BOS_GRUPLAR = (GRUP_KATEGORISIZ, GRUP_ACIKLAMASIZ)
EN_UZUN_AD = 60


def temiz_kategori(ad, bilinen: Iterable[str] = ()) -> str:
    """Boşlukları düzeltir; adı yalnızca büyük/küçük harfte ayrılan bilinen bir kategori varsa onu döndürür."""
    temiz = " ".join(str(ad or "").split())[:EN_UZUN_AD].strip()
    anahtar = turkish_lower(temiz)
    if anahtar in {turkish_lower(g) for g in BOS_GRUPLAR}:
        return ""
    return next((b for b in bilinen if turkish_lower(b) == anahtar), temiz)


def gruplar(df: pd.DataFrame) -> np.ndarray:
    """Her kaydın grubu: kategorisi, yoksa `Açıklamasız` ya da `Kategorisiz`."""
    return np.array(
        [
            k or (GRUP_KATEGORISIZ if str(a).strip() else GRUP_ACIKLAMASIZ)
            for k, a in zip(df["Kategori"], df["Aciklama"])
        ],
        dtype=object,
    )


def kategori_ozeti(df: pd.DataFrame) -> list[dict]:
    """Kategoriler ve kayıt sayıları (en kalabalık önce, boş gruplar en sonda). Hiç kategori yoksa boş liste."""
    if df.empty or not df["Kategori"].astype(bool).any():
        return []
    sayilar = Counter(gruplar(df))
    return [
        {"ad": ad, "adet": adet}
        for ad, adet in sorted(sayilar.items(), key=lambda s: (s[0] in BOS_GRUPLAR, -s[1], s[0]))
    ]


def elle_degisenler(once: pd.DataFrame, sonra: pd.DataFrame) -> pd.DataFrame:
    """Tabloda kategorisi değiştirilen (ya da yeni eklenen) satırları "elle" olarak işaretler."""
    out = sonra.copy()
    out["Kategori"] = [temiz_kategori("" if pd.isna(k) else k) for k in out["Kategori"]]
    eski = once["Kategori"].reindex(out.index, fill_value="")
    out.loc[out["Kategori"] != eski, "KategoriKaynak"] = KAYNAK_ELLE
    return out
