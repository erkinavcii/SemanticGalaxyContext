import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../offline/offline_widgets.dart';
import '../state.dart';
import '../widgets.dart';

class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({super.key});

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _controller = TextEditingController();
  Timer? _debounce;

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _onChanged(String text) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () {
      ref.read(searchFilterProvider.notifier).setQuery(text);
    });
  }

  void _lucky(List<Bookmark> results) {
    if (results.isNotEmpty) context.push('/kayit/${Uri.encodeComponent(results.first.id)}');
  }

  @override
  Widget build(BuildContext context) {
    final filter = ref.watch(searchFilterProvider);
    final page = ref.watch(bookmarkPageProvider);
    final searching = filter.query.isNotEmpty;
    final results = ref.watch(searchResultsProvider);
    final tags = page.value?.etiketler ?? const <String>[];

    return Scaffold(
      appBar: AppBar(
        title: const Text('Semantic Galaxy'),
        actions: [
          IconButton(
            tooltip: 'Ayarlar',
            icon: const Icon(Icons.settings_outlined),
            onPressed: () => context.push('/ayarlar'),
          ),
        ],
      ),
      body: Column(children: [
        const PendingQueueBanner(),
        if (searching ? (results.value?.cevrimdisi ?? false) : (page.value?.cevrimdisi ?? false))
          OfflineNotice(searching
              ? 'Çevrimdışı: kayıtlı listede kelimeyle arıyorum, anlam araması bağlantı gelince.'
              : 'Çevrimdışı: son kaydedilen liste (${cacheAge(page.value?.kaydedilme)}).'),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: TextField(
            controller: _controller,
            onChanged: _onChanged,
            textInputAction: TextInputAction.search,
            decoration: InputDecoration(
              hintText: 'Anlamına göre ara…',
              prefixIcon: const Icon(Icons.search),
              border: const OutlineInputBorder(),
              suffixIcon: searching
                  ? IconButton(
                      tooltip: 'Şanslıyım',
                      icon: const Icon(Icons.casino_outlined),
                      onPressed: () => _lucky(results.value?.kayitlar ?? const []),
                    )
                  : null,
            ),
          ),
        ),
        if (tags.isNotEmpty)
          SizedBox(
            height: 48,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 8),
              children: [
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  child: ChoiceChip(
                    label: Text(filter.and ? 'VE' : 'VEYA'),
                    selected: filter.and,
                    onSelected: (v) => ref.read(searchFilterProvider.notifier).setAnd(v),
                  ),
                ),
                for (final t in tags)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 4),
                    child: FilterChip(
                      label: Text(t),
                      selected: filter.tags.contains(t),
                      onSelected: (_) => ref.read(searchFilterProvider.notifier).toggleTag(t),
                    ),
                  ),
              ],
            ),
          ),
        if (searching && !(results.value?.cevrimdisi ?? false))
          Row(children: [
            const SizedBox(width: 16),
            const Text('En az alaka'),
            Expanded(
              child: Slider(
                value: filter.minSkor,
                max: 0.8,
                divisions: 8,
                label: filter.minSkor.toStringAsFixed(1),
                onChanged: (v) => ref.read(searchFilterProvider.notifier).setMinSkor(v),
              ),
            ),
          ]),
        Expanded(
          child: searching
              ? results.when(
                  data: (r) => _list(r.kayitlar, empty: 'Bu aramayla eşleşen kayıt yok.'),
                  loading: () => const Center(child: CircularProgressIndicator()),
                  error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(searchResultsProvider)),
                )
              : page.when(
                  data: (p) => _list(p.kayitlar, empty: 'Henüz kayıt yok. + ile ekleyebilirsin.'),
                  loading: () => const Center(child: CircularProgressIndicator()),
                  error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(bookmarkPageProvider)),
                ),
        ),
      ]),
    );
  }

  Widget _list(List<Bookmark> items, {required String empty}) {
    if (items.isEmpty) return Center(child: Text(empty));
    return RefreshIndicator(
      onRefresh: () async => ref.read(revisionProvider.notifier).bump(),
      child: ListView.separated(
        itemCount: items.length,
        separatorBuilder: (_, _) => const Divider(height: 1),
        itemBuilder: (context, i) => BookmarkTile(
          bookmark: items[i],
          onTap: () => context.push('/kayit/${Uri.encodeComponent(items[i].id)}'),
        ),
      ),
    );
  }
}
