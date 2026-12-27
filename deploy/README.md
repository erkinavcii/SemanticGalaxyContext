# Mobil API'yi VPS'te yayına alma (PLAN_MOBIL M3)

Bu klasör mobil uygulamanın konuştuğu API'yi bir VPS'te HTTPS ile çalıştırır:
`api` (FastAPI + ONNX model) ve önünde `caddy` (sertifikayı kendisi alır).

> 🚦 **Proje sahibi**: VPS seçimi, alan adı ve Supabase koşulları senin kararın (PLAN_MOBIL M0).
> Aşağıdaki adımlar o kararlardan sonra çalıştırılır. Hiçbir anahtar repoya girmez.

## Gerekenler

- **4 GB RAM**'li bir Linux VPS (toplu aktarımda kategori modeliyle 1,9 GB kullanıyor), Docker ve Docker Compose.
  API fp32 modelle ~1.2 GB kullanır (CI ölçümü); int8 seçeneği aşağıda
- VPS'in IP'sine yönlenmiş bir alan adı ya da alt alan adı (`A` kaydı), ör. `galaxy.ornek.com`
- Supabase projesi: `supabase/schema.sql` SQL Editor'da bir kez çalıştırılmış olmalı

## 1. VPS güvenliği (bir kez)

```bash
# SSH yalnızca anahtarla: /etc/ssh/sshd_config içinde PasswordAuthentication no
sudo ufw allow 22 && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
```

## 2. Kurulum

```bash
git clone https://github.com/erkinavcii/SemanticGalaxyContext.git
cd SemanticGalaxyContext/deploy
cp .env.example .env
nano .env        # API_DOMAIN, API_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_KEY
docker compose up -d --build
```

`API_TOKEN` için uzun rastgele bir değer üret ve uygulamanın ayarlarına da aynısını gir:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 3. Kişisel verini taşıma (bir kez)

Kendi bilgisayarında, repo kökünde, `.env` içinde Supabase anahtarlarıyla:

```bash
pip install -r api/requirements.txt
python scripts/migrate_csv.py data.csv --dry-run   # önce ne yazılacağına bak
python scripts/migrate_csv.py data.csv
```

Zaten tabloda olan linkler atlanır; tekrar çalıştırmak güvenlidir.

## 4. Kontrol

```bash
curl https://galaxy.ornek.com/health                      # 200, {"durum":"ok",...}
curl -i https://galaxy.ornek.com/bookmarks                 # 401 (token yok)
curl -H "Authorization: Bearer $API_TOKEN" https://galaxy.ornek.com/bookmarks?limit=3
docker stats --no-stream                                   # RAM kullanımı
```

İlk istek modeli belleğe yükler ve tüm kayıtları bir kez kodlar; birkaç saniye sürebilir.
Sonraki istekler `/data` önbelleğini kullanır.

## Güncelleme

```bash
cd SemanticGalaxyContext && git pull && cd deploy && docker compose up -d --build
```

## Sık sorulanlar

- **RAM yetmiyor**: `.env`'ye `ONNX_FILE=onnx/model_quint8_avx2.onnx` ekle (int8, ~120 MB). Arama sırası
  torch'lu web demosundan biraz sapabilir (CI karşılaştırması: ortalama benzerlik 0.991).
- **Galaksi dağınık görünüyor**: çok kayıt ekledikten sonra
  `curl -X POST -H "Authorization: Bearer $API_TOKEN" https://galaxy.ornek.com/galaxy/refit`
- **Yedek**: `curl -H "Authorization: Bearer $API_TOKEN" https://galaxy.ornek.com/export.csv -o yedek.csv`
- **Loglar**: `docker compose logs -f api`
