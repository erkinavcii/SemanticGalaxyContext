"""Otomatik kategoriyi gerçek modelle, uydurma Türkçe ve İngilizce açıklamalarla ölçer.

Kullanım (repo kökünden, gerçek model indirir):
    python scripts/kategori_olc.py
    python scripts/kategori_olc.py --vektor vektorler.npz   # eşik ayarı için embedding'leri de yazar
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.categories import KATEGORILER, KONUSUZ, Kategorici, metin_hazirla  # noqa: E402

VERI = ROOT / "scripts" / "veri" / "kategori_ornekleri.txt"


def oku(yol: Path = VERI) -> list[tuple[str, str, str]]:
    """(küme, kategori, açıklama); kategori "" ise hiçbirine girmemeli."""
    satirlar = []
    for satir in yol.read_text(encoding="utf-8").splitlines():
        if not satir.strip() or satir.startswith("#"):
            continue
        kume, kategori, aciklama = satir.split(" | ", 2)
        if kategori != "-" and kategori not in KATEGORILER:
            raise ValueError(f"Bilinmeyen kategori: {kategori}")
        satirlar.append((kume, "" if kategori == "-" else kategori, aciklama))
    return satirlar


def olc(kategorici: Kategorici, satirlar: list[tuple[str, str, str]]) -> dict:
    tahminler = kategorici.tahmin([a for _, _, a in satirlar])
    sonuc: Counter = Counter()
    for (_, beklenen, aciklama), t in zip(satirlar, tahminler):
        if not beklenen:
            durum = "konusuz_yanlis" if t.kategori else "konusuz_dogru"
        elif not t.kategori:
            durum = "bos"
        else:
            durum = "dogru" if t.kategori == beklenen else "yanlis"
        sonuc[durum] += 1
        if durum in ("yanlis", "konusuz_yanlis", "bos"):
            print(f"  {durum:14} {t.puan:.2f}/{t.fark:.2f} {beklenen or '-'} -> {t.en_yakin or '-'}: {aciklama[:70]}")
    return dict(sonuc)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vektor", help="embedding'lerin yazılacağı .npz")
    args = ap.parse_args()

    from src.onnx_encoder import OnnxEncoder

    encoder = OnnxEncoder.from_hub()
    satirlar = oku()
    kategorici = Kategorici(encoder.encode)
    for kume in ("ayar", "test"):
        alt = [s for s in satirlar if s[0] == kume]
        print(f"== {kume} ==")
        s = olc(kategorici, alt)
        konulu = sum(s.get(k, 0) for k in ("dogru", "yanlis", "bos"))
        atanan = s.get("dogru", 0) + s.get("yanlis", 0)
        konusuz = s.get("konusuz_dogru", 0) + s.get("konusuz_yanlis", 0)
        print(
            f"{kume}: {konulu} açıklamanın {atanan} tanesine kategori verildi, {s.get('dogru', 0)} doğru, "
            f"{s.get('yanlis', 0)} yanlış; {s.get('bos', 0)} boş. "
            f"Konusuz {konusuz} metnin {s.get('konusuz_yanlis', 0)} tanesine yanlışlıkla kategori verildi."
        )
    if args.vektor:
        ornekler = [o for liste in (*KATEGORILER.values(), KONUSUZ) for o in liste]
        np.savez_compressed(
            args.vektor,
            ornek=encoder.encode(ornekler),
            metin=encoder.encode([metin_hazirla(a) for _, _, a in satirlar]),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
