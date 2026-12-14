import pandas as pd

from src.data import (
    COLUMNS,
    build_new_record,
    get_unique_tags,
    normalize_records,
    read_records,
    tag_mask,
    write_records,
)


def test_normalize_fills_missing_columns_and_source():
    raw = pd.DataFrame(
        {"Baslik": ["a"], "Link": ["https://youtu.be/abc"], "Aciklama": ["x"], "Tags": ["ai"]}
    )
    out = normalize_records(raw)
    assert list(out.columns) == COLUMNS
    assert out.loc[0, "Kaynak"] == "youtube"
    assert out.loc[0, "Durum"] == "hazir"
    assert out.loc[0, "HatirlamaSayisi"] == 0


def test_read_creates_demo_and_roundtrip(tmp_path):
    path = tmp_path / "data.csv"
    df = read_records(str(path))
    assert len(df) == 5 and path.exists()
    df["x"] = 1.0  # hesaplanmış kolon dosyaya gitmemeli
    write_records(df, str(path))
    assert list(pd.read_csv(path).columns) == COLUMNS


def test_read_without_demo_returns_empty(tmp_path):
    df = read_records(str(tmp_path / "yok.csv"), create_demo=False)
    assert df.empty and list(df.columns) == COLUMNS


def test_tags_and_mask():
    df = pd.DataFrame({"Tags": ["ai, ses", "ai, kod", None]})
    assert get_unique_tags(df) == ["ai", "kod", "ses"]
    assert tag_mask(df, ["ai", "ses"], use_and=True).tolist() == [True, False, False]
    assert tag_mask(df, ["ses", "kod"], use_and=False).tolist() == [True, True, False]
    assert tag_mask(df, []).all()


def test_build_new_record():
    rec = build_new_record("B", "https://github.com/a/b", "A", "ai", eklenme="2026-12-14")
    assert set(rec) == set(COLUMNS)
    assert rec["Kaynak"] == "github" and rec["Durum"] == "hazir"
    assert build_new_record("B", "", "A", "ai")["Kaynak"] == "web"
