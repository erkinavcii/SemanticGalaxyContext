/// Toplu içe aktarmanın kaynaktan bağımsız modelleri. Instagram bugün tek kaynak; tarayıcı yer imleri ya da
/// başka bir uygulama eklenirse aynı [ImportPackage]'ı üretmesi yeterli.
class ImportItem {
  const ImportItem({
    required this.link,
    required this.baslik,
    this.aciklama = '',
    this.tags = const [],
    this.kategori = '',
    this.tarih,
  });

  final String link;
  final String baslik;

  /// Boş olabilir; sunucu boş açıklamalı kaydı "Bugün Hatırla"da "Bu neydi?" diye sorar.
  final String aciklama;
  final List<String> tags;

  /// Kullanıcının kendi grubu (Instagram koleksiyonu). Boşsa sunucu açıklamadan tahmin eder.
  final String kategori;

  /// Kaynakta kaydedildiği an (yerel saat); bilinmiyorsa null.
  final DateTime? tarih;

  Map<String, dynamic> toApiJson() => {
        'baslik': baslik,
        'link': link,
        'aciklama': aciklama,
        'tags': tags,
        if (kategori.isNotEmpty) 'kategori': kategori,
        'tarih': ?_day(tarih),
      };

  static String? _day(DateTime? d) => d == null
      ? null
      : '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}

/// Bir dosyadan okunan, gönderilmeye hazır kayıtlar (en eski önce).
class ImportPackage {
  const ImportPackage({
    required this.kayitlar,
    required this.kanal,
    this.koleksiyonlar = const [],
    this.atlanan = 0,
    this.yalnizLink = false,
  });

  final List<ImportItem> kayitlar;

  /// API'deki kaynak adı (ör. `import_instagram`).
  final String kanal;
  final List<String> koleksiyonlar;

  /// Dosyada olup gönderi linki taşımayan satırlar (ör. kaydedilen müzik).
  final int atlanan;

  /// Dosya biçimi yalnızca link ve hesap adını veriyor (HTML).
  final bool yalnizLink;

  int get aciklamasiz => kayitlar.where((k) => k.aciklama.isEmpty).length;

  /// Koleksiyonu olmayanlar; kategorilerini sunucu açıklamadan bulur.
  int get kategorisiz => kayitlar.where((k) => k.kategori.isEmpty).length;
}

/// Kullanıcıya olduğu gibi gösterilecek okuma hatası.
class ImportFormatException implements Exception {
  const ImportFormatException(this.mesaj);
  final String mesaj;

  @override
  String toString() => mesaj;
}
