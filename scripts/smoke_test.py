"""UI açmadan uçtan uca smoke test: uygulama bir kez çalışır, hiç exception çıkmamalı.

Kullanım (repo kökünden):
    python scripts/smoke_test.py               # gerçek model (ilk koşuda ~470MB indirir)
    python scripts/smoke_test.py --fake-model  # modelsiz: deterministik sahte embedding
"""
import hashlib
import sys
from pathlib import Path

import numpy as np

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


class FakeSentenceTransformer:
    """Hugging Face'e erişilemeyen ortamlar için metin özetinden türetilen 384 boyutlu vektörler."""

    def __init__(self, *args, **kwargs):
        self.dim = 384

    def encode(self, texts, normalize_embeddings=False, **kwargs):
        single = isinstance(texts, str)
        batch = [texts] if single else list(texts)
        vecs = []
        for text in batch:
            seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "little")
            v = np.random.default_rng(seed).normal(size=self.dim).astype(np.float32)
            if normalize_embeddings:
                v /= np.linalg.norm(v) + 1e-12
            vecs.append(v)
        out = np.vstack(vecs)
        return out[0] if single else out


def main() -> int:
    if "--fake-model" in sys.argv:
        import sentence_transformers

        sentence_transformers.SentenceTransformer = FakeSentenceTransformer

    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP_PATH), default_timeout=600)
    at.run()
    errors = list(at.exception)
    print("exceptions:", len(errors))
    for err in errors:
        print(err.value)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
