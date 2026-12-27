# 📱 Semantic Galaxy — Mobil Sürüm Planı (Faz M)

> **Durum**: Plan (14 Aralık 2026). Henüz kod yazılmadı.
> **Kapsam**: Flutter mobil uygulama + küçük Python API + Supabase. Mevcut Streamlit demosu (CV linki) olduğu gibi kalır.
> **İlişki**: `PLAN_ETKILESIM.md` K8 kararını revize eder; Faz 2'nin Supabase adımlarını (P2.1–P2.2) yeniden kullanır.
> Çelişkide mobil konularında bu dosya, diğer konularda `PLAN_ETKILESIM.md` geçerlidir.

---

## 0. Özet

| | |
|---|---|
| **Ne yapılıyor** | Telefonda arama, linkten kayıt, Bugün Hatırla ve 3D galaksi; Android paylaş menüsünden tek dokunuşla kayıt |
| **Mimari** | Flutter uygulama → FastAPI (`api/`, mevcut `src/` modüllerini kullanır, ONNX int8 model) → Supabase Postgres |
| **Barındırma** | Küçük bir VPS (Docker + Caddy ile HTTPS). SocialTunnel ile aynı makine olabilir |
| **Toplam iş** | Yaklaşık 5–7 iş günü (M0–M6), mağaza yayını hariç |
| **Aylık maliyet** | VPS (aylık birkaç euro) + Supabase ücretsiz katman. Kesin fiyatlar M0 karar kapısında kontrol edilir |
| **Kapsam dışı (v1)** | iOS yayını, analiz sekmesi (word cloud, grafikler), RAG sohbet, çok kullanıcı |

---

## 1. Kararlar

