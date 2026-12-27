"""Kayıt depoları: API ve script'ler aynı arayüzle CSV, bellek veya Supabase'e yazar.

Her depo `list()` ile `COLUMNS` + `id` (metin) kolonlu bir DataFrame döndürür.
Silme yoktur; arşivleme `update(id, {"Durum": "arsiv"})` ile yapılır (geri alınabilir).
"""
from __future__ import annotations

import threading
from typing import Protocol

import pandas as pd

from src.data import COLUMNS, normalize_records, read_records, write_records
from src.recall import recall_id

ID_COLUMN = "id"


class RecordNotFound(KeyError):
    pass


class Store(Protocol):
    def list(self) -> pd.DataFrame: ...

    def insert(self, record: dict) -> str: ...

    def insert_many(self, records: list[dict]) -> int:
        """Toplu içe aktarma: hepsini tek seferde yazar, yazılan kayıt sayısını döndürür."""
        ...

    def update(self, rid: str, fields: dict) -> str:
        """Kaydı günceller ve (değişmiş olabilecek) kimliğini döndürür."""
        ...


def _empty_frame() -> pd.DataFrame:
    df = normalize_records(pd.DataFrame(columns=COLUMNS))
    df.insert(0, ID_COLUMN, pd.Series(dtype=str))
    return df


class MemoryStore:
    """Testler ve geçici kullanım için bellek içi depo."""

    def __init__(self, records: list[dict] | None = None):
        self._lock = threading.Lock()
        self._rows: dict[str, dict] = {}
        self._next = 1
        for rec in records or []:
            self.insert(rec)

    def list(self) -> pd.DataFrame:
        with self._lock:
            if not self._rows:
                return _empty_frame()
            df = normalize_records(pd.DataFrame(list(self._rows.values())))
            df.insert(0, ID_COLUMN, list(self._rows.keys()))
            return df.reset_index(drop=True)

    def insert(self, record: dict) -> str:
        with self._lock:
            rid = str(self._next)
            self._next += 1
            self._rows[rid] = {c: record.get(c, "") for c in COLUMNS}
            return rid

    def insert_many(self, records: list[dict]) -> int:
        for rec in records:
            self.insert(rec)
        return len(records)

    def update(self, rid: str, fields: dict) -> str:
        with self._lock:
            if rid not in self._rows:
                raise RecordNotFound(rid)
            self._rows[rid].update({k: v for k, v in fields.items() if k in COLUMNS})
            return rid


class CsvStore:
    """`data.csv` üstünde depo. Kimlik başlık + link özetidir; başlık/link değişince kimlik de değişir."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()

    def _read(self) -> pd.DataFrame:
        return read_records(self.path, create_demo=False)

    @staticmethod
    def _ids(df: pd.DataFrame) -> list[str]:
        return [recall_id(b, lk) for b, lk in zip(df["Baslik"], df["Link"])]

    def list(self) -> pd.DataFrame:
        with self._lock:
            df = self._read()
            df.insert(0, ID_COLUMN, self._ids(df))
            return df.reset_index(drop=True)

    def insert(self, record: dict) -> str:
        with self._lock:
            df = self._read()
            df = pd.concat([df, pd.DataFrame([record])], ignore_index=True)
            write_records(df, self.path)
            return recall_id(record.get("Baslik", ""), record.get("Link", ""))

    def insert_many(self, records: list[dict]) -> int:
        if not records:
            return 0
        with self._lock:
            df = self._read()
            write_records(pd.concat([df, pd.DataFrame(records)], ignore_index=True), self.path)
            return len(records)

    def update(self, rid: str, fields: dict) -> str:
        with self._lock:
            df = self._read()
            ids = self._ids(df)
            if rid not in ids:
                raise RecordNotFound(rid)
            pos = ids.index(rid)
            for col, value in fields.items():
                if col in COLUMNS:
                    df.loc[df.index[pos], col] = value
            write_records(df, self.path)
            row = df.iloc[pos]
            return recall_id(row["Baslik"], row["Link"])


# Uygulama kolonu -> Supabase `bookmarks` kolonu (PLAN_ETKILESIM P2.1 şeması)
SUPABASE_COLUMNS = {
    "Baslik": "baslik",
    "Link": "link",
    "Aciklama": "aciklama",
    "Tags": "tags",
    "Kaynak": "kaynak",
    "Gorsel": "gorsel",
    "EklenmeTarihi": "created_at",
    "SonGosterim": "son_gosterim",
    "HatirlamaSayisi": "gosterim_sayisi",
    "Durum": "durum",
}
PAGE_SIZE = 1000  # Supabase istek başına en fazla 1000 satır döner


def _to_db(fields: dict) -> dict:
    out = {}
    for col, value in fields.items():
        if col not in SUPABASE_COLUMNS:
            continue
        key = SUPABASE_COLUMNS[col]
        if key in ("created_at", "son_gosterim"):
            value = value or None  # boş tarih -> NULL
        out[key] = value
    return out


def _from_db(row: dict) -> dict:
    out = {app: row.get(db) for app, db in SUPABASE_COLUMNS.items()}
    for col in ("EklenmeTarihi", "SonGosterim"):
        out[col] = str(out[col])[:10] if out[col] else ""
    return out


class SupabaseStore:
    """Kişisel veri: Supabase `bookmarks` tablosu. Yalnızca sunucu tarafında, service_role anahtarıyla."""

    def __init__(self, url: str, service_key: str, table: str = "bookmarks", kanal: str = "mobil"):
        from supabase import create_client

        self.client = create_client(url, service_key)
        self.table = table
        self.kanal = kanal

    def list(self) -> pd.DataFrame:
        rows: list[dict] = []
        start = 0
        while True:
            page = (
                self.client.table(self.table)
                .select("*")
                .order("id")
                .range(start, start + PAGE_SIZE - 1)
                .execute()
                .data
            )
            rows.extend(page)
            if len(page) < PAGE_SIZE:
                break
            start += PAGE_SIZE
        if not rows:
            return _empty_frame()
        df = normalize_records(pd.DataFrame([_from_db(r) for r in rows]))
        df.insert(0, ID_COLUMN, [str(r["id"]) for r in rows])
        return df.reset_index(drop=True)

    def _payload(self, record: dict) -> dict:
        payload = _to_db(record)
        payload["kanal"] = record.get("_kanal", self.kanal)
        if not payload.get("created_at"):
            payload.pop("created_at", None)
        return payload

    def insert(self, record: dict) -> str:
        data = self.client.table(self.table).insert(self._payload(record)).execute().data
        return str(data[0]["id"])

    def insert_many(self, records: list[dict]) -> int:
        if not records:
            return 0
        rows = [self._payload(r) for r in records]
        return len(self.client.table(self.table).insert(rows).execute().data)

    def update(self, rid: str, fields: dict) -> str:
        data = self.client.table(self.table).update(_to_db(fields)).eq("id", int(rid)).execute().data
        if not data:
            raise RecordNotFound(rid)
        return rid
