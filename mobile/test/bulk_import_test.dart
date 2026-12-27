import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:semantic_galaxy/main.dart';
import 'package:semantic_galaxy/src/api/api_client.dart';
import 'package:semantic_galaxy/src/api/models.dart';
import 'package:semantic_galaxy/src/config.dart';
import 'package:semantic_galaxy/src/importing/bulk_import.dart';
import 'package:semantic_galaxy/src/importing/import_models.dart';
import 'package:semantic_galaxy/src/router.dart';
import 'package:semantic_galaxy/src/state.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Sunucu gibi davranır: aynı linki ikinci kez eklemez, sayfa sayfa listeler.
class ImportApi extends ApiClient {
  ImportApi() : super(baseUrl: 'https://api.test', token: 't');

  final links = <String>[];
  final batches = <int>[];
  int refits = 0;
  ApiException? failOnce;
  int failAtBatch = -1;
  Completer<void>? gate;

  @override
  Future<ImportCounts> importBatch(List<Map<String, dynamic>> kayitlar, {required String kanal}) async {
    expect(kanal, 'import_instagram');
    if (gate != null) await gate!.future;
    if (failOnce != null && batches.length == failAtBatch) {
      final e = failOnce!;
      failOnce = null;
      throw e;
    }
    batches.add(kayitlar.length);
    var added = 0;
    for (final k in kayitlar) {
      if (links.contains(k['link'])) continue;
      links.add(k['link'] as String);
      added++;
    }
    return ImportCounts(eklendi: added, zatenVar: kayitlar.length - added);
  }

  @override
  Future<void> refitGalaxy() async => refits++;

  @override
  Future<BookmarkPage> list({List<String> tags = const [], bool and = false, bool arsiv = false, String kategori = '', int limit = 100, int offset = 0}) async {
    final rows = links.reversed.skip(offset).take(limit);
    return BookmarkPage(links.length, [
      for (final l in rows) Bookmark(id: l, baslik: 'Kayıt $l', link: l, aciklama: '', tags: const ['yemek']),
    ], links.isEmpty ? [] : ['yemek']);
  }

  @override
  Future<String> galaxyHtml({String q = ''}) async => '<html></html>';
}

ImportPackage package(int n, {int noText = 0}) => ImportPackage(
      kanal: 'import_instagram',
      koleksiyonlar: const ['Yemek'],
      kayitlar: [
        for (var i = 0; i < n; i++)
          ImportItem(link: 'l$i', baslik: 'Gönderi $i', aciklama: i < noText ? '' : 'metin', tags: const ['Yemek']),
      ],
    );

