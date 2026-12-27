/// API'nin döndürdüğü kayıt ve yardımcı modeller (api/service.py `record`).
class Bookmark {
  Bookmark({
    required this.id,
    required this.baslik,
    required this.link,
    required this.aciklama,
    required this.tags,
    this.kaynak = '',
    this.gorsel = '',
    this.eklenmeTarihi = '',
    this.sonGosterim = '',
    this.hatirlamaSayisi = 0,
    this.durum = 'hazir',
    this.skor,
    this.rozet,
    this.benzerlik,
    this.buNeydi = false,
  });

  final String id;
  final String baslik;
  final String link;
  final String aciklama;
  final List<String> tags;
  final String kaynak;
  final String gorsel;
  final String eklenmeTarihi;
  final String sonGosterim;
  final int hatirlamaSayisi;
  final String durum;
  final double? skor;
  final String? rozet;
  final double? benzerlik;
  final bool buNeydi;

  bool get arsivde => durum == 'arsiv';

  factory Bookmark.fromJson(Map<String, dynamic> j) => Bookmark(
        id: '${j['id']}',
        baslik: (j['baslik'] ?? '') as String,
        link: (j['link'] ?? '') as String,
        aciklama: (j['aciklama'] ?? '') as String,
        tags: ((j['tags'] ?? const []) as List).map((e) => '$e').toList(),
        kaynak: (j['kaynak'] ?? '') as String,
        gorsel: (j['gorsel'] ?? '') as String,
        eklenmeTarihi: (j['eklenme_tarihi'] ?? '') as String,
        sonGosterim: (j['son_gosterim'] ?? '') as String,
        hatirlamaSayisi: (j['hatirlama_sayisi'] ?? 0) as int,
        durum: (j['durum'] ?? 'hazir') as String,
        skor: (j['skor'] as num?)?.toDouble(),
        rozet: j['rozet'] as String?,
        benzerlik: (j['benzerlik'] as num?)?.toDouble(),
        buNeydi: (j['bu_neydi'] ?? false) as bool,
      );

  /// Çevrimdışı önbellek için (fromJson ile aynı anahtarlar).
  Map<String, dynamic> toJson() => {
        'id': id,
        'baslik': baslik,
        'link': link,
        'aciklama': aciklama,
        'tags': tags,
        'kaynak': kaynak,
        'gorsel': gorsel,
        'eklenme_tarihi': eklenmeTarihi,
        'son_gosterim': sonGosterim,
        'hatirlama_sayisi': hatirlamaSayisi,
        'durum': durum,
        'skor': ?skor,
        'rozet': ?rozet,
        'benzerlik': ?benzerlik,
        'bu_neydi': buNeydi,
      };
}

class BookmarkDetail {
  BookmarkDetail(this.kayit, this.komsular, {this.cevrimdisi = false});
  final Bookmark kayit;
  final List<Bookmark> komsular;

  /// Sunucuya ulaşılamadı; kayıt önbellekten, komşular yok.
  final bool cevrimdisi;

  factory BookmarkDetail.fromJson(Map<String, dynamic> j) => BookmarkDetail(
        Bookmark.fromJson(j),
        ((j['komsular'] ?? const []) as List)
            .map((e) => Bookmark.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class BookmarkPage {
  BookmarkPage(this.toplam, this.kayitlar, this.etiketler, {this.cevrimdisi = false, this.kaydedilme});
  final int toplam;
  final List<Bookmark> kayitlar;
  final List<String> etiketler;

  /// Sunucuya ulaşılamadı; liste önbellekten.
  final bool cevrimdisi;

  /// Önbelleğin ne zaman kaydedildiği (yalnızca çevrimdışıyken dolu).
  final DateTime? kaydedilme;

  factory BookmarkPage.fromJson(Map<String, dynamic> j) => BookmarkPage(
        (j['toplam'] ?? 0) as int,
        ((j['kayitlar'] ?? const []) as List)
            .map((e) => Bookmark.fromJson(e as Map<String, dynamic>))
            .toList(),
        ((j['etiketler'] ?? const []) as List).map((e) => '$e').toList(),
      );

  Map<String, dynamic> toJson() => {
        'toplam': toplam,
        'kayitlar': [for (final b in kayitlar) b.toJson()],
        'etiketler': etiketler,
      };
}

class RecallDay {
  RecallDay(this.gun, this.kayitlar, this.bugunEleAlinan, {this.cevrimdisi = false});
  final String gun;
  final List<Bookmark> kayitlar;
  final int bugunEleAlinan;

  /// Sunucuya ulaşılamadı; bugünün listesi önbellekten.
  final bool cevrimdisi;

  factory RecallDay.fromJson(Map<String, dynamic> j) => RecallDay(
        (j['gun'] ?? '') as String,
        ((j['kayitlar'] ?? const []) as List)
            .map((e) => Bookmark.fromJson(e as Map<String, dynamic>))
            .toList(),
        (j['bugun_ele_alinan'] ?? 0) as int,
      );

  Map<String, dynamic> toJson() => {
        'gun': gun,
        'kayitlar': [for (final b in kayitlar) b.toJson()],
        'bugun_ele_alinan': bugunEleAlinan,
      };
}

/// `/bookmarks/bulk` yanıtındaki sayılar.
class ImportCounts {
  const ImportCounts({this.eklendi = 0, this.zatenVar = 0, this.hata = 0});
  final int eklendi;
  final int zatenVar;
  final int hata;

  factory ImportCounts.fromJson(Map<String, dynamic> j) => ImportCounts(
        eklendi: (j['eklendi'] ?? 0) as int,
        zatenVar: (j['zaten_var'] ?? 0) as int,
        hata: (j['hata'] ?? 0) as int,
      );
}

/// `/enrich` yanıtı (src/enrich.py LinkMeta).
class LinkPreview {
  LinkPreview({
    required this.url,
    this.title = '',
    this.description = '',
    this.image = '',
    this.tagCandidates = const [],
    this.ok = false,
    this.error = '',
  });

  final String url;
  final String title;
  final String description;
  final String image;
  final List<String> tagCandidates;
  final bool ok;
  final String error;

  factory LinkPreview.fromJson(Map<String, dynamic> j) => LinkPreview(
        url: (j['url'] ?? '') as String,
        title: (j['title'] ?? '') as String,
        description: (j['description'] ?? '') as String,
        image: (j['image'] ?? '') as String,
        tagCandidates:
            ((j['tag_candidates'] ?? const []) as List).map((e) => '$e').toList(),
        ok: (j['ok'] ?? false) as bool,
        error: (j['error'] ?? '') as String,
      );
}

/// API'nin `{hata, mesaj, ...}` biçimindeki hatası.
class ApiException implements Exception {
  ApiException(this.kod, this.mesaj, {this.status, this.ek = const {}});

  final String kod;
  final String mesaj;
  final int? status;
  final Map<String, dynamic> ek;

  /// 409 `kopya_link`: kayıtlı olan kayıt.
  Bookmark? get kopyaKayit {
    final k = ek['kayit'];
    return k is Map<String, dynamic> ? Bookmark.fromJson(k) : null;
  }

  /// 409 `cok_benzer`: benzer kayıtlar.
  List<Bookmark> get benzerler => ((ek['benzerler'] ?? const []) as List)
      .map((e) => Bookmark.fromJson(e as Map<String, dynamic>))
      .toList();

  /// İnternet yok ya da sunucuya ulaşılamıyor.
  bool get baglantiYok => kod == 'baglanti';

  @override
  String toString() => mesaj;
}
