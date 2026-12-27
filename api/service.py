"""API'nin iş mantığı: kayıtlar, embedding'ler ve 3D konumlar bellekte tutulur, her yazmadan sonra tazelenir.

Embedding'ler `src/vector_store.py` disk önbelleğiyle artımlı hesaplanır (yalnızca yeni/değişen metin encode
edilir); 3D konumlar fit edilmiş UMAP ile `transform` edilir. Kişisel ölçekte (birkaç bin kayıt) arama
tamamen bellekte yapılır (PLAN_MOBIL M-K8).
"""
from __future__ import annotations

import logging
import threading
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from src.categories import (
    KATEGORILER,
    KAYNAK_ELLE,
    KAYNAK_KOLEKSIYON,
    KAYNAK_OTO,
    Kategorici,
    gruplar,
    kategori_ozeti,
    temiz_kategori,
)
from src.data import COLUMNS, build_new_record, get_unique_tags, tag_mask, today_str
from src.duplicates import find_duplicate_link, find_similar, link_key
from src.engine import RECALL_ACTIONS, recall_updates, suggest_tags
from src.enrich import canonical_url
from src.galaxy_3d import prepare_galaxy_payload, render_galaxy_html
from src.recall import DURUM_ARSIV, build_recall_frame, pick_for_recall
from src.search_core import build_embedding_texts, clean_tags, compute_hybrid_scores, relevance_badge
from src.store import ID_COLUMN, RecordNotFound, Store
from src.vector_store import compute_incremental_embeddings, make_text_key, project_3d_coordinates

RECALL_PER_DAY = 3
KATEGORI_UYARISI = (
    "Kategori modeli açılamadı, gönderiler kategorisiz eklendi. Bilgisayarın interneti açıkken aynı dosyayı "
    "yeniden seçersen kategoriler verilir."
)
logger = logging.getLogger("semantic_galaxy.api")
SHORT_DESC = 20


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str, extra: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra or {}


def _not_found(rid: str) -> ServiceError:
    return ServiceError(404, "bulunamadi", f"Kayıt bulunamadı: {rid}")


