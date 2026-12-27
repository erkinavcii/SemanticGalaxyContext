import numpy as np
import pandas as pd

from scripts.kategori_olc import oku
from src.categories import (
    BOS_GRUPLAR,
    FARK,
    KATEGORILER,
    KONUSUZ,
    ONEK,
    Kategorici,
    elle_degisenler,
    gruplar,
    kategori_ozeti,
    kelime_sayilari,
    konu_var_mi,
    metin_hazirla,
    temiz_kategori,
)

ADLAR = [*KATEGORILER, ""]


class KonuModeli:
    """Örnekleri kategorisinin eksenine koyar; diğer metinlerin konusu `konular`la verilir."""

    def __init__(self, konular: dict[str, dict[str, float]]):
        self.konular = konular
        self.boylar: list[int] = []

    def encode(self, texts, normalize_embeddings=True):
        assert all(t.startswith(ONEK) for t in texts)
        self.boylar.append(len(texts))
        eksen = {metin_hazirla(o): {ad: 1.0} for ad, liste in (*KATEGORILER.items(), ("", KONUSUZ)) for o in liste}
        out = np.zeros((len(texts), len(ADLAR) + 1), dtype=np.float32)
        for i, t in enumerate(t[len(ONEK) :] for t in texts):
            agirlik = eksen.get(t) or next((k for s, k in self.konular.items() if s in t), {})
            for ad, w in agirlik.items():
                out[i, ADLAR.index(ad)] = w
            out[i, -1] = np.sqrt(max(0.0, 1.0 - float((out[i] ** 2).sum())))  # kalan: hiçbir konu
        return out


KONULAR = {
    "net": {"Yemek": 1.0},
    "arada": {"Yemek": 0.7, "Gezi": 0.7},
    "selam": {"": 1.0},
}


def test_prepares_text_without_links_accounts_and_hashtag_piles():
    metin = metin_hazirla("Fırında makarna 🍝\n\nhttps://a.b/c #tarif #yemek #tarif\n\n@ornek.hesap")
    assert metin == "Fırında makarna 🍝 tarif yemek"
    yigin = metin_hazirla("Kısa " + " ".join(f"#etiket{i}" for i in range(30)))
    assert len(yigin.split()) == 9
    assert not konu_var_mi(metin_hazirla("🔥🔥 @ornek.hesap")) and konu_var_mi("makarna tarifi")


def test_assigns_only_when_sure():
    k = Kategorici(lambda: KonuModeli(KONULAR))
    sonuc = k.tahmin(["net bir şey", "arada kalan metin", "selam herkese", "bambaşka bir metin", "", "🔥🔥"])
    assert [t.kategori for t in sonuc] == ["Yemek", "", "", "", "", ""]
    assert sonuc[1].en_yakin in ("Yemek", "Gezi") and sonuc[1].fark < FARK
    assert sonuc[2].en_yakin == "" and sonuc[4].puan == 0


def test_training_is_cached_and_model_loads_lazily(tmp_path):
    modeller = []

    def yukle():
        modeller.append(KonuModeli(KONULAR))
        return modeller[-1]

    k = Kategorici(yukle, cache_dir=tmp_path / "onbellek")
    assert k.tahmin(["", "🔥"])[0].kategori == "" and modeller == []  # konu yoksa model yüklenmez
    ilk = k.tahmin(["net bir şey"])
    assert modeller[0].boylar[0] > 1000 and modeller[0].boylar[1] == 1

    ikinci = Kategorici(yukle, cache_dir=tmp_path / "onbellek").tahmin(["net bir şey"])
    assert modeller[1].boylar == [1]  # örnekler yeniden hesaplanmadı
    assert ikinci[0].kategori == ilk[0].kategori and abs(ikinci[0].puan - ilk[0].puan) < 1e-6

    (tmp_path / "onbellek" / "kategorici.npz").write_bytes(b"bozuk")
    assert Kategorici(yukle, cache_dir=tmp_path / "onbellek").tahmin(["net bir şey"])[0].kategori == "Yemek"


def test_keywords_count_prefixes_whole_words_and_emoji():
    sayi = dict(zip(ADLAR, kelime_sayilari("TARİFLER hazır, ev kedisi 😂 tariff")))
    assert sayi["Yemek"] == 1 and sayi["Hayvanlar"] == 1 and sayi["Mizah"] == 1 and sayi["Araç"] == 0


def test_clean_name_reuses_known_spelling():
    assert temiz_kategori("  Kış   Tatili ") == "Kış Tatili"
    assert temiz_kategori("YEMEK", ["yemek", "Gezi"]) == "yemek"
    assert temiz_kategori("İş", ["iş"]) == "iş"
    assert all(temiz_kategori(g.upper()) == "" for g in ("kategorisiz",)) and temiz_kategori(BOS_GRUPLAR[1]) == ""
    assert temiz_kategori(None) == "" and len(temiz_kategori("a" * 90)) == 60


def test_groups_and_summary():
    df = pd.DataFrame(
        {"Kategori": ["Gezi", "", "Yemek", "", "Yemek"], "Aciklama": ["a", "not", "b", " ", ""]}
    )
    assert gruplar(df).tolist() == ["Gezi", "Kategorisiz", "Yemek", "Açıklamasız", "Yemek"]
    assert [(k["ad"], k["adet"]) for k in kategori_ozeti(df)] == [
        ("Yemek", 2),
        ("Gezi", 1),
        ("Açıklamasız", 1),
        ("Kategorisiz", 1),
    ]
    assert kategori_ozeti(df.iloc[[1, 3]]) == []  # hiç kategori yoksa grup da gösterilmez


def test_table_edit_marks_only_changed_rows_as_manual():
    once = pd.DataFrame({"Kategori": ["Yemek", "Gezi", ""], "KategoriKaynak": ["oto", "oto", ""]})
    sonra = once.copy()
    sonra.loc[0, "Kategori"] = "Tarifler"
    sonra.loc[1, "Kategori"] = None
    sonra.loc[7] = [None, None]  # tabloda yeni açılmış satır
    out = elle_degisenler(once, sonra)
    assert out["Kategori"].tolist() == ["Tarifler", "", "", ""]
    assert out["KategoriKaynak"].iloc[:3].tolist() == ["elle", "elle", ""]


def test_measurement_set_covers_every_category_and_was_not_used_as_example():
    satirlar = oku()
    assert {k for k, _ in satirlar} == {*KATEGORILER, ""}
    metinler = {a.lower() for _, a in satirlar}
    ornekler = {o.lower() for liste in (*KATEGORILER.values(), KONUSUZ) for o in liste}
    assert len(metinler) == len(satirlar) and not ornekler & metinler
