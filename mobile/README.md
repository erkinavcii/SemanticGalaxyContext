# Semantic Galaxy mobil (Flutter)

Android öncelikli istemci. Tüm arama ve model işi sunucudaki API'de (`api/`, kurulum: `deploy/README.md`);
uygulama yalnızca adres + token ile konuşur. Plan: `PLAN_MOBIL.md` Faz M4.

## Ekranlar

- **Ara**: 300 ms gecikmeli anlamsal arama, etiket filtresi (VE/VEYA), en az alaka kaydırıcısı, "Şanslıyım"
- **Ekle** (+ düğmesi ya da paylaş menüsü): linkten önizleme, etiket önerisi, kopya/çok benzer uyarısı
- **Bugün Hatırla**: günün 3 kaydı; Hatırladım / Not ekle / Arşivle; açıklaması kısa kayıtlarda "Bu neydi?"
- **Galaksi**: sunucunun Three.js sahnesi WebView'de; aramadaki sorgu Sorgu Yıldızı olur, yıldıza dokununca kayıt açılır
- **Kayıt**: link, en yakın 5 kayıt, düzenle, arşivle
- **Ayarlar**: API adresi ve token (token Android Keystore'da), günlük hatırlatma (aç/kapa, saat)

## Çevrimdışı

Son liste ve son "Bugün Hatırla" telefonda saklanır. İnternet yokken liste, kayıt ayrıntısı ve kelimeyle arama
çalışır (anlam araması sunucu ister); üstte "Çevrimdışı" şeridi görünür. Eklenen kayıt sıraya alınır ve
uygulama açılınca ya da öne gelince gönderilir; Ara ekranındaki banttan "Şimdi gönder" de denebilir.
Sunucunun reddettiği kayıt hatasıyla sırada bekler, banttan silinebilir.

## Günlük hatırlatma

Ayarlar'dan açılır (izin o an istenir), varsayılan 20:00. Bildirim telefonda kurulur, sunucuya bir şey gitmez;
dokununca Bugün Hatırla açılır. Tam zamanlı alarm izni istenmediği için birkaç dakika kayabilir.

## Paylaş menüsü

Android'de YouTube, Instagram, X ya da Chrome'dan **Paylaş → Semantic Galaxy** seçilince Ekle ekranı linkle açılır
ve önizleme kendiliğinden gelir. iOS için ayrı bir Share Extension hedefi gerekir (henüz yok).

## Geliştirme

```bash
cd mobile
flutter pub get
flutter analyze && flutter test
flutter run                      # bağlı telefon ya da emülatör
```

Emülatörden bilgisayardaki API'ye: adres `http://10.0.2.2:8000` (http yalnızca yerel ağ adreslerinde kabul edilir).
Yerel API: repo kökünde `API_TOKEN=deneme DATA_BACKEND=csv uvicorn api.main:app --port 8000`.

## Açık işler

- Paket adı geçici: `com.erkinavcii.semantic_galaxy` (stüdyo adı belli olunca değişecek)
- Sürüm imzası ve Play yüklemesi (M5) *(proje sahibi)*
