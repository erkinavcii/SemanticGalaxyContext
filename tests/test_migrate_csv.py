import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from migrate_csv import plan_rows  # noqa: E402


def test_plan_rows_skips_existing_and_inner_duplicates(tmp_path):
    csv = tmp_path / "data.csv"
    pd.DataFrame(
        [
            {"Baslik": "A", "Link": "https://a.com/x", "Aciklama": "a", "Tags": "t", "EklenmeTarihi": "2026-01-02"},
            {"Baslik": "B", "Link": "https://b.com", "Aciklama": "b", "Tags": "t"},
            {"Baslik": "B2", "Link": "https://b.com", "Aciklama": "b", "Tags": "t"},
            {"Baslik": "Not", "Link": "", "Aciklama": "linksiz", "Tags": "t"},
            {"Baslik": "Not", "Link": "", "Aciklama": "linksiz", "Tags": "t"},
        ]
    ).to_csv(csv, index=False)
    rows, skipped = plan_rows(str(csv), existing_links={"https://a.com/x"}, existing_notes=set())
    assert [r["baslik"] for r in rows] == ["B", "Not"]
    assert skipped == 3
    assert all(r["kanal"] == "import_csv" and r["durum"] == "hazir" for r in rows)
    assert "created_at" not in rows[0] or rows[0]["created_at"]
