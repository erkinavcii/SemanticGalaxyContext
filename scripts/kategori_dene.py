import json, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sklearn.linear_model import LogisticRegression
from scripts.kategori_olc import oku
from src.categories import KATEGORILER, KONUSUZ, kelime_sayilari, metin_hazirla
from src.onnx_encoder import OnnxEncoder

ADLAR = [*KATEGORILER, ""]; BOS = len(ADLAR) - 1
sat = oku(); M = [metin_hazirla(a) for _, _, a in sat]; y = np.array([ADLAR.index(k) for _, k, _ in sat])
kume = np.array([0] * 253 + [1] * 156 + [2] * (len(sat) - 409))
orn = [(ADLAR.index(a), o) for a, l in KATEGORILER.items() for o in l] + [(BOS, o) for o in KONUSUZ]
yo = np.array([a for a, _ in orn]); K = np.stack([kelime_sayilari(m) for m in M]); Ko = np.stack([kelime_sayilari(o) for _, o in orn])
KS = np.sqrt(np.minimum(K, 3)); KSo = np.sqrt(np.minimum(Ko, 3))
parca = np.arange(len(y)) % 5

def yakin(X, yy, Q, k):
    S = Q @ X.T
    return np.stack([np.sort(S[:, yy == c], axis=1)[:, -k:].mean(axis=1) for c in range(len(ADLAR))], axis=1)

def lr(X, yy, Q, C):
    m = LogisticRegression(C=C, max_iter=300, class_weight="balanced").fit(X, yy)
    return m.predict_proba(Q)

def ozet(S, sec):
    T, yy = S[sec], y[sec]
    sira = np.sort(T, axis=1); ust, fark, tah = sira[:, -1], sira[:, -1] - sira[:, -2], T.argmax(axis=1)
    kon = yy != BOS
    ham = (tah == yy)[kon].mean()
    out = [f"ham {100*ham:3.0f}"]
    for hedef in (0.15, 0.10, 0.05):
        en = (0, 0, 0)
        for t in np.quantile(ust, np.linspace(0, .8, 25)):
            for m in np.quantile(fark, np.linspace(0, .9, 40)):
                a = (ust >= t) & (fark >= m) & (tah != BOS)
                if a.sum() and (tah[a] != yy[a]).mean() <= hedef and (tah[a] == yy[a]).sum() > en[0]:
                    en = (int((tah[a] == yy[a]).sum()), float(t), float(m))
        out.append(f"%{100*(1-hedef):.0f}: {100*en[0]/kon.sum():3.0f} (t{en[1]:.2f} m{en[2]:.2f})")
    return "  ".join(out)

MODELLER = [
    ("e5small-q", "Xenova/multilingual-e5-small", "onnx/model_quantized.onnx", "query: "),
    ("e5small", "intfloat/multilingual-e5-small", "onnx/model.onnx", "query: "),
    ("e5base-q", "Xenova/multilingual-e5-base", "onnx/model_quantized.onnx", "query: "),
    ("mpnet-xq", "Xenova/paraphrase-multilingual-mpnet-base-v2", "onnx/model_quantized.onnx", ""),
]
for ad, repo, dosya, on in MODELLER:
    if ad != sys.argv[1]: continue
    try:
        enc = OnnxEncoder.from_hub(repo, dosya, threads=4)
        t0 = time.time(); Xo = enc.encode([on + o for _, o in orn]); t1 = time.time(); X = enc.encode([on + m for m in M])
    except Exception as e:
        print(ad, "olmadı:", type(e).__name__, str(e)[:200]); continue
    if on:  # e5: ortak yön çıkarılınca benzerlikler ayrışır
        o = Xo.mean(axis=0); Xo, X = Xo - o, X - o
        Xo /= np.linalg.norm(Xo, axis=1, keepdims=True); X /= np.linalg.norm(X, axis=1, keepdims=True)
    print(f"\n#### {ad}: {len(orn)} örnek {t1-t0:.1f} sn"); sonuc = []
    for ayarla in (0, 1):
        def cv(f):
            S = np.zeros((len(y), len(ADLAR)))
            if not ayarla: return f(Xo, yo, KSo, X, KS)
            for p in range(5):
                q = parca == p
                S[q] = f(np.vstack([Xo, X[~q]]), np.concatenate([yo, y[~q]]), np.vstack([KSo, KS[~q]]), X[q], KS[q])
            return S
        for k in (3, 5, 7, 10):
            S = cv(lambda A, yy, _k, Q, _q, k=k: yakin(A, yy, Q, k))
            for b in (0, .02, .04, .06, .08): sonuc.append((f"yakın{k} b{b} {'+ayar' if ayarla else ''}", S + b * KS))
        for C in (1, 3):
            sonuc.append((f"lr{C} {'+ayar' if ayarla else ''}", cv(lambda A, yy, _k, Q, _q, C=C: lr(A, yy, Q, C))))
            for w in (.1, .2): sonuc.append((f"lr{C} kelime{w} {'+ayar' if ayarla else ''}", cv(lambda A, yy, k, Q, q, C=C, w=w: lr(np.hstack([A, w * k]), yy, np.hstack([Q, w * q]), C))))
    puan = []
    for n, S in sonuc:
        s = ozet(S, kume >= 1); puan.append((int(s.split("%90:")[1].split("(")[0]), n, s, ozet(S, kume == 2)))
    for _, n, s, s2 in sorted(puan, key=lambda x: -x[0])[:12]: print(f"{n:24} | {s} | son küme: {s2}")
    import os, resource; print("dosya MB", round(os.path.getsize(enc.session._model_path)/1e6), "bellek MB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024); sys.stdout.flush()
