# CLAUDE.md — Semantic Galaxy

Kişisel "kaydet ve unutma" aracı: kaydedilen linkleri çok dilli embedding ile anlamlandırıp semantik arama,
3D galaksi (UMAP + Three.js), günlük hatırlatma ve analizle sunan Streamlit uygulaması. CV/portfolyo projesi;
herkese açık demo Streamlit Cloud'da.

## Dokümanlar: hangisi geçerli?
1. `CLAUDE.md`: çalışma kuralları (bu dosya)
2. `PLAN_ETKILESIM.md`: özellik planı (Faz 1-5, K1-K8 kararları). Çelişkide en üstün plan dokümanı.
   `PLAN_MOBIL.md`: mobil sürüm planı (Faz M, M-K1–M-K9). Mobil konularında `PLAN_ETKILESIM.md`'den önce gelir;
   K8'i revize eder.
3. `BACKLOG_GUNCEL.md`: güncel iş listesi; `fable.md`: teknik borç backlog'u (Görev 1-8)
4. `FUTURISTIC_UPDATES_2025.md`, `RoadmapAlternative2025.md`, `FUTURE_VISION.md`, `IMPLEMENTATION_PLAN.md`,
   `TASK_PROGRESS.md`, `PROJECT_CONTEXT.txt`, `modelkullanımıneden.md`: **arşiv / fikir havuzu**.
   Yukarıdakilerle çelişirse geçersizdir.

## Komutlar (repo kökünden)
```bash
python -m streamlit run app.py
python -m pytest tests/ -v
ruff check .
```
UI açmadan uçtan uca smoke test (değişiklikten sonra çalıştır, `exceptions: 0` beklenir):
```bash
python scripts/smoke_test.py               # gerçek modeli indirir (~470MB)
python scripts/smoke_test.py --fake-model  # model indirmeden, sahte deterministik embedding ile
```
Geliştirme araçları `requirements-dev.txt` içinde (pytest, ruff). Windows'ta `python` yerine
`venv/Scripts/python.exe` kullan.

## CI
`.github/workflows/ci.yml` her push ve PR'da Python 3.10 ve 3.12 üzerinde çalışır:
1. `test`: `ruff check .` + `pytest tests/` (hafif bağımlılıklarla, model indirmeden)
2. `smoke`: CPU torch + `requirements.txt` kurulur, gerçek modelle `scripts/smoke_test.py`
Kural ayarları `ruff.toml` içinde.