**M-K1 — K8 revize edildi.** Eski karar: "kendi mobil uygulama yok, Telegram paylaş akışı yeter". Yeni karar
(proje sahibi, 14 Ara 2026): Flutter ile kendi Android uygulaması yapılır. Telefonun paylaş menüsü doğrudan
uygulamaya gelir; Telegram botu (P2.4–P2.5) gereksizleşir ve **yapılmaz** (ileride istenirse aynı API'yi kullanır).

**M-K2 — Model sunucuda, cihazda değil.** Tamamen cihazda çalışan sürüm (int8 model uygulamaya gömülü, Dart'ta
XLM-R tokenizer, UMAP yerine PCA) 2–3 hafta sürer ve uygulama boyutunu ~120 MB büyütür. v1'de sorgu embedding'i
API'de hesaplanır. Çevrimdışı modda yalnızca önbellekteki liste ve leksikal arama çalışır.

**M-K3 — API'de torch yok, ONNX int8 var.** `paraphrase-multilingual-MiniLM-L12-v2` modelinin ONNX int8 sürümü
`onnxruntime` + `tokenizers` ile çalışır. Torch'lu kurulum ~1 GB+ RAM ister; ONNX ile hedef < 400 MB RAM. Hazır
int8 portları var (Qdrant ve Xenova'nın Hugging Face sayfaları); kendimiz `optimum` ile de çevirebiliriz.
Önbellek anahtarındaki model adı değişir (`...-onnx-int8`), bu yüzden tüm kayıtlar bir kez yeniden encode edilir.

**M-K4 — Barındırma: VPS.** Ücretsiz Hugging Face Spaces CPU Basic, forum raporlarına göre Temmuz 2026'dan beri
yeni Docker/Gradio alanlarına kapalı. Render ücretsiz katmanı 15 dk sonra uyur; mobilde 1 dk açılış kabul
edilemez. Küçük bir VPS (2 vCPU, 2–4 GB RAM) hem bu API'yi hem SocialTunnel'ı taşır.

**M-K5 — Veri: Supabase, anahtar asla uygulamada değil.** Uygulama Supabase'e doğrudan bağlanmaz; yalnızca
API'ye bağlanır. `service_role` anahtarı yalnızca VPS'teki `.env` dosyasında durur. Herkese açık demo
`data.csv` ile çalışmaya devam eder (K5 aynen geçerli).

**M-K6 — Kimlik doğrulama: tek kullanıcılı statik token.** v1'de API `Authorization: Bearer <API_TOKEN>` ister.
Token uygulamada bir kez Ayarlar'a girilir ve `flutter_secure_storage` ile saklanır. Çok kullanıcı gerekirse
Supabase Auth'a geçilir (v2).

**M-K7 — Galaksi yeniden yazılmaz.** `src/galaxy_3d.py`'nin ürettiği HTML, Flutter'da `webview_flutter`
içinde açılır. Yıldıza dokununca JS → Flutter köprüsü (`JavaScriptChannel`) kaydın detay ekranını açar.

**M-K8 — Arama sunucuda, bellekte.** Kişisel ölçekte (birkaç bin kayda kadar) tüm embedding'ler API açılışında
belleğe yüklenir ve mevcut `compute_hybrid_scores` aynen kullanılır. `pgvector` kolonu yine tutulur (kalıcılık ve
ileride ölçek için), ama v1 sorguları ona dayanmaz.

**M-K9 — Tek repo.** `api/` ve `mobile/` bu repoya eklenir; `src/` paylaşılır. Streamlit Cloud yalnızca
`app.py`'yi çalıştırdığı için yeni klasörler demoyu etkilemez (yine de her `master` push'u demoyu yeniden yayınlar).

---

## 2. Mimari

```mermaid
flowchart LR
  subgraph Telefon
    A[Flutter uygulama] -->|paylaş menüsü| A
  end
  A -->|HTTPS + Bearer token| C[Caddy]
  C --> B[FastAPI api/]
  B -->|src/search_core, recall, duplicates, enrich, vector_store, galaxy_3d| B
  B -->|ONNX int8| M[(Model ~120 MB)]
  B -->|service_role| D[(Supabase Postgres + pgvector)]
  S[Streamlit demo] -->|data.csv| S
```

**API bellekteki durum** (açılışta Supabase'ten yüklenir, her yazmada güncellenir):
`df` (kayıtlar), `emb` (N×384, normalize), `coords` (N×3), `umap_state` (VPS diskinde `/data/umap_state.joblib`).

---

## 3. Veri şeması (Supabase)

P2.1'deki `bookmarks` tablosu temel alınır, mobil için şu kolonlar eklenir:

```sql
create extension if not exists vector;

-- P2.1'deki create table aynen çalıştırılır, ardından:
alter table bookmarks add column if not exists embedding vector(384);
alter table bookmarks add column if not exists embedding_model text not null default '';
alter table bookmarks add column if not exists x real;
alter table bookmarks add column if not exists y real;
alter table bookmarks add column if not exists z real;
alter table bookmarks add column if not exists updated_at timestamptz not null default now();
alter table bookmarks drop constraint if exists bookmarks_kanal_check;
alter table bookmarks add constraint bookmarks_kanal_check
  check (kanal in ('streamlit','telegram','mobil','mobil_paylas','import_csv','import_instagram','import_tarayici'));
```

CSV kolon eşlemesi (P2.2 taşıma script'i bunu kullanır):

| CSV | Tablo |
|---|---|
| `Baslik` | `baslik` |
| `Link` | `link` |
| `Aciklama` | `aciklama` |
| `Tags` | `tags` |
| `EklenmeTarihi` | `created_at` |
| `SonGosterim` | `son_gosterim` |
| `HatirlamaSayisi` | `gosterim_sayisi` |
| `Durum` | `durum` |

RLS açık, hiç policy yok (P2.1 ile aynı): anon anahtarla hiçbir şey okunamaz.

---

## 4. API sözleşmesi (`api/`)

Tüm uçlar `Authorization: Bearer <API_TOKEN>` ister (`/health` hariç). Yanıtlar JSON, alan adları Türkçe.

| Metot | Yol | Ne yapar | Tekrar kullanılan kod |
|---|---|---|---|
| GET | `/health` | Model ve DB durumu, kayıt sayısı, sürüm | — |
| GET | `/bookmarks` | Liste; `durum`, `tags`, `mod=and\|or`, `limit`, `offset` | `clean_tags` |
| GET | `/bookmarks/{id}` | Tek kayıt + en yakın 5 semantik komşu | `np.dot` |
| POST | `/bookmarks` | Ekle: kopya link → `409`; çok benzer (≥0.90) → `409` + benzerler, `force=true` ile geçer; embedding + `transform` ile 3D konum | `duplicates`, `vector_store` |
| PATCH | `/bookmarks/{id}` | Başlık/açıklama/etiket düzenle; metin değişince yeniden encode | `build_embedding_texts` |
| DELETE | `/bookmarks/{id}` | Yumuşak silme: `durum='arsiv'` | — |
| POST | `/enrich` | `{url}` → başlık, açıklama, görsel, etiket, kaynak önizlemesi | `enrich.enrich` |
| POST | `/tags/suggest` | `{metin}` → önerilen etiketler | app.py'deki tag öner mantığı |
| GET | `/search` | `q`, `min_skor`, `k`, `tags` → hibrit skorlu sonuçlar + rozet | `compute_hybrid_scores`, `relevance_badge` |
| GET | `/recall/today` | Günün 3 kaydı (Europe/Istanbul gününe göre sabit tohum) | `recall.pick_for_recall` |
| POST | `/recall/{id}/{eylem}` | `hatirladim` / `not` (`{not}` gövdesi) / `arsivle` | app.py recall callback mantığı |
| GET | `/galaxy` | `q` (opsiyonel) → tam galaksi HTML'i (`text/html`) | `prepare_galaxy_payload`, `render_galaxy_html` |
| POST | `/galaxy/refit` | UMAP'i baştan fit et ("Galaksiyi Yeniden Hizala") | `project_3d_coordinates(force_refit=True)` |
| GET | `/export.csv` | Tüm kayıtların `COLUMNS` şemasında CSV yedeği | `COLUMNS` |

**Hata biçimi**: `{"hata": "kod", "mesaj": "Türkçe açıklama"}`. Kodlar: `kopya_link`, `cok_benzer`,
`bulunamadi`, `gecersiz_url`, `ic_ag_engellendi`, `yetkisiz`.

**Sınırlar**: istek başına 30 sn; `/enrich` için dakikada 20 istek; gövde ≤ 64 KB.

---

## 5. Faz ve görevler

Biçim: her görevin **Neden**, **Adımlar**, **Kabul kriteri**, **Süre** alanı var.
🚦 = karar kapısı: proje sahibi karar vermeden geçilmez. "Proje sahibi" yazan adımları yürütücü yapmaz.

### M0 — Hazırlık ve kararlar (0,5 gün)

**M0.1 🚦 Barındırma ve Supabase koşulları**
- **Adımlar**:
  1. Proje sahibi: Supabase ücretsiz katmanında hareketsiz projelerin duraklatılma kuralını ve limitleri okur.
     Duraklatma sorun olursa API her gün bir hafif sorgu atarak projeyi canlı tutar (M2.6).
  2. Proje sahibi: VPS sağlayıcı ve planı seçer (öneri: 2 vCPU, 4 GB RAM, Avrupa bölgesi). SocialTunnel ile
     paylaşılacaksa ikisinin portları ve alan adları birlikte planlanır.
  3. Proje sahibi: alan adı seçer (ör. `galaxy-api.<alanadi>`); alan adı yoksa geçici olarak `<ip>.sslip.io`.
- **Kabul kriteri**: Seçilen VPS, alan adı ve Supabase projesi `api/README.md`'ye (gizli bilgi olmadan) yazılır.

**M0.2 Repo düzeni**
- **Adımlar**: `api/`, `mobile/` klasörleri; `CLAUDE.md` doküman sırasına bu dosya eklenir;
  `PLAN_ETKILESIM.md` K8 maddesine "M-K1 ile revize edildi" notu düşülür; `BACKLOG_GUNCEL.md`'ye Faz M eklenir.
- **Kabul kriteri**: `ruff check .` ve `pytest` yeşil; demo açılıyor.

### M1 — Katman ayrımı ve ONNX model (1–1,5 gün)

**M1.1 Kalan mantığı `app.py`'den çıkar (fable Görev 2'nin kalanı)**
- **Neden**: API, Streamlit import etmeden aynı mantığı çağırmalı.
- **Adımlar**:
  1. `src/data.py`: `COLUMNS`, CSV okuma/yazma (`ensure_recall_columns` ile), `get_unique_tags`.
  2. `src/engine.py`: `get_model()` (Streamlit'siz, `logging.warning` ile fallback), tag önerisi
     `suggest_tags(metin, mevcut_etiketler, encode_fn)`, recall eylemleri
     `apply_recall_action(satir, eylem, not_metni, bugun)` → güncellenecek alanlar sözlüğü.
  3. `app.py` bu fonksiyonları `@st.cache_*` sarmalayıcılarıyla çağırır. Davranış değişmez.
- **Kabul kriteri**: `python -I -c "import src.data, src.engine"` Streamlit kurulu olmayan ortamda çalışır;
  smoke test `exceptions: 0`; yeni fonksiyonlar için birim testleri var.

**M1.2 ONNX int8 encoder**
- **Adımlar**:
  1. `src/onnx_encoder.py`: `OnnxEncoder(model_dir).encode(texts) -> np.ndarray` — `tokenizers` ile
     tokenize (max 128 token), `onnxruntime` ile çalıştır, **attention mask'li mean pooling**, L2 normalize.
  2. Model dosyaları repoya girmez; ilk açılışta indirilir veya Docker imajına build sırasında konur.
  3. `scripts/onnx_parity.py`: torch modeli ile ONNX çıktısını aynı 200 Türkçe/İngilizce cümlede karşılaştırır.
- **Kabul kriteri**: Ortalama kosinüs(torch, onnx) ≥ 0.98, en düşük ≥ 0.95; `data.csv` üzerindeki 5 örnek
  sorguda ilk 3 sonuç sırası iki modelde aynı. Değilse int8 yerine fp32 ONNX kullanılır (~470 MB, RAM ~700 MB).
- **Sonuç (2026-12-14, CI)**: fp32 `onnx/model.onnx` torch ile birebir (ortalama ve en düşük kosinüs 1.0000, ilk 3 aynı).
  int8 `model_quint8_avx2` ortalama 0.9914 / en düşük 0.9763 ama ilk 3 sırası kaydı; bu yüzden **varsayılan fp32**.
  VPS en az 2 GB RAM olmalı. int8 istenirse `ONNX_FILE=onnx/model_quint8_avx2.onnx` ile açılır.
  CI'daki Docker ölçümü: API fp32 ile ~1.2 GB RAM (UMAP/numba ~200 MB, model ~470 MB). M3.3'teki "< 400 MB"
  hedefi fp32 ile tutmaz; 4 GB'lık VPS önerisi geçerli.
- **Not**: Streamlit demosu torch'la kalabilir. İstenirse ayrı bir görevde demo da ONNX'e geçer (Cloud'da RAM rahatlar).

### M2 — API (1,5–2 gün)

**M2.1 İskelet**: `api/main.py` (FastAPI), `api/deps.py` (token kontrolü, `hmac.compare_digest`),
`api/state.py` (bellekteki `df/emb/coords`), `api/requirements.txt` (`fastapi`, `uvicorn`, `onnxruntime`,
`tokenizers`, `supabase`, `python-dotenv`, `numpy`, `pandas`, `umap-learn`, `scikit-learn`, `requests`; sürümler `==` ile).

**M2.2 Depo katmanı**: `src/store.py` — `SupabaseStore` (P2.3 taslağıyla uyumlu) + testler için `MemoryStore`.
Okuma 1000'lik sayfalarla. Embedding `vector(384)` olarak yazılır/okunur.

**M2.3 Uçlar**: Bölüm 4'teki tablo. Yazan her uç bellekteki durumu ve Supabase'i birlikte günceller;
Supabase yazması başarısızsa bellek değişmez.

**M2.4 🔒 İç ağ engeli (`enrich.py`)** — mobilden önce **zorunlu**.
- **Neden**: API internete açık; `/enrich` sunucudan istek attığı için iç ağ adreslerine yönlendirilebilir.
- **Adımlar**: Yalnızca `http/https`; hostname çözülür, `ipaddress` ile private/loopback/link-local/reserved
  adresler reddedilir; yönlendirmeler (`allow_redirects=False` + elle en fazla 3 adım) her adımda aynı kontrolden
  geçer; yanıt boyutu ≤ 2 MB.
- **Kabul kriteri**: `127.0.0.1`, `localhost`, `10.x`, `169.254.169.254` ve bunlara yönlenen linkler
  `ic_ag_engellendi` döndürür; testler var. `BACKLOG_GUNCEL.md` 1b'deki açık madde kapanır.

**M2.5 Testler**: `tests/api/` — `httpx` + FastAPI `TestClient`, `MemoryStore` ve sahte deterministik encoder
(smoke testteki `--fake-model` mantığı). Token yoksa `401`, kopya linkte `409`, arama sıralaması, recall eylemleri.

**M2.6 Zamanlanmış işler**: Günde bir Supabase'e hafif sorgu (duraklatmayı önlemek için, M0.1'e göre);
kayıt sayısı son fit'ten %20 fazla değiştiyse gece UMAP yeniden fit.

**M2.7 CI**: `.github/workflows/ci.yml`'e `api` işi (yalnızca `api/**`, `src/**`, `tests/**` değişince):
`ruff` + `pytest tests/api`. Model indirilmez.

- **Kabul kriteri (M2)**: Lokalde `uvicorn api.main:app` açılır; `/docs` sayfasındaki tüm uçlar sahte modelle ve
  gerçek ONNX modelle çalışır; CI yeşil.

### M3 — Veri taşıma ve yayın (0,5–1 gün)

**M3.1 Supabase kurulumu**: P2.1 adımları + Bölüm 3'teki `alter` komutları. Proje sahibi anahtarları alır.

**M3.2 Taşıma**: `scripts/migrate_csv.py` (P2.2) — kişisel CSV → Supabase, `--dry-run` destekli; ardından
`scripts/backfill_embeddings.py` tüm satırlara ONNX embedding ve UMAP koordinatı yazar.
- **Kabul kriteri**: Supabase satır sayısı = CSV satır sayısı; boş `embedding` kalmaz.

**M3.3 Docker ve VPS**:
1. `api/Dockerfile` (python:3.12-slim, model build sırasında indirilir, root olmayan kullanıcı).
2. `deploy/docker-compose.yml`: `api` + `caddy` (otomatik HTTPS); `/data` kalıcı volume (UMAP durumu, log).
3. `deploy/README.md`: VPS'te kurulum adımları, `.env` örneği (değersiz), güncelleme komutu.
4. Proje sahibi: VPS'te `.env`'yi doldurur (`SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `API_TOKEN`).
5. VPS güvenliği: SSH yalnızca anahtarla, güvenlik duvarında yalnızca 22/80/443.
- **Kabul kriteri**: `https://<alan-adi>/health` telefondan `200`; token'sız `/bookmarks` → `401`;
  boşta RAM < 400 MB (`docker stats`).

**M3.4 Otomatik dağıtım (opsiyonel)**: `master`'a `api/**` push'unda GitHub Actions → GHCR imajı → VPS'te
`docker compose pull && up -d` (SSH anahtarı GitHub Secrets'ta). İlk sürümde elle dağıtım yeterli.

### M4 — Flutter uygulama (2–2,5 gün)

**M4.1 Proje kurulumu**: `mobile/` — Flutter stable, paket adı `com.arkintech.semanticgalaxy`
(kalıcı). Paketler: `dio`, `flutter_riverpod`, `go_router`, `flutter_secure_storage`,
`webview_flutter`, `receive_sharing_intent`, `url_launcher`, `cached_network_image`,
`flutter_local_notifications`, `shared_preferences`. Koyu tema, demo renkleri (`#0E1117`, `#ff4b4b`).

**M4.2 Ekranlar**

| Ekran | İçerik | API |
|---|---|---|
| **Ayarlar** (ilk açılış) | API adresi, token, bağlantıyı test et, bildirim saati | `/health` |
| **Ara** (ana sekme) | Arama kutusu (300 ms gecikmeli), etiket filtresi (AND/OR), alaka rozetleri, min. alaka kaydırıcısı, "Şanslıyım" | `/search`, `/bookmarks` |
| **Ekle** | Link yapıştır → önizleme (başlık, açıklama, görsel, etiket), "Tag öner", kopya/benzer uyarısı ve "Yine de kaydet" | `/enrich`, `/tags/suggest`, `POST /bookmarks` |
| **Bugün Hatırla** | 3 kart; Hatırladım / Not ekle / Arşivle; kısa açıklamalı kayıtta "Bu neydi?" vurgusu | `/recall/today`, `/recall/{id}/{eylem}` |
| **Galaksi** | WebView'de Three.js sahnesi; aramadaki sorgu "Sorgu Yıldızı" olarak gelir; yıldıza dokununca detay | `/galaxy?q=` |
| **Detay / Düzenle** | Kayıt, linki aç, en yakın 5 komşu, düzenle, arşivle | `/bookmarks/{id}`, `PATCH`, `DELETE` |

**M4.3 Paylaş menüsü (asıl kazanç)**: `receive_sharing_intent` ile Android'de `text/plain` paylaşımları alınır;
uygulama Ekle ekranını linkle açar ve `/enrich` önizlemesini otomatik getirir; tek dokunuşla kaydeder
(`kanal='mobil_paylas'`). Instagram/TikTok/YouTube/X uygulamalarından paylaşılan metinden URL ayıklanır.
- **Kabul kriteri**: Gerçek telefonda YouTube, Instagram, X ve Chrome'dan paylaşım → kayıt ≤ 3 dokunuş.

**M4.4 Galaksi köprüsü**:
1. `src/galaxy_3d.py`: iki parmakla yakınlaştırma (pointer olaylarında iki aktif pointer arası mesafe → kamera
   mesafesi), dokunmatikte hover etiketleri yerine dokunma, mobil için HUD sıkıştırma (`max-width: 600px`).
2. Yıldıza dokununca `window.GalaxyBridge?.postMessage(JSON.stringify({id}))` — WebView yoksa (Streamlit)
   hiçbir şey olmaz.
3. Flutter tarafı HTML'i `dio` ile token'lı çeker, `loadHtmlString` ile açar (token URL'ye yazılmaz).
- **Kabul kriteri**: Orta seviye Android telefonda 100 kayıtla akıcı döner; Streamlit demosundaki galaksi
  eskisi gibi çalışır (galaxy testleri yeşil).

**M4.5 Çevrimdışı ve hata durumu**: Son liste ve son "Bugün Hatırla" yerel önbellekte; ağ yokken liste ve
leksikal (başlık/etiket) arama çalışır, ekleme kuyruğa alınır ve bağlantı gelince gönderilir.
✅ Yapıldı: `mobile/lib/src/offline/`. Sıra açılışta, uygulama öne gelince ve "Şimdi gönder" ile gider;
aynı link zaten varsa kayıt düşülür, "çok benzer" uyarısında yine de kaydedilir (eklerken görülemedi),
diğer redler sırada hatasıyla bekler. Kayıt ayrıntısı da önbellekten açılır (komşular olmadan).

**M4.6 Günlük bildirim**: `flutter_local_notifications` ile kullanıcının seçtiği saatte (varsayılan 20:00,
Europe/Istanbul) "Bugün hatırlanacak 3 kayıt var" bildirimi; dokununca Bugün Hatırla açılır. Sunucu push'u yok.
✅ Yapıldı: `mobile/lib/src/notifications/daily_reminder.dart`, Ayarlar'da aç/kapa ve saat, varsayılan kapalı
(açınca izin istenir). Bildirim önceden kurulduğu için kayıt sayısı metinde yok: "Eski kayıtlarından birkaçı
seni bekliyor." Tam zamanlı alarm izni istenmez, Android birkaç dakika kaydırabilir. Saat dilimi telefondan.

**M4.8 Instagram'dan toplu aktarma ve otomatik kategori** ✅ (commit be79e87, kategori 27 Aralık): veri dosyası telefonda okunur, `POST /bookmarks/bulk` ile
40'arlık partiler gider; ayrıntı `mobile/README.md`. Gerçek dışa aktarma dosyasıyla ve telefonda deneme bekliyor
*(proje sahibi)*.

**M4.7 Testler ve CI**: Widget testleri (Ara, Ekle akışı sahte API ile); `mobile/**` değişince CI'da
`flutter analyze` + `flutter test`.

### M5 — Cihaz testi ve sürüm (0,5 gün)

**M5.1 Proje sahibi: cihaz testi** (Pixel üzerinde): kontrol listesi — ilk kurulum, paylaş menüsü (4 uygulama),
arama, Bugün Hatırla eylemleri, galaksi dokunma/yakınlaştırma, çevrimdışı ekleme kuyruğu, bildirim.

**M5.2 Dağıtım**: v1 kişisel kullanım için imzalı APK, telefona elle kurulur. GitHub Releases'a konacaksa
herkes indirebilir; bu yüzden APK'ye API adresi veya token gömülmez, ikisi de Ayarlar'dan girilir.
İmza anahtarı repoya girmez.

**M5.3 🚦 Play Store**: Proje sahibi karar verir. İşletme Play hesabı D-U-N-S beklediği için ilk aşamada
mağaza yok. Mağazaya çıkılacaksa gizlilik politikası (stüdyo sitesi), veri güvenliği formu ve çok kullanıcı
(M-K6 v2) gerekir.

### M6 — Dokümantasyon (0,25 gün)
- README'ye "📱 Mobil" bölümü ve ekran görüntüleri; `CLAUDE.md` mimari bölümüne `api/` ve `mobile/`;
  `BACKLOG_GUNCEL.md` güncellemesi; sürüm `1.0.0`.

---

## 6. Süre ve sıra

| Faz | İş | Süre | Bağımlılık |
|---|---|---|---|
| M0 | Kararlar, repo düzeni | 0,5 gün | — |
| M1 | Katman ayrımı + ONNX | 1–1,5 gün | M0 |
| M2 | API + iç ağ engeli + testler | 1,5–2 gün | M1 |
| M3 | Supabase, taşıma, VPS | 0,5–1 gün | M2, M0.1 kararları |
| M4 | Flutter uygulama | 2–2,5 gün | M2 (M3 olmadan lokal API ile başlanabilir) |
| M5 | Cihaz testi, APK | 0,5 gün | M3, M4 |
| M6 | Dokümantasyon | 0,25 gün | M5 |

**Toplam**: ~6–8 gün (M4, M2 bittikten sonra M3 ile paralel yürütülebilir → takvimde ~5–7 gün).

---

## 7. Riskler

| Risk | Etki | Önlem |
|---|---|---|
| int8 ONNX skorları torch'tan sapar | Arama sıralaması değişir | M1.2 parity eşikleri; tutmazsa fp32 ONNX |
| Supabase ücretsiz projesi duraklar | API veriye erişemez | M2.6 günlük canlı tutma; M0.1'de koşul kontrolü |
| `/enrich` üzerinden iç ağa istek (SSRF) | VPS ve iç servisler açığa çıkar | M2.4 mobilden önce zorunlu |
| Token sızması | Kişisel veri okunur | Token yalnızca secure storage'da; döndürmek için `.env` değişir ve API yeniden başlar |
| Instagram/X paylaşımında metin yok | Boş kayıt | Bugün Hatırla "Bu neydi?" akışı (K6 aynen geçerli: oturum/çerez/scraping yok) |
| Repo herkese açık | Plan ve kod görünür | Gizli bilgi yalnızca `.env` / secure storage; APK'de adres/token yok |
| UMAP `transform` ile yeni noktalar zamanla dağılır | Galaksi düzeni bozulur | M2.6 gece yeniden fit + Ayarlar'da "Yeniden hizala" |

---

## 8. İlk adım

M0.1 kararları (VPS, alan adı, Supabase koşulları) proje sahibinden gelene kadar M1 (katman ayrımı + ONNX
parity) beklemeden başlayabilir; altyapı gerektirmez ve demoyu bozmaz.
