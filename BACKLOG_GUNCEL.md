# 📌 Semantic Galaxy — Güncel Durum & Eylem Backlog'u

> **Amaç**: Aktif bugfix/optimizasyon turunu, bekleyen kararları ve mimari/ürün backlog'unu tek yerde izlemek.
> **Referanslar**: `fable.md` (Görev 1–8) · `PLAN_ETKILESIM.md` (Faz 1–4; `P1.1`–`P1.3` ✅ tamamlandı)
> **Durum kuralı**: Bölüm 1'deki maddeler `app.py` ve `pytest` doğrulaması tamamlandıktan sonra `✅` ile işaretlenecektir.

---

## 1. Kritik Bugfix & Optimizasyon Listesi (Bu Turda Uygulandı ✅)

- [x] **CSV Yedekleme & Rerun Döngüsü Fix** ✅: İndirilen CSV'nin yalnızca `COLUMNS` şemasıyla dışa aktarılması; yüklenen CSV'nin `file_uploader` değişiminde otomatik sonsuz rerun tetiklemesi yerine kontrollü `"📤 Yedeği Uygula"` butonuyla uygulanması.
- [x] **`Baslik` Embedding Desteği** ✅: Embedding metnine (`build_embedding_texts`) `Baslik` kolonunun eklenmesi (`Baslik. Aciklama. Etiketler: Tags`).
- [x] **Küçük Veri Seti UMAP Çökmesi & Metrik Fix** ✅: `N < 5` iken PCA/sıfır fallback ile çökmenin önlenmesi; `N >= 5` iken `metric="cosine"` kullanımı ve DataFrame in-place mutasyonunun kaldırılması.
- [x] **Gerçek Alaka Rozeti & Min-Max Yanılgısı Fix** ✅: Alakasız sonuçları %100 gösteren min-max bar normalizasyonunun kaldırılıp doğrudan kosinüs/hibrit skor (`🟢 Çok İlgili`, `🟡 İlgili`, `⚪ Zayıf`) ve isteğe bağlı eşik filtresi eklenmesi.
- [x] **Plotly 3D Tema & Parametre Fix** ✅: `theme=None`, derin uzay arka plan rengi (`#0E1117`), etkisiz `size_max=15` parametresinin temizlenmesi.
- [x] **Tag, Stopword, Link ve Şanslıyım Düzeltmeleri** ✅:
  - [x] `clean_tags`: boş parça filtreleme (`"ai, , ses"` → `"ai, ses"`) ve Türkçe `İ` lower düzeltmesi.
  - [x] `load_stopwords`: `#` yorum satırı ve boş satırların elenmesi, temel İngilizce stopword'lerin eklenmesi.
  - [x] `data.csv` & güvenli link render'ı: `#` / şemasız / tehlikeli URL'lerin filtrelenmesi, `Gemini AI` satırındaki kırık URL ve fazla `\n` temizliği.
  - [x] Şanslıyım seçiminin yeni manuel aramada sıfırlanması.
