import numpy as np
import pytest

from src.engine import recall_updates, suggest_tags


def test_suggest_tags_orders_and_thresholds():
    tags = ["ai", "ses", "kod"]
    tag_vecs = np.eye(3, dtype=np.float32)
    text = np.array([0.8, 0.5, 0.1], dtype=np.float32)
    assert suggest_tags(text, tag_vecs, tags) == ["ai", "ses"]
    assert suggest_tags(text, tag_vecs, tags, limit=1) == ["ai"]
    assert suggest_tags(text, np.empty((0, 0)), []) == []


def test_recall_updates():
    row = {"HatirlamaSayisi": 2, "Aciklama": "eski"}
    assert recall_updates(row, "hatirladim", "2026-12-14") == {
        "HatirlamaSayisi": 3,
        "SonGosterim": "2026-12-14",
    }
    assert recall_updates(row, "arsivle", "2026-12-14")["Durum"] == "arsiv"
    assert recall_updates(row, "not", "2026-12-14", " yeni ")["Aciklama"] == "eski yeni"
    with pytest.raises(ValueError):
        recall_updates(row, "not", "2026-12-14", "  ")
    with pytest.raises(ValueError):
        recall_updates(row, "uc", "2026-12-14")
