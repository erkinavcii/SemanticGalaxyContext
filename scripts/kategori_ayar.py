"""Otomatik kategori için yöntem ve eşik seçimi (gerçek model, uydurma açıklamalar).

Yalnızca `ayar` kümesini kullanır, 5 parçalı çapraz doğrulamayla; `test` kümesine bakmaz.
Kullanım: python scripts/kategori_ayar.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.categories import metin_hazirla  # noqa: E402
from src.search_core import turkish_lower  # noqa: E402

VERI = json.loads((ROOT / "src" / "assets" / "kategoriler.json").read_text(encoding="utf-8"))
ADLAR = [*VERI["kategoriler"], ""]
MIZAH = ADLAR.index("Mizah")


def kelime_sayilari(metin: str) -> np.ndarray:
    kucuk = turkish_lower(metin)
    tokenlar = set(re.findall(r"\w+", kucuk))
    out = np.zeros(len(ADLAR))
    for c, v in enumerate(VERI["kategoriler"].values()):
        for k in v["kelimeler"]:
            if k.endswith("*"):
                out[c] += any(t.startswith(k[:-1]) for t in tokenlar)
            else:
                out[c] += k in tokenlar if k.isalnum() else k in kucuk
    return out


def yakinlik(X, y, Q, k):
    S = Q @ X.T
    return np.stack([np.sort(S[:, y == c], axis=1)[:, -k:].mean(axis=1) for c in range(len(ADLAR))], axis=1)


def ridge(X, y, Q, lam):
    orta = X.mean(axis=0)
    Y = np.eye(len(ADLAR))[y]
    A = X - orta
    W = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ (Y - Y.mean(axis=0)))
    return (Q - orta) @ W + Y.mean(axis=0)


def en_iyi_esik(S, y):
    sira = np.sort(S, axis=1)
    ust, fark, sec = sira[:, -1], sira[:, -1] - sira[:, -2], S.argmax(axis=1)
    bos = len(ADLAR) - 1
    en = None
    for t in np.quantile(ust, np.linspace(0, 0.6, 25)):
        for m in np.quantile(fark, np.linspace(0, 0.6, 25)):
            ata = (ust >= t) & (fark >= m) & (sec != bos)
            dogru = int((ata & (sec == y)).sum())
            yanlis = int((ata & (sec != y) & (y != bos)).sum())
            konusuz = int((ata & (y == bos)).sum())
            u = dogru - 3 * yanlis - 3 * konusuz
            if en is None or u > en[0]:
                en = (u, dogru, yanlis, konusuz, float(t), float(m))
    return en


def main() -> int:
    from scripts.kategori_olc import oku
    from src.onnx_encoder import OnnxEncoder

    enc = OnnxEncoder.from_hub()
    ayar = [(k, metin_hazirla(a)) for kume, k, a in oku() if kume == "ayar"]
    ornek = [(ad, o) for ad, v in VERI["kategoriler"].items() for o in v["ornekler"]]
    ornek += [("", o) for o in VERI["konusuz"]]
    Xo, yo = enc.encode([o for _, o in ornek]), np.array([ADLAR.index(a) for a, _ in ornek])
    Xa, ya = enc.encode([m for _, m in ayar]), np.array([ADLAR.index(a) for a, _ in ayar])
    K = np.stack([kelime_sayilari(m) for _, m in ayar])
    konulu = ya != len(ADLAR) - 1
    parca = np.arange(len(ya)) % 5

    def puan(fn, ayarla):
        S = np.zeros((len(ya), len(ADLAR)))
        for p in range(5):
            q = parca == p
            X, y = (np.vstack([Xo, Xa[~q]]), np.concatenate([yo, ya[~q]])) if ayarla else (Xo, yo)
            S[q] = fn(X, y, Xa[q])
        return S

    yontemler = {}
    for ayarla in (False, True):
        ek = "+ayar" if ayarla else ""
        for k in (1, 3, 5):
            yontemler[f"yakın{k}{ek}"] = (puan(lambda X, y, Q, k=k: yakinlik(X, y, Q, k), ayarla), (0, 0.05, 0.1, 0.15))
        for lam in (1.0, 3.0, 8.0):
            yontemler[f"ridge{lam:g}{ek}"] = (puan(lambda X, y, Q, lam=lam: ridge(X, y, Q, lam), ayarla), (0, 0.05, 0.1, 0.2))
    print(f"{len(ya)} açıklama ({konulu.sum()} konulu). Sütunlar: ham isabet, doğru/yanlış/konusuza atanan, eşik, fark")
    satirlar = []
    for ad, (S, bonuslar) in yontemler.items():
        for b in bonuslar:
            for mizah in (False, True):
                T = S + b * np.minimum(K, 3) ** 0.5
                if mizah:  # mizah konu değil üslup: belirtisi yoksa seçilmesin
                    T[K[:, MIZAH] == 0, MIZAH] -= 1
                ham = float((T.argmax(axis=1) == ya)[konulu].mean())
                u, d, y, n, t, m = en_iyi_esik(T, ya)
                satirlar.append((u, f"{ad:14} b={b:<4} mizah={int(mizah)}  ham %{100 * ham:.0f}  {d}/{y}/{n}  t={t:.2f} m={m:.3f}"))
    for _, s in sorted(satirlar, key=lambda x: -x[0]):
        print(s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
