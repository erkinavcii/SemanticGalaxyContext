import hashlib

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from api.main import create_app  # noqa: E402
from api.service import GalaxyService  # noqa: E402
from api.settings import Settings  # noqa: E402
from src.categories import Tahmin  # noqa: E402
from src.store import MemoryStore  # noqa: E402

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class HashEncoder:
    """Aynı metne aynı vektörü veren, modelsiz deterministik kodlayıcı."""

    def encode(self, texts, normalize_embeddings=True, **kwargs):
        out = []
        for text in texts:
            seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "little")
            v = np.random.default_rng(seed).normal(size=384).astype(np.float32)
            out.append(v / (np.linalg.norm(v) + 1e-12))
        return np.vstack(out) if out else np.empty((0, 384), dtype=np.float32)


SEED = [
    {
        "Baslik": f"Kayıt {i}",
        "Link": f"https://ornek.com/{i}",
        "Aciklama": f"Python ile veri analizi notu numara {i}",
        "Tags": "Python, Veri" if i % 2 else "Tasarım",
        "Kaynak": "Web",
        "EklenmeTarihi": "2026-11-01",
    }
    for i in range(8)
]


@pytest.fixture
def client(tmp_path):
    store = MemoryStore(SEED)
    service = GalaxyService(store, HashEncoder(), "hash-test", cache_dir=tmp_path)
    app = create_app(Settings(api_token=TOKEN), service_factory=lambda: service)
    return TestClient(app)


