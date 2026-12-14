import numpy as np
import pandas as pd

from src.recall import (
    build_recall_frame,
    ensure_recall_columns,
    pick_for_recall,
    recall_id,
)


def _ornek():
    return pd.DataFrame(
        {
            "id": [1, 2, 3, 4, 5, 6],
            "aciklama": [
                "uzun bir açıklama metni burada",
                "",
                "yeni eklendi ama uzun açıklama",
                "çok eski ve hiç görülmemiş kayıt",
                "arşivde uzun açıklama",
                "sık görülen uzun açıklama",
            ],
            "created_at": ["2026-09-13", "2026-01-01", "2026-09-14", "2025-01-01", "2024-01-01", "2025-01-01"],
            "son_gosterim": [None, None, None, None, None, "2026-09-10"],
            "gosterim_sayisi": [0, 0, 0, 0, 0, 9],
            "durum": ["hazir", "hazir", "hazir", "hazir", "arsiv", "hazir"],
        }
    )


def test_pick_for_recall_kurallari():
    df, now, sayac = _ornek(), pd.Timestamp("2026-09-14", tz="UTC"), {}
    for seed in range(300):
        secilen = pick_for_recall(df, k=3, now=now, rng=np.random.default_rng(seed))
        ids = list(secilen["id"])
        assert len(ids) == 3 and len(set(ids)) == 3
        assert 5 not in ids  # arşiv hiç seçilmez
        assert 2 in ids  # açıklaması eksik kayıt slotu
        for i in ids:
            sayac[i] = sayac.get(i, 0) + 1
    assert sayac[4] > sayac.get(6, 0)  # çok eski + hiç hatırlanmamış > sık hatırlanan


def test_bos_havuz():
    df = _ornek().assign(durum="arsiv")
    assert pick_for_recall(df, k=3).empty


def test_seed_ayni_gun_ayni_secim_ve_ele_alinan_cikinca_digerleri_kalir():
    df, now = _ornek(), pd.Timestamp("2026-09-14", tz="UTC")
    ilk = list(pick_for_recall(df, k=3, now=now, seed=20260914)["id"])
    assert ilk == list(pick_for_recall(df, k=3, now=now, seed=20260914)["id"])

    # Seçilenlerden biri (eksik açıklamalı olmayan) ele alınıp havuzdan çıkarsa diğerleri yerinde kalır
    cikan = next(i for i in ilk if i != 2)
    sonra = list(pick_for_recall(df[df["id"] != cikan], k=3, now=now, seed=20260914)["id"])
    assert [i for i in ilk if i != cikan] == [i for i in sonra if i in ilk]
    assert cikan not in sonra


def test_ensure_recall_columns_defaults_and_cleanup():
    df = pd.DataFrame(
        {
            "Baslik": ["a", "b", "c"],
            "HatirlamaSayisi": ["2", None, "-1"],
            "Durum": ["ARSIV", "", "bilinmiyor"],
        }
    )
    out = ensure_recall_columns(df)
    assert out["HatirlamaSayisi"].tolist() == [2, 0, 0]
    assert out["Durum"].tolist() == ["arsiv", "hazir", "hazir"]
    assert out["SonGosterim"].tolist() == ["", "", ""]


def test_build_recall_frame_from_app_data():
    df = pd.DataFrame(
        {
            "Baslik": ["Eski", "Yeni"],
            "Link": ["https://a.com", ""],
            "Aciklama": ["kısa", "yeterince uzun bir açıklama metni"],
            "EklenmeTarihi": ["", "2026-12-01"],
            "SonGosterim": ["2026-12-10", ""],
            "HatirlamaSayisi": [3, 0],
            "Durum": ["hazir", "hazir"],
        },
        index=[7, 9],
    )
    frame = build_recall_frame(df)
    assert list(frame.index) == [7, 9]
    assert frame.loc[7, "id"] == recall_id("Eski", "https://a.com")
    assert frame.loc[7, "created_at"] == pd.Timestamp("2025-01-01", tz="UTC")
    assert pd.isna(frame.loc[9, "son_gosterim"])
    secilen = pick_for_recall(frame, k=3, now=pd.Timestamp("2026-12-14", tz="UTC"), seed=1)
    assert set(secilen.index) == {7, 9}
