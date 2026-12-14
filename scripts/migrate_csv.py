"""Kişisel CSV'yi Supabase `bookmarks` tablosuna taşır (PLAN_MOBIL M3.2 / PLAN_ETKILESIM P2.2).

Önce `--dry-run` ile ne yazılacağına bak, sonra gerçek çalıştır:
    python scripts/migrate_csv.py data.csv --dry-run
    python scripts/migrate_csv.py data.csv

Anahtarlar ortam değişkeninden (ya da repo kökündeki `.env`'den) okunur:
    SUPABASE_URL, SUPABASE_SERVICE_KEY
Zaten tabloda olan linkler atlanır; linksiz notlar başlık+açıklama aynıysa atlanır.
Tekrar çalıştırmak güvenlidir.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data import read_records  # noqa: E402
from src.enrich import canonical_url  # noqa: E402
from src.store import _to_db  # noqa: E402

BATCH = 200


def plan_rows(csv_path: str, existing_links: set[str], existing_notes: set[tuple[str, str]]) -> tuple[list, int]:
    """(yazılacak satırlar, atlanan sayısı)."""
    df = read_records(csv_path, create_demo=False)
    rows, skipped = [], 0
    seen_links = set(existing_links)
    seen_notes = set(existing_notes)
    for rec in df.to_dict("records"):
        link = canonical_url(str(rec.get("Link", "")).strip())
        rec["Link"] = link
        key = (str(rec.get("Baslik", "")).strip(), str(rec.get("Aciklama", "")).strip())
        if (link and link in seen_links) or (not link and key in seen_notes):
            skipped += 1
            continue
        if link:
            seen_links.add(link)
        else:
            seen_notes.add(key)
        row = _to_db(rec)
        row["kanal"] = "import_csv"
        row["durum"] = row.get("durum") or "hazir"
        row["gosterim_sayisi"] = int(row.get("gosterim_sayisi") or 0)
        if not row.get("created_at"):
            row.pop("created_at", None)
        rows.append(row)
    return rows, skipped


def fetch_existing(client) -> tuple[set[str], set[tuple[str, str]]]:
    links, notes, start = set(), set(), 0
    while True:
        page = (
            client.table("bookmarks").select("link,baslik,aciklama").order("id").range(start, start + 999).execute().data
        )
        for r in page:
            if r["link"]:
                links.add(r["link"])
            else:
                notes.add((r["baslik"], r["aciklama"]))
        if len(page) < 1000:
            return links, notes
        start += 1000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", help="Taşınacak CSV dosyası")
    parser.add_argument("--dry-run", action="store_true", help="Hiçbir şey yazmadan özet göster")
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    client = None
    if url and key:
        from supabase import create_client

        client = create_client(url, key)
    elif not args.dry_run:
        print("SUPABASE_URL ve SUPABASE_SERVICE_KEY gerekli (.env ya da ortam değişkeni).")
        return 2

    existing_links, existing_notes = fetch_existing(client) if client else (set(), set())
    rows, skipped = plan_rows(args.csv, existing_links, existing_notes)
    print(f"CSV: {len(rows) + skipped} satır | yazılacak: {len(rows)} | zaten var: {skipped}")
    if args.dry_run:
        for row in rows[:5]:
            print(f"  - {row.get('baslik', '')[:60]} | {row.get('link', '')[:60]}")
        print("Dry-run: hiçbir şey yazılmadı.")
        return 0

    for i in range(0, len(rows), BATCH):
        client.table("bookmarks").insert(rows[i : i + BATCH]).execute()
        print(f"  {min(i + BATCH, len(rows))}/{len(rows)} yazıldı")

    total = client.table("bookmarks").select("id", count="exact").limit(1).execute().count
    print(f"Tamam. Tablodaki toplam satır: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