def test_health_needs_no_token(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["durum"] == "ok"


def test_missing_or_wrong_token_is_401(client):
    assert client.get("/bookmarks").json()["hata"] == "yetkisiz"
    r = client.get("/bookmarks", headers={"Authorization": "Bearer yanlis"})
    assert r.status_code == 401


def test_no_token_configured_refuses_everything(tmp_path):
    app = create_app(Settings(api_token=""), service_factory=lambda: None)
    r = TestClient(app).get("/bookmarks", headers=AUTH)
    assert r.status_code == 503


def test_list_and_tag_filter(client):
    data = client.get("/bookmarks", headers=AUTH).json()
    assert data["toplam"] == 8
    assert {"Python", "Veri", "Tasarım"} <= set(data["etiketler"])
    py = client.get("/bookmarks", params={"tags": "Python"}, headers=AUTH).json()
    assert py["toplam"] == 4
    assert all("Python" in k["tags"] for k in py["kayitlar"])


def test_get_has_position_and_neighbors(client):
    rid = client.get("/bookmarks", headers=AUTH).json()["kayitlar"][0]["id"]
    rec = client.get(f"/bookmarks/{rid}", headers=AUTH).json()
    assert len(rec["konum"]) == 3
    assert len(rec["komsular"]) == 5
    assert client.get("/bookmarks/yok", headers=AUTH).json()["hata"] == "bulunamadi"


def test_add_then_duplicate_link_and_similar(client):
    body = {"baslik": "Yeni", "aciklama": "FastAPI ile mobil arka uç", "link": "https://yeni.com/a", "tags": ["API"]}
    r = client.post("/bookmarks", json=body, headers=AUTH)
    assert r.status_code == 201
    assert r.json()["tags"] == ["api"]  # clean_tags: küçük harf, sıralı (web ile aynı)

    again = client.post("/bookmarks", json=body, headers=AUTH)
    assert again.status_code == 409 and again.json()["hata"] == "kopya_link"

    same_text = {**body, "link": "https://baska.com/b"}
    sim = client.post("/bookmarks", json=same_text, headers=AUTH)
    assert sim.status_code == 409 and sim.json()["hata"] == "cok_benzer"
    forced = client.post("/bookmarks", json={**same_text, "force": True}, headers=AUTH)
    assert forced.status_code == 201


def test_search_puts_exact_text_first(client):
    q = "Python ile veri analizi notu numara 3"
    hits = client.get("/search", params={"q": q}, headers=AUTH).json()["sonuclar"]
    assert hits[0]["baslik"] == "Kayıt 3"
    assert hits == sorted(hits, key=lambda h: h["skor"], reverse=True)


def test_patch_and_archive(client):
    rid = client.get("/bookmarks", headers=AUTH).json()["kayitlar"][0]["id"]
    rec = client.patch(f"/bookmarks/{rid}", json={"tags": ["Yeni", "Etiket"]}, headers=AUTH).json()
    assert rec["tags"] == ["etiket", "yeni"]
    archived = client.delete(f"/bookmarks/{rec['id']}", headers=AUTH).json()
    assert archived["durum"] == "arsiv"
    assert client.get("/bookmarks", headers=AUTH).json()["toplam"] == 7
    assert client.get("/bookmarks", params={"arsiv": True}, headers=AUTH).json()["toplam"] == 8


def test_recall_today_and_actions(client):
    today = client.get("/recall/today", headers=AUTH).json()
    assert 0 < len(today["kayitlar"]) <= 3
    rid = today["kayitlar"][0]["id"]
    done = client.post(f"/recall/{rid}/hatirladim", headers=AUTH).json()
    assert done["hatirlama_sayisi"] == 1
    assert client.post(f"/recall/{done['id']}/not", json={"not": "  "}, headers=AUTH).status_code == 422
    assert client.post(f"/recall/{done['id']}/sil", headers=AUTH).status_code == 422


def test_tag_suggestions_come_from_existing_tags(client):
    tags = client.post("/tags/suggest", json={"metin": "Python"}, headers=AUTH).json()["etiketler"]
    assert set(tags) <= {"Python", "Veri", "Tasarım"}


def test_galaxy_html_carries_record_ids(client):
    r = client.get("/galaxy", headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert '"rid"' in r.text


def test_enrich_blocks_internal_address(client):
    r = client.post("/enrich", json={"url": "http://127.0.0.1/admin"}, headers=AUTH)
    assert r.status_code == 422 and r.json()["hata"] == "ic_ag_engellendi"


def test_export_csv(client):
    r = client.get("/export.csv", headers=AUTH)
    assert r.status_code == 200
    assert r.text.splitlines()[0].startswith("Baslik,Link,Aciklama")
    assert len(r.text.splitlines()) == 9


def _gonderi(i, **extra):
    return {
        "baslik": f"Gönderi {i}",
        "link": f"https://www.instagram.com/reel/KOD{i}/",
        "aciklama": f"Makarna tarifi numara {i}",
        "tags": ["Yemek"],
        "tarih": "2024-03-05",
        **extra,
    }


def _bulk(client, items, kanal="import_instagram"):
    return client.post("/bookmarks/bulk", json={"kayitlar": items, "kanal": kanal}, headers=AUTH)


def test_bulk_import_adds_with_date_and_skips_known_links(client):
    r = _bulk(client, [_gonderi(1), _gonderi(2), _gonderi(1, link="https://www.instagram.com/p/KOD1/?igsh=x")])
    assert r.status_code == 200
    body = r.json()
    assert (body["eklendi"], body["zaten_var"], body["hata"]) == (2, 1, 0)
    assert [s["durum"] for s in body["sonuclar"]] == ["eklendi", "eklendi", "zaten_var"]

    page = client.get("/bookmarks", headers=AUTH).json()
    assert page["toplam"] == 10
    top = page["kayitlar"][0]  # son gönderilen en üstte
    assert top["baslik"] == "Gönderi 2" and top["eklenme_tarihi"] == "2024-03-05"
    assert top["tags"] == ["yemek"] and top["kaynak"] == "instagram"

    again = _bulk(client, [_gonderi(1), _gonderi(2)]).json()
    assert (again["eklendi"], again["zaten_var"]) == (0, 2)
    # Paylaş menüsünden tek tek eklerken de aynı gönderi yakalanır
    single = client.post(
        "/bookmarks",
        json={"baslik": "x", "aciklama": "y", "link": "https://www.instagram.com/hesap/p/KOD2/"},
        headers=AUTH,
    )
    assert single.status_code == 409 and single.json()["hata"] == "kopya_link"


def test_bulk_import_is_searchable_and_galaxy_places_all(client):
    items = [_gonderi(i) for i in range(30)]
    assert _bulk(client, items).json()["eklendi"] == 30
    hits = client.get("/search", params={"q": "Gönderi 7. Makarna tarifi numara 7. Etiketler: yemek"}, headers=AUTH)
    assert hits.json()["sonuclar"][0]["baslik"] == "Gönderi 7"
    html = client.get("/galaxy", headers=AUTH).text
    assert html.count('"rid"') == 38
    konum = {tuple(k["konum"]) for k in client.get("/bookmarks", headers=AUTH).json()["kayitlar"]}
    assert len(konum) == 38  # aktarım sırasında ertelenen konumlar galaksi açılınca hesaplandı


def test_bulk_import_without_caption_asks_what_it_was(client):
    items = [_gonderi(i, baslik="@hesap · Instagram", aciklama="") for i in range(20)]
    assert _bulk(client, items).json()["eklendi"] == 20
    kayitlar = client.get("/recall/today", headers=AUTH).json()["kayitlar"]
    assert any(k["bu_neydi"] and k["aciklama"] == "" for k in kayitlar)
    assert client.get("/galaxy", headers=AUTH).status_code == 200


def test_bulk_import_rejects_bad_requests(client):
    assert _bulk(client, []).status_code == 422
    assert _bulk(client, [_gonderi(i) for i in range(101)]).status_code == 422
    assert _bulk(client, [_gonderi(1)], kanal="baska").status_code == 422
    mixed = _bulk(client, [_gonderi(1, baslik="  "), _gonderi(2)]).json()
    assert (mixed["eklendi"], mixed["hata"]) == (1, 1)
    assert client.post("/bookmarks/bulk", json={"kayitlar": [_gonderi(3)], "kanal": "import_csv"}).status_code == 401


def test_description_is_optional_only_with_link(client):
    ok = client.post("/bookmarks", json={"baslik": "Reels", "aciklama": "", "link": "https://x.org/1"}, headers=AUTH)
    assert ok.status_code == 201
    no_link = client.post("/bookmarks", json={"baslik": "Not", "aciklama": ""}, headers=AUTH)
    assert no_link.status_code == 422 and no_link.json()["hata"] == "eksik_alan"


# --- kategoriler ---
class SahteKategorici:
    """Açıklamada geçen kelimeye göre kategori verir; `bozuk` ise model inmemiş gibi davranır."""

    KELIME = {"makarna": "Yemek", "koy": "Gezi"}
    bozuk = False

    def tahmin(self, aciklamalar):
        if self.bozuk:
            raise OSError("model yok")
        adlar = [next((k for s, k in self.KELIME.items() if s in a.lower()), "") for a in aciklamalar]
        return [Tahmin(ad, 0.9, 0.5, ad) for ad in adlar]


@pytest.fixture
def kategorici():
    return SahteKategorici()


@pytest.fixture
def kategorili(tmp_path, kategorici):
    service = GalaxyService(
        MemoryStore(SEED), HashEncoder(), "hash-test", cache_dir=tmp_path, kategorici=kategorici
    )
    return TestClient(create_app(Settings(api_token=TOKEN), service_factory=lambda: service))


def _liste(client, **params):
    return client.get("/bookmarks", params=params, headers=AUTH).json()


def _by_title(client):
    return {k["baslik"]: k for k in _liste(client, limit=500)["kayitlar"]}


def test_bulk_import_categorises_and_leaves_old_records_alone(kategorili):
    assert _liste(kategorili)["kategoriler"] == []  # aktarımdan önce kategori satırı yok
    body = _bulk(
        kategorili,
        [
            _gonderi(1, tags=[]),
            _gonderi(2, aciklama="Sakin bir koy buldum", tags=["Yaz Planı"], kategori="Yaz Planı"),
            _gonderi(3, aciklama="Bugün böyle hissettim", tags=[]),
            _gonderi(4, aciklama="", baslik="@hesap · Instagram", tags=[]),
        ],
    ).json()
    assert body["kategoriler"] == {"Yemek": 1, "Yaz Planı": 1, "Kategorisiz": 1, "Açıklamasız": 1}

    kayit = _by_title(kategorili)
    assert (kayit["Gönderi 1"]["kategori"], kayit["Gönderi 1"]["kategori_kaynak"]) == ("Yemek", "oto")
    # Koleksiyon adı olduğu gibi kalır, açıklamasındaki konu onu değiştirmez
    assert (kayit["Gönderi 2"]["kategori"], kayit["Gönderi 2"]["kategori_kaynak"]) == ("Yaz Planı", "koleksiyon")
    assert kayit["Gönderi 3"]["kategori"] == kayit["Gönderi 3"]["kategori_kaynak"] == ""
    assert all(kayit[f"Kayıt {i}"]["kategori"] == "" for i in range(8))

    page = _liste(kategorili)
    assert {k["ad"]: k["adet"] for k in page["kategoriler"]} == {
        "Yaz Planı": 1,
        "Yemek": 1,
        "Kategorisiz": 9,
        "Açıklamasız": 1,
    }
    assert "Yemek" in page["hazir_kategoriler"]
    assert [k["baslik"] for k in _liste(kategorili, kategori="Yemek")["kayitlar"]] == ["Gönderi 1"]
    assert _liste(kategorili, kategori="Açıklamasız")["toplam"] == 1
    arama = kategorili.get("/search", params={"q": "makarna", "kategori": "Yaz Planı"}, headers=AUTH).json()
    assert [k["baslik"] for k in arama["sonuclar"]] == ["Gönderi 2"]


def test_manual_category_survives_reimport(kategorili):
    gonderiler = [_gonderi(1), _gonderi(2), _gonderi(3)]
    _bulk(kategorili, gonderiler)
    kayit = _by_title(kategorili)

    def patch(baslik, kategori):
        r = kategorili.patch(f"/bookmarks/{kayit[baslik]['id']}", json={"kategori": kategori}, headers=AUTH)
        return r.json()["kategori"], r.json()["kategori_kaynak"]

    assert patch("Gönderi 1", " Hafta  sonu ") == ("Hafta sonu", "elle")
    assert patch("Gönderi 2", "Kategorisiz") == ("", "elle")
    # Başka alanı düzenlemek kategoriye dokunmaz
    r = kategorili.patch(f"/bookmarks/{kayit['Gönderi 3']['id']}", json={"tags": ["x"]}, headers=AUTH)
    assert (r.json()["kategori"], r.json()["kategori_kaynak"]) == ("Yemek", "oto")

    again = _bulk(kategorili, [{**g, "kategori": "Koleksiyonum"} for g in gonderiler]).json()
    assert (again["eklendi"], again["zaten_var"], again["kategori_verilen"]) == (0, 3, 0)
    son = _by_title(kategorili)
    assert [son[f"Gönderi {i}"]["kategori"] for i in (1, 2, 3)] == ["Hafta sonu", "", "Yemek"]


def test_reimport_fills_only_empty_categories(kategorili):
    # Kategori özelliğinden önce aktarılmış kayıtlar: kategori ve kaynak boş
    eski = {"baslik": "Eski", "link": "https://www.instagram.com/p/ESKI/", "aciklama": "makarna notum", "tags": "a"}
    kategorili.post("/bookmarks", json=eski, headers=AUTH)
    once = _by_title(kategorili)["Eski"]
    assert once["kategori"] == ""
    body = _bulk(kategorili, [_gonderi(9, link=eski["link"], aciklama="dosyadaki metin", tags=[])]).json()
    assert (body["eklendi"], body["zaten_var"], body["kategori_verilen"]) == (0, 1, 1)
    sonra = _by_title(kategorili)["Eski"]
    assert (sonra.pop("kategori"), sonra.pop("kategori_kaynak")) == ("Yemek", "oto")
    assert sonra == {k: v for k, v in once.items() if not k.startswith("kategori")}


def test_collection_spelling_wins_over_automatic_name(kategorili):
    _bulk(kategorili, [_gonderi(1), _gonderi(2, kategori="yemek")])
    assert {k["ad"]: k["adet"] for k in _liste(kategorili)["kategoriler"]}["yemek"] == 2


def test_import_continues_when_category_model_is_missing(kategorili, kategorici):
    kategorici.bozuk = True
    body = _bulk(kategorili, [_gonderi(1), _gonderi(2, kategori="Tariflerim")]).json()
    assert body["eklendi"] == 2 and "kategorisiz eklendi" in body["kategori_uyari"]
    assert [_by_title(kategorili)[f"Gönderi {i}"]["kategori"] for i in (1, 2)] == ["", "Tariflerim"]
    # Model geri gelince aynı dosya boş kategorileri doldurur
    kategorici.bozuk = False
    body = _bulk(kategorili, [_gonderi(1), _gonderi(2, kategori="Tariflerim")]).json()
    assert (body["eklendi"], body["kategori_verilen"], body["kategori_uyari"]) == (0, 1, "")
    assert _by_title(kategorili)["Gönderi 1"]["kategori"] == "Yemek"
