import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/api_client.dart';
import 'api/models.dart';
import 'config.dart';
import 'offline/add_queue.dart';
import 'offline/offline_store.dart';

/// Arama ekranındaki seçimler. Galaksi aynı sorguyu "Sorgu Yıldızı" olarak gösterir.
class SearchFilter {
  const SearchFilter({this.query = '', this.tags = const [], this.and = false, this.minSkor = 0, this.kategori = ''});

  final String query;
  final List<String> tags;
  final bool and;
  final double minSkor;

  /// Seçili kategori ya da boş kategori grubu; hepsi için boş.
  final String kategori;

  bool get suzuluyor => tags.isNotEmpty || kategori.isNotEmpty;

  SearchFilter copyWith({String? query, List<String>? tags, bool? and, double? minSkor, String? kategori}) =>
      SearchFilter(
        query: query ?? this.query,
        tags: tags ?? this.tags,
        and: and ?? this.and,
        minSkor: minSkor ?? this.minSkor,
        kategori: kategori ?? this.kategori,
      );
}

class SearchFilterNotifier extends Notifier<SearchFilter> {
  @override
  SearchFilter build() => const SearchFilter();

  void setQuery(String q) => state = state.copyWith(query: q.trim());
  void toggleTag(String tag) {
    final tags = [...state.tags];
    tags.contains(tag) ? tags.remove(tag) : tags.add(tag);
    state = state.copyWith(tags: tags);
  }

  /// Aynı kategoriye ikinci dokunuş süzgeci kaldırır.
  void toggleKategori(String ad) => state = state.copyWith(kategori: state.kategori == ad ? '' : ad);
  void setKategori(String ad) => state = state.copyWith(kategori: ad);
  void setAnd(bool and) => state = state.copyWith(and: and);
  void setMinSkor(double v) => state = state.copyWith(minSkor: v);
}

final searchFilterProvider =
    NotifierProvider<SearchFilterNotifier, SearchFilter>(SearchFilterNotifier.new);

/// Kayıt eklenince/değişince artırılır; listeler yeniden yüklenir.
class RevisionNotifier extends Notifier<int> {
  @override
  int build() => 0;
  void bump() => state++;
}

final revisionProvider = NotifierProvider<RevisionNotifier, int>(RevisionNotifier.new);

/// Sunucu istek başına en çok 500 kayıt verir; toplu aktarmadan sonra hepsi listede ve çevrimdışı
/// önbellekte olsun diye sayfalar sırayla alınır.
Future<BookmarkPage> _loadAll(ApiClient api, SearchFilter f) async {
  const size = 500;
  final first = await api.list(tags: f.tags, and: f.and, kategori: f.kategori, limit: size);
  final items = [...first.kayitlar];
  while (items.length < first.toplam) {
    final next =
        await api.list(tags: f.tags, and: f.and, kategori: f.kategori, limit: size, offset: items.length);
    if (next.kayitlar.isEmpty) break;
    items.addAll(next.kayitlar);
  }
  return BookmarkPage(first.toplam, items, first.etiketler,
      kategoriler: first.kategoriler, hazirKategoriler: first.hazirKategoriler);
}

/// Liste (etiketlerle birlikte). Arama kutusu boşken gösterilir.
/// Filtresiz liste her başarılı yüklemede önbelleğe yazılır; bağlantı yoksa
/// önbellekteki liste (etiket ve kategori filtresi cihazda uygulanarak) gösterilir.
final bookmarkPageProvider = FutureProvider<BookmarkPage>((ref) async {
  ref.watch(revisionProvider);
  final f = ref.watch(searchFilterProvider);
  final store = ref.watch(offlineStoreProvider);
  try {
    final page = await _loadAll(ref.watch(apiClientProvider), f);
    if (!f.suzuluyor) await store.saveList(page);
    return page;
  } on ApiException catch (e) {
    if (!e.baglantiYok) rethrow;
    final cached = await store.loadList();
    if (cached == null) rethrow;
    final items = filterByTags(cached.kayitlar, f.tags, and: f.and, kategori: f.kategori);
    return BookmarkPage(items.length, items, cached.etiketler,
        kategoriler: cached.kategoriler,
        hazirKategoriler: cached.hazirKategoriler,
        cevrimdisi: true,
        kaydedilme: cached.kaydedilme);
  }
});

/// Arama sonucu; çevrimdışıysa sonuçlar önbellekteki listede kelime eşleşmesidir.
class SearchResults {
  const SearchResults(this.kayitlar, {this.cevrimdisi = false});
  final List<Bookmark> kayitlar;
  final bool cevrimdisi;
}

/// Arama sonuçları. Sorgu boşsa boş liste.
final searchResultsProvider = FutureProvider<SearchResults>((ref) async {
  ref.watch(revisionProvider);
  final f = ref.watch(searchFilterProvider);
  if (f.query.isEmpty) return const SearchResults([]);
  try {
    final items = await ref
        .watch(apiClientProvider)
        .search(f.query, tags: f.tags, and: f.and, minSkor: f.minSkor, kategori: f.kategori);
    return SearchResults(items);
  } on ApiException catch (e) {
    if (!e.baglantiYok) rethrow;
    final cached = await ref.watch(offlineStoreProvider).loadList();
    if (cached == null) rethrow;
    return SearchResults(
        localSearch(cached.kayitlar, f.query, tags: f.tags, and: f.and, kategori: f.kategori),
        cevrimdisi: true);
  }
});

final recallProvider = FutureProvider<RecallDay>((ref) async {
  ref.watch(revisionProvider);
  final store = ref.watch(offlineStoreProvider);
  try {
    final day = await ref.watch(apiClientProvider).recallToday();
    await store.saveRecall(day);
    return day;
  } on ApiException catch (e) {
    if (!e.baglantiYok) rethrow;
    return await store.loadRecall() ?? (throw e);
  }
});

/// Kayıt ayrıntısı; çevrimdışıysa önbellekteki listeden (komşular olmadan).
final detailProvider = FutureProvider.family<BookmarkDetail, String>((ref, id) async {
  ref.watch(revisionProvider);
  try {
    return await ref.watch(apiClientProvider).get(id);
  } on ApiException catch (e) {
    if (!e.baglantiYok) rethrow;
    final store = ref.watch(offlineStoreProvider);
    final pools = [(await store.loadList())?.kayitlar, (await store.loadRecall())?.kayitlar];
    for (final pool in pools) {
      for (final b in pool ?? const <Bookmark>[]) {
        if (b.id == id) return BookmarkDetail(b, const [], cevrimdisi: true);
      }
    }
    rethrow;
  }
});
