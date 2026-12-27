import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../api/models.dart';

/// Ağ yokken eklenmek istenen kayıt (PLAN_MOBIL M4.5). Bağlantı gelince sırayla gönderilir.
class PendingAdd {
  PendingAdd({
    required this.yerelId,
    required this.baslik,
    required this.aciklama,
    this.link = '',
    this.tags = const [],
    this.gorsel = '',
    this.paylasimdan = false,
    required this.olusturma,
    this.sonHata = '',
  });

  final String yerelId;
  final String baslik;
  final String aciklama;
  final String link;
  final List<String> tags;
  final String gorsel;
  final bool paylasimdan;
  final DateTime olusturma;

  /// Sunucu kaydı reddettiyse nedeni; kullanıcı görsün diye sırada tutulur.
  final String sonHata;

  PendingAdd withError(String hata) => PendingAdd(
        yerelId: yerelId,
        baslik: baslik,
        aciklama: aciklama,
        link: link,
        tags: tags,
        gorsel: gorsel,
        paylasimdan: paylasimdan,
        olusturma: olusturma,
        sonHata: hata,
      );

  factory PendingAdd.fromJson(Map<String, dynamic> j) => PendingAdd(
        yerelId: '${j['yerel_id']}',
        baslik: (j['baslik'] ?? '') as String,
        aciklama: (j['aciklama'] ?? '') as String,
        link: (j['link'] ?? '') as String,
        tags: ((j['tags'] ?? const []) as List).map((e) => '$e').toList(),
        gorsel: (j['gorsel'] ?? '') as String,
        paylasimdan: (j['paylasimdan'] ?? false) as bool,
        olusturma: DateTime.tryParse('${j['olusturma']}') ?? DateTime.now(),
        sonHata: (j['son_hata'] ?? '') as String,
      );

  Map<String, dynamic> toJson() => {
        'yerel_id': yerelId,
        'baslik': baslik,
        'aciklama': aciklama,
        'link': link,
        'tags': tags,
        'gorsel': gorsel,
        'paylasimdan': paylasimdan,
        'olusturma': olusturma.toIso8601String(),
        'son_hata': sonHata,
      };
}

/// Son liste, son "Bugün Hatırla" ve ekleme sırası cihazda (SharedPreferences, JSON).
/// Token burada tutulmaz; o yalnızca güvenli depoda.
class OfflineStore {
  OfflineStore({Future<SharedPreferences>? prefs}) : _prefs = prefs ?? SharedPreferences.getInstance();

  final Future<SharedPreferences> _prefs;

  static const _listKey = 'offline.liste';
  static const _listTimeKey = 'offline.liste_zaman';
  static const _recallKey = 'offline.hatirla';
  static const _queueKey = 'offline.sira';

  Future<void> saveList(BookmarkPage page) async {
    final p = await _prefs;
    await p.setString(_listKey, jsonEncode(page.toJson()));
    await p.setString(_listTimeKey, DateTime.now().toIso8601String());
  }

  Future<BookmarkPage?> loadList() async {
    final p = await _prefs;
    final raw = p.getString(_listKey);
    if (raw == null) return null;
    try {
      final page = BookmarkPage.fromJson(jsonDecode(raw) as Map<String, dynamic>);
      return BookmarkPage(page.toplam, page.kayitlar, page.etiketler,
          kategoriler: page.kategoriler,
          hazirKategoriler: page.hazirKategoriler,
          cevrimdisi: true, kaydedilme: DateTime.tryParse(p.getString(_listTimeKey) ?? ''));
    } on Object {
      return null; // bozuk önbellek: yok say
    }
  }

  Future<void> saveRecall(RecallDay day) async =>
      (await _prefs).setString(_recallKey, jsonEncode(day.toJson()));

  Future<RecallDay?> loadRecall() async {
    final raw = (await _prefs).getString(_recallKey);
    if (raw == null) return null;
    try {
      final d = RecallDay.fromJson(jsonDecode(raw) as Map<String, dynamic>);
      return RecallDay(d.gun, d.kayitlar, d.bugunEleAlinan, cevrimdisi: true);
    } on Object {
      return null;
    }
  }

  Future<List<PendingAdd>> loadQueue() async {
    final raw = (await _prefs).getString(_queueKey);
    if (raw == null) return [];
    try {
      return (jsonDecode(raw) as List)
          .map((e) => PendingAdd.fromJson(e as Map<String, dynamic>))
          .toList();
    } on Object {
      return [];
    }
  }

  Future<void> saveQueue(List<PendingAdd> queue) async => (await _prefs)
      .setString(_queueKey, jsonEncode([for (final q in queue) q.toJson()]));

  /// Ayarlarda sunucu değişince eski sunucunun verisi gösterilmesin.
  Future<void> clearCache() async {
    final p = await _prefs;
    await p.remove(_listKey);
    await p.remove(_listTimeKey);
    await p.remove(_recallKey);
  }
}

/// Türkçe küçük harfe çevirir (İ→i, I→ı) ve aksanları korur.
String trLower(String s) => s.replaceAll('İ', 'i').replaceAll('I', 'ı').toLowerCase();

/// Çevrimdışı arama: başlık, etiket ve açıklamada kelime eşleşmesi.
/// Anlamsal arama sunucu gerektirir; burada yalnızca kelimeler sayılır.
List<Bookmark> localSearch(List<Bookmark> items, String query,
    {List<String> tags = const [], bool and = false, String kategori = ''}) {
  final words = trLower(query).split(RegExp(r'\s+')).where((w) => w.length > 1).toList();
  if (words.isEmpty) return const [];
  final scored = <(Bookmark, int)>[];
  for (final b in filterByTags(items, tags, and: and, kategori: kategori)) {
    final title = trLower(b.baslik);
    final tagText = trLower(b.tags.join(' '));
    final desc = trLower(b.aciklama);
    var score = 0;
    for (final w in words) {
      if (title.contains(w)) score += 3;
      if (tagText.contains(w)) score += 2;
      if (desc.contains(w)) score += 1;
    }
    if (score > 0) scored.add((b, score));
  }
  scored.sort((a, b) => b.$2.compareTo(a.$2));
  return [for (final s in scored) s.$1];
}

/// API'deki süzgecin aynısı: etiketlerde VE ise hepsi, VEYA ise en az biri; kategori seçiliyse o grup.
List<Bookmark> filterByTags(List<Bookmark> items, List<String> tags, {bool and = false, String kategori = ''}) {
  if (tags.isEmpty && kategori.isEmpty) return items;
  return items.where((b) {
    if (kategori.isNotEmpty && b.grup != kategori) return false;
    if (tags.isEmpty) return true;
    final has = b.tags.toSet();
    return and ? tags.every(has.contains) : tags.any(has.contains);
  }).toList();
}
