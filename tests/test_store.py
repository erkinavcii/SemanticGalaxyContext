import pytest

from src.store import CsvStore, MemoryStore, RecordNotFound, SupabaseStore

REC = {"Baslik": "A", "Link": "https://a.com", "Aciklama": "aciklama", "Tags": "x"}


def test_memory_store_insert_update():
    store = MemoryStore()
    rid = store.insert(REC)
    assert store.update(rid, {"Tags": "y"}) == rid
    assert store.list().iloc[0]["Tags"] == "y"
    with pytest.raises(RecordNotFound):
        store.update("999", {"Tags": "z"})


def test_csv_store_roundtrip_and_id_follows_title(tmp_path):
    path = tmp_path / "data.csv"
    store = CsvStore(str(path))
    rid = store.insert(REC)
    assert rid in store.list()["id"].tolist()
    same = store.update(rid, {"Tags": "y"})
    assert same == rid
    renamed = store.update(rid, {"Baslik": "B"})
    assert renamed != rid
    df = CsvStore(str(path)).list()
    assert df.iloc[-1]["Baslik"] == "B" and df.iloc[-1]["Tags"] == "y"
    assert "id" not in open(path, encoding="utf-8").readline()


def test_csv_store_insert_many_keeps_newlines_and_empty_description(tmp_path):
    path = tmp_path / "yeni.csv"  # dosya yokken de çalışır
    store = CsvStore(str(path))
    n = store.insert_many(
        [
            {**REC, "Link": "https://a.com/1", "Aciklama": 'iki satır\n"tırnak", virgül 🌙'},
            {**REC, "Link": "https://a.com/2", "Aciklama": ""},
        ]
    )
    assert n == 2 and store.insert_many([]) == 0
    df = CsvStore(str(path)).list()
    assert df["Aciklama"].tolist() == ['iki satır\n"tırnak", virgül 🌙', ""]


def test_supabase_insert_many_sends_one_request_with_channel_and_date():
    sent = []

    class FakeClient:
        def table(self, name):
            assert name == "bookmarks"
            return self

        def insert(self, rows):
            sent.append(rows)
            return self

        def execute(self):
            return type("Yanit", (), {"data": sent[-1]})()

    store = object.__new__(SupabaseStore)  # gerçek istemci kurulmasın
    store.client, store.table, store.kanal = FakeClient(), "bookmarks", "mobil"
    rows = [
        {**REC, "EklenmeTarihi": "2024-03-05", "_kanal": "import_instagram"},
        {**REC, "Link": "https://a.com/2", "EklenmeTarihi": ""},
    ]
    assert store.insert_many(rows) == 2 and store.insert_many([]) == 0
    assert len(sent) == 1
    assert sent[0][0]["kanal"] == "import_instagram" and sent[0][0]["created_at"] == "2024-03-05"
    assert sent[0][1]["kanal"] == "mobil" and "created_at" not in sent[0][1]
