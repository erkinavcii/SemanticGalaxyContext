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
import 'package:semantic_galaxy/src/offline/offline_store.dart';
import 'package:semantic_galaxy/src/router.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Kategorileri sunucu gibi tutar: süzer, sayar, elle değişeni işaretler.
class CategoryApi extends ApiClient {
  CategoryApi(this.items) : super(baseUrl: 'https://api.test', token: 't');

  List<Bookmark> items;
  final patches = <Map<String, dynamic>>[];
  ImportCounts counts = const ImportCounts();

  @override
  Future<BookmarkPage> list({List<String> tags = const [], bool and = false, bool arsiv = false, String kategori = '', int limit = 100, int offset = 0}) async {
    final rows = filterByTags(items, tags, and: and, kategori: kategori);
    final sayi = <String, int>{};
    for (final b in items) {
      sayi[b.grup] = (sayi[b.grup] ?? 0) + 1;
    }
    return BookmarkPage(rows.length, rows, const [],
        kategoriler: items.any((b) => b.kategori.isNotEmpty)
            ? [for (final e in sayi.entries) CategoryCount(e.key, e.value)]
            : const [],
        hazirKategoriler: const ['Yemek', 'Gezi', 'Spor']);
  }

  @override
  Future<BookmarkDetail> get(String id) async => BookmarkDetail(items.firstWhere((b) => b.id == id), const []);

  @override
  Future<Bookmark> update(String id, Map<String, dynamic> fields) async {
    patches.add(fields);
    final i = items.indexWhere((b) => b.id == id);
    final b = items[i];
    items[i] = Bookmark.fromJson({...b.toJson(), 'kategori': fields['kategori'], 'kategori_kaynak': 'elle'});
    return items[i];
  }

  @override
  Future<ImportCounts> importBatch(List<Map<String, dynamic>> kayitlar, {required String kanal}) async => counts;

  @override
  Future<void> refitGalaxy() async {}
}

Bookmark bm(String id, String baslik, String kategori, {String kaynak = 'oto', String aciklama = 'metin'}) => Bookmark(
    id: id, baslik: baslik, link: '', aciklama: aciklama, tags: const [], kategori: kategori, kategoriKaynak: kaynak);

Future<ProviderContainer> pumpApp(WidgetTester tester, CategoryApi api, {ImportPackage? package}) async {
  tester.view.physicalSize = const Size(1080, 2340);
  tester.view.devicePixelRatio = 2.6;
  addTearDown(tester.view.reset);
  final c = ProviderContainer(retry: (_, _) => null, overrides: [
    configProvider.overrideWith(() => ConfigNotifier(const ApiConfig(baseUrl: 'https://api.test', token: 't'))),
    apiClientProvider.overrideWithValue(api),
    if (package != null) exportReaderProvider.overrideWithValue((_) async => package),
    exportPickerProvider.overrideWithValue(() async => ['/tmp/yok/secilen.zip']),
  ]);
  addTearDown(c.dispose);
  await tester.pumpWidget(UncontrolledProviderScope(
    container: c,
    child: const SemanticGalaxyApp(listenToShares: false, showSplash: false),
  ));
  await tester.pumpAndSettle();
  return c;
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('kategoriye dokununca liste süzülür, ikinci dokunuş kaldırır', (tester) async {
    await pumpApp(tester, CategoryApi([bm('1', 'Fırında makarna', 'Yemek'), bm('2', 'Sakin koy', 'Gezi')]));
    expect(find.text('Fırında makarna'), findsOneWidget);
    await tester.tap(find.text('Gezi 1'));
    await tester.pumpAndSettle();
    expect(find.text('Fırında makarna'), findsNothing);
    expect(find.text('Sakin koy'), findsOneWidget);
    await tester.tap(find.text('Gezi 1'));
    await tester.pumpAndSettle();
    expect(find.text('Fırında makarna'), findsOneWidget);
  });

  testWidgets('kategori yokken kategori satırı görünmez', (tester) async {
    await pumpApp(tester, CategoryApi([bm('1', 'Not', '', kaynak: '')]));
    expect(find.byType(ChoiceChip), findsNothing);
  });

  testWidgets('yanlış kategori kayıttan değiştirilir, süzgeçte kilitlenmez', (tester) async {
    final api = CategoryApi([bm('1', 'Fırında makarna', 'Gezi'), bm('2', 'Eski not', '', kaynak: '')]);
    await pumpApp(tester, api);
    await tester.tap(find.text('Gezi 1'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Fırında makarna'));
    await tester.pumpAndSettle();
    expect(find.textContaining('tahmin edildi'), findsOneWidget);

    await tester.tap(find.widgetWithText(ActionChip, 'Gezi'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ListTile, 'Yemek'));
    await tester.pumpAndSettle();
    expect(api.patches, [
      {'kategori': 'Yemek'}
    ]);
    expect(find.widgetWithText(ActionChip, 'Yemek'), findsOneWidget);
    expect(find.textContaining('tahmin edildi'), findsNothing);

    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Bu seçimle kayıt yok.'), findsOneWidget);
    await tester.tap(find.text('Gezi 0'));
    await tester.pumpAndSettle();
    expect(find.text('Fırında makarna'), findsOneWidget);
  });

  testWidgets('yeni ad yazılabilir, Kategorisiz yapılabilir', (tester) async {
    final api = CategoryApi([bm('1', 'Fırında makarna', 'Yemek')]);
    await pumpApp(tester, api);
    await tester.tap(find.text('Fırında makarna'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(ActionChip));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), ' Hafta sonu ');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(api.patches.last, {'kategori': 'Hafta sonu'});
    await tester.tap(find.byType(ActionChip));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kategorisiz yap'));
    await tester.pumpAndSettle();
    expect(api.patches.last, {'kategori': ''});
    expect(find.widgetWithText(ActionChip, kKategorisiz), findsOneWidget);
  });

  testWidgets('aktarma sonunda dağılım görünür, dokununca o kategori açılır', (tester) async {
    final api = CategoryApi([bm('1', 'Fırında makarna', 'Yemek'), bm('2', 'Sakin koy', 'Gezi')])
      ..counts = const ImportCounts(
          zatenVar: 3, kategoriVerilen: 3, kategoriler: {kKategorisiz: 5, 'Gezi': 1, 'Yemek': 2}, kategoriUyari: 'Model açılamadı.');
    final c = await pumpApp(
      tester,
      api,
      package: const ImportPackage(kanal: 'import_instagram', kayitlar: [
        ImportItem(link: 'a', baslik: 'A', aciklama: 'x'),
        ImportItem(link: 'b', baslik: 'B', kategori: 'Yaz'),
      ]),
    );
    final n = c.read(bulkImportProvider.notifier);
    await n.pick();
    expect(c.read(bulkImportProvider).paket!.kategorisiz, 1);
    await n.start();
    expect(c.read(bulkImportProvider).siraliKategoriler.map((k) => k.ad), ['Yemek', 'Gezi', kKategorisiz]);

    unawaited(c.read(routerProvider).push('/aktar'));
    await tester.pumpAndSettle();
    expect(find.text('3 gönderiye kategori verildi'), findsOneWidget);
    expect(find.text('Model açılamadı.'), findsOneWidget);
    await tester.tap(find.widgetWithText(ActionChip, 'Gezi 1'));
    await tester.pumpAndSettle();
    expect(find.text('Sakin koy'), findsOneWidget);
    expect(find.text('Fırında makarna'), findsNothing);
  });
}
