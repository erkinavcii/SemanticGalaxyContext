import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/models.dart';
import 'config.dart';

/// Arama ekranındaki seçimler. Galaksi aynı sorguyu "Sorgu Yıldızı" olarak gösterir.
class SearchFilter {
  const SearchFilter({this.query = '', this.tags = const [], this.and = false, this.minSkor = 0});

  final String query;
  final List<String> tags;
  final bool and;
  final double minSkor;

  SearchFilter copyWith({String? query, List<String>? tags, bool? and, double? minSkor}) =>
      SearchFilter(
        query: query ?? this.query,
        tags: tags ?? this.tags,
        and: and ?? this.and,
        minSkor: minSkor ?? this.minSkor,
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

/// Liste (etiketlerle birlikte). Arama kutusu boşken gösterilir.
final bookmarkPageProvider = FutureProvider<BookmarkPage>((ref) {
  ref.watch(revisionProvider);
  final f = ref.watch(searchFilterProvider);
  return ref.watch(apiClientProvider).list(tags: f.tags, and: f.and);
});

/// Arama sonuçları. Sorgu boşsa boş liste.
final searchResultsProvider = FutureProvider<List<Bookmark>>((ref) {
  ref.watch(revisionProvider);
  final f = ref.watch(searchFilterProvider);
  if (f.query.isEmpty) return Future.value(const []);
  return ref.watch(apiClientProvider).search(f.query, tags: f.tags, and: f.and, minSkor: f.minSkor);
});

final recallProvider = FutureProvider<RecallDay>((ref) {
  ref.watch(revisionProvider);
  return ref.watch(apiClientProvider).recallToday();
});

final detailProvider = FutureProvider.family<BookmarkDetail, String>((ref, id) {
  ref.watch(revisionProvider);
  return ref.watch(apiClientProvider).get(id);
});