- [x] **Gizli Sekme & Cache Optimizasyonları** ✅:
  - [x] `load_data()` önbellekleme + yazma noktalarında `load_data.clear()`.
  - [x] Tab 2 (Three.js galaksi HTML'i) ve Tab 4 (analiz verisi + WordCloud görseli) çıktılarının `@st.cache_data` ile önbelleğe alınması.
  - [x] `matplotlib` bağımlılığının ve `pyplot` figür üretiminin kaldırılması (`WordCloud.to_array()` + `st.image`).
  - [x] `"✨ Tag Öner"` için etiket vektör önbelleği (`get_tag_vectors`) + güvenli `on_click` callback.
- [x] **Artımlı Embedding & Sabit UMAP Haritası** ✅:
  - [x] `src/vector_store.py` ile metin bazlı SHA-256 disk/RAM önbelleği (yalnızca yeni/değişen kayıtların encode edilmesi).
  - [x] Fit edilmiş UMAP modeli üzerinden yeni noktalar için `.transform()` (mevcut noktaların konumlarının korunması + `"🔄 Galaksiyi Yeniden Hizala"` butonu).
- [x] **Hibrit Arama (Semantik + Lexical Boost)** ✅:
  - [x] `src/search_core.py` içinde başlık/etiket/açıklama kelime eşleşme skoru ile semantik kosinüs skorunun birleştirilmesi.
- [x] **Sürüm Sabitleme** ✅: `requirements.txt` içinde `sentence-transformers==5.1.2` ve `wordcloud==1.9.4` sabitlemesi, `matplotlib` çıkarılması.

---

## 1b. Aralık 2026 Turu ✅
- [x] **Leksikal skor tam kelime eşleşmesi** ✅ (commit cc1d716): "ai" sorgusu artık "Detail" içinde eşleşmiyor.
- [x] **Embedding önbelleği budama** ✅ (commit fe044a8): Silinen/düzenlenen kayıtların vektörleri ve 3D koordinatları önbellekten atılıyor.
- [x] **Bağımlılık yükseltmesi** ✅ (commit e48b107): Streamlit 1.65, sentence-transformers 6.3, umap-learn 0.6, NumPy 2; eski sabitlemeler temiz kurulumda çalışmıyordu (pyarrow ↔ NumPy 1.26).
- [x] **İç ağ adreslerine istek engeli (`enrich.py`)** ✅: `is_public_url` + elle izlenen yönlendirmeler (PLAN_MOBIL M2.4).

## 2. Görselleştirme Kararı (Seçenek B Uygulandı ✅)

- **Seçenek A — Gelişmiş Kozmik Plotly + Yön Vektörleri / Takımyıldız Toggle**: *(Seçilmedi)*
- [x] **Seçenek B — Gömülü Hafif Three.js Galaksi + Yön Vektörleri + Kamera Uçuşu** ✅:
  - Yerel offline paket (`src/assets/three.min.js`, r147 UMD) ve saf Python HTML/veri üreticisi (`src/galaxy_3d.py`) eklendi.
  - Ağır `UnrealBloomPass` olmadan tek `THREE.Points` + `ShaderMaterial` parlayan yıldızlar ve 450 arka plan yıldız tozu ile 60 FPS WebGL sahnesi kuruldu.
  - HUD üzerinde 3 anlık görünüm modu (**🌌 Takımyıldız**, **🧭 Yön Vektörleri**, **✨ Karma**), galaksi içi arama + kübik kamera uçuşu (`flyTo`), çakışma önlemeli yüzen etiketler, tıklanabilir kategori lejandı, sağ detay kartı + **En Yakın Semantik Komşular** ve Tab 1 aramasından beslenen **Sorgu Yıldızı (`query_beacon`)** eklendi.
  - Gizli sekme `ResizeObserver` desteği sağlandı ve `screenshots/` altındaki tüm ekran görüntüleri güncellendi (`03b_galaxy_vectors.png` dahil).

---

## 3. Mimari Geliştirmeler & Sonraki Özellikler Backlog'u

### Güvenlik, Mimari & CI (`fable.md` Görev 1–3)
- [x] ~~**Canlı demo yönetici parolası (`fable.md` Görev 1)**~~ *(İptal — Kullanıcı kararıyla şifre eklenmeyecek)*
- [ ] **Tam katman ayrımı (`fable.md` Görev 2)**: Veri ve ML iş mantığının `src/data.py` + `src/engine.py` modüllerine ayrılması; `app.py` içinde yalnızca Streamlit UI ve `@st.cache_*` sarmalayıcılarının bırakılması.
- [x] **GitHub Actions CI (`fable.md` Görev 3)** ✅ (commit 281b4f5): `.github/workflows/ci.yml` ve `requirements-dev.txt` ile `ruff` + `pytest` çalıştırılması (ağır ML kurulumu olmadan saf mantık testleri). Ek olarak `smoke` işi gerçek modelle `scripts/smoke_test.py` çalıştırır; Python 3.10 ve 3.12.

### Çok Kanallı Yakalama & Veri Katmanı (`PLAN_ETKILESIM.md` Faz 2–4)
- [ ] **Paylaşılan kalıcı veritabanı (`PLAN_ETKILESIM.md` Faz 2, `P2.1`–`P2.3`, K4–K5)**: Supabase / Postgres katmanı (`src/store.py`, `src/inbox.py`); `DATA_BACKEND` anahtarı ile herkese açık demoda `data.csv` korunurken kişisel verinin ayrılması *(Faz 2 yapılacaksa `fable.md` Görev 4 yerel SQLite adımı atlanır)*.
- [ ] **Telegram Botu (`PLAN_ETKILESIM.md` Faz 2, `P2.4`–`P2.5`)**: Telefondan saniyeler içinde paylaş → kaydet + anında hafif link zenginleştirme (`bot/main.py`).
- [ ] **Günlük/akşam hatırlatma döngüsü (`PLAN_ETKILESIM.md` Faz 3, `P3.1`–`P3.3`)** — web tarafı ✅ (commit 99ace1f), bot tarafı (`bot/recall_jobs.py`) bekliyor: Eksik notlar için `"Bu neydi?"` tamamlama akışı ve günlük hatırlatma (`src/recall.py`, `bot/recall_jobs.py`, `"🧠 Bugün Hatırla"`).
- [ ] **Toplu içe aktarma (`PLAN_ETKILESIM.md` Faz 4, `P4.1`–`P4.2`)**: Instagram kaydedilenler ✅ mobil uygulamada (commit be79e87), açıklamadan otomatik kategoriyle (`src/categories.py`), gerçek dosyayla deneme bekliyor *(proje sahibi)*. Tarayıcı yer imleri (HTML/JSON) yapılmadı.

### Mobil Sürüm (`PLAN_MOBIL.md`, Faz M)
- [ ] **M0 Kararlar**: VPS, alan adı ve Supabase ücretsiz katman koşulları *(proje sahibi)*.
- [x] **M1 Katman ayrımı + ONNX encoder** ✅: `src/data.py`, `src/engine.py`, `src/onnx_encoder.py`; CI karşılaştırmasında fp32 torch ile birebir, int8 sırayı kaydırdığı için varsayılan fp32.
- [x] **M2 FastAPI (`api/`)** ✅: arama, kayıt, Bugün Hatırla, galaksi uçları, `src/store.py` (CSV/Supabase); `enrich.py` iç ağ engeli.
- [ ] **M3 Supabase taşıma + VPS yayını**: dosyalar hazır (`api/Dockerfile`, `deploy/`, `supabase/schema.sql`, `scripts/migrate_csv.py`); VPS'e kurulum M0 kararlarını bekliyor *(proje sahibi)*.
- [ ] **M4 Flutter uygulama (`mobile/`)**: paylaş menüsü, arama, ekleme, Bugün Hatırla, WebView galaksi. Galaksi köprüsü (`GalaxyBridge`, pinch) ✅. Uygulama, çevrimdışı önbellek + ekleme sırası (M4.5) ve günlük hatırlatma (M4.6) kodda, CI'da APK derleniyor ✅; cihaz testi bekliyor *(proje sahibi)*.
- [ ] **M5 Cihaz testi + APK**, **M6 Dokümantasyon**.
- Not: Telegram botu (P2.4–P2.5) M-K1 ile yapılmayacak.

### Ürün & Galaksi Etkileşim Özellikleri (Sonraki Adımlar)
- [ ] **Kart küçük resimleri, kaynak filtresi & geriye dönük doldurma (`PLAN_ETKILESIM.md` `P1.4`–`P1.5`)**: Kart önizlemeleri, kaynak bazlı filtre, galakside tekil ana etiket/kaynak renklendirmesi (`fable.md` Görev 6'yı kapsar) ve eski kayıtların linkten tamamlanması.
- [x] **Arama ↔ Galaksi senkronizasyonu** ✅: Tab 1'deki aktif sorgu `src/galaxy_3d.py` içinde `"Sorgu Yıldızı"` (`query_beacon`) olarak konumlanıp Top-3 sonuca lazer bağı çekiyor.
- [x] **Yıldıza tıklama → Detay & En Yakın Semantik Komşular paneli** ✅: Three.js HUD içindeki sağ detay kartında içerik önizlemesi, güvenli URL ve tıklanabilir semantik komşu uçuşları eklendi *(Telegram/harici DB entegrasyonu için `PLAN_ETKILESIM.md` Faz 5 devam edecek)*.
- [ ] **Otomatik kümeleme & bölge isimlendirme**: HDBSCAN/KMeans ile kümelerin çıkarılması ve haritada otomatik bölge etiketleme.
- [x] **Kopya (Duplicate) URL & yüksek benzerlik (`≥ 0.90`) uyarısı** ✅ (commit 2829c1d): Kayıt ekleme sırasında aynı URL veya çok yüksek semantik benzerlik için erken uyarı.

### Repo & Dokümantasyon Hijyeni
- [ ] **Eski/çakışan `.md` plan dosyalarının arşivlenmesi**: Kök dizindeki eski plan/bağlam dosyalarının (`FUTURE_VISION.md`, `FUTURISTIC_UPDATES_2025.md`, `IMPLEMENTATION_PLAN.md`, `RoadmapAlternative2025.md`, `TASK_PROGRESS.md`, `modelkullanımıneden.md`, `PROJECT_CONTEXT.txt`) `docs/archive/` altına toplanması.
- [ ] **README güncellemesi & iki dilli yapı (`fable.md` Görev 8)**: `README.md` içindeki sürüm/model boyutu bilgilerinin (`~470MB`) güncellenmesi; İngilizce `README.md` + Türkçe `README.tr.md` yapısına geçilmesi.
- [ ] **Yetim `__pycache__` temizliği**: Repoda gereksiz kalmış `__pycache__` kalıntılarının temizlenmesi.
