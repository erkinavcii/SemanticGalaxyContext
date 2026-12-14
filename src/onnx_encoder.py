"""Torch'suz embedding: sentence-transformers modelinin ONNX sürümü + `tokenizers`.

`paraphrase-multilingual-MiniLM-L12-v2` için sentence-transformers'ın kendi pipeline'ını taklit eder:
tokenize (en fazla 128 token) → ONNX → attention mask'li ortalama havuzlama → L2 normalize.
Mobil API (PLAN_MOBIL M-K3) bu sınıfı kullanır; RAM ihtiyacı torch'lu kuruluma göre çok düşüktür.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

DEFAULT_REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# fp32: torch ile birebir aynı (CI parity: ortalama 1.0000). int8 dosyalar ortalama 0.991 verdi ama
# örnek sorgularda ilk 3 sırası kaydı; PLAN_MOBIL M1.2 kuralı gereği fp32 varsayılan. int8 için ONNX_FILE ayarı.
DEFAULT_ONNX_FILE = "onnx/model.onnx"
MAX_TOKENS = 128
ONNX_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2-onnx"


def mean_pool(token_embeddings: np.ndarray, attention_mask: np.ndarray) -> np.ndarray:
    """(batch, seq, dim) çıktıyı maskeli ortalamayla (batch, dim) yapar."""
    mask = attention_mask.astype(np.float32)[..., None]
    summed = (token_embeddings.astype(np.float32) * mask).sum(axis=1)
    counts = np.clip(mask.sum(axis=1), 1e-9, None)
    return summed / counts


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.clip(norms, 1e-12, None)).astype(np.float32)


def download_model_files(
    repo_id: str = DEFAULT_REPO,
    onnx_file: str = DEFAULT_ONNX_FILE,
    cache_dir: str | Path | None = None,
) -> tuple[str, str]:
    """(onnx_yolu, tokenizer_yolu). Hugging Face Hub'dan indirir, önbellekte varsa ağa çıkmaz."""
    from huggingface_hub import hf_hub_download

    onnx_path = hf_hub_download(repo_id, onnx_file, cache_dir=cache_dir)
    tok_path = hf_hub_download(repo_id, "tokenizer.json", cache_dir=cache_dir)
    return onnx_path, tok_path


class OnnxEncoder:
    """`encode(texts, normalize_embeddings=True)` arayüzü SentenceTransformer ile uyumludur."""

    def __init__(
        self,
        onnx_path: str | Path,
        tokenizer_path: str | Path,
        max_tokens: int = MAX_TOKENS,
        threads: int = 2,
        batch_size: int = 32,
    ):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.enable_truncation(max_length=max_tokens)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>") or 1, pad_token="<pad>")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        # Küçük sunucuda RAM'i düşük tutmak için onnxruntime'ın bellek havuzu kapalı (hız farkı ihmal edilir).
        opts.enable_cpu_mem_arena = False
        opts.enable_mem_pattern = False
        self.session = ort.InferenceSession(
            str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        self.input_names = {i.name for i in self.session.get_inputs()}
        self.batch_size = batch_size

    @classmethod
    def from_hub(cls, repo_id: str = DEFAULT_REPO, onnx_file: str = DEFAULT_ONNX_FILE, **kwargs):
        onnx_path, tok_path = download_model_files(repo_id, onnx_file)
        return cls(onnx_path, tok_path, **kwargs)

    def _encode_batch(self, texts: list[str]) -> np.ndarray:
        encodings = self.tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encodings], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.input_names:
            feeds["token_type_ids"] = np.zeros_like(ids)
        feeds = {k: v for k, v in feeds.items() if k in self.input_names}
        token_embeddings = self.session.run(None, feeds)[0]
        return mean_pool(token_embeddings, mask)

    def encode(self, texts, normalize_embeddings: bool = True, **_kwargs) -> np.ndarray:
        single = isinstance(texts, str)
        batch = [texts] if single else [str(t) for t in texts]
        if not batch:
            return np.empty((0, 0), dtype=np.float32)
        parts = [
            self._encode_batch(batch[i : i + self.batch_size])
            for i in range(0, len(batch), self.batch_size)
        ]
        out = np.vstack(parts).astype(np.float32)
        if normalize_embeddings:
            out = l2_normalize(out)
        return out[0] if single else out
