import ast
import hashlib
from pathlib import Path

import numpy as np

from src.vector_store import (
    compute_incremental_embeddings,
    make_text_key,
    project_3d_coordinates,
)


def _deterministic_encode(dim: int = 8):
    calls: list[list[str]] = []

    def encode_fn(batch: list[str]) -> np.ndarray:
        calls.append(list(batch))
        vecs = []
        for text in batch:
            seed = int.from_bytes(
                hashlib.sha256(text.encode("utf-8")).digest()[:8], "little"
            )
            rng = np.random.default_rng(seed)
            v = rng.normal(size=dim).astype(np.float32)
            v /= np.linalg.norm(v) + 1e-12
            vecs.append(v)
        return np.vstack(vecs).astype(np.float32)

    return encode_fn, calls


def test_no_streamlit_import():
    source = Path("src/vector_store.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    assert "streamlit" not in imports


def test_make_text_key():
    k1 = make_text_key("model-a", "merhaba")
    k2 = make_text_key("model-b", "merhaba")
    k3 = make_text_key("model-a", "dünya")
    assert k1 == make_text_key("model-a", "merhaba")
    assert k1 != k2
    assert k1 != k3
    assert k1.startswith("model-a:")


def test_compute_incremental_embeddings_empty(tmp_path):
    encode_fn, calls = _deterministic_encode()
    mat, stats = compute_incremental_embeddings([], "m1", encode_fn, cache_dir=tmp_path)
    assert mat.shape == (0, 0)
    assert mat.dtype == np.float32
    assert stats == {"total": 0, "cached": 0, "computed": 0, "pruned": 0}
    assert calls == []


def test_compute_incremental_embeddings_caching_and_reload(tmp_path):
    encode_fn, calls = _deterministic_encode(dim=8)
    texts = ["ilk metin", "ikinci metin", "üçüncü metin"]
    mem_cache: dict = {}

    mat1, stats1 = compute_incremental_embeddings(
        texts, "model-tr", encode_fn, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert mat1.shape == (3, 8)
    assert mat1.dtype == np.float32
    assert stats1 == {"total": 3, "cached": 0, "computed": 3, "pruned": 0}
    assert len(calls) == 1 and calls[0] == texts
    assert (tmp_path / "embeddings_cache.npz").exists()

    # İkinci çağrı: 0 yeni hesaplama
    mat2, stats2 = compute_incremental_embeddings(
        texts, "model-tr", encode_fn, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert stats2 == {"total": 3, "cached": 3, "computed": 0, "pruned": 0}
    assert len(calls) == 1
    assert np.array_equal(mat1, mat2)

    # Boş memory_cache ile diskten yükleme + 1 yeni öğe ekleme: sadece 1 hesaplama
    fresh_mem: dict = {}
    texts_plus_one = texts + ["dördüncü metin"]
    mat3, stats3 = compute_incremental_embeddings(
        texts_plus_one, "model-tr", encode_fn, cache_dir=tmp_path, memory_cache=fresh_mem
    )
    assert mat3.shape == (4, 8)
    assert stats3 == {"total": 4, "cached": 3, "computed": 1, "pruned": 0}
    assert len(calls) == 2 and calls[1] == ["dördüncü metin"]
    assert np.allclose(mat3[:3], mat1)


def test_compute_incremental_embeddings_dedup_and_model_isolation(tmp_path):
    encode_a, calls_a = _deterministic_encode(dim=6)
    encode_b, calls_b = _deterministic_encode(dim=12)
    mem_cache: dict = {}

    dup_texts = ["aynı", "aynı", "farklı"]
    mat_a, stats_a = compute_incremental_embeddings(
        dup_texts, "org/model-a", encode_a, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert mat_a.shape == (3, 6)
    assert stats_a == {"total": 3, "cached": 0, "computed": 2, "pruned": 0}
    assert calls_a == [["aynı", "farklı"]]
    assert np.array_equal(mat_a[0], mat_a[1])

    # Farklı model aynı metinler için izole şekilde yeniden hesaplamalı
    mat_b, stats_b = compute_incremental_embeddings(
        dup_texts, "org/model-b", encode_b, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert mat_b.shape == (3, 12)
    assert stats_b == {"total": 3, "cached": 0, "computed": 2, "pruned": 0}
    assert calls_b == [["aynı", "farklı"]]

    # Önceki modelin önbelleği bozulmamış olmalı
    mat_a_again, stats_a_again = compute_incremental_embeddings(
        dup_texts, "org/model-a", encode_a, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert stats_a_again == {"total": 3, "cached": 3, "computed": 0, "pruned": 0}
    assert np.array_equal(mat_a, mat_a_again)


def test_project_3d_coordinates_small_n_shapes(tmp_path):
    rng = np.random.default_rng(7)
    existing_state = {"marker": "keep_me"}

    for n in (0, 1, 2, 3, 4):
        emb = rng.normal(size=(n, 8)).astype(np.float32) if n > 0 else np.empty((0, 8), dtype=np.float32)
        keys = [f"k{i}" for i in range(n)]
        coords, state = project_3d_coordinates(
            emb, keys, cache_dir=tmp_path, umap_state=existing_state
        )
        assert coords.shape == (n, 3)
        assert coords.dtype == np.float32
        assert state.get("marker") == "keep_me"

    # Embedding boyutu < 3 iken sağdan 0 ile doldurma testi (N=3, dim=2)
    emb_2d = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]], dtype=np.float32)
    coords_2d, _ = project_3d_coordinates(emb_2d, ["a", "b", "c"], cache_dir=tmp_path)
    assert coords_2d.shape == (3, 3)
    assert np.allclose(coords_2d[:, 2], 0.0)


def test_project_3d_coordinates_incremental_preserves_existing_and_refits_on_large_growth(tmp_path):
    rng = np.random.default_rng(42)
    emb_10 = rng.normal(size=(10, 16)).astype(np.float32)
    emb_10 /= np.linalg.norm(emb_10, axis=1, keepdims=True)
    keys_10 = [f"item-{i}" for i in range(10)]
    state: dict = {}

    coords_10, state = project_3d_coordinates(
        emb_10, keys_10, cache_dir=tmp_path, umap_state=state
    )
    assert coords_10.shape == (10, 3)
    assert coords_10.dtype == np.float32
    assert state["fitted_count"] == 10
    assert (tmp_path / "umap_state.joblib").exists()

    # 1 yeni öğe (%10 artış <= %20): önceki 10 koordinat birebir aynı kalmalı
    new_vec = rng.normal(size=(1, 16)).astype(np.float32)
    new_vec /= np.linalg.norm(new_vec, axis=1, keepdims=True)
    emb_11 = np.vstack([emb_10, new_vec])
    keys_11 = keys_10 + ["item-10"]

    coords_11, state = project_3d_coordinates(
        emb_11, keys_11, cache_dir=tmp_path, umap_state=state
    )
    assert coords_11.shape == (11, 3)
    assert coords_11.dtype == np.float32
    assert np.array_equal(coords_11[:10], coords_10)
    assert state["fitted_count"] == 10

    # Diskten boş state ile yüklenince de aynı 11 koordinatı korumalı
    coords_reloaded, reloaded_state = project_3d_coordinates(
        emb_11, keys_11, cache_dir=tmp_path, umap_state={}
    )
    assert np.array_equal(coords_reloaded, coords_11)
    assert reloaded_state["fitted_count"] == 10

    # > %20 büyüme (10 -> 13): yeniden fit tetiklenmeli
    extra_vecs = rng.normal(size=(2, 16)).astype(np.float32)
    extra_vecs /= np.linalg.norm(extra_vecs, axis=1, keepdims=True)
    emb_13 = np.vstack([emb_11, extra_vecs])
    keys_13 = keys_11 + ["item-11", "item-12"]
    coords_13, state = project_3d_coordinates(
        emb_13, keys_13, cache_dir=tmp_path, umap_state=state
    )
    assert coords_13.shape == (13, 3)
    assert state["fitted_count"] == 13

    # force_refit=True ile zorla refit
    coords_forced, state = project_3d_coordinates(
        emb_13, keys_13, cache_dir=tmp_path, umap_state=state, force_refit=True
    )
    assert coords_forced.shape == (13, 3)
    assert state["fitted_count"] == 13


def test_compute_incremental_embeddings_prunes_stale_vectors(tmp_path):
    encode_fn, calls = _deterministic_encode(dim=8)
    other_encode, _ = _deterministic_encode(dim=4)
    mem_cache: dict = {}

    compute_incremental_embeddings(["eski", "kalan"], "m1", encode_fn, cache_dir=tmp_path, memory_cache=mem_cache)
    compute_incremental_embeddings(["eski"], "m2", other_encode, cache_dir=tmp_path, memory_cache=mem_cache)

    # "eski" kaydı silindi, "kalan" düzenlendi: ikisinin de eski vektörü atılmalı
    _, stats = compute_incremental_embeddings(
        ["kalan (düzenlendi)"], "m1", encode_fn, cache_dir=tmp_path, memory_cache=mem_cache
    )
    assert stats == {"total": 1, "cached": 0, "computed": 1, "pruned": 2}
    assert set(mem_cache) == {make_text_key("m1", "kalan (düzenlendi)"), make_text_key("m2", "eski")}

    # Diskteki önbellek de budanmış olmalı
    with np.load(tmp_path / "embeddings_cache.npz") as data:
        assert set(data.files) == set(mem_cache)


def test_project_3d_coordinates_prunes_deleted_keys(tmp_path):
    rng = np.random.default_rng(3)
    emb = rng.normal(size=(10, 16)).astype(np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    keys = [f"item-{i}" for i in range(10)]
    _, state = project_3d_coordinates(emb, keys, cache_dir=tmp_path, umap_state={})

    # 1 kayıt silindi (%10 <= %20, refit yok): koordinatı haritadan atılmalı, diğerleri korunmalı
    coords_9, state = project_3d_coordinates(emb[1:], keys[1:], cache_dir=tmp_path, umap_state=state)
    assert coords_9.shape == (9, 3)
    assert set(state["coords"]) == set(keys[1:])
