"""Kayıt verisi: kolon şeması, CSV okuma/yazma, etiket filtreleri ve yeni kayıt üretimi.

Streamlit'e bağımlı değildir; hem `app.py` hem `api/` bu modülü kullanır.
"""
from __future__ import annotations

import os
from collections.abc import Iterable

import pandas as pd

from src.enrich import canonical_url, detect_source
from src.recall import DURUM_HAZIR, ensure_recall_columns

DATA_FILE = "data.csv"
# CSV'ye yazılan tek kolon listesi; hesaplanan kolonlar (x, y, z, Benzerlik) asla dosyaya gitmez
COLUMNS = [
    "Baslik",
    "Link",
    "Aciklama",
    "Tags",
    "Kaynak",
    "Gorsel",
    "EklenmeTarihi",
    "SonGosterim",
    "HatirlamaSayisi",
    "Durum",
    "Kategori",
    "KategoriKaynak",  # "koleksiyon" | "oto" | "elle" | "" (src/categories.py)
]
# "Bugün Hatırla" günü kullanıcının saat dilimine göre döner (sunucu UTC olabilir)
APP_TZ = "Europe/Istanbul"
# Boş hücre CSV'den NaN okunur; hepsi boş metne çevrilir (açıklamasız kayıtlar "nan" görünmesin)
TEXT_COLUMNS = [
    "Baslik",
    "Link",
    "Aciklama",
    "Tags",
    "Kaynak",
    "Gorsel",
    "EklenmeTarihi",
    "Kategori",
    "KategoriKaynak",
]

DEMO_DATA = {
    "Baslik": ["ElevenLabs", "Midjourney", "Notion AI", "ChatGPT", "Blender"],
    "Link": [
        "https://elevenlabs.io",
        "https://www.midjourney.com",
        "https://www.notion.so",
        "https://chatgpt.com",
        "https://www.blender.org",
    ],
    "Aciklama": [
        "Yapay zeka ile ses kopyalama ve metinden ses üretme aracı.",
        "Metinden görsel oluşturan yapay zeka sanat aracı.",
        "Not alma uygulaması içinde yapay zeka asistanı.",
        "Sohbet edebilen, kod yazan yapay zeka asistanı.",
        "3 boyutlu modelleme ve animasyon programı.",
    ],
    "Tags": [
        "ai, ses, tool",
        "ai, görsel, sanat",
        "ai, ofis, not",
        "ai, chat, bot",
        "tasarım, 3d, modelleme",
    ],
}


def today_str(tz: str = APP_TZ) -> str:
    """Kullanıcının saat dilimine göre bugünün tarihi (YYYY-MM-DD)."""
    return pd.Timestamp.now(tz=tz).strftime("%Y-%m-%d")


def normalize_records(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Eksik kolonları tamamlar, kaynağı linkten çıkarır ve `COLUMNS` sırasıyla döndürür."""
    out = raw_df.copy()
    for col in COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out[TEXT_COLUMNS] = out[TEXT_COLUMNS].fillna("").astype(str)
    out["Kaynak"] = [
        k or (detect_source(canonical_url(link)) if canonical_url(link) else "web")
        for k, link in zip(out["Kaynak"], out["Link"])
    ]
    return ensure_recall_columns(out)[COLUMNS].copy()


def read_records(path: str = DATA_FILE, create_demo: bool = True) -> pd.DataFrame:
    """CSV'yi okur; dosya yoksa (create_demo ise) örnek veriyle oluşturur."""
    if not os.path.exists(path):
        if not create_demo:
            return normalize_records(pd.DataFrame(columns=COLUMNS))
        pd.DataFrame(DEMO_DATA).to_csv(path, index=False)
    return normalize_records(pd.read_csv(path))


def write_records(df: pd.DataFrame, path: str = DATA_FILE) -> None:
    """Yalnızca `COLUMNS` şemasıyla yazar; hesaplanmış kolonlar dosyaya gitmez."""
    ensure_recall_columns(df)[COLUMNS].to_csv(path, index=False)


def split_tags(raw_tags) -> list[str]:
    return [t.strip() for t in str(raw_tags if raw_tags is not None else "").split(",") if t.strip()]


def get_unique_tags(df: pd.DataFrame) -> list[str]:
    all_tags: set[str] = set()
    if not df.empty:
        for tags in df["Tags"].fillna("").astype(str):
            all_tags.update(split_tags(tags))
    return sorted(all_tags)


def tag_mask(df: pd.DataFrame, selected_tags: Iterable[str], use_and: bool = False) -> pd.Series:
    """Seçili etiketlere göre satır maskesi (AND: hepsi, OR: en az biri)."""
    selected = list(selected_tags)
    if not selected:
        return pd.Series(True, index=df.index)

    def check(row_tags):
        row_list = split_tags(row_tags)
        if use_and:
            return all(tag in row_list for tag in selected)
        return any(tag in row_list for tag in selected)

    return df["Tags"].apply(check).astype(bool)


def build_new_record(
    baslik: str,
    link: str,
    aciklama: str,
    tags: str,
    gorsel: str = "",
    eklenme: str | None = None,
) -> dict:
    """Yeni kaydın `COLUMNS` şemasındaki satırı. `link` önceden canonical_url'den geçmiş olmalı."""
    return {
        "Baslik": baslik,
        "Link": link,
        "Aciklama": aciklama,
        "Tags": tags,
        "Kaynak": detect_source(link) if link else "web",
        "Gorsel": gorsel,
        "EklenmeTarihi": eklenme or today_str(),
        "SonGosterim": "",
        "HatirlamaSayisi": 0,
        "Durum": DURUM_HAZIR,
        "Kategori": "",
        "KategoriKaynak": "",
    }