ProviderContainer container(ImportApi api, ExportReader reader) {
  final c = ProviderContainer(retry: (_, _) => null, overrides: [
    configProvider.overrideWith(() => ConfigNotifier(const ApiConfig(baseUrl: 'https://api.test', token: 't'))),
    apiClientProvider.overrideWithValue(api),
    exportReaderProvider.overrideWithValue(reader),
    exportPickerProvider.overrideWithValue(() async => ['/tmp/yok/secilen.zip']),
  ]);
  addTearDown(c.dispose);
  return c;
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('parti parti gönderir, sayıları toplar, sonunda yıldızları bir kez yerleştirir', () async {
    final api = ImportApi()..links.addAll(['l1', 'l2']);
    final c = container(api, (_) async => package(100));
    final n = c.read(bulkImportProvider.notifier);
    await n.pick();
    expect(c.read(bulkImportProvider).asama, ImportStage.hazir);
    await n.start();
    final s = c.read(bulkImportProvider);
    expect(s.asama, ImportStage.bitti);
    expect(api.batches, [40, 40, 20]);
    expect((s.sira, s.eklenen, s.zatenVar, s.hatali), (100, 98, 2, 0));
    expect(api.refits, 1);
    expect(c.read(revisionProvider), 1);
  });

  test('bağlantı koparsa durur, devam edince kaldığı partiden sürer', () async {
    final api = ImportApi()
      ..failAtBatch = 1
      ..failOnce = ApiException('baglanti', 'Sunucuya ulaşılamadı.');
    final c = container(api, (_) async => package(100));
    final n = c.read(bulkImportProvider.notifier);
    await n.pick();
    await n.start();
    var s = c.read(bulkImportProvider);
    expect((s.asama, s.sira, s.eklenen, s.mesaj), (ImportStage.durdu, 40, 40, 'Sunucuya ulaşılamadı.'));
    await n.start();
    s = c.read(bulkImportProvider);
    expect((s.asama, s.sira, s.eklenen), (ImportStage.bitti, 100, 100));
    expect(api.batches, [40, 40, 20]);
  });

  test('aynı dosya ikinci kez aktarılınca yeni kayıt oluşmaz', () async {
    final api = ImportApi();
    final c = container(api, (_) async => package(10));
    final n = c.read(bulkImportProvider.notifier);
    for (var i = 0; i < 2; i++) {
      await n.pick();
      await n.start();
    }
    final s = c.read(bulkImportProvider);
    expect((s.eklenen, s.zatenVar, api.links.length, api.refits), (0, 10, 10, 1));
  });

  test('eski sunucuda ne yapılacağını söyler, okuma hatasını gösterir', () async {
    final api = ImportApi()
      ..failAtBatch = 0
      ..failOnce = ApiException('bilinmeyen', 'Beklenmeyen hata (405).', status: 405);
    final c = container(api, (_) async => package(5));
    final n = c.read(bulkImportProvider.notifier);
    await n.pick();
    await n.start();
    expect(c.read(bulkImportProvider).mesaj, contains('projeyi güncelleyip'));

    final c2 = container(ImportApi(), (_) async => throw const ImportFormatException('Bu dosyayı tanımadım.'));
    await c2.read(bulkImportProvider.notifier).pick();
    final s = c2.read(bulkImportProvider);
    expect((s.asama, s.mesaj), (ImportStage.bos, 'Bu dosyayı tanımadım.'));
  });

  test('yalnızca uygulamanın kendi önbelleğindeki kopya silinir', () {
    expect(isAppCacheCopy('/data/user/0/com.x/cache/file_picker/1/instagram.zip'), isTrue);
    expect(isAppCacheCopy('/storage/emulated/0/Download/instagram.zip'), isFalse);
    expect(isAppCacheCopy('/home/erkin/cache/instagram.zip'), isFalse);
  });

  test('500\'den fazla kayıtta liste bütün sayfaları alır', () async {
    final api = ImportApi()..links.addAll([for (var i = 0; i < 1234; i++) 'l$i']);
    final c = container(api, (_) async => package(0));
    final page = await c.read(bookmarkPageProvider.future);
    expect(page.kayitlar.length, 1234);
    expect(page.kayitlar.map((k) => k.id).toSet().length, 1234);
  });

  testWidgets('boş listeden aktarmaya: seç, önizle, aktar, sonuç', (tester) async {
    tester.view.physicalSize = const Size(1080, 2340);
    tester.view.devicePixelRatio = 2.6;
    addTearDown(tester.view.reset);
    final api = ImportApi();
    final c = container(api, (_) async => package(50, noText: 12));
    await tester.pumpWidget(UncontrolledProviderScope(
      container: c,
      child: const SemanticGalaxyApp(listenToShares: false, showSplash: false),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Instagram\'dan aktar'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Kaydedilenler'), findsOneWidget);

    await tester.tap(find.text('Dosya seç'));
    await tester.pumpAndSettle();
    expect(find.text('50 gönderi bulundu'), findsOneWidget);
    expect(find.textContaining('38 tanesinin açıklaması var'), findsOneWidget);
    expect(find.text('Yemek'), findsOneWidget);

    api.gate = Completer<void>();
    await tester.tap(find.text('50 gönderiyi aktar'));
    await tester.pump();
    expect(find.text('0 / 50 gönderi'), findsOneWidget);
    expect(find.text('Durdur'), findsOneWidget);
    api.gate!.complete();
    api.gate = null;
    await tester.pumpAndSettle();
    expect(find.text('50 gönderi galaksine eklendi'), findsOneWidget);

    await tester.tap(find.text('Listeye dön'));
    await tester.pumpAndSettle();
    expect(c.read(routerProvider).routerDelegate.currentConfiguration.uri.path, '/');
    expect(find.text('Kayıt l49'), findsOneWidget);
  });
}
