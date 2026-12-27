"""Mobil uygulamayı kendi bilgisayarındaki API ile, ev Wi-Fi'ında dene.

Kullanım (repo kökünden):
    python -m pip install -r api/requirements.txt    # bir kez
    python scripts/telefonla_dene.py

Uygulamaya yazılacak adresi ve token'ı ekrana basar, sonra API'yi başlatır. Kayıtlar `kisisel/` klasöründe
durur (git dışı): herkese açık demonun `data.csv` dosyasına dokunulmaz. Kapatmak için Ctrl+C.
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import secrets
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Telefonda yazarken karışan harfler (l/1, o/0) yok
TOKEN_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def load_or_create_token(folder: Path) -> str:
    """Token bir kez üretilir; uygulamaya her seferinde yeniden yazmak gerekmez."""
    path = folder / "token.txt"
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = "-".join("".join(secrets.choice(TOKEN_ALPHABET) for _ in range(4)) for _ in range(4))
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(token + "\n", encoding="utf-8")
    return token


def lan_addresses() -> list[str]:
    """Bu bilgisayarın yerel ağ adresleri; internete çıkan bağdaştırıcınınki en başta."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # paket gitmez; işletim sistemi yalnızca çıkış adresini seçer
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += [info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    unique = list(dict.fromkeys(found))
    return [a for a in unique if ipaddress.ip_address(a).is_private and not a.startswith("127.")]


def main() -> int:
    parser = argparse.ArgumentParser(description="Mobil uygulamayı bilgisayardaki API ile dene.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--klasor", type=Path, default=ROOT / "kisisel", help="kayıtların ve token'ın klasörü")
    args = parser.parse_args()

    folder: Path = args.klasor.resolve()
    token = load_or_create_token(folder)
    os.environ.update(
        API_TOKEN=token,
        DATA_BACKEND="csv",
        CSV_PATH=str(folder / "kayitlar.csv"),
        CACHE_DIR=str(folder / "onbellek"),
    )
    try:
        import uvicorn

        from api.main import create_app
        from api.settings import Settings

        print("Model hazırlanıyor (ilk seferde yaklaşık 470 MB iner)...", flush=True)
        settings = Settings.from_env()
        service = settings.build_service()
        print("Kategori modeli hazırlanıyor (ilk seferde yaklaşık 280 MB iner)...", flush=True)
        try:
            service.kategorici.hazirla()
        except ImportError:
            raise
        except Exception as e:  # inmezse aktarma yine çalışır, yalnızca kategoriler boş kalır
            print(f"  Hazırlanamadı ({type(e).__name__}). Aktarma çalışır, kategoriler boş kalır.")
    except ImportError as e:
        print(f"Eksik paket: {e.name}. Önce şunu çalıştır:\n  python -m pip install -r api/requirements.txt")
        return 1

    addresses = lan_addresses()
    print("\nTelefon aynı Wi-Fi'dayken uygulamada Ayarlar'a şunları yaz:")
    for address in addresses or ["<bilgisayarının IP adresi>"]:
        print(f"  API adresi: http://{address}:{args.port}")
    if len(addresses) > 1:
        print("  (birden çok adres varsa ilkini dene)")
    print(f"  Token:      {token}")
    print(f"\n{service.stats()['kayit']} kayıt var. Bağlanamıyorsa güvenlik duvarında Python'a özel ağ izni ver.\n", flush=True)
    uvicorn.run(create_app(settings, service_factory=lambda: service), host="0.0.0.0", port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
