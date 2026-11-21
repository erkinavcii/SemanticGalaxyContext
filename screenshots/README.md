# 📸 Semantic Galaxy - Ekran Görüntüleri

> **Güncel durum**: Three.js 3B Semantik Galaksi + Hibrit Arama + Artımlı Embedding  
> **Kaynak**: Canlı Streamlit uygulamasından güncellenmiş ekran görüntüleri

## 🎯 Uygulama Özellikleri

### 1️⃣ Ana Arama Ekranı
![Ana Arama](01_main_search.png)

**Özellikler:**
- Hibrit semantik + leksikal arama (`Baslik` + `Aciklama` + `Tags`)
- Gerçek kosinüs/hibrit skora dayalı alaka rozetleri (`🟢 Çok İlgili`, `🟡 İlgili`, `⚪ Zayıf`) ve minimum alaka eşiği kaydırıcısı
- Sidebar'da `🔗 Linkten Doldur`, `✨ Tag Öner` ve `AND/OR` etiket filtresi

---

### 2️⃣ "Kendimi Şanslı Hissediyorum" Butonu
![Şanslı Buton](02_lucky_button.png)

**Özellikler:**
- Rastgele bookmark keşfi (`🎲 Şanslıyım`)
- Seçilen kaydın başlığını arama kutusuna yerleştirip açıklamasından semantik olarak en benzer kayıtları getirir
- Manuel yeni arama yapıldığında otomatik sıfırlanır

---

### 3️⃣ 3D Semantik Galaksi (Takımyıldız & Yön Vektörleri)
![3D Galaksi — Takımyıldız](03_galaxy_3d.png)

![3D Galaksi — Yön Vektörleri ve Yıldız Detayı](03b_galaxy_vectors.png)

**Özellikler:**
- **Hafif Three.js (WebGL)** sahnesi (`src/assets/three.min.js`, CDN-bağımsız/offline)
- **3 anlık görünüm modu**: `🌌 Takımyıldız` (384D semantik komşu bağları), `🧭 Yön Vektörleri` (merkezden uzanan vektör ışınları + 3B ok uçları + referans küresi), `✨ Karma`
- **Yumuşak kamera uçuşu (`fly-to`)**: Yıldıza veya sağdaki **En Yakın Semantik Komşular** listesindeki bir komşuya tıklandığında kamera hedefe süzülür
- **Akıllı HUD**: Galaksi içi anlık arama, tıklanabilir kategori lejandı, çakışma önlemeli yüzen etiketler, Tab 1 aramasından beslenen Sorgu Yıldızı

**Teknik:**
- `SentenceTransformer` (`paraphrase-multilingual-MiniLM-L12-v2`, 384D)
- Artımlı embedding önbelleği (`.cache/embeddings_cache.npz`) + sabit UMAP (`n>=5`, `metric="cosine"`) / PCA (`n<5`) 3B projeksiyon
- Tek `ShaderMaterial` `Points` draw-call ile 60 FPS yıldız parıltısı (ağır post-processing BloomPass olmadan)

---

### 4️⃣ Veri Yönetimi (CRUD)
![Veri Yönetimi](04_data_management.png)

**Özellikler:**
- Excel-like `st.data_editor` (`st.form` ile son hücre kaybı olmadan toplu kayıt)
- Checkbox ile toplu/tekli silme, otomatik tag normalizasyonu (`clean_tags`), boş değer doğrulaması

---

### 5️⃣ Analiz & Word Cloud
![Analytics](05_analytics.png)

**Özellikler:**
- Word Cloud (`Etiketler` veya `Açıklamalar` kaynağı) — `matplotlib` bağımlılığı olmadan doğrudan `st.image` ile dark-mode render
- Türkçe + temel İngilizce stopword temizliği
- Top 10 Donut Pie Chart & Horizontal Bar Chart (Plotly dark mode)

---

## 🚀 Kullanılan Teknolojiler

**Frontend:**
- Streamlit 1.30.0
- Three.js r147 (3B WebGL Semantik Galaksi)
- Plotly 5.18.0 (Analitik grafikler)
- WordCloud 1.9.4

**Backend/ML:**
- SentenceTransformer 5.1.2 (`paraphrase-multilingual-MiniLM-L12-v2`, 384D)
- UMAP 0.5.5 (`metric="cosine"`) + Scikit-learn 1.3.2 (küçük veri PCA fallback)
- NumPy 1.26.2 + Pandas 2.1.4 + Requests 2.32.5
