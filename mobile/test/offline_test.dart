import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:semantic_galaxy/src/api/api_client.dart';
import 'package:semantic_galaxy/src/api/models.dart';
import 'package:semantic_galaxy/src/config.dart';
import 'package:semantic_galaxy/src/offline/add_queue.dart';
import 'package:semantic_galaxy/src/offline/offline_store.dart';
import 'package:semantic_galaxy/src/offline/offline_widgets.dart';
import 'package:semantic_galaxy/src/state.dart';
import 'package:shared_preferences/shared_preferences.dart';

Bookmark bm(String id, String baslik, {String aciklama = '', List<String> tags = const []}) =>
    Bookmark(id: id, baslik: baslik, link: '', aciklama: aciklama, tags: tags);

ApiException get offline => ApiException('baglanti', 'Sunucuya ulaşılamadı.');

/// İstenen yanıtı ya da hatayı döndüren sahte API.
class ScriptedApi extends ApiClient {
  ScriptedApi() : super(baseUrl: 'https://api.test', token: 't');

  bool down = false;
  final addErrors = <ApiException?>[];
  final added = <Map<String, Object>>[];
  BookmarkPage page = BookmarkPage(2, [
    bm('1', 'Python notları', aciklama: 'liste ve sözlük', tags: ['kod']),
    bm('2', 'Kedi bakımı', aciklama: 'mama ve aşı', tags: ['evcil']),
  ], ['evcil', 'kod']);

  @override
  Future<BookmarkPage> list({List<String> tags = const [], bool and = false, bool arsiv = false, String kategori = '', int limit = 100, int offset = 0}) async {
    if (down) throw offline;
    return page;
  }

  @override
  Future<List<Bookmark>> search(String q, {List<String> tags = const [], bool and = false, double minSkor = 0, String kategori = '', int k = 30}) async {
    if (down) throw offline;
    return [page.kayitlar.last];
  }

  @override
  Future<RecallDay> recallToday() async {
    if (down) throw offline;
    return RecallDay('2026-12-14', [page.kayitlar.first], 0);
  }

  @override
  Future<BookmarkDetail> get(String id) async {
    if (down) throw offline;
    return BookmarkDetail(page.kayitlar.firstWhere((b) => b.id == id), const []);
  }

  @override
  Future<Bookmark> add({required String baslik, required String aciklama, String link = '', List<String> tags = const [], String gorsel = '', bool force = false, bool paylasimdan = false}) async {
    if (down) throw offline;
    final err = addErrors.isNotEmpty ? addErrors.removeAt(0) : null;
    if (err != null) throw err;
    added.add({'baslik': baslik, 'force': force, 'paylasimdan': paylasimdan});
    return bm('${added.length + 10}', baslik);
  }
}

