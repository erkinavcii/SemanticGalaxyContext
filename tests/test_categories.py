import numpy as np
import pandas as pd

from scripts.kategori_olc import oku
from src.categories import (
    BOS_GRUPLAR,
    KATEGORILER,
    KONUSUZ,
    Kategorici,
    elle_degisenler,
    gruplar,
    kategori_ozeti,
    konu_var_mi,
    metin_hazirla,
    temiz_kategori,
)

ADLAR = [*KATEGORILER, ""]


class KonuEncoder:
    """Örnek cümleleri kategorisinin eksenine koyar; diğer metinlerin konusu `konular`la verilir."""

    def __init__(self, konular: dict[str, dict[str, float]]):
        self.konular = konular
        self.cagri = 0

    def encode(self, texts, normalize_embeddings=True, **_):
        self.cagri += 1
        eksen = {o: {ad: 1.0} for ad, liste in (*KATEGORILER.items(), ("", KONUSUZ)) for o in liste}
        out = np.zeros((len(texts), len(ADLAR) + 1), dtype=np.float32)
        for i, t in enumerate(texts):
            agirlik = eksen.get(t) or next((k for s, k in self.konular.items() if s in t), {})
            for ad, w in agirlik.items():
                out[i, ADLAR.index(ad)] = w
            out[i, -1] = np.sqrt(max(0.0, 1.0 - float((out[i] ** 2).sum())))  # kalan: hiçbir konu
        return out


def test_prepares_text_without_links_accounts_and_hashtag_piles():
    metin = metin_hazirla("Fırında makarna 🍝\n\nhttps://a.b/c #tarif #yemek #tarif\n\n@ornek.hesap")
    assert metin == "Fırında makarna 🍝 tarif yemek"
    yigin = metin_hazirla("Kısa " + " ".join(f"#etiket{i}" for i in range(30)))
    assert len(yigin.split()) == 9
    assert not konu_var_mi(metin_hazirla("🔥🔥 @ornek.hesap")) and konu_var_mi("makarna tarifi")


def test_assigns_only_when_sure():
    enc = KonuEncoder(
        {
            "net": {"Yemek": 0.9},
            "zayif": {"Yemek": 0.2},
            "arada": {"Yemek": 0.68, "Gezi": 0.68},
            "selam": {"": 0.9, "Yemek": 0.3},
        }
    )
    k = Kategorici(enc.encode)
    sonuc = k.tahmin(["net bir tarif", "zayif bir metin", "arada kalan metin", "selam herkese", "", "🔥🔥"])
    assert [t.kategori for t in sonuc] == ["Yemek", "", "", "", "", ""]
    assert sonuc[1].en_yakin == "Yemek" and sonuc[4].puan == 0
    once = enc.cagri
    k.tahmin(["net tekrar"])
    assert enc.cagri == once + 1  # örnek cümleler yeniden hesaplanmaz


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


def test_measurement_set_covers_every_category_and_stays_separate():
    satirlar = oku()
    for kume in ("ayar", "test"):
        assert {k for s, k, _ in satirlar if s == kume} == {*KATEGORILER, ""}
    metinler = [a for _, _, a in satirlar]
    ornekler = {o for liste in KATEGORILER.values() for o in liste} | set(KONUSUZ)
    assert len(set(metinler)) == len(metinler) and not ornekler & set(metinler)
