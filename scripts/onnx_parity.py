"""Torch (sentence-transformers) ile ONNX int8 encoder çıktısını karşılaştırır (PLAN_MOBIL M1.2).

Kabul: ortalama kosinüs ≥ 0.98, en düşük ≥ 0.95 ve örnek sorgularda ilk 3 sonuç aynı sırada.
Kullanım (repo kökünden, gerçek model indirir):
    python scripts/onnx_parity.py                       # varsayılan ONNX dosyası
    python scripts/onnx_parity.py onnx/model.onnx ...   # başka dosyalar (yalnızca rapor)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.onnx_encoder import DEFAULT_ONNX_FILE, OnnxEncoder  # noqa: E402
from src.search_core import build_embedding_texts  # noqa: E402

MEAN_MIN = 0.98
WORST_MIN = 0.95

SENTENCES = [
    "Yapay zeka ile ses kopyalama aracı",
    "Metinden görsel üreten uygulama",
    "Python ile web kazıma eğitimi",
    "Flutter'da durum yönetimi nasıl yapılır",
    "Evde ekmek mayalama tarifi",
    "Kışın bisiklet bakımı için ipuçları",
    "Büyük dil modelleri için RAG mimarisi",
    "İstanbul'da hafta sonu gezilecek yerler",
    "Kredi kartı borcu nasıl yapılandırılır",
    "Uzaktan çalışırken odaklanma yöntemleri",
    "How to fine-tune a sentence embedding model",
    "Best practices for PostgreSQL indexing",
    "A short documentary about deep sea creatures",
    "Learn chess openings for beginners",
    "Docker compose ile çoklu servis kurulumu",
    "ESP32 ile sıcaklık sensörü okuma",
    "Satranç oyun analizi için mobil uygulama",
    "Günlük koşu antrenman planı",
    "Kısa video: kedinin komik anları",
    "Müzik prodüksiyonunda sidechain kompresyon",
    "ai, ses, tool",
    "tasarım, 3d, modelleme",
    "Bu neydi?",
    "x",
]
QUERIES = ["ses üretme", "görsel yapay zeka", "3d modelleme programı", "not alma", "kod yazan asistan"]


def compare(st_model, onnx: OnnxEncoder, corpus: list[str]) -> dict:
    a = np.asarray(st_model.encode(corpus, normalize_embeddings=True), dtype=np.float32)
    b = onnx.encode(corpus, normalize_embeddings=True)
    cos = (a * b).sum(axis=1)
    same_top3 = True
    data_texts = corpus[len(SENTENCES):]
    if len(data_texts) >= 3:
        da, db = a[len(SENTENCES):], b[len(SENTENCES):]
        qa = np.asarray(st_model.encode(QUERIES, normalize_embeddings=True), dtype=np.float32)
        qb = onnx.encode(QUERIES, normalize_embeddings=True)
        for i in range(len(QUERIES)):
            ta = list(np.argsort(da @ qa[i])[::-1][:3])
            tb = list(np.argsort(db @ qb[i])[::-1][:3])
            same_top3 &= ta == tb
    return {"mean": float(cos.mean()), "worst": float(cos.min()), "same_top3": bool(same_top3)}


def main() -> int:
    from sentence_transformers import SentenceTransformer

    files = sys.argv[1:] or [DEFAULT_ONNX_FILE]
    st_model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    data_texts = build_embedding_texts(pd.read_csv(ROOT / "data.csv"))
    corpus = SENTENCES + data_texts

    failed = False
    for onnx_file in files:
        try:
            onnx = OnnxEncoder.from_hub(onnx_file=onnx_file)
            r = compare(st_model, onnx, corpus)
        except Exception as exc:  # ör. dosya yok ya da CPU komut seti desteklemiyor
            print(f"{onnx_file}: çalıştırılamadı ({type(exc).__name__}: {exc})")
            failed |= onnx_file == DEFAULT_ONNX_FILE
            continue
        ok = r["mean"] >= MEAN_MIN and r["worst"] >= WORST_MIN and r["same_top3"]
        print(
            f"{onnx_file}: ortalama={r['mean']:.4f} en_dusuk={r['worst']:.4f} "
            f"ilk3_ayni={r['same_top3']} -> {'GEÇTİ' if ok else 'KALDI'}"
        )
        if onnx_file == DEFAULT_ONNX_FILE and not ok:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