ProviderContainer makeContainer(ScriptedApi api) {
  // Riverpod 3 hatada otomatik yeniden dener; testte hatanın hemen görünmesi için kapalı.
  final c = ProviderContainer(retry: (_, _) => null, overrides: [
    configProvider.overrideWith(() => ConfigNotifier(const ApiConfig(baseUrl: 'https://api.test', token: 't'))),
    apiClientProvider.overrideWithValue(api),
  ]);
  addTearDown(c.dispose);
  return c;
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('localSearch', () {
    final items = [
      bm('1', 'Python notları', aciklama: 'liste', tags: ['kod']),
      bm('2', 'İstanbul gezisi', aciklama: 'python yok', tags: ['seyahat']),
      bm('3', 'Kedi', aciklama: 'mama', tags: ['evcil']),
    ];

    test('başlık eşleşmesi açıklamadan önce gelir', () {
      expect(localSearch(items, 'python').map((b) => b.id), ['1', '2']);
    });

    test('Türkçe büyük İ doğru küçülür', () {
      expect(localSearch(items, 'istanbul').map((b) => b.id), ['2']);
      expect(localSearch(items, 'İSTANBUL').map((b) => b.id), ['2']);
    });

    test('etiket filtresi uygulanır, tek harf yok sayılır', () {
      expect(localSearch(items, 'python', tags: ['seyahat']).map((b) => b.id), ['2']);
      expect(localSearch(items, 'a'), isEmpty);
    });
  });

  test('filterByTags VE / VEYA', () {
    final items = [bm('1', 'a', tags: ['x', 'y']), bm('2', 'b', tags: ['x'])];
    expect(filterByTags(items, ['x', 'y']).length, 2);
    expect(filterByTags(items, ['x', 'y'], and: true).map((b) => b.id), ['1']);
  });

  test('kategori süzgeci boş grupları da ayırır', () {
    Bookmark k(String id, String kategori, {String aciklama = 'metin'}) => Bookmark(
        id: id, baslik: id, link: '', aciklama: aciklama, tags: const ['x'], kategori: kategori, kategoriKaynak: 'oto');
    final items = [k('1', 'Yemek'), k('2', ''), k('3', '', aciklama: ' '), k('4', 'Gezi')];
    List<String> ids(String kategori) => [for (final b in filterByTags(items, const [], kategori: kategori)) b.id];
    expect(ids('Yemek'), ['1']);
    expect(ids(kKategorisiz), ['2']);
    expect(ids(kAciklamasiz), ['3']);
    expect(localSearch(items, 'metin', kategori: 'Gezi').single.id, '4');
    // Önbelleğe yazılıp okununca kategori kaybolmaz
    final b = Bookmark.fromJson(items.first.toJson());
    expect((b.kategori, b.kategoriOtomatik), ('Yemek', true));
  });

  test('cacheAge metni', () {
    final now = DateTime(2026, 12, 14, 12);
    expect(cacheAge(now.subtract(const Duration(minutes: 5)), now: now), '5 dakika önce');
    expect(cacheAge(now.subtract(const Duration(hours: 3)), now: now), '3 saat önce');
    expect(cacheAge(now.subtract(const Duration(days: 2)), now: now), '2 gün önce');
  });

  test('liste önbelleğe yazılır, bağlantı yokken oradan gelir', () async {
    final api = ScriptedApi();
    final c = makeContainer(api);
    final online = await c.read(bookmarkPageProvider.future);
    expect(online.cevrimdisi, isFalse);

    api.down = true;
    c.read(revisionProvider.notifier).bump();
    final cached = await c.read(bookmarkPageProvider.future);
    expect(cached.cevrimdisi, isTrue);
    expect(cached.kayitlar.map((b) => b.baslik), ['Python notları', 'Kedi bakımı']);
    expect(cached.kaydedilme, isNotNull);

    c.read(searchFilterProvider.notifier).setQuery('mama');
    final r = await c.read(searchResultsProvider.future);
    expect(r.cevrimdisi, isTrue);
    expect(r.kayitlar.single.id, '2');

    final d = await c.read(detailProvider('1').future);
    expect(d.cevrimdisi, isTrue);
    expect(d.kayit.baslik, 'Python notları');
  });

  test('önbellek yoksa bağlantı hatası olduğu gibi gelir', () async {
    final api = ScriptedApi()..down = true;
    final c = makeContainer(api);
    await expectLater(c.read(bookmarkPageProvider.future), throwsA(isA<ApiException>()));
  });

  test('Bugün Hatırla önbellekten', () async {
    final api = ScriptedApi();
    final c = makeContainer(api);
    await c.read(recallProvider.future);
    api.down = true;
    c.read(revisionProvider.notifier).bump();
    final day = await c.read(recallProvider.future);
    expect(day.cevrimdisi, isTrue);
    expect(day.kayitlar.single.baslik, 'Python notları');
  });

  group('ekleme sırası', () {
    test('sıra kalıcıdır ve bağlantı gelince gönderilir', () async {
      final api = ScriptedApi()..down = true;
      final c = makeContainer(api);
      final q = c.read(addQueueProvider.notifier);
      await q.enqueue(baslik: 'A', aciklama: 'a', paylasimdan: true);
      await q.enqueue(baslik: 'B', aciklama: 'b');

      var report = await q.flush();
      expect(report.baglantiYok, isTrue);
      expect(c.read(addQueueProvider).length, 2);

      // Uygulama kapanıp açılmış gibi: yeni container sırayı diskten okur.
      api.down = false;
      final c2 = makeContainer(api);
      report = await c2.read(addQueueProvider.notifier).flush();
      expect(report.gonderilen, 2);
      expect(c2.read(addQueueProvider), isEmpty);
      expect(api.added.map((a) => a['baslik']), ['A', 'B']);
      expect(api.added.first['paylasimdan'], isTrue);
      expect(report.mesaj, '2 bekleyen kayıt gönderildi.');
    });

    test('kopya link düşülür, çok benzer yine de kaydedilir, diğer hata sırada kalır', () async {
      final api = ScriptedApi();
      api.addErrors.addAll([
        ApiException('kopya_link', 'Bu link zaten kayıtlı.'),
        ApiException('cok_benzer', 'Çok benzer kayıt var.'),
        null, // force ile ikinci deneme
        ApiException('gecersiz', 'Başlık çok uzun.'),
      ]);
      final c = makeContainer(api);
      final q = c.read(addQueueProvider.notifier);
      for (final t in ['kopya', 'benzer', 'uzun']) {
        await q.enqueue(baslik: t, aciklama: t);
      }
      final report = await q.flush();
      expect(report.zatenKayitli, 1);
      expect(report.gonderilen, 1);
      expect(report.reddedilen, 1);
      expect(api.added.single, {'baslik': 'benzer', 'force': true, 'paylasimdan': false});
      final left = c.read(addQueueProvider);
      expect(left.single.baslik, 'uzun');
      expect(left.single.sonHata, 'Başlık çok uzun.');

      // Otomatik tur reddedileni tekrar denemez; "Şimdi gönder" dener.
      expect((await q.flush()).bosMu, isTrue);
      expect((await q.flush(hepsi: true)).gonderilen, 1);
      expect(c.read(addQueueProvider), isEmpty);
    });
  });
}