class GalaxyService:
    def __init__(
        self,
        store: Store,
        encoder,
        model_name: str,
        cache_dir: str | Path = ".cache_api",
        kategorici: Kategorici | None = None,
    ):
        self.store = store
        self.encoder = encoder
        self.model_name = model_name
        self.cache_dir = Path(cache_dir)
        self._lock = threading.RLock()
        self._emb_cache: dict = {}
        self._umap_state: dict = {}
        self._layout_stale = False
        self.kategorici = kategorici
        self.df = pd.DataFrame()
        self.emb = np.empty((0, 0), dtype=np.float32)
        self.refresh()

    # --- durum ---
    def _encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.encoder.encode(texts, normalize_embeddings=True), dtype=np.float32)

    def refresh(self, force_refit: bool = False, layout: bool = True) -> None:
        """Kayıtları depodan yeniden okur. `layout=False`: toplu aktarımda her partide UMAP yeniden
        kurulmasın diye 3D konumlar ertelenir; galaksi ilk istendiğinde (ya da /galaxy/refit) hesaplanır."""
        with self._lock:
            df = self.store.list()
            if df.empty:
                self.df, self.emb = df.assign(x=[], y=[], z=[]), np.empty((0, 0), dtype=np.float32)
                self._layout_stale = False
                return
            texts = build_embedding_texts(df)
            emb, _ = compute_incremental_embeddings(
                texts=texts,
                model_name=self.model_name,
                encode_fn=self._encode,
                cache_dir=self.cache_dir,
                memory_cache=self._emb_cache,
            )
            if not layout:
                self.df = df.assign(x=0.0, y=0.0, z=0.0).reset_index(drop=True)
                self.emb = emb
                self._layout_stale = True
                return
            keys = [make_text_key(self.model_name, t) for t in texts]
            coords, _ = project_3d_coordinates(
                embeddings=emb,
                keys=keys,
                cache_dir=self.cache_dir,
                umap_state=self._umap_state,
                force_refit=force_refit,
            )
            df = df.copy()
            df["x"], df["y"], df["z"] = coords[:, 0], coords[:, 1], coords[:, 2]
            self.df, self.emb = df.reset_index(drop=True), emb
            self._layout_stale = False

    def _pos(self, rid: str) -> int:
        matches = np.flatnonzero(self.df[ID_COLUMN].to_numpy() == rid) if not self.df.empty else []
        if len(matches) == 0:
            raise _not_found(rid)
        return int(matches[0])

    def _visible(self, include_archived: bool) -> np.ndarray:
        if self.df.empty:
            return np.zeros(0, dtype=bool)
        if include_archived:
            return np.ones(len(self.df), dtype=bool)
        return (self.df["Durum"] != DURUM_ARSIV).to_numpy()

    def _filter(self, tags: list[str] | None, use_and: bool, include_archived: bool, kategori: str) -> np.ndarray:
        mask = self._visible(include_archived) & tag_mask(self.df, tags or [], use_and).to_numpy()
        return mask & (gruplar(self.df) == kategori) if kategori else mask

    # --- okuma ---
    def record(self, pos: int) -> dict:
        row = self.df.iloc[pos]
        return {
            "id": str(row[ID_COLUMN]),
            "baslik": str(row["Baslik"]),
            "link": str(row["Link"]),
            "aciklama": str(row["Aciklama"]),
            "tags": [t.strip() for t in str(row["Tags"]).split(",") if t.strip()],
            "kaynak": str(row["Kaynak"]),
            "gorsel": str(row["Gorsel"]),
            "eklenme_tarihi": str(row["EklenmeTarihi"]),
            "son_gosterim": str(row["SonGosterim"]),
            "hatirlama_sayisi": int(row["HatirlamaSayisi"]),
            "durum": str(row["Durum"]),
            "kategori": str(row["Kategori"]),
            "kategori_kaynak": str(row["KategoriKaynak"]),
            "konum": [float(row["x"]), float(row["y"]), float(row["z"])],
        }

    def stats(self) -> dict:
        with self._lock:
            n = len(self.df)
            archived = int((self.df["Durum"] == DURUM_ARSIV).sum()) if n else 0
            return {"kayit": n, "arsiv": archived, "model": self.model_name}

    def list(
        self,
        tags: list[str] | None = None,
        use_and: bool = False,
        include_archived: bool = False,
        limit: int = 100,
        offset: int = 0,
        kategori: str = "",
    ) -> dict:
        with self._lock:
            hazir = list(KATEGORILER)
            if self.df.empty:
                return {
                    "toplam": 0, "kayitlar": [], "etiketler": [], "kategoriler": [], "hazir_kategoriler": hazir
                }
            mask = self._filter(tags, use_and, include_archived, kategori)
            visible = self.df[self._visible(include_archived)]
            positions = np.flatnonzero(mask)[::-1]  # en yeni en üstte
            page = positions[offset : offset + limit]
            return {
                "toplam": int(len(positions)),
                "kayitlar": [self.record(int(p)) for p in page],
                "etiketler": get_unique_tags(visible),
                "kategoriler": kategori_ozeti(visible),
                "hazir_kategoriler": hazir,
            }

    def get(self, rid: str, neighbors: int = 5) -> dict:
        with self._lock:
            pos = self._pos(rid)
            out = self.record(pos)
            sims = self.emb @ self.emb[pos]
            order = [int(i) for i in np.argsort(sims)[::-1] if int(i) != pos][:neighbors]
            out["komsular"] = [
                {**self.record(i), "benzerlik": round(float(sims[i]), 4)} for i in order
            ]
            return out

    def search(
        self,
        query: str,
        tags: list[str] | None = None,
        use_and: bool = False,
        include_archived: bool = False,
        min_score: float = 0.0,
        limit: int = 20,
        kategori: str = "",
    ) -> dict:
        query = (query or "").strip()
        with self._lock:
            if self.df.empty or not query:
                return {"sorgu": query, "sonuclar": []}
            positions = np.flatnonzero(self._filter(tags, use_and, include_archived, kategori))
            if positions.size == 0:
                return {"sorgu": query, "sonuclar": []}
            qv = self._encode([query])[0]
            sub = self.df.iloc[positions].reset_index(drop=True)
            hybrid, sem, lex = compute_hybrid_scores(self.emb[positions], qv, sub, query)
            order = np.argsort(hybrid)[::-1]
            results = []
            for i in order:
                score = float(hybrid[i])
                if score < min_score:
                    continue
                rec = self.record(int(positions[i]))
                rec.update(
                    skor=round(score, 4),
                    semantik=round(float(sem[i]), 4),
                    kelime=round(float(lex[i]), 4),
                    rozet=relevance_badge(score),
                )
                results.append(rec)
                if len(results) >= limit:
                    break
            return {"sorgu": query, "sonuclar": results}

    def suggest_tags(self, text: str) -> list[str]:
        text = (text or "").strip()
        with self._lock:
            tags = get_unique_tags(self.df) if not self.df.empty else []
        if not text or not tags:
            return []
        return suggest_tags(self._encode([text])[0], self._encode(tags), tags)

    # --- yazma ---
    def add(
        self,
        baslik: str,
        aciklama: str,
        link: str = "",
        tags: str = "",
        gorsel: str = "",
        force: bool = False,
        kanal: str = "mobil",
    ) -> dict:
        baslik, aciklama = (baslik or "").strip(), (aciklama or "").strip()
        link = canonical_url(link)
        if not baslik:
            raise ServiceError(422, "eksik_alan", "Başlık zorunlu.")
        if not aciklama and not link:
            raise ServiceError(422, "eksik_alan", "Linki olmayan kayıtta açıklama zorunlu.")
        final_tags = clean_tags(tags)
        with self._lock:
            if link and not self.df.empty:
                dup = find_duplicate_link(self.df["Link"].tolist(), link)
                if dup is not None:
                    raise ServiceError(
                        409, "kopya_link", "Bu link zaten kayıtlı.", {"kayit": self.record(dup)}
                    )
            if not force and self.emb.size > 0:
                text = build_embedding_texts(
                    pd.DataFrame([{"Baslik": baslik, "Aciklama": aciklama, "Tags": final_tags}])
                )[0]
                similar = find_similar(self.emb, self._encode([text])[0])
                if similar:
                    raise ServiceError(
                        409,
                        "cok_benzer",
                        "Çok benzer kayıt var. Yine de kaydetmek için force=true gönder.",
                        {"benzerler": [{**self.record(i), "benzerlik": round(s, 4)} for i, s in similar]},
                    )
            record = build_new_record(baslik, link, aciklama, final_tags, gorsel=gorsel)
            record["_kanal"] = kanal
            rid = self.store.insert(record)
            self.refresh()
            return self.record(self._pos(rid))

    def add_many(self, items: list[dict], kanal: str) -> dict:
        """Toplu içe aktarma. Kayıtlı linkler atlanır, kalanlar tek seferde yazılır.

        "Çok benzer" uyarısı burada sorulmaz: kullanıcı bunları zaten kaydetmişti ve yüzlerce kayıtta tek
        tek sorulamaz. Açıklama boş olabilir; "Bugün Hatırla" böyle kayıtlarda "Bu neydi?" diye sorar.
        Aynı dosyayı yeniden göndermek zararsızdır (hepsi `zaten_var` döner).

        Kategori: öğeyle gelen (koleksiyon adı) olduğu gibi kullanılır, yoksa açıklamadan tahmin edilir. Kayıtlı
        olanların yalnızca boş kategorisi doldurulur; kullanıcının seçtiği ya da boşalttığı kategoriye dokunulmaz.
        """
        with self._lock:
            seen = {k: i for i, k in enumerate(map(link_key, self.df["Link"].tolist())) if k} if len(self.df) else {}
            bilinen = [k["ad"] for k in kategori_ozeti(self.df)]
            for item in items:  # koleksiyonlar önce: aynı adlı otomatik kategori kullanıcının yazışını alır
                ad = temiz_kategori(item.get("kategori"), bilinen)
                if ad and ad not in bilinen:
                    bilinen.append(ad)
            records, results = [], []
            bos_kategorili: dict[str, dict] = {}
            for item in items:
                link = canonical_url(item.get("link", ""))
                key = link_key(link)
                baslik = " ".join(str(item.get("baslik") or "").split())
                if not key or not baslik:
                    results.append({"link": item.get("link", ""), "durum": "hata", "mesaj": "Link ya da başlık yok."})
                    continue
                kategori = temiz_kategori(item.get("kategori"), bilinen)
                if key in seen:
                    results.append({"link": link, "durum": "zaten_var"})
                    pos = seen[key]
                    row = self.df.iloc[pos] if pos is not None else None
                    if row is not None and not row["Kategori"] and not row["KategoriKaynak"]:
                        bos_kategorili[str(row[ID_COLUMN])] = {"Aciklama": row["Aciklama"], "Kategori": kategori}
                    continue
                seen[key] = None  # bu partide eklendi
                tags = item.get("tags") or []
                record = build_new_record(
                    baslik,
                    link,
                    str(item.get("aciklama") or "").replace("\r\n", "\n").replace("\r", "\n").strip(),
                    clean_tags(tags if isinstance(tags, str) else ", ".join(tags)),
                    eklenme=item.get("tarih") or None,
                )
                record["_kanal"] = kanal
                record["Kategori"] = kategori
                records.append(record)
                results.append({"link": link, "durum": "eklendi"})
            uyari = self._kategorile([*records, *bos_kategorili.values()], bilinen)
            dolan = {
                rid: {k: v[k] for k in ("Kategori", "KategoriKaynak")}
                for rid, v in bos_kategorili.items()
                if v["Kategori"]
            }
            if records:
                self.store.insert_many(records)
            if dolan:
                self.store.update_many(dolan)
            if records or dolan:
                # Yalnızca kategori değiştiyse konumlar aynı kalır, ertelemeye gerek yok
                self.refresh(layout=not records and not self._layout_stale)
            counts = {d: sum(r["durum"] == d for r in results) for d in ("eklendi", "zaten_var", "hata")}
            islenen = pd.DataFrame([*records, *(bos_kategorili[rid] for rid in dolan)], columns=["Kategori", "Aciklama"])
            return {
                **counts,
                "kategori_verilen": len(dolan),
                "kategoriler": dict(Counter(gruplar(islenen).tolist())),
                "kategori_uyari": uyari,
                "sonuclar": results,
            }

    def _kategorile(self, records: list[dict], bilinen: list[str]) -> str:
        """Kategorisi boş kayıtlara açıklamadan kategori verir (emin değilse boş bırakır).

        Kategori modeli açılamazsa aktarma durmaz: kayıtlar kategorisiz yazılır ve nedeni döndürülür. Aynı dosya
        sonra yeniden aktarılınca boş kategoriler dolar.
        """
        for r in records:
            r["KategoriKaynak"] = KAYNAK_KOLEKSIYON if r["Kategori"] else ""
        bos = [r for r in records if not r["Kategori"]]
        if not bos or self.kategorici is None:
            return ""
        try:
            tahminler = self.kategorici.tahmin([str(r["Aciklama"]) for r in bos])
        except Exception:
            logger.exception("Kategori modeli kullanılamadı")
            return KATEGORI_UYARISI
        for r, tahmin in zip(bos, tahminler):
            if tahmin.kategori:
                r.update(Kategori=temiz_kategori(tahmin.kategori, bilinen), KategoriKaynak=KAYNAK_OTO)
        return ""

    def update(self, rid: str, fields: dict) -> dict:
        allowed = {"baslik": "Baslik", "aciklama": "Aciklama", "tags": "Tags", "link": "Link", "durum": "Durum"}
        changes = {}
        for key, col in allowed.items():
            if fields.get(key) is None:
                continue
            value = fields[key]
            if key == "tags":
                value = clean_tags(", ".join(value) if isinstance(value, list) else value)
            elif key == "link":
                value = canonical_url(value)
            elif key in ("baslik", "aciklama"):
                value = str(value).strip()
                if not value:
                    raise ServiceError(422, "eksik_alan", "Başlık ve açıklama boş olamaz.")
            elif key == "durum" and value not in ("hazir", DURUM_ARSIV):
                raise ServiceError(422, "gecersiz_durum", "Durum 'hazir' ya da 'arsiv' olmalı.")
            changes[col] = value
        with self._lock:
            self._pos(rid)
            if fields.get("kategori") is not None:
                # Boş seçim de kullanıcının kararıdır: "elle" kalır, sonraki aktarım doldurmaz
                bilinen = [k["ad"] for k in kategori_ozeti(self.df)]
                changes["Kategori"] = temiz_kategori(fields["kategori"], bilinen)
                changes["KategoriKaynak"] = KAYNAK_ELLE
            try:
                new_id = self.store.update(rid, changes)
            except RecordNotFound:
                raise _not_found(rid) from None
            self.refresh()
            return self.record(self._pos(new_id))

    # --- Bugün Hatırla ---
    def recall_today(self, today: str | None = None) -> dict:
        today = today or today_str()
        with self._lock:
            if self.df.empty:
                return {"gun": today, "kayitlar": [], "bugun_ele_alinan": 0}
            frame = build_recall_frame(self.df)
            handled = (self.df["SonGosterim"] == today).to_numpy()
            remaining = max(0, RECALL_PER_DAY - int(handled.sum()))
            picks = pick_for_recall(
                frame[~handled],
                k=remaining,
                now=pd.Timestamp.now(tz="UTC"),
                seed=int(today.replace("-", "")),
            )
            records = []
            for idx in picks.index:
                rec = self.record(int(idx))
                rec["bu_neydi"] = len(rec["aciklama"].strip()) < SHORT_DESC
                records.append(rec)
            return {"gun": today, "kayitlar": records, "bugun_ele_alinan": int(handled.sum())}

    def recall_action(self, rid: str, action: str, note: str = "", today: str | None = None) -> dict:
        if action not in RECALL_ACTIONS:
            raise ServiceError(422, "gecersiz_eylem", f"Eylem şunlardan biri olmalı: {', '.join(RECALL_ACTIONS)}")
        today = today or today_str()
        with self._lock:
            row = self.df.iloc[self._pos(rid)]
            try:
                changes = recall_updates(row, action, today, note)
            except ValueError:
                raise ServiceError(422, "bos_not", "Not boş olamaz.") from None
            try:
                new_id = self.store.update(rid, changes)
            except RecordNotFound:
                raise _not_found(rid) from None
            self.refresh()
            return self.record(self._pos(new_id))

    # --- galaksi & dışa aktarma ---
    def galaxy_html(self, query: str = "", include_archived: bool = False) -> str:
        query = (query or "").strip()
        with self._lock:
            if self._layout_stale:
                self.refresh()
            mask = self._visible(include_archived)
            positions = np.flatnonzero(mask)
            sub = self.df.iloc[positions].reset_index(drop=True) if positions.size else self.df.iloc[0:0]
            emb = self.emb[positions] if positions.size else np.empty((0, 0), dtype=np.float32)
            scores = None
            if query and positions.size:
                scores, _, _ = compute_hybrid_scores(emb, self._encode([query])[0], sub, query)
            payload = prepare_galaxy_payload(sub, emb, query_text=query, query_scores=scores)
            # Mobil köprü: yıldıza dokununca kaydın kimliği Flutter'a gider
            for node, rid in zip(payload.get("nodes", []), sub[ID_COLUMN].tolist() if len(sub) else []):
                node["rid"] = str(rid)
            return render_galaxy_html(payload)

    def refit(self) -> dict:
        self.refresh(force_refit=True)
        return self.stats()

    def export_csv_text(self) -> str:
        with self._lock:
            return self.df[COLUMNS].to_csv(index=False) if not self.df.empty else ",".join(COLUMNS) + "\n"
