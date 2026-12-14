"""Streamlit'ten bağımsız artımlı embedding ve 3D UMAP/PCA koordinat deposu."""
from __future__ import annotations

import hashlib
from pathlib import Path

import joblib
import numpy as np
from sklearn.decomposition import PCA
from umap import UMAP


def make_text_key(model_name: str, text: str) -> str:
    """Model adı ve metnin SHA-256 özetinden benzersiz önbellek anahtarı üretir."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"{model_name}:{digest}"


def _save_umap_state(state_path: Path, umap_state: dict) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(umap_state, state_path)
    except OSError:
        pass


def compute_incremental_embeddings(
    texts: list[str],
    model_name: str,
    encode_fn,
    cache_dir: str | Path = ".cache",
    memory_cache: dict | None = None,
) -> tuple[np.ndarray, dict]:
    """Yalnızca önbellekte olmayan metinler için embedding hesaplar ve diske yazar.

    Yinelenen eksik metinler tek seferde `encode_fn` ile hesaplanır; döndürülen
    istatistiklerde `cached` önbellekten karşılanan giriş sayısını, `computed` ise
    yeni hesaplanan benzersiz metin sayısını gösterir.

    Aynı modelin artık kullanılmayan (silinmiş/düzenlenmiş kayıtlara ait) vektörleri
    önbellekten atılır; `pruned` atılan vektör sayısıdır. Diğer modellerin vektörlerine
    dokunulmaz.
    """
    if not texts:
        return np.empty((0, 0), dtype=np.float32), {"total": 0, "cached": 0, "computed": 0, "pruned": 0}

    if memory_cache is None:
        memory_cache = {}

    cache_path = Path(cache_dir) / "embeddings_cache.npz"
    if len(memory_cache) == 0 and cache_path.exists():
        try:
            with np.load(cache_path, allow_pickle=False) as data:
                for k in data.files:
                    memory_cache[k] = np.asarray(data[k], dtype=np.float32).reshape(-1)
        except Exception:
            pass

    keys = [make_text_key(model_name, t) for t in texts]
    missing_keys: list[str] = []
    missing_texts: list[str] = []
    seen_missing: set[str] = set()
    cached_count = 0

    for key, text in zip(keys, texts):
        if key in memory_cache:
            cached_count += 1
        elif key not in seen_missing:
            seen_missing.add(key)
            missing_keys.append(key)
            missing_texts.append(text)

    if missing_texts:
        new_vecs = np.asarray(encode_fn(missing_texts), dtype=np.float32)
        if new_vecs.ndim == 1:
            new_vecs = new_vecs.reshape(len(missing_texts), -1)
        for idx, key in enumerate(missing_keys):
            memory_cache[key] = np.asarray(new_vecs[idx], dtype=np.float32).reshape(-1)

    live_keys = set(keys)
    model_prefix = f"{model_name}:"
    stale_keys = [k for k in memory_cache if k.startswith(model_prefix) and k not in live_keys]
    for key in stale_keys:
        del memory_cache[key]

    if missing_texts or stale_keys:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(cache_path, **memory_cache)
        except OSError:
            pass

    matrix = np.vstack([memory_cache[k] for k in keys]).astype(np.float32)
    stats = {
        "total": len(texts),
        "cached": cached_count,
        "computed": len(missing_texts),
        "pruned": len(stale_keys),
    }
    return matrix, stats


def project_3d_coordinates(
    embeddings: np.ndarray,
    keys: list[str],
    cache_dir: str | Path = ".cache",
    umap_state: dict | None = None,
    force_refit: bool = False,
) -> tuple[np.ndarray, dict]:
    """Embedding vektörlerini artımlı UMAP (N>=5) veya PCA (2<=N<5) ile 3B'ye indirger."""
    n_items = len(keys)
    if umap_state is None:
        umap_state = {}

    state_path = Path(cache_dir) / "umap_state.joblib"
    if not umap_state and state_path.exists():
        try:
            loaded = joblib.load(state_path)
            if isinstance(loaded, dict):
                umap_state.update(loaded)
        except Exception:
            pass

    if n_items == 0:
        return np.empty((0, 3), dtype=np.float32), umap_state
    if n_items == 1:
        return np.zeros((1, 3), dtype=np.float32), umap_state

    emb = np.asarray(embeddings, dtype=np.float32)
    if emb.ndim == 1:
        emb = emb.reshape(n_items, -1)

    if n_items < 5:
        coords = np.zeros((n_items, 3), dtype=np.float32)
        n_components = min(3, n_items, emb.shape[1])
        if n_components > 0:
            proj = PCA(n_components=n_components, random_state=42).fit_transform(emb)
            coords[:, :n_components] = np.asarray(proj, dtype=np.float32)
        return coords, umap_state

    fitted_count = umap_state.get("fitted_count", 0)
    is_valid = (
        not force_refit
        and umap_state.get("model") is not None
        and fitted_count >= 5
        and umap_state.get("dim") == emb.shape[1]
        and abs(n_items - fitted_count) / fitted_count <= 0.20
    )

    if is_valid:
        coords_map = umap_state.setdefault("coords", {})
        live_keys = set(keys)
        stale_coord_keys = [k for k in coords_map if k not in live_keys]
        for key in stale_coord_keys:
            del coords_map[key]
        missing_indices: list[int] = []
        seen_missing: set[str] = set()
        for idx, key in enumerate(keys):
            if key not in coords_map and key not in seen_missing:
                seen_missing.add(key)
                missing_indices.append(idx)

        if missing_indices:
            new_proj = umap_state["model"].transform(emb[missing_indices])
            for pos, idx in enumerate(missing_indices):
                coords_map[keys[idx]] = np.asarray(new_proj[pos], dtype=np.float32).reshape(3)
        if missing_indices or stale_coord_keys:
            _save_umap_state(state_path, umap_state)

        coords = np.vstack([coords_map[k] for k in keys]).astype(np.float32)
        return coords, umap_state

    n_neighbors = min(15, max(2, n_items - 1))
    umap_model = UMAP(
        n_components=3,
        n_neighbors=n_neighbors,
        metric="cosine",
        init="random",
        random_state=42,
        # umap-learn 0.6: eski (0.5.x) yerleşim hattını koru; haritanın görünümü sürüm yükseltmesiyle değişmesin
        compatibility_layout=True,
    )
    projections = np.asarray(umap_model.fit_transform(emb), dtype=np.float32)
    coords_map = {key: projections[idx].astype(np.float32) for idx, key in enumerate(keys)}
    umap_state.clear()
    umap_state.update(
        {
            "model": umap_model,
            "fitted_count": n_items,
            "dim": emb.shape[1],
            "coords": coords_map,
        }
    )
    _save_umap_state(state_path, umap_state)
    return projections.astype(np.float32), umap_state