## Mimari (şu an)
- `app.py`: model yükleme → `data.csv` → embedding + UMAP (`process_embeddings`, cache'li) →
  kenar çubuğu (filtre, ekleme, yedek) → 4 sekme (liste & arama + Bugün Hatırla, galaksi, veri yönetimi, analiz).
- `src/`:
  - `search_core.py`: hibrit arama (semantik + 0.25 × kelime sınırlı leksikal skor), etiket temizleme
  - `vector_store.py`: embedding önbelleği (`.npz`, silinen kayıtları budar), artımlı UMAP (kayıt sayısı
    %20'den fazla değişince yeniden fit)
  - `galaxy_3d.py`: Three.js r147 galaksi; 40 kayıttan sonra üst üste binen kümeler açılır, yıldızlar küçülür; script HTML'e gömülür, `st.iframe` ile çizilir
  - `enrich.py`: linkten başlık/açıklama/etiket doldurma (oEmbed → OpenGraph)
  - `categories.py`: açıklamadan kategori (ayrı e5 modeli + `assets/kategoriler.json` örnekleri); emin değilse boş
    bırakır. Örnek/eşik değişince `scripts/kategori_olc.py` CI'da ölçer; `scripts/veri/kategori_testi.txt`e bakarak ayar yapılmaz
  - `duplicates.py`: aynı link (normalize edilmiş URL; Instagram'da gönderi kodu) ve çok benzer içerik (kosinüs ≥ 0.90) kontrolü
  - `recall.py`: Bugün Hatırla seçimi (ağırlıklı, gün bazlı sabit tohum; arşivdekiler hariç)
- Analiz sekmesindeki pasta/çubuk grafikler hâlâ Plotly; galaksi Plotly kullanmaz.
- `data.csv` kolonları: `Baslik, Link, Aciklama, Tags, Kaynak, Gorsel, EklenmeTarihi, SonGosterim, HatirlamaSayisi,
  Durum, Kategori, KategoriKaynak` (`KategoriKaynak`: `koleksiyon`/`oto`/`elle`; `elle` olanı otomatik iş değiştirmez).
  Eski dosyalarda `SonGosterim`, `HatirlamaSayisi`, `Durum` yoksa `ensure_recall_columns` varsayılanla doldurur (`Durum`: `hazir`/`arsiv`).
- `data.csv` herkese açık demo verisidir; kişisel veri buraya commit'lenmez. Kişisel deneme verisi git dışındaki
  `kisisel/` klasöründe durur (`scripts/telefonla_dene.py`). Gerçek Instagram dosyası da repoya girmez.
- Deploy: Streamlit Community Cloud, GitHub `master` dalına bağlı. **`master`'a her push canlı demoyu otomatik
  yeniden yayınlar** (README rozetindeki link, CV'de paylaşılan adres). `requirements.txt` Python 3.10–3.13
  ile uyumlu; Cloud'daki Python sürümü uygulama ayarlarından seçilir (hedef 3.12, `.python-version`).
- Bağımlılıklar: Streamlit 1.65, sentence-transformers 6.3, umap-learn 0.6 (`compatibility_layout=True`).
- Demo ziyaret edilmeyince uykuya geçer; ilk açılış "Yes, get this app back up" butonu + 1-2 dk sürer.
- GitHub reposu herkese açık: commit'lenen her doküman (planlar dahil) herkes tarafından görülür.

## Kurallar
- **Embedding**: model `paraphrase-multilingual-MiniLM-L12-v2` (veri Türkçe). Her `model.encode` çağrısında
  `normalize_embeddings=True` olmalı; skorlar `np.dot` ile hesaplanıyor, normalize olmazsa kosinüs değildir.
- **Cache**: veriyi yazan her kod yolundan sonra `_invalidate_data_caches()` çağır (callback dışındaysa
  ardından `st.rerun()`).
- **session_state**: widget çizildikten sonra aynı çalıştırmada key'ini değiştirme; `on_click` callback kullan.
- **`st.secrets`**: `secrets.toml` yokken erişim hata fırlatır. Her zaman try/except'li yardımcıyla oku.
- **Veri kaybı**: CSV'ye sabit kolon listesiyle (`COLUMNS`) yaz; hesaplanmış kolonları (`x, y, z, Benzerlik`)
  yazma. Otomatik doldurma kullanıcının yazdığı başlık/açıklamayı asla ezmez.
- **Sosyal medya**: resmî oEmbed/API → OpenGraph → sadece link. Kullanıcının oturum çerezi, `yt-dlp`,
  giriş duvarını aşan scraping YOK (hesap ban riski).
- **Gizli bilgiler**: sadece `.streamlit/secrets.toml` ve `.env` (git dışı). Koda/commit'e asla.
- **Git**: Conventional Commits, Türkçe mesaj (`feat(arama): ...`). Her iş kendi commit'inde. Sadece kendi
  değiştirdiğin dosyaları stage'le (`git add <dosya>`, `git add -A` değil); commit'lenmemiş başka değişiklikler
  proje sahibine ait olabilir. Commit mesajlarında AI ortak yazar satırı (`Co-Authored-By`) yok.
- **Canlıya çıkış**: Proje sahibi tek başına çalışıyor; commit'ler doğrudan `master`'a push'lanır, PR yok.
  Push'tan önce `ruff check .`, `pytest` ve smoke test geçmeli; push'tan sonra CI ve demo linki kontrol edilir.
- **Plan görevleri**: "Kabul kriteri" doğrulanmadan görev bitmiş sayılmaz. Bitince görev başlığına
  `✅ (commit abc1234)` ekle. "Karar kapısı" / "Proje sahibi" yazan adımları kendin yapma, dur ve sor.
- UI metinleri Türkçe.

## Bilinen durumlar
- HuggingFace indirmesi başarısız olursa `load_model` cache'teki İngilizce `all-MiniLM-L6-v2` modeline düşer ve
  uyarı gösterir.
- `enrich.py` kullanıcının verdiği linke istek atar; `is_public_url` iç ağ/loopback adreslerini ve oralara
  yönlenen linkleri engeller (DNS rebinding'e karşı tam koruma değildir).
- Repo adındaki "Sematic" yazım hatası bilinçli olarak düzeltilmiyor (deploy ve CV linkleri kırılır).
