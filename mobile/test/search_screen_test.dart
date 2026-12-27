import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:semantic_galaxy/main.dart';
import 'package:semantic_galaxy/src/api/api_client.dart';
import 'package:semantic_galaxy/src/api/models.dart';
import 'package:semantic_galaxy/src/config.dart';
import 'package:shared_preferences/shared_preferences.dart';

Bookmark bm(String id, String baslik, {String? rozet}) =>
    Bookmark(id: id, baslik: baslik, link: '', aciklama: 'açıklama $id', tags: const ['kod'], rozet: rozet);

class FakeApi extends ApiClient {
  FakeApi() : super(baseUrl: 'https://api.test', token: 't');

  final queries = <String>[];

  @override
  Future<BookmarkPage> list({List<String> tags = const [], bool and = false, bool arsiv = false, String kategori = '', int limit = 100, int offset = 0}) async =>
      BookmarkPage(2, [bm('1', 'Python notları'), bm('2', 'Kedi bakımı')], ['kod']);

  @override
  Future<List<Bookmark>> search(String q, {List<String> tags = const [], bool and = false, double minSkor = 0, String kategori = '', int k = 30}) async {
    queries.add(q);
    return [bm('2', 'Kedi bakımı', rozet: 'Yüksek')];
  }
}

Widget app(FakeApi api, {ApiConfig config = const ApiConfig(baseUrl: 'https://api.test', token: 't')}) =>
    ProviderScope(
      overrides: [
        configProvider.overrideWith(() => ConfigNotifier(config)),
        apiClientProvider.overrideWithValue(api),
      ],
      child: const SemanticGalaxyApp(listenToShares: false),
    );

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('liste açılır, arama 300 ms sonra gider ve rozet görünür', (tester) async {
    final api = FakeApi();
    await tester.pumpWidget(app(api));
    await tester.pumpAndSettle();
    expect(find.text('Python notları'), findsOneWidget);
    expect(find.text('kod'), findsOneWidget); // etiket filtresi

    await tester.enterText(find.byType(TextField), 'evcil hayvan');
    await tester.pump(const Duration(milliseconds: 100));
    expect(api.queries, isEmpty);
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();
    expect(api.queries, ['evcil hayvan']);
    expect(find.text('Yüksek'), findsOneWidget);
    expect(find.text('Python notları'), findsNothing);
  });

  testWidgets('ayar yoksa Ayarlar ekranı açılır', (tester) async {
    await tester.pumpWidget(app(FakeApi(), config: const ApiConfig()));
    await tester.pumpAndSettle();
    expect(find.text('Ayarlar'), findsOneWidget);
    expect(find.text('Bağlantıyı test et'), findsOneWidget);
  });
}
