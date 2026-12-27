"""Otomatik kategoriyi gerçek modelle, uydurma Türkçe ve İngilizce açıklamalarla ölçer (CI'da her push'ta çalışır).

İki çıktı: örneklerle çapraz doğrulama (eşik seçimi için) ve hiç kullanılmamış `veri/kategori_testi.txt` ölçümü.
Kullanım (repo kökünden, gerçek modeli indirir): python scripts/kategori_olc.py
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.categories import ESIK, FARK, KATEGORILER, Kategorici, Siniflandirici  # noqa: E402

VERI = ROOT / "scripts" / "veri" / "kategori_testi.txt"
# Altına düşerse CI kırılır: örnekler ya da eşikler değişirken isabet sessizce bozulmasın
EN_AZ_ISABET, EN_AZ_KAPSAM = 0.80, 0.50


def oku(yol: Path = VERI) -> list[tuple[str, str]]:
    """(kategori, açıklama); kategori "" ise hiçbirine girmemeli."""
    satirlar = []
    for satir in yol.read_text(encoding="utf-8").splitlines():
        if not satir.strip() or satir.startswith("#"):
            continue
        kategori, aciklama = satir.split(" | ", 1)
        if kategori != "-" and kategori not in KATEGORILER:
            raise ValueError(f"Bilinmeyen kategori: {kategori}")
        satirlar.append(("" if kategori == "-" else kategori, aciklama))
    return satirlar


def esik_tablosu(kategorici: Kategorici) -> None:
    """Örneklerin beşte biri sırayla dışarıda bırakılır; fark eşiğine göre kapsam ve isabet."""
    emb, kelime, hedef = kategorici.ornekler()
    konusuz = hedef.max()
    parca = np.random.default_rng(0).permutation(len(hedef)) % 5
    p = np.zeros((len(hedef), konusuz + 1))
    for i in range(5):
        dis = parca == i
        p[dis] = Siniflandirici.egit(emb[~dis], kelime[~dis], hedef[~dis]).olasilik(emb[dis], kelime[dis])
    sirali, secim = np.sort(p, axis=1), p.argmax(axis=1)
    print(f"Çapraz doğrulama, {len(hedef)} örnek (eşik {ESIK}):")
    for fark in (0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4):
        atanan = (sirali[:, -1] >= ESIK) & (sirali[:, -1] - sirali[:, -2] >= fark) & (secim != konusuz)
        dogru = (atanan & (secim == hedef)).sum()
        print(f"  fark {fark:.2f}: kapsam %{100 * atanan[hedef != konusuz].mean():.0f}, isabet %{100 * dogru / atanan.sum():.0f}")


def main() -> int:
    from api.settings import Settings

    kategorici = Settings(cache_dir="").build_kategorici()
    esik_tablosu(kategorici)

    satirlar = oku()
    sonuc: Counter = Counter()
    print(f"\nÖlçüm kümesi (eşik {ESIK}, fark {FARK}):")
    for (beklenen, aciklama), t in zip(satirlar, kategorici.tahmin([a for _, a in satirlar])):
        if not beklenen:
            durum = "konusuz_yanlis" if t.kategori else "konusuz_bos"
        else:
            durum = "bos" if not t.kategori else "dogru" if t.kategori == beklenen else "yanlis"
        sonuc[durum] += 1
        if durum in ("yanlis", "konusuz_yanlis", "bos"):
            print(f"  {durum:14} {t.puan:.2f}/{t.fark:.2f} {beklenen or '-'} -> {t.en_yakin or '-'}: {aciklama[:70]}")
    konulu = sonuc["dogru"] + sonuc["yanlis"] + sonuc["bos"]
    atanan = sonuc["dogru"] + sonuc["yanlis"]
    print(
        f"SONUÇ: {konulu} açıklamanın {atanan} tanesine kategori verildi: {sonuc['dogru']} doğru, "
        f"{sonuc['yanlis']} yanlış, {sonuc['bos']} boş. Konusuz {sonuc['konusuz_yanlis'] + sonuc['konusuz_bos']} "
        f"metnin {sonuc['konusuz_yanlis']} tanesine yanlışlıkla kategori verildi."
    )
    return 0 if atanan and sonuc["dogru"] / atanan >= EN_AZ_ISABET and atanan / konulu >= EN_AZ_KAPSAM else 1


if __name__ == "__main__":
    raise SystemExit(main())
