# 🌌 Semantic Galaxy

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://sematicgalaxycontext-ysbtyhl4rqg7ijsja43fs4.streamlit.app/)

> ⚠️ **Demo notu**: Streamlit Cloud'un dosya sistemi geçicidir — canlı demoda eklenen/silinen kayıtlar uygulama yeniden başladığında repo'daki `data.csv`'ye döner. Kalıcı kullanım için projeyi lokal çalıştırın.
![Version](https://img.shields.io/badge/version-0.9.0-blue)
![Python](https://img.shields.io/badge/python-3.10–3.13-green)
[![CI](https://github.com/erkinavcii/SemanticGalaxyContext/actions/workflows/ci.yml/badge.svg)](https://github.com/erkinavcii/SemanticGalaxyContext/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-green)

> 3D semantik bookmark görselleştirme ve akıllı arama sistemi.

**Semantic Galaxy**, kaydettiğin içerikleri makine öğrenmesi ile analiz edip 3D uzayda görselleştiren, tag'ler ve semantik arama ile erişim sağlayan yeni nesil kişisel bilgi yönetim sistemidir.

![Ana Ekran](screenshots/01_main_search.png)

### 📸 Özellik Galerisi

<details>
<summary>🔍 Akıllı Arama & Şanslıyım Butonu</summary>

![Şanslıyım Özelliği](screenshots/02_lucky_button.png)
*Rastgele bookmark keşfi ve semantik benzer sonuçlar*
</details>

<details>
<summary>🌌 3D Semantik Galaksi (Three.js — Takımyıldız & Yön Vektörleri)</summary>

![3D Görselleştirme — Takımyıldız](screenshots/03_galaxy_3d.png)
![3D Görselleştirme — Yön Vektörleri](screenshots/03b_galaxy_vectors.png)
*Hafif Three.js WebGL sahnesi: Takımyıldız, Yön Vektörleri ve Karma modları, kamera uçuşu ve semantik komşu kartı*
</details>

<details>
<summary>🛠️ Veri Yönetimi (CRUD)</summary>

![Veri Editörü](screenshots/04_data_management.png)
*Excel-like editing, checkbox ile toplu silme*
</details>

<details>
<summary>☁️ Analytics & Word Cloud</summary>

![Analiz Grafikleri](screenshots/05_analytics.png)
*Word Cloud, Pie Chart, Bar Chart - Türkçe stopwords ile*
</details>

---

## 🎯 Problem & Çözüm

**Sorun**: Sosyal medyada ilginç içerikler buluyorsun, kaydediyorsun, zamanla yüzlerce kayıt birikiyor ama bulamıyorsun.

**Çözüm**: Semantic Galaxy içeriklerini **anlar**, **ilişkilenir** ve **görselleştirir**.

---

## ✨ Özellikler

### 🔍 Akıllı Arama
- ✅ **Hibrit arama**: Çok dilli semantik kosinüs benzerliği + `Baslik` / `Tags` / `Aciklama` leksikal desteği (tam kelime eşleşmesi; "ai" sorgusu "Detail" kelimesini eşlemez)
- ✅ **Tag filtresi**: Multi-select, AND/OR logic toggle
- ✅ **Alaka rozetleri & eşik**: Gerçek skora dayalı `🟢 Çok İlgili` / `🟡 İlgili` / `⚪ Zayıf` rozetleri ve minimum alaka filtresi
- ✅ **Linkten otomatik doldurma**: YouTube, X, TikTok, Spotify, GitHub, Reddit ve OpenGraph sayfalarından başlık/açıklama/görsel/etiket çekme

### 🧠 Bugün Hatırla
- ✅ **Günlük 3 kayıt**: Uzun süredir görülmeyen ve az hatırlanan kayıtlar öne çıkar; açıklaması kısa olan bir kayıt ilk sırada gelir
- ✅ **Hatırladım / Not ekle / Arşivle**: Hatırlanan kayıt daha seyrek sorulur, not açıklamaya eklenir, arşivlenen kayıt listeden gizlenir
- ✅ **Gün içinde sabit seçim**: Sayfa yenilense de aynı gün aynı kayıtlar gelir

### 🌌 Görselleştirme
- ✅ **Hafif Three.js 3D Galaksi (WebGL)**: Offline/CDN-bağımsız `three.min.js` + tek shader draw-call ile parlayan yıldızlar
- ✅ **3 Görünüm Modu**: `🌌 Takımyıldız` (384D komşuluk çizgileri), `🧭 Yön Vektörleri` (merkezden yön okları + referans küresi), `✨ Karma`
- ✅ **Kamera uçuşu & detay kartı**: Tıklanan yıldıza veya semantik komşusuna yumuşak kamera uçuşu (`fly-to`), tıklanabilir kategori lejandı ve Sorgu Yıldızı

### ☁️ İleri Seviye Analitik
- ✅ **Word Cloud**: Tag ve açıklama analizi (`matplotlib`'siz hızlı `st.image` çıktısı)
- ✅ **Pie Chart**: Top 10 dağılımı (donut style)
- ✅ **Bar Chart**: Frekans sıralaması
- ✅ **Stop Words**: Türkçe + temel İngilizce etkisiz kelime filtresi
- ✅ **Kaynak seçimi**: "Etiketler" veya "Açıklamalar" analizi

### 🛠️ Veri Yönetimi
- ✅ **Excel-like editing**: Inline düzenleme (st.data_editor)
- ✅ **Checkbox silme**: Toplu satır silme + toast notifications
- ✅ **Auto-refresh**: st.rerun() ile otomatik güncelleme
- ✅ **Tag normalizasyonu**: Otomatik clean, sort, deduplicate
- ✅ **Validasyon**: NaN handling, boş değer kontrolü
- ✅ **Aynı kayıt kontrolü**: Aynı link ikinci kez kaydedilmez; çok benzer içerikte uyarı verilir, istersen yine de kaydedersin
- ✅ **Arşiv**: `Durum` kolonu (`hazir` / `arsiv`), kenar çubuğunda arşivdekileri gösterme seçeneği

### 🧠 ML Pipeline
- ✅ **sentence-transformers**: paraphrase-multilingual-MiniLM-L12-v2 model (384D, Türkçe destekli)
- ✅ **Başlık + İçerik + Tag embedding**: Başlık, açıklama ve etiketler birlikte encode edilir
- ✅ **Artımlı önbellek**: Yalnızca yeni/değişen kayıtlar encode edilir; mevcut harita noktalarının konumları korunur; silinen kayıtların vektörleri önbellekten atılır
- ✅ **UMAP & PCA fallback**: 384D → 3D kosinüs UMAP (`N<5` için güvenli PCA fallback)

---

## 🛠️ Teknoloji

```
Backend: Python 3.10–3.13 (önerilen 3.12), pandas, scikit-learn
ML/NLP: sentence-transformers 6, UMAP 0.6
Frontend: Streamlit 1.65, Three.js r147 (3D galaksi, WebGL), Plotly (yalnızca analiz grafikleri)
Analytics: WordCloud
Storage: CSV (lightweight, portable)
CI: GitHub Actions (ruff, pytest, uygulama smoke testi)
```

---

## 🚀 Kurulum

### Hızlı Başlangıç

```bash
# 1. Clone
git clone https://github.com/erkinavcii/SemanticGalaxyContext.git
cd SemanticGalaxyContext

# 2. Virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # macOS/Linux

# 3. Dependencies
pip install -r requirements.txt

# 4. Run
streamlit run app.py

# 5. Open browser
http://localhost:8501
```

### Test

```bash
pip install -r requirements-dev.txt
ruff check .
pytest tests/ -v
python scripts/smoke_test.py --fake-model   # modeli indirmeden uygulamayı uçtan uca çalıştırır
```

### Gereksinimler
- Python 3.10–3.13 (önerilen 3.12)
- 4GB RAM
- İnternet (ilk çalıştırmada çok dilli model indirimi, ~470MB)

---

## 📖 Kullanım

### 1. İçerik Ekleme (Sidebar)
```
Başlık: AI Ses Değiştirici
Link: https://elevenlabs.io
Açıklama: Yapay zeka ile ses kopyalama ve text-to-speech
Etiketler: ai, ses, tool
```

### 2. Bugün Hatırla (Tab 1, üstte)
- Günün 3 kaydına bak: hatırlıyorsan **✅ Hatırladım**, ne olduğunu unuttuysan kısa not yazıp **✏️ Not ekle**, artık gerekmiyorsa **🗄️ Arşivle**

### 3. Arama & Filtreleme (Tab 1)
**Tag Filtresi:**
- Etiket seç: ["ai", "ses"]
- AND/OR toggle: ☐ "Tüm etiketleri içerenleri getir"

**Semantik Arama:**
- Sorgu: "müzik yapan programlar"
- Sistem: "music", "audio", "production" içeren tüm benzer içerikler

### 4. 3D Galaksi (Tab 2)
- `Takımyıldız`, `Yön Vektörleri` ve `Karma` modları arasında tek tıkla geçiş
- Yıldıza veya HUD aramasına tıklayarak yumuşak kamera uçuşu (`fly-to`) ve En Yakın Semantik Komşular inceleme
- Kategori lejandına tıklayarak ilgili kümeyi vurgulama

### 5. Analitik (Tab 4)
**Kaynak Seçimi:**
- 🔘 Etiketler: Genel kategorilere bak
- 🔘 Açıklamalar: İçerik detaylarına in

**Görselleştirmeler:**
- 🥧 Pie Chart: Dağılım yüzde
- 📊 Bar Chart: Frekans sıralaması
- ☁️ Word Cloud: Kelime bulutu (stop words temiz)

### 6. Veri Yönetimi (Tab 3)
- Tabloda direkt düzenle
- "Sil" checkbox'ı işaretle
- "Kaydet" → otomatik refresh

---

## 📊 Veri Modeli

### CSV Format
```csv
Baslik,Link,Aciklama,Tags,EklenmeTarihi,SonGosterim,HatirlamaSayisi,Durum
"ElevenLabs","https://elevenlabs.io","AI sesklonlama","ai, ses, tool","2026-01-05","2026-12-14",2,"hazir"
"Midjourney","#","Metinden görsel AI","ai, görsel, sanat","2026-01-07","",0,"arsiv"
```

> Eski dosyalarda `SonGosterim`, `HatirlamaSayisi`, `Durum` kolonları yoksa uygulama varsayılanlarla doldurur.

> **Not**: `x, y, z` koordinatları runtime'da hesaplanır, CSV'ye kaydedilmez.

---

## 🎨 Kullanım Senaryoları

### Senaryo 1: "Buna benzer ne var?"
**Durum**: "AI ses aracı" eklemişsin, benzerlerini istiyorsun.

**Çözüm**:
1. **Tab 2** (3D Galaksi) → "AI Ses" noktasının yakınındaki noktalar
2. veya **Tab 1** (Arama) → "ses değiştirme ai"

### Senaryo 2: "AI + Video kombinasyonu"
**Durum**: Hem AI hem video tag'li araçları görmek istiyorsun.

**Çözüm**:
1. Sidebar → Tag filtresi: ["ai", "video"]
2. AND toggle → ☑ (her ikisi de olsun)
3. **Tab 2** → Sadece ikisini de içeren noktalar

### Senaryo 3: "Beynim ne hakkında dolu?"
**Durum**: Genel dağılımı görmek istiyorsun.

**Çözüm**:
1. **Tab 4** (Analitik)
2. Kaynak: 🔘 Etiketler
3. Pie Chart: "%40 AI, %25 Tasarımım, %15 Video" gibi

---

## 🔧 Özelleştirme

### Stop Words Listesi
`stopwords.txt` dosyasına ekle/çıkar:
```
ve
ile
bir
bu
...
```

### Embedding Modeli Değiştir
```python
# app.py (load_model içinde) — varsayılan: çok dilli, Türkçe destekli
model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')

# Sadece İngilizce veri için daha hafif alternatif:
model = SentenceTransformer('all-MiniLM-L6-v2')
```

### UMAP Parametreleri
```python
# src/vector_store.py (project_3d_coordinates)
n_neighbors = min(15, max(2, n_items - 1))  # Komşuluk boyutu
UMAP(n_components=3, metric="cosine", random_state=42, compatibility_layout=True)
```

---

## 📈 Performans

| İşlem | Süre (100 veri) | Notlar |
|-------|-----------------|--------|
| Embedding | ~1 saniye | İlk çalıştırmada model indirimi |
| UMAP | ~0.5 saniye | Veri artınca artar |
| Render | ~0.2 saniye | Browser tarafında |
|**Toplam** | **~2 saniye** | Yeni veri ekleme |

**Caching**: Streamlit `@st.cache_resource` otomatik

---

## 🗺️ Roadmap

### ✅ Tamamlanan (v0.9)
- [x] 🧠 Bugün Hatırla döngüsü (Hatırladım / Not ekle / Arşivle)
- [x] Aynı link ve çok benzer kayıt kontrolü
- [x] Tam kelime eşleşmeli leksikal skor
- [x] Silinen kayıtları budayan embedding önbelleği
- [x] GitHub Actions CI (ruff, pytest, smoke test)
- [x] Streamlit 1.65, sentence-transformers 6, NumPy 2'ye yükseltme

### ✅ Tamamlanan (v0.6–v0.8)
- [x] Three.js 3D galaksi, kamera uçuşu, semantik komşular
- [x] Semantik arama & tag filtresi
- [x] AND/OR logic
- [x] Word cloud & analytics
- [x] Stop words sistemi
- [x] Checkbox delete
- [x] Auto-refresh
- [x] Tag normalizasyonu

### 🔜 Sırada (v0.7)
- [ ] N-Grams analizi (bigrams, trigrams)
- [ ] Export/Import (CSV, JSON)
- [ ] Description word cloud
- [ ] Tag consistency checker

### 🔮 Gelecek (v1.0)
- [ ] LLM chat integration (RAG)
- [ ] Verb extraction (eylem analizi)
- [ ] Co-occurrence network
- [ ] Sentiment analysis

---

## 🤝 Katkıda Bulunma

Öneri/hata için GitHub Issues kullan.

---

## 📝 Lisans

[MIT License](LICENSE) — © 2025-2026 Ali Erkin Avcı

Telif bildirimini koruduğun sürece kişisel ve ticari olarak özgürce kullanabilir, değiştirebilir ve dağıtabilirsin.

---

## 🙏 Teşekkür

- [sentence-transformers](https://www.sbert.net/)
- [UMAP](https://umap-learn.readthedocs.io/)
- [Streamlit](https://streamlit.io/)
- [Three.js](https://threejs.org/)
- [Plotly](https://plotly.com/)
- [WordCloud](https://github.com/amueller/word_cloud)

---

<div align="center">

**v0.9.0** 🚀

[Demo](https://sematicgalaxycontext-ysbtyhl4rqg7ijsja43fs4.streamlit.app/) | [Plan](PLAN_ETKILESIM.md) | [Issues](https://github.com/erkinavcii/SemanticGalaxyContext/issues)

</div>
