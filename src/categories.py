"""Otomatik kategori: gönderi açıklamasını örneklerden öğrenilmiş kategorilerle eşler (ücretli servis yok).

Her kategorinin Türkçe ve İngilizce uydurma örnek açıklamaları ve anahtar kelimeleri vardır
(`assets/kategoriler.json`). En olası kategorinin olasılığı `ESIK`in altındaysa ya da ikinciyle arası `FARK`tan
azsa kategori ATANMAZ: yanlış kategori, boş kategoriden daha can sıkıcıdır. "Link bio'da", "günaydın" gibi konu
taşımayan metinler de boş kalır. Ölçüm: `scripts/kategori_olc.py`.
"""
from __future__ import annotations

import hashlib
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
# Konu taşımayan metinler: ayrı bir sınıf olarak öğrenilir, kategori atanmaz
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


# Aramanın modelinden ayrı, sınıflandırmada belirgin daha isabetli ücretsiz model (küçültülmüş sürümü ~280 MB).
# Uydurma açıklamalarda "kategori verirse %90 doğru" sınırında 100 gönderinin yaklaşık 80'ine kategori verebildi,
# aramanın modeli aynı örneklerle 64'üne.
KATEGORI_REPO = "Xenova/multilingual-e5-base"
KATEGORI_DOSYA = "onnx/model_quantized.onnx"
ONEK = "query: "  # e5 modelleri metnin başında bunu bekler

KELIME_AGIRLIGI = 0.1
DUZENLEME = 3.0  # lojistik regresyonun C'si
ESIK = 0.20  # en olası kategorinin olasılığı
FARK = 0.15  # ikinciyle arasındaki en az fark


@dataclass(frozen=True)
class Tahmin:
    kategori: str  # boşsa emin olunamadı
    puan: float
    fark: float
    en_yakin: str  # eşik geçilmese de en olası kategori ("" = konusuz)


class Siniflandirici:
    """Metin vektörü ve anahtar kelimelerden kategori olasılıkları (lojistik regresyon, numpy ağırlıkları)."""

    def __init__(self, orta: np.ndarray, agirlik: np.ndarray, sabit: np.ndarray):
        self.orta, self.agirlik, self.sabit = orta, agirlik, sabit

    @staticmethod
    def _ozellik(emb: np.ndarray, kelime: np.ndarray, orta: np.ndarray) -> np.ndarray:
        # e5 vektörlerinin ortak yönü büyüktür; çıkarılınca kategoriler ayrışır
        x = emb - orta
        x = x / np.clip(np.linalg.norm(x, axis=1, keepdims=True), 1e-9, None)
        return np.hstack([x, KELIME_AGIRLIGI * np.sqrt(np.minimum(kelime, 3))])

    @classmethod
    def egit(cls, emb: np.ndarray, kelime: np.ndarray, hedef: np.ndarray) -> Siniflandirici:
        from sklearn.linear_model import LogisticRegression

        orta = emb.mean(axis=0)
        model = LogisticRegression(C=DUZENLEME, max_iter=500, class_weight="balanced")
        model.fit(cls._ozellik(emb, kelime, orta), hedef)
        return cls(orta, model.coef_, model.intercept_)

    def olasilik(self, emb: np.ndarray, kelime: np.ndarray) -> np.ndarray:
        z = self._ozellik(emb, kelime, self.orta) @ self.agirlik.T + self.sabit
        z = np.exp(z - z.max(axis=1, keepdims=True))
        return z / z.sum(axis=1, keepdims=True)


class Kategorici:
    """Örneklerle bir kez eğitilir (birkaç saniye), sonuç `cache_dir`de saklanır; model ilk kullanımda yüklenir."""

    def __init__(self, model_yukle: Callable[[], object], cache_dir: str | Path | None = None):
        self._model_yukle = model_yukle
        self._dosya = Path(cache_dir) / "kategorici.npz" if cache_dir else None
        self._adlar = [*KATEGORILER, ""]
        self._model = None
        self._siniflandirici: Siniflandirici | None = None

    def _encode(self, metinler: list[str]) -> np.ndarray:
        if self._model is None:
            self._model = self._model_yukle()
        return np.asarray(self._model.encode([ONEK + m for m in metinler], normalize_embeddings=True))

    def ornekler(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(vektörler, anahtar kelime sayıları, kategori numaraları)."""
        listeler = [*KATEGORILER.values(), KONUSUZ]
        metinler = [metin_hazirla(o) for liste in listeler for o in liste]
        hedef = np.repeat(np.arange(len(listeler)), [len(liste) for liste in listeler])
        return self._encode(metinler), np.stack([kelime_sayilari(m) for m in metinler]), hedef

    @staticmethod
    def _anahtar() -> str:
        ayar = [_VERI, KATEGORI_REPO, KATEGORI_DOSYA, ONEK, KELIME_AGIRLIGI, DUZENLEME]
        return hashlib.sha256(json.dumps(ayar, ensure_ascii=False).encode("utf-8")).hexdigest()

    def hazirla(self) -> Siniflandirici:
        """Saklanan sonucu okur; yoksa ya da örnekler değiştiyse yeniden eğitir."""
        if self._siniflandirici is None and self._dosya and self._dosya.exists():
            try:
                with np.load(self._dosya) as z:
                    if str(z["anahtar"]) == self._anahtar():
                        self._siniflandirici = Siniflandirici(z["orta"], z["agirlik"], z["sabit"])
            except (OSError, ValueError, KeyError):
                pass  # bozuk dosya: yeniden eğitilir
        if self._siniflandirici is None:
            s = self._siniflandirici = Siniflandirici.egit(*self.ornekler())
            if self._dosya:
                self._dosya.parent.mkdir(parents=True, exist_ok=True)
                np.savez(self._dosya, anahtar=self._anahtar(), orta=s.orta, agirlik=s.agirlik, sabit=s.sabit)
        return self._siniflandirici

    def tahmin(self, aciklamalar: list[str]) -> list[Tahmin]:
        metinler = [metin_hazirla(a) for a in aciklamalar]
        dolu = [i for i, m in enumerate(metinler) if konu_var_mi(m)]
        sonuc = [Tahmin("", 0.0, 0.0, "")] * len(metinler)
        if not dolu:
            return sonuc
        siniflandirici = self.hazirla()
        kelime = np.stack([kelime_sayilari(metinler[i]) for i in dolu])
        for i, p in zip(dolu, siniflandirici.olasilik(self._encode([metinler[i] for i in dolu]), kelime)):
            sonuc[i] = karar(p, self._adlar)
        return sonuc


def karar(olasiliklar: np.ndarray, adlar: list[str]) -> Tahmin:
    ilk, ikinci = np.argsort(olasiliklar)[::-1][:2]
    ad, puan, fark = adlar[ilk], float(olasiliklar[ilk]), float(olasiliklar[ilk] - olasiliklar[ikinci])
    return Tahmin(ad if puan >= ESIK and fark >= FARK else "", puan, fark, ad)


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
