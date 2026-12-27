import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../config.dart';
import '../offline/add_queue.dart';
import '../state.dart';
import '../util/share_text.dart';
import '../widgets.dart';

class AddScreen extends ConsumerStatefulWidget {
  const AddScreen({super.key, this.initialLink = '', this.initialTitle = '', this.fromShare = false});

  final String initialLink;
  final String initialTitle;
  final bool fromShare;

  @override
  ConsumerState<AddScreen> createState() => _AddScreenState();
}

class _AddScreenState extends ConsumerState<AddScreen> {
  late final TextEditingController _link;
  late final TextEditingController _title;
  final _desc = TextEditingController();
  final _tags = TextEditingController();
  String _image = '';
  bool _busy = false;
  List<String> _suggested = const [];

  @override
  void initState() {
    super.initState();
    _link = TextEditingController(text: widget.initialLink);
    _title = TextEditingController(text: widget.initialTitle);
    if (widget.initialLink.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _fetchPreview());
    }
  }

  @override
  void dispose() {
    for (final c in [_link, _title, _desc, _tags]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
    } on ApiException catch (e) {
      if (mounted) showMessage(context, e.mesaj);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Linkten başlık, açıklama, görsel ve etiket adaylarını getirir; kullanıcının yazdıklarını ezmez.
  Future<void> _fetchPreview() => _run(() async {
        final url = _link.text.trim();
        if (url.isEmpty) return;
        final p = await ref.read(apiClientProvider).enrich(url);
        if (!mounted) return;
        setState(() {
          if (p.url.isNotEmpty) _link.text = p.url;
          if (_title.text.trim().isEmpty) _title.text = p.title;
          if (_desc.text.trim().isEmpty) _desc.text = p.description;
          if (_tags.text.trim().isEmpty && p.tagCandidates.isNotEmpty) {
            _tags.text = p.tagCandidates.take(5).join(', ');
          }
          _image = p.image;
        });
        if (!p.ok && p.error.isNotEmpty && mounted) {
          showMessage(context, 'Önizleme alınamadı. Kısa bir başlık yazman yeter.');
        }
      });

  Future<void> _suggestTags() => _run(() async {
        final text = '${_title.text} ${_desc.text}'.trim();
        if (text.isEmpty) return;
        final tags = await ref.read(apiClientProvider).suggestTags(text);
        if (mounted) setState(() => _suggested = tags);
      });

  void _addTag(String tag) {
    final tags = parseTags(_tags.text);
    if (!tags.contains(tag)) tags.add(tag);
    _tags.text = tags.join(', ');
  }

  Future<void> _save({bool force = false}) async {
    if (_title.text.trim().isEmpty) {
      showMessage(context, 'Kısa bir başlık yaz; sonra onunla bulacaksın.');
      return;
    }
    if (_desc.text.trim().isEmpty && _link.text.trim().isEmpty) {
      showMessage(context, 'Linki olmayan kayıtta açıklama gerekli.');
      return;
    }
    setState(() => _busy = true);
    try {
      final saved = await ref.read(apiClientProvider).add(
            baslik: _title.text.trim(),
            aciklama: _desc.text.trim(),
            link: _link.text.trim(),
            tags: parseTags(_tags.text),
            gorsel: _image,
            force: force,
            paylasimdan: widget.fromShare,
          );
      ref.read(revisionProvider.notifier).bump();
      if (!mounted) return;
      showMessage(context, 'Kaydedildi: ${saved.baslik}');
      context.pop();
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.baglantiYok) {
        await _enqueue();
      } else if (e.kod == 'kopya_link') {
        await _showDuplicate(e.kopyaKayit);
      } else if (e.kod == 'cok_benzer') {
        await _showSimilar(e.benzerler);
      } else {
        showMessage(context, e.mesaj);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Bağlantı yok: kaydı cihazda sıraya al, bağlantı gelince gönderilir.
  Future<void> _enqueue() async {
    await ref.read(addQueueProvider.notifier).enqueue(
          baslik: _title.text.trim(),
          aciklama: _desc.text.trim(),
          link: _link.text.trim(),
          tags: parseTags(_tags.text),
          gorsel: _image,
          paylasimdan: widget.fromShare,
        );
    if (!mounted) return;
    showMessage(context, 'İnternet yok. Kaydı sıraya aldım, bağlantı gelince gönderirim.');
    context.pop();
  }

  Future<void> _showDuplicate(Bookmark? existing) => showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Bu link zaten kayıtlı'),
          content: Text(existing?.baslik ?? ''),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Tamam')),
            if (existing != null)
              FilledButton(
                onPressed: () {
                  Navigator.pop(ctx);
                  context.pushReplacement('/kayit/${Uri.encodeComponent(existing.id)}');
                },
                child: const Text('Kaydı aç'),
              ),
          ],
        ),
      );

  Future<void> _showSimilar(List<Bookmark> similar) async {
    final saveAnyway = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Çok benzer kayıt var'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final b in similar.take(3))
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Text('• ${b.baslik} (%${((b.benzerlik ?? 0) * 100).round()})'),
              ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Vazgeç')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yine de kaydet')),
        ],
      ),
    );
    if (saveAnyway == true) await _save(force: true);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.fromShare ? 'Paylaşılanı kaydet' : 'Kayıt ekle'),
        actions: [
          if (!widget.fromShare)
            IconButton(
              tooltip: 'Instagram\'dan toplu aktar',
              icon: const Icon(Icons.move_to_inbox_outlined),
              onPressed: () => context.push('/aktar'),
            ),
        ],
      ),
      body: AbsorbPointer(
        absorbing: _busy,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          TextField(
            controller: _link,
            keyboardType: TextInputType.url,
            autocorrect: false,
            decoration: InputDecoration(
              labelText: 'Link (isteğe bağlı)',
              border: const OutlineInputBorder(),
              suffixIcon: IconButton(
                tooltip: 'Linkten doldur',
                icon: const Icon(Icons.auto_fix_high),
                onPressed: _fetchPreview,
              ),
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _title,
            decoration: const InputDecoration(labelText: 'Başlık', border: OutlineInputBorder()),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _desc,
            minLines: 3,
            maxLines: 8,
            decoration: const InputDecoration(labelText: 'Açıklama (link varsa isteğe bağlı)', border: OutlineInputBorder()),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _tags,
            decoration: InputDecoration(
              labelText: 'Etiketler (virgülle)',
              border: const OutlineInputBorder(),
              suffixIcon: IconButton(
                tooltip: 'Etiket öner',
                icon: const Icon(Icons.sell_outlined),
                onPressed: _suggestTags,
              ),
            ),
          ),
          if (_suggested.isNotEmpty)
            Wrap(spacing: 6, children: [
              for (final t in _suggested) ActionChip(label: Text(t), onPressed: () => _addTag(t)),
            ]),
          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: _busy ? null : _save,
            icon: _busy
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.save_outlined),
            label: const Text('Kaydet'),
          ),
        ]),
      ),
    );
  }
}
