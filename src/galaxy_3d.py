"""Streamlit'ten bağımsız hafif Three.js Semantik Galaksi hazırlama ve HTML üretimi."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.categories import gruplar
from src.search_core import safe_display_url

COSMIC_PALETTE: tuple[str, ...] = (
    "#38BDF8",
    "#A78BFA",
    "#F472B6",
    "#34D399",
    "#FBBF24",
    "#FB923C",
    "#60A5FA",
    "#E879F9",
    "#2DD4BF",
    "#F87171",
)

# Detay kartına yeten uzunluk; binlerce karakterlik gönderi metinleri sahneyi megabaytlarca büyütmesin
MAX_DESC_CHARS = 600

GALAXY_RADIUS = 14.0
# Bu sayıdan sonra yıldızlar küçülür ve üst üste binen kümeler açılır
CROWDED_FROM = 40

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_THREE_JS_CACHE: str | None = None


def load_three_js(asset_path: Path | None = None) -> str:
    """Yerel Three.js UMD paketini okur (offline / CDN-bağımsız)."""
    global _THREE_JS_CACHE
    if asset_path is None:
        if _THREE_JS_CACHE is not None:
            return _THREE_JS_CACHE
        target = _ASSETS_DIR / "three.min.js"
        content = target.read_text(encoding="utf-8")
        _THREE_JS_CACHE = content
        return content
    return Path(asset_path).read_text(encoding="utf-8")


def _safe_str(value, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, float) and math.isnan(value):
        return default
    text = str(value).strip()
    if text.lower() == "nan":
        return default
    return text or default


def _extract_tags(raw_tags) -> list[str]:
    text = _safe_str(raw_tags)
    if not text:
        return ["genel"]
    tags = [t.strip() for t in text.split(",") if t.strip()]
    return tags or ["genel"]


def _normalize_embeddings_rows(embeddings: np.ndarray) -> np.ndarray:
    arr = np.asarray(embeddings, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms > 1e-12, norms, 1.0)
    return arr / safe_norms


def _spread_overlaps(points: np.ndarray, radius: float = 0.55) -> np.ndarray:
    """Tam üst üste binen yıldızları noktanın çevresine küçük bir küme olarak dağıtır.

    Metni birebir aynı kayıtların (ör. açıklaması olmayan aktarılmış gönderiler) vektörü, dolayısıyla
    konumu da aynıdır; ayrılmazsa galakside tek yıldız gibi görünür ve yalnızca birine dokunulabilir.
    """
    groups: dict[tuple, list[int]] = {}
    for idx, key in enumerate(map(tuple, np.round(points, 3))):
        groups.setdefault(key, []).append(idx)
    out = points.copy()
    golden = np.pi * (3.0 - np.sqrt(5.0))
    for members in groups.values():
        n = len(members)
        if n < 2:
            continue
        for order, idx in enumerate(members):
            z = 1.0 - 2.0 * (order + 0.5) / n
            r = np.sqrt(max(0.0, 1.0 - z * z))
            spread = radius * max(1.0, (n / 8.0) ** (1.0 / 3.0))
            out[idx] += spread * np.array([r * np.cos(golden * order), r * np.sin(golden * order), z])
    return out


def _relax_dense_clusters(points: np.ndarray, extent: float = GALAXY_RADIUS, steps: int = 40) -> np.ndarray:
    """Yüzlerce kayıtta UMAP kümeleri tek bir beyaz lekeye dönmesin diye çok yakın yıldızları iter.

    Komşuluklar korunur, yalnızca birbirine `min_gap`ten yakın olanlar araları açılana kadar ayrılır.
    Az kayıtlı galakside (canlı demo) konumlara dokunulmaz.
    """
    n = len(points)
    if n < CROWDED_FROM:
        return points
    from scipy.spatial import cKDTree  # scikit-learn ile gelir

    min_gap = 0.62 * 2.0 * extent / n ** (1.0 / 3.0) / 1.6
    out = points.astype(np.float64).copy()
    for _ in range(steps):
        pairs = cKDTree(out).query_pairs(min_gap, output_type="ndarray")
        if len(pairs) == 0:
            break
        a, b = pairs[:, 0], pairs[:, 1]
        delta = out[a] - out[b]
        dist = np.maximum(np.linalg.norm(delta, axis=1), 1e-6)
        push = delta * ((min_gap - dist) / dist * 0.5)[:, None]
        move, hits = np.zeros_like(out), np.zeros(n)
        for idx, step in ((a, push), (b, -push)):
            np.add.at(move, idx, step)
            np.add.at(hits, idx, 1.0)
        # Kalabalık bölgede itmeler birikip yıldızları fırlatmasın: karekökle yumuşat
        out += move / np.sqrt(np.maximum(hits, 1.0))[:, None]
    out -= out.mean(axis=0)
    reach = float(np.linalg.norm(out, axis=1).max())
    return out * (extent / reach) if reach > extent else out


def _shorten(text: str, limit: int = MAX_DESC_CHARS) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _color_groups(df: pd.DataFrame, tag_lists: list[list[str]]) -> list[str]:
    """Yıldızın rengi ve lejanddaki grubu: kategorisi varsa o, yoksa ilk etiketi.

    Kategori kullanılan bir galakside etiketsiz ve kategorisiz kayıtlar "genel" yerine listedeki
    `Kategorisiz` / `Açıklamasız` gruplarında görünür. Kategori hiç yoksa davranış eskisi gibidir.
    """
    first = [tags[0] for tags in tag_lists]
    if "Kategori" not in df.columns or not df["Kategori"].astype(bool).any():
        return first
    return [
        str(group) if category or tag == "genel" else tag
        for group, category, tag in zip(gruplar(df), df["Kategori"], first)
    ]


def prepare_galaxy_payload(
    df: pd.DataFrame,
    embeddings: np.ndarray,
    query_text: str = "",
    query_scores: np.ndarray | None = None,
    k_neighbors: int = 2,
    min_edge_sim: float = 0.25,
) -> dict:
    """DataFrame ve embedding matrisinden Three.js sahnesi için JSON yükü üretir."""
    if df is None or df.empty:
        return {
            "nodes": [],
            "edges": [],
            "categories": [],
            "query_beacon": None,
        }

    n_items = len(df)
    if all(col in df.columns for col in ("x", "y", "z")):
        coords = df[["x", "y", "z"]].fillna(0.0).to_numpy(dtype=np.float64)
    else:
        coords = np.zeros((n_items, 3), dtype=np.float64)

    centroid = np.mean(coords, axis=0)
    centered = coords - centroid
    radii = np.linalg.norm(centered, axis=1)
    max_radius = float(np.max(radii)) if radii.size > 0 else 0.0
    if n_items > 1 and max_radius > 1e-8:
        scaled = centered * (GALAXY_RADIUS / max_radius)
    else:
        scaled = np.zeros((n_items, 3), dtype=np.float64)
    if n_items > 1:
        scaled = _relax_dense_clusters(_spread_overlaps(scaled))

    titles = [_safe_str(v, f"Kayıt #{i + 1}") for i, v in enumerate(df.get("Baslik", [""] * n_items))]
    descs = [_shorten(_safe_str(v)) for v in df.get("Aciklama", [""] * n_items)]
    links = [safe_display_url(v) for v in df.get("Link", [""] * n_items)]
    sources = [
        _safe_str(v, "web")
        for v in (df["Kaynak"] if "Kaynak" in df.columns else ["web"] * n_items)
    ]
    tag_lists = [_extract_tags(v) for v in df.get("Tags", [""] * n_items)]
    primary_tags = _color_groups(df, tag_lists)

    cat_counts: dict[str, int] = {}
    for pt in primary_tags:
        cat_counts[pt] = cat_counts.get(pt, 0) + 1
    ordered_cats = sorted(cat_counts.keys(), key=lambda t: (-cat_counts[t], t))
    cat_colors = {
        tag: COSMIC_PALETTE[idx % len(COSMIC_PALETTE)]
        for idx, tag in enumerate(ordered_cats)
    }

    emb_arr = np.asarray(embeddings) if embeddings is not None else np.empty((0, 0))
    has_valid_emb = emb_arr.ndim == 2 and emb_arr.shape[0] == n_items and emb_arr.shape[1] > 0

    neighbors_by_node: list[list[dict]] = [[] for _ in range(n_items)]
    edges: list[dict] = []
    seen_edges: set[tuple[int, int]] = set()

    if has_valid_emb and n_items >= 2:
        emb_norm = _normalize_embeddings_rows(emb_arr)
        sim_matrix = emb_norm @ emb_norm.T
        np.fill_diagonal(sim_matrix, -np.inf)

        for i in range(n_items):
            order = np.argsort(sim_matrix[i])[::-1]
            top_neighbors: list[dict] = []
            for rank, j_raw in enumerate(order):
                j = int(j_raw)
                if j == i:
                    continue
                sim_val = float(sim_matrix[i, j])
                if len(top_neighbors) < 3:
                    top_neighbors.append(
                        {
                            "id": j,
                            "title": titles[j],
                            "sim": round(sim_val, 3),
                        }
                    )
                if rank < max(1, k_neighbors) and (rank == 0 or sim_val >= min_edge_sim):
                    edge_key = (min(i, j), max(i, j))
                    if edge_key not in seen_edges:
                        seen_edges.add(edge_key)
                        edges.append(
                            {
                                "source": edge_key[0],
                                "target": edge_key[1],
                                "sim": round(sim_val, 3),
                            }
                        )
            neighbors_by_node[i] = top_neighbors

    clean_query = _safe_str(query_text)
    scores_arr: np.ndarray | None = None
    query_beacon: dict | None = None

    if clean_query and query_scores is not None:
        candidate = np.asarray(query_scores, dtype=np.float64).reshape(-1)
        if candidate.shape[0] == n_items:
            scores_arr = np.clip(candidate, 0.0, 1.0)
            top_k = min(3, n_items)
            top_indices = [int(idx) for idx in np.argsort(scores_arr)[::-1][:top_k]]
            weights = np.maximum(scores_arr[top_indices], 0.05)
            anchor = np.average(scaled[top_indices], axis=0, weights=weights)
            anchor_norm = float(np.linalg.norm(anchor))
            if anchor_norm > 1e-5:
                q_pos = anchor + (anchor / anchor_norm) * 1.9
            else:
                q_pos = anchor + np.array([0.0, 2.2, 1.6], dtype=np.float64)
            query_beacon = {
                "text": clean_query,
                "pos": [round(float(v), 4) for v in q_pos],
                "targets": top_indices,
            }

    nodes: list[dict] = []
    for idx in range(n_items):
        node_score = round(float(scores_arr[idx]), 4) if scores_arr is not None else None
        nodes.append(
            {
                "id": idx,
                "title": titles[idx],
                "desc": descs[idx],
                "tags": tag_lists[idx],
                "primary_tag": primary_tags[idx],
                "color": cat_colors[primary_tags[idx]],
                "url": links[idx],
                "source": sources[idx],
                "pos": [round(float(v), 4) for v in scaled[idx]],
                "score": node_score,
                "neighbors": neighbors_by_node[idx],
            }
        )

    categories = [
        {"name": tag, "color": cat_colors[tag], "count": cat_counts[tag]}
        for tag in ordered_cats
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "categories": categories,
        "query_beacon": query_beacon,
    }


def _safe_json_for_html(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def render_galaxy_html(payload: dict, three_js_source: str | None = None) -> str:
    """Verilen galaksi yükünden tam etkileşimli, hafif Three.js HTML sayfası üretir."""
    three_code = three_js_source if three_js_source is not None else load_three_js()
    payload_json = _safe_json_for_html(payload)

    template = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #050812;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    color: #F1F5F9;
    user-select: none;
  }
  #galaxy-root {
    position: relative;
    width: 100%;
    height: 100%;
    background: radial-gradient(ellipse at 50% 45%, #121a30 0%, #070b15 62%, #03050b 100%);
    overflow: hidden;
  }
  #galaxy-canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
    cursor: grab;
    touch-action: none;
  }
  #galaxy-canvas.dragging { cursor: grabbing; }
  #galaxy-canvas.hovering { cursor: pointer; }

  #labels-layer {
    position: absolute;
    inset: 0;
    pointer-events: none;
    overflow: hidden;
    z-index: 4;
  }
  .star-label {
    position: absolute;
    top: 0;
    left: 0;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 500;
    letter-spacing: 0.01em;
    color: #E2E8F0;
    background: rgba(9, 14, 28, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.22);
    backdrop-filter: blur(4px);
    white-space: nowrap;
    max-width: 165px;
    overflow: hidden;
    text-overflow: ellipsis;
    transform: translate3d(-9999px, -9999px, 0);
    transition: opacity 0.14s ease, border-color 0.14s ease;
    pointer-events: auto;
    cursor: pointer;
  }
  .star-label.active {
    color: #FFFFFF;
    background: rgba(15, 23, 42, 0.92);
    border-color: #38BDF8;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.35);
    z-index: 6;
  }
  .star-label.beacon {
    color: #FEF3C7;
    background: rgba(120, 53, 15, 0.78);
    border-color: rgba(251, 191, 36, 0.75);
    box-shadow: 0 0 14px rgba(251, 191, 36, 0.35);
    z-index: 7;
  }

  .hud-glass {
    background: rgba(10, 15, 30, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.20);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.42);
  }

  #hud-top-left {
    position: absolute;
    top: 14px;
    left: 14px;
    z-index: 10;
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-width: calc(100% - 28px);
  }
  .pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }
  .mode-btn, .ctrl-btn {
    border: 1px solid rgba(148, 163, 184, 0.22);
    background: rgba(15, 23, 42, 0.75);
    color: #CBD5E1;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.18s ease;
    backdrop-filter: blur(8px);
  }
  .mode-btn:hover, .ctrl-btn:hover {
    color: #FFFFFF;
    border-color: rgba(56, 189, 248, 0.55);
    background: rgba(30, 41, 59, 0.88);
  }
  .mode-btn.active {
    color: #FFFFFF;
    background: linear-gradient(135deg, rgba(56, 189, 248, 0.32), rgba(167, 139, 250, 0.32));
    border-color: rgba(56, 189, 248, 0.85);
    box-shadow: 0 0 14px rgba(56, 189, 248, 0.28);
  }
  .ctrl-btn.active {
    color: #7DD3FC;
    border-color: rgba(56, 189, 248, 0.65);
    background: rgba(14, 116, 144, 0.26);
  }

  #hud-search-wrap {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    width: 268px;
  }
  #hud-search {
    width: 100%;
    background: transparent;
    border: none;
    outline: none;
    color: #F8FAFC;
    font-size: 12.5px;
    user-select: text;
  }
  #hud-search::placeholder { color: #94A3B8; }
  #hud-search-clear {
    border: none;
    background: transparent;
    color: #94A3B8;
    cursor: pointer;
    font-size: 13px;
    display: none;
  }
  #hud-search-clear:hover { color: #FFFFFF; }

  #hud-top-right {
    position: absolute;
    top: 14px;
    right: 14px;
    z-index: 10;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 6px;
  }
  #stats-pill {
    font-size: 11px;
    color: #94A3B8;
    padding: 4px 10px;
    border-radius: 999px;
  }

  #legend-panel {
    position: absolute;
    bottom: 14px;
    left: 14px;
    z-index: 10;
    max-width: min(460px, calc(100% - 28px));
    max-height: 40%;
    overflow-y: auto;
    padding: 8px 10px;
    border-radius: 12px;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .cat-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 9px;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.2);
    background: rgba(15, 23, 42, 0.65);
    color: #CBD5E1;
    font-size: 11.5px;
    cursor: pointer;
    transition: all 0.16s ease;
  }
  .cat-pill:hover {
    border-color: rgba(255, 255, 255, 0.45);
    color: #FFFFFF;
  }
  .cat-pill.active {
    background: rgba(56, 189, 248, 0.2);
    border-color: #38BDF8;
    color: #FFFFFF;
  }
  .cat-pill.dimmed {
    opacity: 0.42;
  }
  .cat-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }

  #detail-card {
    position: absolute;
    top: 88px;
    right: 14px;
    z-index: 12;
    width: 300px;
    max-width: calc(100% - 28px);
    max-height: calc(100% - 140px);
    overflow-y: auto;
    border-radius: 14px;
    padding: 14px;
    display: none;
    user-select: text;
  }
  #detail-card.visible { display: block; }
  .detail-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
    margin-bottom: 8px;
  }
  #detail-title {
    font-size: 15px;
    font-weight: 700;
    color: #F8FAFC;
    line-height: 1.3;
  }
  #detail-close {
    border: none;
    background: rgba(148, 163, 184, 0.15);
    color: #CBD5E1;
    width: 24px;
    height: 24px;
    border-radius: 50%;
    cursor: pointer;
    flex-shrink: 0;
    font-size: 12px;
  }
  #detail-close:hover { background: rgba(248, 113, 113, 0.25); color: #FFFFFF; }
  #detail-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-bottom: 10px;
  }
  .tag-chip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #BAE6FD;
  }
  .score-chip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(251, 191, 36, 0.16);
    border: 1px solid rgba(251, 191, 36, 0.45);
    color: #FDE68A;
  }
  #detail-desc {
    font-size: 12.5px;
    line-height: 1.5;
    color: #CBD5E1;
    margin-bottom: 12px;
  }
  #detail-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 11px;
    border-radius: 8px;
    background: rgba(56, 189, 248, 0.18);
    border: 1px solid rgba(56, 189, 248, 0.45);
    color: #7DD3FC;
    text-decoration: none;
    font-size: 12px;
    font-weight: 600;
    margin-bottom: 12px;
  }
  #detail-link:hover { background: rgba(56, 189, 248, 0.3); color: #FFFFFF; }
  .neighbors-title {
    font-size: 11.5px;
    font-weight: 700;
    color: #94A3B8;
    margin-bottom: 6px;
    padding-top: 8px;
    border-top: 1px solid rgba(148, 163, 184, 0.16);
  }
  #detail-neighbors {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .neighbor-btn {
    width: 100%;
    text-align: left;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 6px 9px;
    border-radius: 8px;
    border: 1px solid rgba(148, 163, 184, 0.16);
    background: rgba(15, 23, 42, 0.55);
    color: #E2E8F0;
    font-size: 12px;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .neighbor-btn:hover {
    border-color: rgba(56, 189, 248, 0.55);
    background: rgba(30, 41, 59, 0.85);
  }
  .neighbor-sim {
    font-size: 11px;
    color: #7DD3FC;
    font-variant-numeric: tabular-nums;
  }

  #hint-bar {
    position: absolute;
    bottom: 14px;
    right: 14px;
    z-index: 8;
    font-size: 11px;
    color: rgba(148, 163, 184, 0.85);
    padding: 5px 10px;
    border-radius: 999px;
    pointer-events: none;
  }
  #webgl-fallback {
    position: absolute;
    inset: 0;
    display: none;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 24px;
    color: #CBD5E1;
    z-index: 20;
  }
  #webgl-fallback.visible { display: flex; }
  @media (max-width: 760px) {
    #hint-bar { display: none; }
    #hud-search-wrap { width: 200px; }
    .mode-btn, .ctrl-btn { padding: 4px 9px; font-size: 11px; }
    #hud-top-right { top: 86px; }
    #detail-card { top: 142px; max-height: calc(100% - 192px); }
    #legend-panel { max-height: 104px; }
  }
</style>
</head>
<body>
<div id="galaxy-root">
  <canvas id="galaxy-canvas"></canvas>
  <div id="labels-layer"></div>

  <div id="hud-top-left">
    <div class="pill-row">
      <button class="mode-btn active" data-mode="constellation" type="button">🌌 Takımyıldız</button>
      <button class="mode-btn" data-mode="vectors" type="button">🧭 Yön Vektörleri</button>
      <button class="mode-btn" data-mode="hybrid" type="button">✨ Karma</button>
    </div>
    <div id="hud-search-wrap" class="hud-glass">
      <input id="hud-search" type="text" placeholder="🔍 Yıldız ara ve uç..." />
      <button id="hud-search-clear" type="button" title="Temizle">✕</button>
    </div>
  </div>

  <div id="hud-top-right">
    <div class="pill-row">
      <button id="btn-rotate" class="ctrl-btn active" type="button">⏯ Döndür</button>
      <button id="btn-labels" class="ctrl-btn active" type="button">🏷️ Etiketler</button>
      <button id="btn-reset" class="ctrl-btn" type="button">⌖ Sıfırla</button>
    </div>
    <div id="stats-pill" class="hud-glass"></div>
  </div>

  <div id="legend-panel" class="hud-glass"></div>

  <div id="detail-card" class="hud-glass">
    <div class="detail-head">
      <div id="detail-title"></div>
      <button id="detail-close" type="button" title="Kapat">✕</button>
    </div>
    <div id="detail-meta"></div>
    <div id="detail-desc"></div>
    <a id="detail-link" href="#" target="_blank" rel="noopener noreferrer">🔗 Siteye Git</a>
    <div class="neighbors-title">🧭 En Yakın Semantik Komşular</div>
    <div id="detail-neighbors"></div>
  </div>

  <div id="hint-bar" class="hud-glass">Sürükle: Döndür · Tekerlek: Yakınlaş · Tıkla: Uç ve İncele · Çift Tık: Sıfırla</div>

  <div id="webgl-fallback">
    <div>
      <h3>WebGL desteklenmiyor</h3>
      <p>Tarayıcınızda 3B galaksi görünümü için donanım hızlandırma veya WebGL etkin olmalıdır.</p>
    </div>
  </div>
</div>

<script>__THREE_JS__</script>
<script>
(function () {
  const PAYLOAD = __PAYLOAD_JSON__;
  const nodes = PAYLOAD.nodes || [];
  const edges = PAYLOAD.edges || [];
  const categories = PAYLOAD.categories || [];
  const queryBeacon = PAYLOAD.query_beacon || null;

  const root = document.getElementById("galaxy-root");
  const canvas = document.getElementById("galaxy-canvas");
  const labelsLayer = document.getElementById("labels-layer");
  const legendPanel = document.getElementById("legend-panel");
  const statsPill = document.getElementById("stats-pill");
  const searchInput = document.getElementById("hud-search");
  const searchClear = document.getElementById("hud-search-clear");
  const detailCard = document.getElementById("detail-card");
  const detailTitle = document.getElementById("detail-title");
  const detailMeta = document.getElementById("detail-meta");
  const detailDesc = document.getElementById("detail-desc");
  const detailLink = document.getElementById("detail-link");
  const detailNeighbors = document.getElementById("detail-neighbors");

  statsPill.textContent = nodes.length + " yıldız · " + edges.length + " bağ";

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas: canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
  } catch (e) {
    document.getElementById("webgl-fallback").classList.add("visible");
    return;
  }
  if (!renderer.getContext()) {
    document.getElementById("webgl-fallback").classList.add("visible");
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x050812, 0.0075);

  const camera = new THREE.PerspectiveCamera(48, 16 / 9, 0.1, 220);

  // Kalabalık galakside yıldızlar küçülür; dikey ekranda (telefon) kamera geriden başlar ki kenarlar kesilmesin
  const crowdScale = nodes.length < __CROWDED_FROM__ ? 1.0 : Math.max(0.3, Math.pow(__CROWDED_FROM__ / nodes.length, 0.42));
  const startAspect = (root.clientWidth || 16) / (root.clientHeight || 9);
  const homeRadius = nodes.length >= __CROWDED_FROM__ && startAspect < 0.8 ? 40.0 : 28.0;

  // --- Durum değişkenleri ---
  let currentMode = "constellation";
  let autoRotate = true;
  let showLabels = true;
  let selectedId = null;
  let hoveredId = null;
  let activeCategory = null;
  let localQuery = "";
  let isPageHidden = false;

  // Küresel kamera kontrol durumu
  const camState = {
    theta: 0.72,
    phi: 1.18,
    radius: homeRadius,
    target: new THREE.Vector3(0, 0, 0),
    desiredTheta: 0.72,
    desiredPhi: 1.18,
    desiredRadius: homeRadius,
    desiredTarget: new THREE.Vector3(0, 0, 0),
  };

  function applyCamera() {
    camState.theta += (camState.desiredTheta - camState.theta) * 0.085;
    camState.phi += (camState.desiredPhi - camState.phi) * 0.085;
    camState.radius += (camState.desiredRadius - camState.radius) * 0.085;
    camState.target.lerp(camState.desiredTarget, 0.085);

    const sinPhi = Math.sin(camState.phi);
    camera.position.set(
      camState.target.x + camState.radius * sinPhi * Math.cos(camState.theta),
      camState.target.y + camState.radius * Math.cos(camState.phi),
      camState.target.z + camState.radius * sinPhi * Math.sin(camState.theta)
    );
    camera.lookAt(camState.target);
  }

  function resetCamera() {
    camState.desiredTarget.set(0, 0, 0);
    camState.desiredRadius = homeRadius;
    camState.desiredPhi = 1.18;
  }

  function flyToPoint(vec3, distance) {
    camState.desiredTarget.copy(vec3);
    camState.desiredRadius = distance || 11.5;
    autoRotate = false;
    updateRotateBtn();
  }

  function updateSize() {
    const w = root.clientWidth;
    const h = root.clientHeight;
    if (w > 0 && h > 0) {
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
      renderer.setSize(w, h, false);
    }
  }
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(updateSize).observe(root);
  }
  window.addEventListener("resize", updateSize);
  updateSize();

  document.addEventListener("visibilitychange", function () {
    isPageHidden = document.hidden;
  });

  // --- 1. Arka Plan Yıldız Tozu (450 parıldayan yıldız, tek draw-call) ---
  let bgStarShaderMat = null;
  (function buildStarfield() {
    const count = 450;
    const pos = new Float32Array(count * 3);
    const col = new Float32Array(count * 3);
    const sizes = new Float32Array(count);
    const phases = new Float32Array(count);
    let seed = 1337;
    function rand() {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    for (let i = 0; i < count; i++) {
      const r = 24 + rand() * 44;
      const th = rand() * Math.PI * 2;
      const ph = Math.acos(2 * rand() - 1);
      pos[i * 3] = r * Math.sin(ph) * Math.cos(th);
      pos[i * 3 + 1] = r * Math.cos(ph);
      pos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
      const tint = 0.65 + rand() * 0.35;
      col[i * 3] = tint * 0.84;
      col[i * 3 + 1] = tint * 0.92;
      col[i * 3 + 2] = tint;
      sizes[i] = 3.0 + Math.pow(rand(), 1.8) * 5.8;
      phases[i] = rand() * Math.PI * 2.0;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("aBgColor", new THREE.BufferAttribute(col, 3));
    geo.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
    geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
    bgStarShaderMat = new THREE.ShaderMaterial({
      uniforms: {
        uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 1.75) },
        uTime: { value: 0.0 },
      },
      vertexShader: [
        "attribute vec3 aBgColor;",
        "attribute float aSize;",
        "attribute float aPhase;",
        "uniform float uPixelRatio;",
        "uniform float uTime;",
        "varying vec3 vColor;",
        "varying float vTwinkle;",
        "varying float vSpark;",
        "void main() {",
        "  vColor = aBgColor;",
        "  vTwinkle = 0.52 + 0.48 * sin(uTime * 1.45 + aPhase);",
        "  vSpark = step(6.3, aSize);",
        "  vec4 mvPos = modelViewMatrix * vec4(position, 1.0);",
        "  float dist = max(12.0, -mvPos.z);",
        "  gl_PointSize = clamp(aSize * uPixelRatio * (34.0 / dist), 2.5, 18.0);",
        "  gl_Position = projectionMatrix * mvPos;",
        "}",
      ].join("\n"),
      fragmentShader: [
        "varying vec3 vColor;",
        "varying float vTwinkle;",
        "varying float vSpark;",
        "void main() {",
        "  vec2 p = (gl_PointCoord - vec2(0.5)) * 2.0;",
        "  float d = length(p);",
        "  if (d > 1.0) discard;",
        "  float dotCore = exp(-d * d * 10.0);",
        "  float miniCross = (exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 2.5) + exp(-abs(p.x) * 14.0) * exp(-abs(p.y) * 2.5)) * 0.45 * vSpark;",
        "  float alpha = clamp((dotCore + miniCross) * (0.28 + 0.45 * vTwinkle), 0.0, 0.85);",
        "  gl_FragColor = vec4(vColor, alpha);",
        "}",
      ].join("\n"),
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    scene.add(new THREE.Points(geo, bgStarShaderMat));
  })();

  // --- 2. Yıldız Düğümleri (Tek ShaderMaterial Points — ✦ Işınlı Gerçek Yıldızlar) ---
  const nCount = nodes.length;
  const nodePositions = new Float32Array(Math.max(1, nCount) * 3);
  const nodeColors = new Float32Array(Math.max(1, nCount) * 3);
  const nodeSizes = new Float32Array(Math.max(1, nCount));
  const nodeOpacities = new Float32Array(Math.max(1, nCount));
  const nodeHighlights = new Float32Array(Math.max(1, nCount));
  const nodeVec3 = [];

  for (let i = 0; i < nCount; i++) {
    const n = nodes[i];
    const p = n.pos || [0, 0, 0];
    nodePositions[i * 3] = p[0];
    nodePositions[i * 3 + 1] = p[1];
    nodePositions[i * 3 + 2] = p[2];
    nodeVec3.push(new THREE.Vector3(p[0], p[1], p[2]));

    const c = new THREE.Color(n.color || "#38BDF8");
    nodeColors[i * 3] = c.r;
    nodeColors[i * 3 + 1] = c.g;
    nodeColors[i * 3 + 2] = c.b;
    nodeSizes[i] = 34.0;
    nodeOpacities[i] = 1.0;
    nodeHighlights[i] = 0.0;
  }

  const starsGeo = new THREE.BufferGeometry();
  starsGeo.setAttribute("position", new THREE.BufferAttribute(nodePositions, 3));
  starsGeo.setAttribute("aColor", new THREE.BufferAttribute(nodeColors, 3));
  starsGeo.setAttribute("aSize", new THREE.BufferAttribute(nodeSizes, 1));
  starsGeo.setAttribute("aOpacity", new THREE.BufferAttribute(nodeOpacities, 1));
  starsGeo.setAttribute("aHighlight", new THREE.BufferAttribute(nodeHighlights, 1));

  const starShaderMat = new THREE.ShaderMaterial({
    uniforms: {
      uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 1.75) },
      uTime: { value: 0.0 },
      uCrowdScale: { value: crowdScale },
    },
    vertexShader: [
      "attribute vec3 aColor;",
      "attribute float aSize;",
      "attribute float aOpacity;",
      "attribute float aHighlight;",
      "uniform float uPixelRatio;",
      "uniform float uTime;",
      "uniform float uCrowdScale;",
      "varying vec3 vColor;",
      "varying float vOpacity;",
      "varying float vHighlight;",
      "varying float vTwinkle;",
      "void main() {",
      "  vColor = aColor;",
      "  vOpacity = aOpacity;",
      "  vHighlight = aHighlight;",
      "  vTwinkle = 0.88 + 0.12 * sin(uTime * 2.1 + position.x * 1.7 + position.y * 2.3);",
      "  vec4 mvPos = modelViewMatrix * vec4(position, 1.0);",
      "  float pulse = 1.0 + 0.09 * aHighlight * sin(uTime * 3.2 + position.x);",
      "  float dist = max(6.0, -mvPos.z);",
      "  gl_PointSize = clamp((aSize * pulse * uPixelRatio) * (32.0 / dist), 24.0, 140.0);",
      "  gl_PointSize *= mix(uCrowdScale, 1.0, aHighlight);",
      "  gl_Position = projectionMatrix * mvPos;",
      "}",
    ].join("\n"),
    fragmentShader: [
      "varying vec3 vColor;",
      "varying float vOpacity;",
      "varying float vHighlight;",
      "varying float vTwinkle;",
      "void main() {",
      "  vec2 p = (gl_PointCoord - vec2(0.5)) * 2.0;",
      "  float ax = abs(p.x);",
      "  float ay = abs(p.y);",
      "  float d = length(p);",
      "  float edgeMask = smoothstep(1.0, 0.72, max(ax, ay));",
      "  float core = exp(-d * d * 24.0);",
      "  float halo = exp(-d * 3.8) * 0.40;",
      "  float spikeH = exp(-ay * 17.5) * exp(-ax * 2.0);",
      "  float spikeV = exp(-ax * 17.5) * exp(-ay * 2.0);",
      "  float spikesMain = (spikeH + spikeV) * 1.05;",
      "  vec2 rot = vec2(p.x + p.y, p.x - p.y) * 0.70710678;",
      "  float diag1 = exp(-abs(rot.y) * 24.0) * exp(-abs(rot.x) * 4.0);",
      "  float diag2 = exp(-abs(rot.x) * 24.0) * exp(-abs(rot.y) * 4.0);",
      "  float spikesDiag = (diag1 + diag2) * (0.38 + 0.38 * vHighlight);",
      "  float starShape = core + halo + (spikesMain + spikesDiag) * edgeMask;",
      "  float ring = smoothstep(0.60, 0.53, d) * smoothstep(0.45, 0.51, d) * 0.40 * vHighlight;",
      "  float whiteMix = clamp(core * 0.95 + spikesMain * 0.62 * exp(-d * 2.2), 0.0, 1.0);",
      "  vec3 col = mix(vColor, vec3(1.0), whiteMix) + vColor * ring;",
      "  float alpha = clamp((starShape + ring) * vOpacity * vTwinkle, 0.0, 1.0);",
      "  if (alpha < 0.005) discard;",
      "  gl_FragColor = vec4(col, alpha);",
      "}",
    ].join("\n"),
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  if (nCount > 0) {
    scene.add(new THREE.Points(starsGeo, starShaderMat));
  }

  // --- 3. Takımyıldız Kenarları Grubu ---
  const constellationGroup = new THREE.Group();
  scene.add(constellationGroup);
  let constellationMat = null;

  if (edges.length > 0) {
    const ePos = new Float32Array(edges.length * 6);
    const eCol = new Float32Array(edges.length * 6);
    for (let i = 0; i < edges.length; i++) {
      const e = edges[i];
      const a = nodeVec3[e.source];
      const b = nodeVec3[e.target];
      const cA = new THREE.Color(nodes[e.source].color || "#38BDF8");
      const cB = new THREE.Color(nodes[e.target].color || "#38BDF8");
      ePos[i * 6] = a.x; ePos[i * 6 + 1] = a.y; ePos[i * 6 + 2] = a.z;
      ePos[i * 6 + 3] = b.x; ePos[i * 6 + 4] = b.y; ePos[i * 6 + 5] = b.z;
      const boost = 0.55 + 0.45 * Math.max(0, e.sim || 0.3);
      eCol[i * 6] = cA.r * boost; eCol[i * 6 + 1] = cA.g * boost; eCol[i * 6 + 2] = cA.b * boost;
      eCol[i * 6 + 3] = cB.r * boost; eCol[i * 6 + 4] = cB.g * boost; eCol[i * 6 + 5] = cB.b * boost;
    }
    const eGeo = new THREE.BufferGeometry();
    eGeo.setAttribute("position", new THREE.BufferAttribute(ePos, 3));
    eGeo.setAttribute("color", new THREE.BufferAttribute(eCol, 3));
    constellationMat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.34,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    constellationGroup.add(new THREE.LineSegments(eGeo, constellationMat));
  }

  // Seçili/hover komşu vurgu çizgileri
  const neighborHighlightGeo = new THREE.BufferGeometry();
  const neighborHighlightMat = new THREE.LineBasicMaterial({
    color: 0x7dd3fc,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const neighborHighlightLines = new THREE.LineSegments(neighborHighlightGeo, neighborHighlightMat);
  neighborHighlightLines.visible = false;
  scene.add(neighborHighlightLines);

  function refreshNeighborHighlight() {
    const focusId = selectedId !== null ? selectedId : hoveredId;
    if (focusId === null || !nodes[focusId]) {
      neighborHighlightLines.visible = false;
      return;
    }
    const nbs = nodes[focusId].neighbors || [];
    if (!nbs.length) {
      neighborHighlightLines.visible = false;
      return;
    }
    const pts = [];
    const src = nodeVec3[focusId];
    for (let i = 0; i < nbs.length; i++) {
      const tgt = nodeVec3[nbs[i].id];
      if (tgt) {
        pts.push(src.x, src.y, src.z, tgt.x, tgt.y, tgt.z);
      }
    }
    neighborHighlightGeo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    neighborHighlightGeo.computeBoundingSphere();
    neighborHighlightLines.visible = pts.length > 0;
  }

  // --- 4. Yön Vektörleri Grubu (Merkez Çekirdek + Referans Küresi + Işınlar + Instanced Oklar) ---
  const vectorsGroup = new THREE.Group();
  vectorsGroup.visible = false;
  scene.add(vectorsGroup);

  let vectorLinesMat = null;
  let vectorConesMat = null;

  (function buildVectorsGroup() {
    // Merkez çekirdeği
    const originGeo = new THREE.SphereGeometry(0.32, 16, 16);
    const originMat = new THREE.MeshBasicMaterial({ color: 0xe0f2fe });
    vectorsGroup.add(new THREE.Mesh(originGeo, originMat));

    // Merkez halo noktası
    const haloGeo = new THREE.BufferGeometry();
    haloGeo.setAttribute("position", new THREE.Float32BufferAttribute([0, 0, 0], 3));
    haloGeo.setAttribute("aColor", new THREE.Float32BufferAttribute([0.55, 0.85, 1.0], 3));
    haloGeo.setAttribute("aSize", new THREE.Float32BufferAttribute([40.0], 1));
    haloGeo.setAttribute("aOpacity", new THREE.Float32BufferAttribute([0.92], 1));
    haloGeo.setAttribute("aHighlight", new THREE.Float32BufferAttribute([1.0], 1));
    vectorsGroup.add(new THREE.Points(haloGeo, starShaderMat));

    // Referans küresi (tel kafes)
    const sphereGeo = new THREE.IcosahedronGeometry(14.5, 2);
    const sphereMat = new THREE.MeshBasicMaterial({
      color: 0x60a5fa,
      wireframe: true,
      transparent: true,
      opacity: 0.045,
      depthWrite: false,
    });
    vectorsGroup.add(new THREE.Mesh(sphereGeo, sphereMat));

    // Soluk X, Y, Z eksenleri
    const axisPos = new Float32Array([
      -15.5, 0, 0, 15.5, 0, 0,
      0, -15.5, 0, 0, 15.5, 0,
      0, 0, -15.5, 0, 0, 15.5,
    ]);
    const axisGeo = new THREE.BufferGeometry();
    axisGeo.setAttribute("position", new THREE.BufferAttribute(axisPos, 3));
    const axisMat = new THREE.LineBasicMaterial({
      color: 0x64748b,
      transparent: true,
      opacity: 0.16,
      depthWrite: false,
    });
    vectorsGroup.add(new THREE.LineSegments(axisGeo, axisMat));

    if (nCount === 0) return;

    // Merkez -> düğüm renk gradyanlı yön ışınları
    const vPos = new Float32Array(nCount * 6);
    const vCol = new Float32Array(nCount * 6);
    const up = new THREE.Vector3(0, 1, 0);
    const coneGeo = new THREE.ConeGeometry(0.16, 0.54, 8);
    vectorConesMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.86,
    });
    const cones = new THREE.InstancedMesh(coneGeo, vectorConesMat, nCount);
    const dummy = new THREE.Object3D();

    for (let i = 0; i < nCount; i++) {
      const target = nodeVec3[i];
      const len = target.length();
      const col = new THREE.Color(nodes[i].color || "#38BDF8");

      const tip = len > 0.45 ? target.clone().multiplyScalar((len - 0.32) / len) : target.clone();
      vPos[i * 6] = 0; vPos[i * 6 + 1] = 0; vPos[i * 6 + 2] = 0;
      vPos[i * 6 + 3] = tip.x; vPos[i * 6 + 4] = tip.y; vPos[i * 6 + 5] = tip.z;

      vCol[i * 6] = 0.08; vCol[i * 6 + 1] = 0.12; vCol[i * 6 + 2] = 0.22;
      vCol[i * 6 + 3] = col.r; vCol[i * 6 + 4] = col.g; vCol[i * 6 + 5] = col.b;

      if (len > 0.6) {
        const dir = target.clone().normalize();
        const conePos = dir.clone().multiplyScalar(Math.max(0.4, len - 0.58));
        dummy.position.copy(conePos);
        dummy.quaternion.setFromUnitVectors(up, dir);
        dummy.scale.set(1, 1, 1);
      } else {
        dummy.position.set(0, 0, 0);
        dummy.scale.set(0, 0, 0);
      }
      dummy.updateMatrix();
      cones.setMatrixAt(i, dummy.matrix);
      cones.setColorAt(i, col);
    }

    cones.instanceMatrix.needsUpdate = true;
    if (cones.instanceColor) cones.instanceColor.needsUpdate = true;
    vectorsGroup.add(cones);

    const vGeo = new THREE.BufferGeometry();
    vGeo.setAttribute("position", new THREE.BufferAttribute(vPos, 3));
    vGeo.setAttribute("color", new THREE.BufferAttribute(vCol, 3));
    vectorLinesMat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    vectorsGroup.add(new THREE.LineSegments(vGeo, vectorLinesMat));
  })();

  // --- 5. Sorgu Yıldızı (query_beacon) ---
  let beaconVec3 = null;
  let beaconLabelEl = null;
  if (queryBeacon && queryBeacon.pos) {
    beaconVec3 = new THREE.Vector3(queryBeacon.pos[0], queryBeacon.pos[1], queryBeacon.pos[2]);

    const bGeo = new THREE.BufferGeometry();
    bGeo.setAttribute("position", new THREE.Float32BufferAttribute(queryBeacon.pos, 3));
    bGeo.setAttribute("aColor", new THREE.Float32BufferAttribute([1.0, 0.78, 0.22], 3));
    bGeo.setAttribute("aSize", new THREE.Float32BufferAttribute([42.0], 1));
    bGeo.setAttribute("aOpacity", new THREE.Float32BufferAttribute([1.0], 1));
    bGeo.setAttribute("aHighlight", new THREE.Float32BufferAttribute([1.0], 1));
    scene.add(new THREE.Points(bGeo, starShaderMat));

    const tIndices = queryBeacon.targets || [];
    if (tIndices.length > 0) {
      const bPts = [];
      for (let i = 0; i < tIndices.length; i++) {
        const tgt = nodeVec3[tIndices[i]];
        if (tgt) {
          bPts.push(beaconVec3.x, beaconVec3.y, beaconVec3.z, tgt.x, tgt.y, tgt.z);
        }
      }
      if (bPts.length > 0) {
        const lGeo = new THREE.BufferGeometry();
        lGeo.setAttribute("position", new THREE.Float32BufferAttribute(bPts, 3));
        const lMat = new THREE.LineBasicMaterial({
          color: 0xfbbf24,
          transparent: true,
          opacity: 0.85,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        scene.add(new THREE.LineSegments(lGeo, lMat));
      }
    }

    beaconLabelEl = document.createElement("div");
    beaconLabelEl.className = "star-label beacon";
    beaconLabelEl.textContent = "🔎 " + queryBeacon.text;
    labelsLayer.appendChild(beaconLabelEl);
  }

  // --- 6. Etiket DOM Havuzu ---
  const labelEls = [];
  for (let i = 0; i < nCount; i++) {
    const el = document.createElement("div");
    el.className = "star-label";
    el.textContent = nodes[i].title;
    el.addEventListener("pointerdown", function (ev) { ev.stopPropagation(); });
    el.addEventListener("click", function (ev) {
      ev.stopPropagation();
      selectNode(i, true);
    });
    labelsLayer.appendChild(el);
    labelEls.push(el);
  }

  // --- 7. Kategori Lejandı ---
  const catButtons = {};
  categories.forEach(function (cat) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "cat-pill";
    const dot = document.createElement("span");
    dot.className = "cat-dot";
    dot.style.background = cat.color;
    const text = document.createElement("span");
    text.textContent = cat.name + " (" + cat.count + ")";
    btn.appendChild(dot);
    btn.appendChild(text);
    btn.addEventListener("click", function () {
      activeCategory = activeCategory === cat.name ? null : cat.name;
      updateLegendUI();
      refreshNodeAttributes();
    });
    legendPanel.appendChild(btn);
    catButtons[cat.name] = btn;
  });

  function updateLegendUI() {
    Object.keys(catButtons).forEach(function (name) {
      const btn = catButtons[name];
      btn.classList.toggle("active", activeCategory === name);
      btn.classList.toggle("dimmed", activeCategory !== null && activeCategory !== name);
    });
  }

  // --- 8. Yıldız Görünüm Güncelleme ---
  function nodeMatchesLocalSearch(node) {
    if (!localQuery) return true;
    const hay = (node.title + " " + node.desc + " " + (node.tags || []).join(" ")).toLowerCase();
    return hay.indexOf(localQuery) !== -1;
  }

  function refreshNodeAttributes() {
    const sizeAttr = starsGeo.getAttribute("aSize");
    const opAttr = starsGeo.getAttribute("aOpacity");
    const hiAttr = starsGeo.getAttribute("aHighlight");
    const beaconTargets = queryBeacon && queryBeacon.targets ? queryBeacon.targets : [];

    for (let i = 0; i < nCount; i++) {
      const n = nodes[i];
      const isSelected = selectedId === i;
      const isHovered = hoveredId === i;
      const isBeaconTop = beaconTargets.indexOf(i) !== -1;
      const matchCat = activeCategory === null || n.primary_tag === activeCategory;
      const matchLocal = nodeMatchesLocalSearch(n);

      let size = 34.0;
      let op = 0.94;
      let hi = 0.0;

      if (n.score !== null && n.score !== undefined) {
        size = 26.0 + 24.0 * n.score;
        op = 0.25 + 0.75 * Math.min(1.0, n.score * 1.35);
      }
      if (isBeaconTop) {
        size = Math.max(size, 42.0);
        op = 1.0;
        hi = 0.8;
      }
      if (!matchCat || !matchLocal) {
        op *= 0.14;
        size *= 0.78;
      } else if (activeCategory !== null || localQuery) {
        size *= 1.18;
        op = 1.0;
        hi = Math.max(hi, 0.45);
      }
      if (isSelected || isHovered) {
        size = Math.max(size, 46.0);
        op = 1.0;
        hi = 1.0;
      }

      nodeSizes[i] = size;
      nodeOpacities[i] = op;
      nodeHighlights[i] = hi;
    }
    if (sizeAttr) sizeAttr.needsUpdate = true;
    if (opAttr) opAttr.needsUpdate = true;
    if (hiAttr) hiAttr.needsUpdate = true;
    refreshNeighborHighlight();
  }

  // --- 9. Detay Kartı ---
  function openDetailCard(id) {
    if (id === null || !nodes[id]) {
      detailCard.classList.remove("visible");
      return;
    }
    const n = nodes[id];
    detailTitle.textContent = n.title;
    detailDesc.textContent = n.desc || "Açıklama bulunmuyor.";

    while (detailMeta.firstChild) detailMeta.removeChild(detailMeta.firstChild);
    (n.tags || []).forEach(function (tag) {
      const chip = document.createElement("span");
      chip.className = "tag-chip";
      chip.textContent = "#" + tag;
      detailMeta.appendChild(chip);
    });
    if (n.score !== null && n.score !== undefined) {
      const sc = document.createElement("span");
      sc.className = "score-chip";
      sc.textContent = "Skor: " + n.score.toFixed(2);
      detailMeta.appendChild(sc);
    }

    if (n.url) {
      detailLink.href = n.url;
      detailLink.style.display = "inline-flex";
    } else {
      detailLink.removeAttribute("href");
      detailLink.style.display = "none";
    }

    while (detailNeighbors.firstChild) detailNeighbors.removeChild(detailNeighbors.firstChild);
    const nbs = n.neighbors || [];
    if (!nbs.length) {
      const emptyNote = document.createElement("div");
      emptyNote.style.fontSize = "12px";
      emptyNote.style.color = "#94A3B8";
      emptyNote.textContent = "Komşu verisi yok.";
      detailNeighbors.appendChild(emptyNote);
    } else {
      nbs.forEach(function (nb) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "neighbor-btn";
        const nameSpan = document.createElement("span");
        nameSpan.textContent = nb.title;
        const simSpan = document.createElement("span");
        simSpan.className = "neighbor-sim";
        simSpan.textContent = nb.sim.toFixed(2);
        btn.appendChild(nameSpan);
        btn.appendChild(simSpan);
        btn.addEventListener("click", function () {
          selectNode(nb.id, true);
        });
        detailNeighbors.appendChild(btn);
      });
    }
    detailCard.classList.add("visible");
  }

  function selectNode(id, shouldFly) {
    selectedId = id;
    refreshNodeAttributes();
    openDetailCard(id);
    if (shouldFly && id !== null && nodeVec3[id]) {
      flyToPoint(nodeVec3[id], 10.5);
    }
    notifyBridge(id);
  }

  // Mobil köprü (PLAN_MOBIL M4.4): Flutter WebView'ı GalaxyBridge kanalını ekler.
  // Tarayıcıda/Streamlit'te bu nesne yoktur, hiçbir şey yapılmaz.
  function notifyBridge(id) {
    const bridge = window.GalaxyBridge;
    if (!bridge || typeof bridge.postMessage !== "function") return;
    const node = id === null ? null : nodes[id];
    try {
      bridge.postMessage(JSON.stringify({ tip: "secim", id: node && node.rid ? node.rid : null }));
    } catch (e) { /* köprü hatası görselleştirmeyi durdurmasın */ }
  }

  document.getElementById("detail-close").addEventListener("click", function () {
    selectNode(null, false);
  });

  // --- 10. Mod Geçişleri & HUD Kontrolleri ---
  function setMode(mode) {
    currentMode = mode;
    document.querySelectorAll(".mode-btn").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-mode") === mode);
    });
    if (mode === "constellation") {
      constellationGroup.visible = true;
      vectorsGroup.visible = false;
      if (constellationMat) constellationMat.opacity = 0.34;
    } else if (mode === "vectors") {
      constellationGroup.visible = false;
      vectorsGroup.visible = true;
      if (vectorLinesMat) vectorLinesMat.opacity = 0.72;
      if (vectorConesMat) vectorConesMat.opacity = 0.88;
    } else {
      constellationGroup.visible = true;
      vectorsGroup.visible = true;
      if (constellationMat) constellationMat.opacity = 0.28;
      if (vectorLinesMat) vectorLinesMat.opacity = 0.42;
      if (vectorConesMat) vectorConesMat.opacity = 0.65;
    }
  }

  document.querySelectorAll(".mode-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      setMode(btn.getAttribute("data-mode"));
    });
  });

  const btnRotate = document.getElementById("btn-rotate");
  const btnLabels = document.getElementById("btn-labels");
  const btnReset = document.getElementById("btn-reset");

  function updateRotateBtn() {
    btnRotate.classList.toggle("active", autoRotate);
  }
  btnRotate.addEventListener("click", function () {
    autoRotate = !autoRotate;
    updateRotateBtn();
  });
  btnLabels.addEventListener("click", function () {
    showLabels = !showLabels;
    btnLabels.classList.toggle("active", showLabels);
    labelsLayer.style.display = showLabels ? "block" : "none";
  });
  btnReset.addEventListener("click", function () {
    activeCategory = null;
    updateLegendUI();
    selectNode(null, false);
    resetCamera();
    refreshNodeAttributes();
  });

  searchInput.addEventListener("input", function () {
    localQuery = searchInput.value.trim().toLowerCase();
    searchClear.style.display = localQuery ? "inline" : "none";
    refreshNodeAttributes();
  });
  searchInput.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && localQuery) {
      for (let i = 0; i < nCount; i++) {
        if (nodeMatchesLocalSearch(nodes[i])) {
          selectNode(i, true);
          break;
        }
      }
    }
  });
  searchClear.addEventListener("click", function () {
    searchInput.value = "";
    localQuery = "";
    searchClear.style.display = "none";
    refreshNodeAttributes();
  });

  // --- 11. Fare & Ekran-Uzayı En Yakın Yıldız Seçimi ---
  let isDragging = false;
  let pointerDown = { x: 0, y: 0 };
  let prevPointer = { x: 0, y: 0 };

  function pickNodeAt(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const w = rect.width;
    const h = rect.height;
    if (w <= 0 || h <= 0) return null;

    let bestId = null;
    let bestScore = Infinity;
    const proj = new THREE.Vector3();

    for (let i = 0; i < nCount; i++) {
      proj.copy(nodeVec3[i]).project(camera);
      if (proj.z < -1 || proj.z > 1) continue;
      const sx = (proj.x * 0.5 + 0.5) * w;
      const sy = (-proj.y * 0.5 + 0.5) * h;
      const dist2d = Math.hypot(sx - px, sy - py);
      if (dist2d <= 28.0) {
        const metric = dist2d + proj.z * 6.0;
        if (metric < bestScore) {
          bestScore = metric;
          bestId = i;
        }
      }
    }
    return bestId;
  }

  // Dokunmatik: iki parmakla yakınlaştırma (pinch). Aktif parmaklar izlenir.
  const activePointers = new Map();
  let pinchStartDist = 0;
  let pinchStartRadius = 0;

  function pinchDistance() {
    const pts = Array.from(activePointers.values());
    return Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
  }

  canvas.addEventListener("pointerdown", function (ev) {
    activePointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (activePointers.size === 2) {
      isDragging = false;
      canvas.classList.remove("dragging");
      pinchStartDist = pinchDistance();
      pinchStartRadius = camState.desiredRadius;
      autoRotate = false;
      updateRotateBtn();
      return;
    }
    if (activePointers.size > 2) return;
    isDragging = true;
    pointerDown = { x: ev.clientX, y: ev.clientY };
    prevPointer = { x: ev.clientX, y: ev.clientY };
    canvas.classList.add("dragging");
  });

  window.addEventListener("pointermove", function (ev) {
    if (activePointers.has(ev.pointerId)) {
      activePointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    }
    if (activePointers.size === 2 && pinchStartDist > 0) {
      const ratio = pinchStartDist / Math.max(1, pinchDistance());
      camState.desiredRadius = Math.max(4.5, Math.min(52.0, pinchStartRadius * ratio));
      return;
    }
    if (isDragging) {
      const dx = ev.clientX - prevPointer.x;
      const dy = ev.clientY - prevPointer.y;
      prevPointer = { x: ev.clientX, y: ev.clientY };
      camState.desiredTheta -= dx * 0.0065;
      camState.desiredPhi = Math.max(0.18, Math.min(Math.PI - 0.18, camState.desiredPhi - dy * 0.0065));
      if (Math.hypot(ev.clientX - pointerDown.x, ev.clientY - pointerDown.y) > 4) {
        autoRotate = false;
        updateRotateBtn();
      }
      return;
    }
    if (ev.target === canvas) {
      const hit = pickNodeAt(ev.clientX, ev.clientY);
      if (hit !== hoveredId) {
        hoveredId = hit;
        canvas.classList.toggle("hovering", hit !== null);
        refreshNodeAttributes();
      }
    }
  });

  function releasePointer(ev) {
    activePointers.delete(ev.pointerId);
    if (activePointers.size < 2) pinchStartDist = 0;
  }
  window.addEventListener("pointercancel", function (ev) {
    releasePointer(ev);
    isDragging = false;
    canvas.classList.remove("dragging");
  });

  window.addEventListener("pointerup", function (ev) {
    const wasPinch = activePointers.size >= 2;
    releasePointer(ev);
    if (wasPinch) return;
    if (!isDragging) return;
    isDragging = false;
    canvas.classList.remove("dragging");
    const moved = Math.hypot(ev.clientX - pointerDown.x, ev.clientY - pointerDown.y);
    if (moved < 5 && ev.target === canvas) {
      const hit = pickNodeAt(ev.clientX, ev.clientY);
      selectNode(hit, hit !== null);
    }
  });

  canvas.addEventListener("wheel", function (ev) {
    ev.preventDefault();
    camState.desiredRadius = Math.max(4.5, Math.min(52.0, camState.desiredRadius + ev.deltaY * 0.018));
  }, { passive: false });

  canvas.addEventListener("dblclick", function () {
    selectNode(null, false);
    resetCamera();
  });

  // --- 12. Çakışma Önlemeli Yüzen Etiketler ---
  function updateLabels() {
    if (!showLabels) return;
    const w = root.clientWidth;
    const h = root.clientHeight;
    if (w <= 0 || h <= 0) return;

    const proj = new THREE.Vector3();
    const candidates = [];
    const beaconTargets = queryBeacon && queryBeacon.targets ? queryBeacon.targets : [];

    for (let i = 0; i < nCount; i++) {
      proj.copy(nodeVec3[i]).project(camera);
      if (proj.z < -1 || proj.z > 1) {
        labelEls[i].style.transform = "translate3d(-9999px, -9999px, 0)";
        continue;
      }
      const sx = (proj.x * 0.5 + 0.5) * w;
      const sy = (-proj.y * 0.5 + 0.5) * h;
      if (sx < -60 || sx > w + 60 || sy < -30 || sy > h + 30) {
        labelEls[i].style.transform = "translate3d(-9999px, -9999px, 0)";
        continue;
      }

      const isFocus = i === selectedId || i === hoveredId;
      const isTop = beaconTargets.indexOf(i) !== -1;
      const matchCat = activeCategory === null || nodes[i].primary_tag === activeCategory;
      const matchLocal = nodeMatchesLocalSearch(nodes[i]);

      let priority = (1.0 - proj.z) * 10.0;
      if (matchCat && matchLocal) priority += 20;
      if (nodes[i].score) priority += nodes[i].score * 25;
      if (isTop) priority += 50;
      if (isFocus) priority += 200;

      candidates.push({
        id: i,
        sx: sx,
        sy: sy,
        priority: priority,
        isFocus: isFocus,
        dimmed: !matchCat || !matchLocal,
      });
    }

    candidates.sort(function (a, b) { return b.priority - a.priority; });
    const placedBoxes = [];

    if (beaconLabelEl && beaconVec3) {
      proj.copy(beaconVec3).project(camera);
      if (proj.z >= -1 && proj.z <= 1) {
        const bx = (proj.x * 0.5 + 0.5) * w;
        const by = (-proj.y * 0.5 + 0.5) * h - 18;
        beaconLabelEl.style.transform = "translate3d(" + Math.round(bx - 48) + "px, " + Math.round(by - 12) + "px, 0)";
        placedBoxes.push({ x1: bx - 55, y1: by - 16, x2: bx + 65, y2: by + 10 });
      } else {
        beaconLabelEl.style.transform = "translate3d(-9999px, -9999px, 0)";
      }
    }

    for (let k = 0; k < candidates.length; k++) {
      const c = candidates[k];
      const el = labelEls[c.id];
      const estW = Math.min(160, Math.max(54, nodes[c.id].title.length * 7.2 + 16));
      const estH = 22;
      const x1 = c.sx + 10;
      const y1 = c.sy - 11;
      const x2 = x1 + estW;
      const y2 = y1 + estH;

      let overlaps = false;
      if (!c.isFocus) {
        for (let b = 0; b < placedBoxes.length; b++) {
          const box = placedBoxes[b];
          if (x1 < box.x2 && x2 > box.x1 && y1 < box.y2 && y2 > box.y1) {
            overlaps = true;
            break;
          }
        }
      }

      if (overlaps || (c.dimmed && !c.isFocus)) {
        el.style.transform = "translate3d(-9999px, -9999px, 0)";
        el.classList.remove("active");
      } else {
        placedBoxes.push({ x1: x1 - 4, y1: y1 - 3, x2: x2 + 4, y2: y2 + 3 });
        el.classList.toggle("active", c.isFocus);
        el.style.opacity = c.dimmed ? "0.3" : "1";
        el.style.transform = "translate3d(" + Math.round(x1) + "px, " + Math.round(y1) + "px, 0)";
      }
    }
  }

  // --- 13. Başlangıç Odaklaması & Render Döngüsü ---
  refreshNodeAttributes();
  if (beaconVec3) {
    flyToPoint(beaconVec3, 18.0);
  }

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    if (isPageHidden || root.clientWidth === 0 || root.clientHeight === 0) return;

    const elapsed = clock.getElapsedTime();
    starShaderMat.uniforms.uTime.value = elapsed;
    if (bgStarShaderMat) bgStarShaderMat.uniforms.uTime.value = elapsed;

    if (autoRotate && !isDragging) {
      camState.desiredTheta += 0.0018;
    }
    applyCamera();
    renderer.render(scene, camera);
    updateLabels();
  }
  animate();
})();
</script>
</body>
</html>"""

    template = template.replace("__CROWDED_FROM__", str(CROWDED_FROM))
    return template.replace("__THREE_JS__", three_code).replace("__PAYLOAD_JSON__", payload_json)
