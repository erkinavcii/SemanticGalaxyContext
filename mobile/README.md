# Semantic Galaxy mobil (Flutter)

Android öncelikli istemci. Tüm arama ve model işi sunucudaki API'de (`api/`, kurulum: `deploy/README.md`);
uygulama yalnızca adres + token ile konuşur. Plan: `PLAN_MOBIL.md` Faz M4.

## Ekranlar

- **Ara**: 300 ms gecikmeli anlamsal arama, etiket filtresi (VE/VEYA), en az alaka kaydırıcısı, "Şanslıyım"
- **Ekle** (+ düğmesi ya da paylaş menüsü): linkten önizleme, etiket önerisi, kopya/çok benzer uyarısı
- **Bugün Hatırla**: günün 3 kaydı; Hatırladım / Not ekle / Arşivle; açıklaması kısa kayıtlarda "Bu neydi?"
- **Galaksi**: sunucunun Three.js sahnesi WebView'de; aramadaki sorgu Sorgu Yıldızı olur, yıldıza dokununca kayıt açılır
- **Kayıt**: link, en yakın 5 kayıt, düzenle, arşivle
- **Instagram'dan aktar** (Ayarlar'dan, Ekle ekranının üstünden ya da boş listeden): kaydedilenleri dosyadan topluca ekler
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

Instagram gönderilerinde önizleme çoğu zaman gelmez (giriş duvarı). O zaman kısa bir başlık yazmak yeter; linki
olan kayıtta açıklama isteğe bağlıdır.

## Instagram'dan toplu aktarma

Instagram kaydedilenleri yalnızca kendi veri dosyasıyla veriyor; uygulama şifre istemez, siteye kullanıcı adına girmez.

1. Instagram: profil > menü > **Hesaplar Merkezi** > **Bilgilerin ve izinlerin** > **Bilgilerini dışa aktar** >
   **Dışa aktarma oluştur** > hesabı seç > **Cihaza aktar**.
2. Yalnızca **Kaydedilenler**; tarih **Tüm zamanlar**; biçim **JSON**.
3. Hazır olunca bildirim gelir (Instagram üst sınır olarak 30 gün diyor; yalnızca kaydedilenler genelde saatler sürer).
   **Mevcut indirmeler**'den zip'i telefona indir; indirme birkaç gün açık kalır.
4. Uygulamada **Instagram'dan aktar > Dosya seç** ya da Dosyalar uygulamasında zip'i **Paylaş > Semantic Galaxy**.

Ne olur:

- Zip telefonda açılır, içinden yalnızca `saved_posts` ve `saved_collections` okunur. Uygulamanın önbelleğindeki kopya
  okunduktan sonra silinir.
- Gönderinin **açıklaması** aranacak metin, ilk satırı başlık, **koleksiyon adı** etiket, kaydettiğin gün ekleme tarihi
  olur. Koleksiyonsuz gönderide, aktarımda en az 3 kez geçen hashtag'ler etiket olur.
- **Kategori:** koleksiyondaki gönderinin kategorisi koleksiyonun adıdır. Koleksiyonsuz gönderiye sunucu
  açıklamasından kategori verir (Yemek, Gezi, Spor, Yazılım ve teknoloji... 17 hazır kategori). Emin olamazsa
  **Kategorisiz**, açıklama yoksa **Açıklamasız** grubunda kalır. Liste ekranında kategoriye dokununca süzülür, kayıt
  ekranında değiştirilir; galaksideki renkler de kategoriye göredir.
- Elle seçtiğin (ya da boşalttığın) kategori sonraki aktarımda değişmez. Kategoriden önce aktarılmış gönderilerde aynı
  dosyayı yeniden seçmek yalnızca boş kategorileri doldurur.
- Dosya biçimi iki türlü: yeni dışa aktarmalarda açıklama var, eskilerde yalnızca link + hesap + tarih. Açıklaması
  olmayan gönderi `@hesap · Instagram Reels` başlığıyla gelir, anlam aramasında zayıftır; Bugün Hatırla "Bu neydi?" diye sorar.
- HTML biçiminden yalnızca link ve hesap okunur (uygulama uyarır).
- 40'arlık partilerle gider. Koparsa **Devam et** kaldığı yerden sürer; aynı dosyayı yeniden seçmek kopya oluşturmaz.
- Süre (CI, gerçek modellerle 200 kısa kayıt): kategori hazırlığı bir kez 15 saniye, sonra 40 kayıt 1 saniyeden az,
  galaksinin yerleşmesi 10 saniye, bellek 1,9 GB.
- Kategori isabeti (CI, ilk kez görülen 136 uydurma açıklama): 110'una kategori verildi, 97'si doğru. Gerçek
  gönderilerle ölçülmedi.
- Kod: `lib/src/importing/`. Yeni kaynak eklemek için dosyadan `ImportPackage` üretmek yeterli.

## Bilgisayardaki API ile telefonda deneme

```bash
python -m pip install -r api/requirements.txt   # repo kökünde, bir kez
python scripts/telefonla_dene.py                # adresi ve token'ı yazar, API'yi başlatır
cd mobile && flutter run --release              # telefon USB ile bağlıyken
```

Telefon ve bilgisayar aynı Wi-Fi'da olmalı. Kayıtlar `kisisel/` klasöründe durur (git dışı).

## Geliştirme

```bash
cd mobile
flutter pub get
flutter analyze && flutter test
flutter run                      # bağlı telefon ya da emülatör
```

Emülatörden bilgisayardaki API'ye: adres `http://10.0.2.2:8000` (http yalnızca yerel ağ adreslerinde kabul edilir).
Yerel API: repo kökünde `API_TOKEN=deneme DATA_BACKEND=csv uvicorn api.main:app --port 8000`.

Uygulama kimliği Android ve iOS'ta `com.arkintech.semanticgalaxy`. Mağazaya ilk yüklemeden sonra değişmez;
yazılı olduğu dosyaları `test/app_identity_test.dart` karşılaştırır.

## Açık işler

- Sürüm imzası ve Play yüklemesi (M5) *(proje sahibi)*
