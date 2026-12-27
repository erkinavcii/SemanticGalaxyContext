"""Otomatik kategori: gönderi açıklamasını örnek cümlelerle karşılaştırır (ücretli servis yok).

Her kategorinin Türkçe ve İngilizce örnek cümleleri vardır. Açıklamanın embedding'i bu örneklere ne kadar
yakınsa kategorinin puanı o kadar yüksektir. Puan `ESIK`in altındaysa ya da ikinci kategoriyle arası `FARK`tan
azsa kategori ATANMAZ: yanlış kategori, boş kategoriden daha can sıkıcıdır. "Link bio'da", "günaydın" gibi konu
taşımayan metinler `KONUSUZ` örnekleriyle elenir. Ölçüm: `scripts/kategori_olc.py`.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.search_core import turkish_lower

KATEGORILER: dict[str, list[str]] = {
    "Yemek": [
        "Kolay yemek tarifi, malzemeler ve yapılışı",
        "Fırında tavuk ve sebze, pişirme süresi ve sıcaklığı",
        "Yumurta, un, süt ve şekerle hazırlanan kek ve kurabiye",
        "Hamur yoğurma, börek, pide ve ekmek yapımı",
        "Pratik akşam yemeği ve çorba önerileri",
        "Sağlıklı atıştırmalık, salata ve kahvaltı fikirleri",
        "Şehirde denenmesi gereken restoran, kebapçı ve kafeler",
        "Kahve demleme ve soğuk içecek tarifi",
        "Easy dinner recipe with ingredients and steps",
        "How to bake chocolate cake and cookies",
        "Healthy meal prep, high protein breakfast ideas",
        "The best pizza and burger place in town",
        "Quick pasta sauce with garlic, olive oil and cheese",
        "Cooking tips: how to season and grill meat",
    ],
    "Gezi": [
        "Tatilde gezilecek yerler ve rota önerisi",
        "Denize girilecek sakin koylar ve plajlar",
        "Yurt dışı seyahat, uçak bileti ve vize bilgisi",
        "Kamp alanı, doğa yürüyüşü ve manzara",
        "Şehir turu, müzeler ve tarihi sokaklar",
        "Otel ve konaklama önerileri, tatil bütçesi",
        "Köy evleri, yaylalar ve gün batımı manzarası",
        "Travel itinerary for a weekend city trip",
        "Hidden beaches and islands to visit this summer",
        "Travel tips: flights, hotels and packing",
        "Hiking trail with an amazing mountain view",
        "Best places to see before you travel to this country",
        "Backpacking and train travel across Europe",
        "Road trip stops and camping spots",
    ],
    "Spor": [
        "Evde yapılabilecek egzersiz ve antrenman programı",
        "Spor salonunda göğüs, sırt ve bacak hareketleri, set ve tekrar",
        "Kilo vermek için kardiyo, plank ve squat",
        "Koşu temposu, maraton hazırlığı ve nabız",
        "Futbol maçı, gol, takım ve lig sonuçları",
        "Esneme, yoga ve pilates hareketleri",
        "Yüzme, bisiklet ve tenis tekniği",
        "Full body workout at home, no equipment",
        "Gym routine for muscle growth, sets and reps",
        "Running plan for your first half marathon",
        "Football highlights, goals and basketball dunks",
        "Morning yoga and stretching for flexibility",
        "How to improve your deadlift and bench press form",
        "Boxing and martial arts training drills",
    ],
    "Sağlık": [
        "Sağlıklı yaşam için doktor önerileri",
        "Hastalık belirtileri, nedenleri ve tedavisi",
        "Vitamin ve mineral eksikliği, takviye kullanımı",
        "Stres, kaygı ve ruh sağlığı üzerine psikolog tavsiyeleri",
        "Daha iyi uyku için alışkanlıklar",
        "Baş ağrısı, bel ağrısı ve duruş bozukluğu",
        "Bağışıklık, sindirim ve bağırsak sağlığı",
        "Doctor explains symptoms and when to get help",
        "Tips for better sleep and less stress",
        "Mental health, anxiety, therapy and self care",
        "Vitamins, hormones and blood pressure explained",
        "Exercises to relieve back and neck pain",
        "Gut health and immune system facts",
    ],
    "Moda ve bakım": [
        "Kombin önerileri, elbise, ceket ve ayakkabı",
        "Cilt bakım rutini, serum, nemlendirici ve güneş kremi",
        "Günlük makyaj, ruj, rimel ve fondöten",
        "Saç modeli, saç bakımı ve boyası",
        "Sokak modası ve sezon trendleri",
        "Tırnak tasarımı ve manikür",
        "Aksesuar, çanta ve takı seçimi",
        "Outfit ideas for work, jeans and jackets",
        "Skincare routine for dry and sensitive skin",
        "Makeup tutorial: eyeliner, foundation and lipstick",
        "Haircut and hairstyle ideas",
        "Fashion trends and wardrobe essentials",
        "Perfume and nail care recommendations",
    ],
    "Ev ve yaşam": [
        "Ev dekorasyonu ve mobilya fikirleri",
        "Küçük odaları düzenleme ve depolama çözümleri",
        "Temizlik tüyoları, leke çıkarma ve çamaşır",
        "Bahçe, balkon ve saksı bitkileri bakımı",
        "Evde tadilat, boya ve tamirat işleri",
        "Mutfak ve banyo yenileme",
        "Kendin yap projesi: ahşap raf ve masa",
        "Living room decor and interior design ideas",
        "Home organization and storage hacks",
        "Cleaning tips for kitchen and bathroom stains",
        "Garden and indoor plant care",
        "DIY home renovation and woodworking project",
        "Cozy bedroom lighting and furniture",
    ],
    "Yazılım ve teknoloji": [
        "Programlama öğrenmek isteyenlere kod örneği",
        "Python, JavaScript ve web geliştirme ipuçları",
        "Yapay zeka araçları ve sohbet robotları",
        "Telefon ve bilgisayar için gizli ayarlar ve uygulamalar",
        "Arduino, sensör ve elektronik proje",
        "Siber güvenlik, şifre ve veri koruma",
        "Yeni çıkan telefon, laptop ve teknoloji ürünü incelemesi",
        "Mobil uygulama, veritabanı ve sunucu kurulumu",
        "Learn to code: programming tips for developers",
        "Useful AI tools and prompts for productivity",
        "Frontend and backend development, API and database",
        "Best apps and hidden smartphone features",
        "Open source project on GitHub, code walkthrough",
        "Tech gadget review: laptop, phone and headphones",
    ],
    "Sanat ve tasarım": [
        "Çizim ve boyama teknikleri, fırça ve renk kullanımı",
        "Grafik tasarım, logo ve afiş çalışması",
        "Fotoğraf çekimi, ışık ve kamera ayarları",
        "Video kurgu ve çekim teknikleri",
        "Heykel, seramik ve el işi sanatı",
        "Resim sergisi, ressamlar ve müze eserleri",
        "Kullanıcı arayüzü ve tipografi tasarımı",
        "Drawing and painting tutorial for beginners",
        "Graphic design, branding and typography inspiration",
        "Photography tips: lighting, lens and composition",
        "3D modeling, animation and digital illustration",
        "Handmade ceramics and craft process",
        "Contemporary art exhibition and architecture",
    ],
    "Müzik": [
        "Gitar ve piyano ile şarkı çalma dersi",
        "Yeni çıkan şarkı ve albüm önerileri",
        "Konser, festival ve sahne performansı",
        "Şarkı söyleme, ses ve nefes çalışması",
        "Rap, türkü ve pop müzik sanatçıları",
        "Müzik prodüksiyonu, ritim ve miks",
        "Çalma listesi, yolda dinlenecek müzikler",
        "Guitar chords and piano lesson",
        "New album release and favorite songs playlist",
        "Live concert performance by the band",
        "Making a beat: drums, bass and synth",
        "Singer covers a famous song",
        "The story behind this hit song",
    ],
    "Film ve dizi": [
        "İzlenecek film ve dizi önerileri",
        "Yönetmen, oyuncular ve film sahnesi incelemesi",
        "Yeni bölüm, sezon finali ve fragman",
        "Korku, komedi ve bilim kurgu filmleri",
        "Belgesel ve animasyon önerisi",
        "Sinema tarihi ve ödüllü filmler",
        "Movies and series to watch this weekend",
        "Best TV shows on streaming right now",
        "Film scene analysis: director and cinematography",
        "Movie trailer and cast announcement",
        "Actors behind the scenes on set",
        "Films with an unexpected ending",
    ],
    "Kitap": [
        "Okunması gereken kitap ve roman önerileri",
        "Kitaptan alıntı ve altı çizili satırlar",
        "Yazarlar, şiir ve edebiyat üzerine",
        "Kitap okuma alışkanlığı ve okuma listesi",
        "Kütüphane, kitapçı ve ikinci el kitaplar",
        "Klasik roman çevirileri ve yayınevleri",
        "Book recommendations and reading list",
        "Novels I read this month, short reviews",
        "Quotes from my favorite author",
        "Poetry, fiction and nonfiction books",
        "How to read more books every year",
        "My bookshelf and library tour",
    ],
    "Eğitim": [
        "İngilizce kelime ve dil öğrenme dersi",
        "Matematik, fizik ve kimya konu anlatımı",
        "Tarih ve coğrafya bilgileri, kısa ders",
        "Sınava hazırlık, ders çalışma yöntemi ve not tutma",
        "Bilim ve uzay hakkında ilginç gerçekler",
        "Üniversite, burs ve öğrenci rehberi",
        "Learn English vocabulary and grammar",
        "Study tips for exams and taking notes",
        "Science facts explained simply",
        "A short history lesson about an ancient empire",
        "Math problem solved step by step",
        "How the human body and the universe work",
    ],
    "İş ve para": [
        "Para biriktirme, bütçe ve tasarruf yöntemleri",
        "Yatırım, borsa, altın ve fon bilgileri",
        "Kendi işini kurma, girişimcilik ve satış",
        "İş görüşmesi, özgeçmiş ve kariyer tavsiyesi",
        "Sosyal medya ile müşteri kazanma ve pazarlama",
        "Vergi, şirket ve sözleşme bilgisi",
        "Kredi, borç ve maaş yönetimi",
        "How to save money and budget your salary",
        "Investing in stocks and funds for beginners",
        "Starting a small business and finding customers",
        "Job interview and resume tips",
        "Marketing strategy and sales growth",
        "Freelancing, side income and productivity at work",
    ],
    "Oyun": [
        "Bilgisayar ve konsol oyunları önerisi",
        "Oyun rehberi, bölüm geçme ve boss taktiği",
        "Mobil oyun incelemesi",
        "Espor turnuvası, nişancı oyunu ve rank atlama",
        "Oyun odası, klavye, fare ve ekran kartı",
        "Yeni oyun fragmanı ve güncelleme",
        "Video games to play with friends",
        "Best PC and PlayStation games this year",
        "Gameplay tips, weapons, builds and boss fights",
        "Gaming setup: monitor, keyboard and controller",
        "Minecraft and open world game builds",
        "Hidden secrets and easter eggs in the game",
    ],
    "Araç": [
        "Araba incelemesi, motor gücü ve yakıt tüketimi",
        "İkinci el araç alırken dikkat edilecekler",
        "Araç bakımı, yağ değişimi, lastik ve fren",
        "Motosiklet sürüşü ve ekipmanı",
        "Elektrikli otomobil, menzil ve şarj",
        "Modifiye araba, jant ve egzoz sesi",
        "Trafik ve park etme, sürüş teknikleri",
        "Car review: engine, horsepower and interior",
        "Motorcycle maintenance and riding tips",
        "Classic car restoration in the garage",
        "Electric vehicle charging and range",
        "Sports car exhaust sound and acceleration",
    ],
    "Hayvanlar": [
        "Kedi ve köpek videoları, sevimli yavrular",
        "Evcil hayvan bakımı, mama ve veteriner",
        "Köpek eğitimi ve kedi davranışları",
        "Sokak hayvanlarını sahiplenme ve barınak",
        "Kuş, balık ve hamster besleme",
        "Vahşi doğada hayvanlar, deniz canlıları",
        "Cute puppy and kitten moments",
        "Dog training and cat behavior tips",
        "Rescue animal finds a new home",
        "Pet care, grooming and vet advice",
        "Wildlife: dolphins, elephants and birds",
        "Funny cat and dog playing at home",
    ],
    "Mizah": [
        "Komik video, çok güldüm",
        "Arkadaşını etiketle, tam olarak ben",
        "Anne ve babaların komik halleri",
        "Okulda ve işte yaşanan komik anlar",
        "Espri, şaka ve caps",
        "Pazartesi sendromu, uyanamayan insanlar",
        "Funny meme, this is so me",
        "POV: when you try to act normal",
        "Comedy sketch about parents and friends",
        "Prank reaction, I can't stop laughing",
        "Relatable jokes about work and relationships",
        "When your friend says one thing and does another",
    ],
}

# Konu taşımayan metinler: bunlara yakın açıklamaya kategori atanmaz
KONUSUZ: list[str] = [
    "Link bio'da, profilimdeki bağlantıya tıkla",
    "Takip etmeyi ve beğenmeyi unutma",
    "Yorumlara yaz, sana mesaj atayım",
    "Kaydet ve arkadaşınla paylaş",
    "Günaydın, iyi geceler, mutlu haftalar",
    "Doğum günün kutlu olsun, iyi ki varsın",
    "Seni çok seviyorum",
    "Bayramınız kutlu olsun, mutlu yıllar",
    "Çekiliş, katılmak için takip et",
    "Hayallerinden vazgeçme, kendine güven",
    "Bugün çok güzel bir gün",
    "Güzel anılar",
    "Link in bio, click to learn more",
    "Follow for more, like and share",
    "Comment below and I will send you the link",
    "Save this for later",
    "Good morning, happy weekend",
    "Happy birthday, love you",
    "Giveaway, tag two friends to enter",
    "Believe in yourself, never give up",
    "New video coming soon",
    "Thank you all for your support",
    "Beautiful memories with you",
    "What do you think? Which one is your favorite?",
]

_URL = re.compile(r"https?://\S+|www\.\S+")
_MENTION = re.compile(r"@[\w.]+")
_HASHTAG = re.compile(r"#(\w+)")
_HARF = re.compile(r"[^\W\d_]")
EN_AZ_HARF = 8  # emoji, "Part 2?" gibi metinlerde tahmin edilecek bir şey yok
EN_COK_ETIKET = 8


def metin_hazirla(aciklama: str) -> str:
    """Kategori için okunan metin: link ve @hesap atılır, hashtag'ler sona kelime olarak eklenir.

    Model ilk 128 parçayı okur; uzun hashtag yığını konuyu anlatan cümlelerin yerini almasın diye sayısı sınırlıdır.
    """
    ham = _MENTION.sub(" ", _URL.sub(" ", str(aciklama or "")))
    etiketler = list(dict.fromkeys(_HASHTAG.findall(ham)))[:EN_COK_ETIKET]
    govde = " ".join(_HASHTAG.sub(" ", ham).split())
    return " ".join(p for p in (govde, " ".join(etiketler)) if p)


def konu_var_mi(metin: str) -> bool:
    return len(_HARF.findall(metin)) >= EN_AZ_HARF


# Eşikler `ayar` kümesiyle seçildi, `test` kümesiyle ölçüldü (scripts/kategori_olc.py)
YAKIN_ORNEK = 3  # puan: kategorinin en yakın 3 örneğine ortalama benzerlik
ESIK = 0.40
FARK = 0.03


@dataclass(frozen=True)
class Tahmin:
    kategori: str  # boşsa emin olunamadı
    puan: float
    fark: float
    en_yakin: str  # eşik geçilmese de en yüksek puanlı kategori


class Kategorici:
    """Örnek cümleleri bir kez encode eder, sonra açıklamaları onlarla karşılaştırır."""

    def __init__(self, encode_fn: Callable[[list[str]], np.ndarray]):
        self._encode = encode_fn
        self._adlar = [*KATEGORILER, ""]
        self._ornek_emb: np.ndarray | None = None

    def _ornekler(self) -> np.ndarray:
        if self._ornek_emb is None:
            self._ornek_emb = self._encode([o for liste in (*KATEGORILER.values(), KONUSUZ) for o in liste])
        return self._ornek_emb

    def puanla(self, emb: np.ndarray) -> np.ndarray:
        """(metin, kategori + konusuz) puan tablosu."""
        benzerlik = emb @ self._ornekler().T
        puanlar, bas = [], 0
        for liste in (*KATEGORILER.values(), KONUSUZ):
            dilim = np.sort(benzerlik[:, bas : bas + len(liste)], axis=1)
            puanlar.append(dilim[:, -YAKIN_ORNEK:].mean(axis=1))
            bas += len(liste)
        return np.stack(puanlar, axis=1)

    def tahmin(self, aciklamalar: list[str]) -> list[Tahmin]:
        metinler = [metin_hazirla(a) for a in aciklamalar]
        dolu = [i for i, m in enumerate(metinler) if konu_var_mi(m)]
        sonuc = [Tahmin("", 0.0, 0.0, "")] * len(metinler)
        if not dolu:
            return sonuc
        for i, p in zip(dolu, self.puanla(self._encode([metinler[i] for i in dolu]))):
            ilk, ikinci = np.argsort(p)[::-1][:2]
            ad, puan, fark = self._adlar[ilk], float(p[ilk]), float(p[ilk] - p[ikinci])
            emin = ad and puan >= ESIK and fark >= FARK
            sonuc[i] = Tahmin(ad if emin else "", puan, fark, ad)
        return sonuc


# --- kayıtlardaki kategori alanı ---
# KategoriKaynak: otomatik kategori kullanıcınınkinden ayırt edilsin, sonraki aktarım onun seçimini ezmesin
KAYNAK_OTO = "oto"
KAYNAK_KOLEKSIYON = "koleksiyon"
KAYNAK_ELLE = "elle"
# Kategorisi boş kayıtların kendi grupları; dosyaya yazılmaz, listede ve süzgeçte hesaplanır
GRUP_KATEGORISIZ = "Kategorisiz"
GRUP_ACIKLAMASIZ = "Açıklamasız"
BOS_GRUPLAR = (GRUP_KATEGORISIZ, GRUP_ACIKLAMASIZ)
EN_UZUN_AD = 60


def temiz_kategori(ad, bilinen: Iterable[str] = ()) -> str:
    """Boşlukları düzeltir; adı yalnızca büyük/küçük harfte ayrılan bilinen bir kategori varsa onu döndürür."""
    temiz = " ".join(str(ad or "").split())[:EN_UZUN_AD].strip()
    anahtar = turkish_lower(temiz)
    if anahtar in {turkish_lower(g) for g in BOS_GRUPLAR}:
        return ""
    return next((b for b in bilinen if turkish_lower(b) == anahtar), temiz)


def gruplar(df: pd.DataFrame) -> np.ndarray:
    """Her kaydın grubu: kategorisi, yoksa `Açıklamasız` ya da `Kategorisiz`."""
    return np.array(
        [
            k or (GRUP_KATEGORISIZ if str(a).strip() else GRUP_ACIKLAMASIZ)
            for k, a in zip(df["Kategori"], df["Aciklama"])
        ],
        dtype=object,
    )


def kategori_ozeti(df: pd.DataFrame) -> list[dict]:
    """Kategoriler ve kayıt sayıları (en kalabalık önce, boş gruplar en sonda). Hiç kategori yoksa boş liste."""
    if df.empty or not df["Kategori"].astype(bool).any():
        return []
    sayilar = Counter(gruplar(df))
    return [
        {"ad": ad, "adet": adet}
        for ad, adet in sorted(sayilar.items(), key=lambda s: (s[0] in BOS_GRUPLAR, -s[1], s[0]))
    ]


def elle_degisenler(once: pd.DataFrame, sonra: pd.DataFrame) -> pd.DataFrame:
    """Tabloda kategorisi değiştirilen (ya da yeni eklenen) satırları "elle" olarak işaretler."""
    out = sonra.copy()
    out["Kategori"] = [temiz_kategori("" if pd.isna(k) else k) for k in out["Kategori"]]
    eski = once["Kategori"].reindex(out.index, fill_value="")
    out.loc[out["Kategori"] != eski, "KategoriKaynak"] = KAYNAK_ELLE
    return out
