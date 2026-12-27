"""src/galaxy_3d.py modülü için birim testleri."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from src.galaxy_3d import (
    CROWDED_FROM,
    GALAXY_RADIUS,
    MAX_DESC_CHARS,
    prepare_galaxy_payload,
    render_galaxy_html,
)


def test_no_streamlit_import():
    sys.modules.pop("streamlit", None)
    import src.galaxy_3d  # noqa: F401

    assert "streamlit" not in sys.modules


def test_prepare_galaxy_payload_empty():
    payload = prepare_galaxy_payload(pd.DataFrame(), np.empty((0, 0)))
    assert payload == {
        "nodes": [],
        "edges": [],
        "categories": [],
        "query_beacon": None,
    }


def test_prepare_galaxy_payload_single_node():
    df = pd.DataFrame(
        [
            {
                "Baslik": "ElevenLabs",
                "Link": "https://elevenlabs.io",
                "Aciklama": "Ses klonlama aracı.",
                "Tags": "ai, ses",
                "Kaynak": "web",
                "x": 5.0,
                "y": -2.0,
                "z": 3.0,
            }
        ]
    )
    emb = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    payload = prepare_galaxy_payload(df, emb)

    assert len(payload["nodes"]) == 1
    assert payload["nodes"][0]["pos"] == [0.0, 0.0, 0.0]
    assert payload["nodes"][0]["primary_tag"] == "ai"
    assert payload["nodes"][0]["neighbors"] == []
    assert payload["edges"] == []
    assert payload["categories"][0]["count"] == 1


def test_prepare_galaxy_payload_edges_categories_beacon_and_safe_links():
    df = pd.DataFrame(
        [
            {
                "Baslik": "Alpha",
                "Link": "https://alpha.example.com/?utm_source=x",
                "Aciklama": "Ses işleme",
                "Tags": "ai, ses",
                "x": 10.0,
                "y": 0.0,
                "z": 0.0,
            },
            {
                "Baslik": "Beta",
                "Link": "#",
                "Aciklama": "Ses sentez",
                "Tags": "ai, ses",
                "x": 12.0,
                "y": 2.0,
                "z": 0.0,
            },
            {
                "Baslik": "Gamma",
                "Link": "javascript:alert(1)",
                "Aciklama": "3D oyun motoru",
                "Tags": "3d, oyun",
                "x": 0.0,
                "y": 0.0,
                "z": 0.0,
            },
            {
                "Baslik": "Delta",
                "Link": "https://delta.example.com",
                "Aciklama": "Derin öğrenme kütüphanesi",
                "Tags": "ml, kod",
                "x": 2.0,
                "y": -4.0,
                "z": 2.0,
            },
            {
                "Baslik": "Epsilon",
                "Link": "https://epsilon.example.com",
                "Aciklama": "3D modelleme",
                "Tags": "3d, tasarım",
                "x": 1.0,
                "y": 1.0,
                "z": -3.0,
            },
        ]
    )
    emb = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.98, 0.15, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.1, 0.9, 0.1, 0.0],
            [0.0, 0.05, 0.95, 0.0],
        ],
        dtype=np.float32,
    )
    scores = np.array([0.91, 0.84, 0.12, 0.22, 0.15], dtype=np.float32)

    payload = prepare_galaxy_payload(
        df, emb, query_text="ses sentez", query_scores=scores, k_neighbors=2, min_edge_sim=0.25
    )

    assert len(payload["nodes"]) == 5
    # Koordinatlar merkeze hizalanmış ve max yarıçap 14.0 olmalı
    radii = [np.linalg.norm(n["pos"]) for n in payload["nodes"]]
    assert np.isclose(max(radii), 14.0, atol=1e-2)

    # Güvenli URL kontrolü
    assert payload["nodes"][0]["url"] == "https://alpha.example.com/"
    assert payload["nodes"][1]["url"] == ""
    assert payload["nodes"][2]["url"] == ""

    # Alpha'nın en yakın komşusu Beta olmalı
    assert payload["nodes"][0]["neighbors"][0]["title"] == "Beta"
    assert len(payload["edges"]) >= 2

    # Kategori deterministik renk ve sayı kontrolü
    cat_map = {c["name"]: c for c in payload["categories"]}
    assert cat_map["ai"]["count"] == 2
    assert cat_map["3d"]["count"] == 2
    assert cat_map["ml"]["count"] == 1
    assert cat_map["ai"]["color"] != cat_map["3d"]["color"]

    # Query beacon top-3 hedefini taşımalı
    beacon = payload["query_beacon"]
    assert beacon is not None
    assert beacon["text"] == "ses sentez"
    assert beacon["targets"][:2] == [0, 1]
    assert len(beacon["pos"]) == 3


def test_render_galaxy_html_contains_three_hud_and_xss_protection():
    df = pd.DataFrame(
        [
            {
                "Baslik": "X</script><script>alert(1)</script>",
                "Link": "https://example.com",
                "Aciklama": "Test",
                "Tags": "ai",
                "x": 0.0,
                "y": 0.0,
                "z": 0.0,
            }
        ]
    )
    payload = prepare_galaxy_payload(df, np.array([[1.0, 0.0]], dtype=np.float32))
    html = render_galaxy_html(payload)

    assert "ShaderMaterial" in html
    assert "ResizeObserver" in html
    assert '].join("\\n")' in html
    assert "spikesMain" in html
    assert "vTwinkle" in html
    assert "Takımyıldız" in html
    assert "Yön Vektörleri" in html
    assert "Karma" in html
    assert "</script><script>alert(1)</script>" not in html
    assert "<\\/script>" in html
    # JSON yükü düzgün parse edilebilmeli
    assert json.loads(json.dumps(payload))["nodes"][0]["title"].startswith("X</script>")


def test_render_galaxy_html_has_mobile_bridge_and_pinch():
    html = render_galaxy_html(prepare_galaxy_payload(pd.DataFrame(), np.empty((0, 0))))
    assert "window.GalaxyBridge" in html
    assert "touch-action: none" in html
    assert "activePointers" in html


def test_identical_texts_do_not_hide_each_other():
    n = 12
    df = pd.DataFrame(
        {
            "Baslik": ["@hesap · Instagram"] * n + ["Uzak"],
            "Aciklama": [""] * n + ["x"],
            "Tags": ["genel"] * (n + 1),
            "Link": [f"https://www.instagram.com/p/K{i}/" for i in range(n + 1)],
            "x": [1.0] * n + [5.0],
            "y": [2.0] * n + [0.0],
            "z": [3.0] * n + [0.0],
        }
    )
    pos = np.array([node["pos"] for node in prepare_galaxy_payload(df, np.ones((n + 1, 4)))["nodes"]])
    gaps = np.linalg.norm(pos[:n, None] - pos[None, :n], axis=2) + np.eye(n) * 9
    assert gaps.min() > 0.2
    assert np.linalg.norm(pos[:n] - pos[:n].mean(axis=0), axis=1).max() < 1.5


def test_long_description_is_shortened_in_scene():
    df = pd.DataFrame({"Baslik": ["a"], "Aciklama": ["uzun " * 1000], "Tags": ["t"], "Link": [""]})
    desc = prepare_galaxy_payload(df, np.ones((1, 4)))["nodes"][0]["desc"]
    assert len(desc) <= MAX_DESC_CHARS + 1 and desc.endswith("…")


def _clustered_frame(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(3)
    centers = np.vstack([np.eye(3), -np.eye(3)]) * 8
    pts = centers[np.arange(n) % 6] + rng.normal(size=(n, 3)) * 0.05
    return pd.DataFrame(
        {
            "Baslik": [f"k{i}" for i in range(n)],
            "Aciklama": [""] * n,
            "Tags": [f"grup {i % 6}" for i in range(n)],
            "Link": [""] * n,
            **{axis: pts[:, j] for j, axis in enumerate("xyz")},
        }
    )


def test_crowded_clusters_open_up_but_stay_together():
    n = 300
    pos = np.array([x["pos"] for x in prepare_galaxy_payload(_clustered_frame(n), np.ones((n, 4)))["nodes"]])
    gaps = np.linalg.norm(pos[:, None] - pos[None], axis=2) + np.eye(n) * 99
    assert np.median(gaps.min(axis=1)) > 0.8  # önce ~0.03: hepsi tek leke görünüyordu
    assert np.linalg.norm(pos, axis=1).max() <= GALAXY_RADIUS + 0.01
    nearest = gaps.argmin(axis=1)
    assert np.mean(nearest % 6 == np.arange(n) % 6) > 0.9


def test_small_galaxy_layout_is_untouched():
    df = _clustered_frame(CROWDED_FROM - 1)
    pts = df[["x", "y", "z"]].to_numpy()
    centered = pts - pts.mean(axis=0)
    expected = centered * (GALAXY_RADIUS / np.linalg.norm(centered, axis=1).max())
    pos = np.array([x["pos"] for x in prepare_galaxy_payload(df, np.ones((len(df), 4)))["nodes"]])
    np.testing.assert_allclose(pos, expected, atol=1e-3)


def test_category_colours_the_star_when_categories_are_used():
    df = pd.DataFrame(
        {
            "Baslik": list("abcd"),
            "Aciklama": ["x", "x", "", "x"],
            "Link": [""] * 4,
            "Tags": ["ai, ses", "genel", "genel", "tasarım"],
            "Kategori": ["Yemek", "", "", ""],
        }
    )
    emb = np.eye(4, dtype=np.float32)
    gruplar = [n["primary_tag"] for n in prepare_galaxy_payload(df, emb)["nodes"]]
    assert gruplar == ["Yemek", "Kategorisiz", "Açıklamasız", "tasarım"]
    df["Kategori"] = ""  # kategori kullanılmıyorsa eskisi gibi ilk etiket
    assert [n["primary_tag"] for n in prepare_galaxy_payload(df, emb)["nodes"]] == ["ai", "genel", "genel", "tasarım"]
