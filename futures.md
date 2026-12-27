# Futures: ileride bakılacaklar

Şimdilik yapılmayan, ama karar verilince dönülecek işler. Ayrıntılı mobil plan: `PLAN_MOBIL.md`.

## Mobil API'yi nerede barındırmalı? (14 Ara 2026 notu)

Mobil uygulama (`mobile/`) yalnızca FastAPI katmanıyla (`api/`) konuşur. API'nin bir yerde açık olması gerekir.

| Seçenek | Durum | Neden |
|---|---|---|
| Streamlit Cloud (mevcut demo) | Olmaz | Yalnızca Streamlit ekranını yayınlar; `/search` gibi REST uçları açılamaz. |
| Render ücretsiz | Şu haliyle olmaz | 512 MB RAM; API gerçek fp32 modelle ~1,2 GB kullanıyor (CI ölçümü). 15 dk boşta kalınca uyur, ilk istek ~1 dk sürer. Diskte kalıcılık yok. 2 GB planı aylık $25. |
| Hugging Face Spaces ücretsiz | Muhtemelen olmaz | Forum kullanıcılarına göre Temmuz 2026'dan beri ücretsiz hesapta yeni Docker Space açılamıyor (resmi duyuru değil). |
| Küçük VPS (2 GB+) | Olur | `deploy/` içindeki Docker + Caddy kurulumu hazır. |

Kaynaklar (14 Ara 2026'da okundu): https://render.com/docs/free, https://render.com/pricing,
https://discuss.huggingface.co/t/official-community-complaint-revert-free-cpu-basic-spaces-and-remove-anti-developer-sdk-restrictions/177703

### Ücretsiz kalmak için denenebilecek

- **int8 modelle RAM ölçümü**: `onnx/model_quint8_avx2.onnx` ile API'yi CI'da çalıştırıp bellek 512 MB altına iniyor mu bak.
  Bedeli: parity testinde ortalama 0,9914, en kötü 0,9763; ilk 3 sonucun sırası kayabiliyor (M1.2 notu).
- Render'da uyuma sorunu için mobil zaten çevrimdışı önbellekle açılıyor (M4.5); ilk istek yine yavaş olur.

### Veri kaybolmasın, web ve mobil senkron olsun

- Kayıtlar **Supabase**'de durmalı (`DATA_BACKEND=supabase`, şema `supabase/schema.sql`, taşıma `scripts/migrate_csv.py`).
  Sunucu yeniden başlasa da veri kaybolmaz; embedding ve UMAP önbelleği açılışta yeniden hesaplanır.
- Streamlit demosu şu an `data.csv`'ye yazıyor; Streamlit Cloud konteyneri yeniden başlayınca bu dosya sıfırlanabilir.
  Streamlit de `src/store.py`'deki `SupabaseStore`'u kullanırsa web ve mobil aynı veriyi görür. (Henüz yapılmadı.)

## Telefonda deneme: PC + ev Wi-Fi'ı

En kısa yol (27 Ara 2026): `python scripts/telefonla_dene.py` adresi ve token'ı yazar, API'yi başlatır; telefon aynı
Wi-Fi'dayken uygulamaya bu ikisi girilir. Kayıtlar git dışındaki `kisisel/` klasöründe durur.

## Evin dışından: PC + Tailscale

Sunucu kiralamadan önce API bilgisayarda çalışır, telefon Tailscale ile bağlanır:

```bash
# bilgisayarda, repo kökünde
API_TOKEN=<kendi_tokenin> DATA_BACKEND=csv uvicorn api.main:app --port 8000
tailscale serve --bg 8000      # https://<makine>.<tailnet>.ts.net adresi verir
```

Uygulamada Ayarlar → API adresi olarak `https://<makine>.<tailnet>.ts.net` ve token girilir.

Not (27 Ara 2026): `scripts/telefonla_dene.py` çalışırken Tailscale'in `http://100.x.x.x:8000` adresi de girilebilir;
uygulama artık bu aralığı kabul ediyor (trafiği Tailscale şifreler). Manifestteki `usesCleartextTraffic=false` Dart'ın
kendi isteklerini etkilemiyor, yalnızca WebView gibi Android bileşenlerini kısıtlıyor.
