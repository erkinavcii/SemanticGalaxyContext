import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.search_core import (
    build_embedding_texts,
    clean_tags,
    compute_hybrid_scores,
    compute_lexical_scores,
    extract_words_for_analytics,
    load_stopwords,
    relevance_badge,
    safe_display_url,
    turkish_lower,
)


def test_no_streamlit_import():
    source = Path("src/search_core.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    assert "streamlit" not in imports


def test_turkish_lower():
    assert turkish_lower("İLETİŞİM") == "iletişim"
    assert turkish_lower("I\u0307STANBUL") == "istanbul"
    assert turkish_lower("AI") == "ai"


def test_clean_tags_cases():
    assert clean_tags("ai, , ses") == "ai, ses"
    assert clean_tags(" , ") == "genel"
    assert clean_tags(None) == "genel"
    assert clean_tags(float("nan")) == "genel"
    assert clean_tags(np.nan) == "genel"
    assert clean_tags("") == "genel"
    assert clean_tags("NaN") == "genel"
    assert clean_tags("İletişim, AI, ai") == "ai, iletişim"


def test_load_stopwords_skips_comments_blanks_and_includes_english(tmp_path):
    sw_file = tmp_path / "stopwords.txt"
    sw_file.write_text(
        "# Yorum satırı\n\n  VE  \nİçin\n# Başka yorum\n   \nÖzelKelime\n",
        encoding="utf-8",
    )
    stops = load_stopwords(str(sw_file))
    assert "ve" in stops
    assert "için" in stops
    assert "özelkelime" in stops
    assert "# yorum satırı" not in stops
    assert "" not in stops
    assert "the" in stops
    assert "without" in stops


def test_load_stopwords_missing_and_oserror(tmp_path, monkeypatch):
    missing = load_stopwords(str(tmp_path / "missing.txt"))
    assert {"ve", "ile", "the", "with"}.issubset(missing)

    sw_file = tmp_path / "unreadable.txt"
    sw_file.write_text("özel\n", encoding="utf-8")

    def raise_oserror(*args, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr("builtins.open", raise_oserror)
    fallback = load_stopwords(str(sw_file))
    assert {"ve", "için", "the", "about"}.issubset(fallback)


def test_extract_words_for_analytics():
    empty_df = pd.DataFrame(columns=["Baslik", "Aciklama", "Tags"])
    assert extract_words_for_analytics(empty_df, "Etiketler", set()) == []
    assert extract_words_for_analytics(empty_df, "Açıklamalar", set()) == []

    df = pd.DataFrame(
        {
            "Baslik": ["A", "B"],
            "Tags": ["ai, , ses", "görsel, 3d"],
            "Aciklama": [
                "İletişim ve yapay zeka 2024 the web3!",
                "Görsel üretim için Python aracı.",
            ],
        }
    )
    tag_words = extract_words_for_analytics(df, "Etiketler", {"ai"})
    assert tag_words == ["ai", "ses", "görsel", "3d"]

    stops = {"ve", "için", "the"}
    desc_words = extract_words_for_analytics(df, "Açıklamalar", stops)
    assert "iletişim" in desc_words
    assert "yapay" in desc_words
    assert "web3" in desc_words
    assert "python" in desc_words
    assert "ve" not in desc_words
    assert "için" not in desc_words
    assert "the" not in desc_words
    assert "2024" not in desc_words


def test_safe_display_url():
    assert safe_display_url("#") == ""
    assert safe_display_url(None) == ""
    assert safe_display_url(float("nan")) == ""
    assert safe_display_url("nan") == ""
    assert safe_display_url("") == ""
    assert safe_display_url("javascript:alert(1)") == ""
    assert safe_display_url("  JavaScript:void(0)") == ""
    assert safe_display_url("java\tscript:alert(1)") == ""
    assert safe_display_url("data:text/html,<script>alert(1)</script>") == ""
    assert safe_display_url("vbscript:msgbox(1)") == ""
    assert safe_display_url("https://") == ""
    assert safe_display_url("gemini.google.com/") == "https://gemini.google.com/"
    assert safe_display_url("https://blender.org") == "https://blender.org"
    assert (
        safe_display_url("https://youtu.be/abc?si=123&t=10")
        == "https://youtu.be/abc?t=10"
    )


def test_build_embedding_texts():
    assert build_embedding_texts(pd.DataFrame()) == []

    df = pd.DataFrame(
        {
            "Baslik": ["Blender", "ElevenLabs"],
            "Aciklama": ["3D modelleme aracı", None],
            "Tags": ["3d, tasarım", np.nan],
        }
    )
    texts = build_embedding_texts(df)
    assert len(texts) == 2
    assert "Blender" in texts[0]
    assert texts[0] == "Blender. 3D modelleme aracı. Etiketler: 3d, tasarım"
    assert texts[1] == "ElevenLabs. . Etiketler: "


def test_compute_lexical_and_hybrid_scores():
    empty_df = pd.DataFrame(columns=["Baslik", "Aciklama", "Tags"])
    assert compute_lexical_scores(empty_df, "blender").shape == (0,)
    h_empty, s_empty, l_empty = compute_hybrid_scores(
        np.empty((0, 4), dtype=np.float32),
        np.ones(4, dtype=np.float32),
        empty_df,
        "blender",
    )
    assert h_empty.shape == (0,) and s_empty.shape == (0,) and l_empty.shape == (0,)

    df = pd.DataFrame(
        {
            "Baslik": ["Blender", "Oyun Motoru", "Yemek Tarifleri", "Semantik Kavram"],
            "Aciklama": [
                "Ücretsiz 3D modelleme ve animasyon.",
                "Blender alternatifi sahne aracı.",
                "Ev yapımı çorba tarifleri.",
                "Anlamsal vektör uzayı keşfi.",
            ],
            "Tags": ["3d, modelleme", "oyun, sahne", "mutfak, tarif", "nlp, vektör"],
        }
    )

    assert np.all(compute_lexical_scores(df, "   ") == 0.0)
    assert np.all(compute_lexical_scores(df, "???") == 0.0)

    # Semantik skorlar eşitken tam başlık eşleşmesi kısmi ve alakasız eşleşmeyi geçmeli;
    # saf semantik eşleşme (row 3: yüksek sem=0.75, lex=0) cezalandırılmamalı.
    embeddings = np.array(
        [
            [0.50, 0.0, 0.0],  # Blender (tam başlık)
            [0.50, 0.0, 0.0],  # Oyun Motoru (açıklamada kısmi)
            [0.05, 0.0, 0.0],  # Yemek Tarifleri (alakasız)
            [0.75, 0.0, 0.0],  # Semantik Kavram (yüksek semantik, 0 leksikal)
        ],
        dtype=np.float32,
    )
    query_vec = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)

    hybrid, sem, lex = compute_hybrid_scores(embeddings, query_vec, df, "blender")
    assert hybrid.dtype == np.float32
    assert sem.dtype == np.float32
    assert lex.dtype == np.float32

    assert lex[0] > lex[1] > lex[2]
    assert lex[2] == 0.0
    assert hybrid[0] > hybrid[1]
    assert hybrid[2] < 0.1
    assert hybrid[3] >= sem[3]
    assert np.all((hybrid >= 0.0) & (hybrid <= 1.0))


def test_relevance_badge():
    assert relevance_badge(0.55) == "🟢 Çok İlgili"
    assert relevance_badge(0.92) == "🟢 Çok İlgili"
    assert relevance_badge(0.35) == "🟡 İlgili"
    assert relevance_badge(0.549) == "🟡 İlgili"
    assert relevance_badge(0.349) == "⚪ Zayıf"
    assert relevance_badge(0.0) == "⚪ Zayıf"


def test_lexical_scores_match_whole_words_only():
    df = pd.DataFrame(
        {
            "Baslik": ["Detail Studio", "AI Ses Aracı", "Müzik Listesi"],
            "Aciklama": ["Mail şablonu hazırlama", "Yapay zeka ses kopyalama", "Sevdiğim müzikler"],
            "Tags": ["tasarım", "ai, ses", "müzik"],
        }
    )
    scores = compute_lexical_scores(df, "ai")
    # "ai", "Detail" ve "Mail" içinde geçse de kelime olarak geçmez
    assert scores[0] == 0.0
    assert scores[1] > 0.7

    # 4+ harfli kelimeler Türkçe ekleri önek olarak yakalar
    muzik = compute_lexical_scores(df, "müzik")
    assert muzik[2] == pytest.approx(1.0)
    assert muzik[0] == 0.0


def test_lexical_title_phrase_requires_word_boundary():
    df = pd.DataFrame({"Baslik": ["Kaynakça", "Kaynak Listesi"], "Aciklama": ["", ""], "Tags": ["", ""]})
    scores = compute_lexical_scores(df, "kaynak listesi")
    assert scores[1] == pytest.approx(0.5)
    assert scores[0] < scores[1]
