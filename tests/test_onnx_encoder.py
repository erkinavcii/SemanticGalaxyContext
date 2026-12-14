import numpy as np

from src.onnx_encoder import l2_normalize, mean_pool


def test_mean_pool_ignores_padding():
    tokens = np.array([[[1.0, 1.0], [3.0, 3.0], [100.0, 100.0]]], dtype=np.float32)
    mask = np.array([[1, 1, 0]])
    np.testing.assert_allclose(mean_pool(tokens, mask), [[2.0, 2.0]])


def test_mean_pool_all_masked_is_zero_not_nan():
    out = mean_pool(np.ones((1, 2, 3), dtype=np.float32), np.zeros((1, 2)))
    assert np.isfinite(out).all()


def test_l2_normalize():
    out = l2_normalize(np.array([[3.0, 4.0], [0.0, 0.0]]))
    np.testing.assert_allclose(out[0], [0.6, 0.8], rtol=1e-6)
    assert np.isfinite(out).all()
