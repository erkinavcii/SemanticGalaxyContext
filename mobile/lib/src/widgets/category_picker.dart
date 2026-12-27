import 'package:material_ui/material_ui.dart';

import '../api/models.dart';

/// Kategori seçimi: kullanılanlar, hazır kategoriler ya da yeni bir ad.
/// Seçilen adı döndürür; "Kategorisiz" için boş metin, vazgeçilirse null.
Future<String?> pickCategory(BuildContext context, {required Bookmark bookmark, BookmarkPage? page}) =>
    showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _CategorySheet(bookmark: bookmark, page: page),
    );

class _CategorySheet extends StatefulWidget {
  const _CategorySheet({required this.bookmark, this.page});

  final Bookmark bookmark;
  final BookmarkPage? page;

  @override
  State<_CategorySheet> createState() => _CategorySheetState();
}

class _CategorySheetState extends State<_CategorySheet> {
  final _name = TextEditingController();

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _submit() {
    final name = _name.text.trim();
    if (name.isNotEmpty) Navigator.pop(context, name);
  }

  @override
  Widget build(BuildContext context) {
    final used = [
      for (final k in widget.page?.kategoriler ?? const <CategoryCount>[])
        if (k.ad != kKategorisiz && k.ad != kAciklamasiz) k.ad,
    ];
    final names = {...used, ...?widget.page?.hazirKategoriler}.toList();
    final current = widget.bookmark.kategori;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.7),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text('Kategori', style: Theme.of(context).textTheme.titleMedium),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: TextField(
              controller: _name,
              textCapitalization: TextCapitalization.sentences,
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => _submit(),
              maxLength: 60,
              decoration: InputDecoration(
                labelText: 'Yeni kategori',
                counterText: '',
                suffixIcon: IconButton(tooltip: 'Ekle', icon: const Icon(Icons.check), onPressed: _submit),
              ),
            ),
          ),
          Flexible(
            child: ListView(shrinkWrap: true, children: [
              for (final ad in names)
                ListTile(
                  title: Text(ad),
                  trailing: ad == current ? const Icon(Icons.check) : null,
                  onTap: () => Navigator.pop(context, ad),
                ),
              if (current.isNotEmpty)
                ListTile(
                  leading: const Icon(Icons.block),
                  title: const Text('Kategorisiz yap'),
                  onTap: () => Navigator.pop(context, ''),
                ),
            ]),
          ),
        ]),
      ),
    );
  }
}
