import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api/models.dart';
import '../config.dart';
import '../state.dart';
import '../util/share_text.dart';
import '../offline/offline_widgets.dart';
import '../widgets.dart';
import '../widgets/category_picker.dart';

class DetailScreen extends ConsumerWidget {
  const DetailScreen({super.key, required this.id});

  final String id;

  Future<void> _openLink(BuildContext context, String link) async {
    final uri = Uri.tryParse(link);
    if (uri == null || !(uri.scheme == 'https' || uri.scheme == 'http')) {
      showMessage(context, 'Link açılamadı.');
      return;
    }
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication) && context.mounted) {
      showMessage(context, 'Link açılamadı.');
    }
  }

  Future<void> _edit(BuildContext context, WidgetRef ref, Bookmark b) async {
    final title = TextEditingController(text: b.baslik);
    final desc = TextEditingController(text: b.aciklama);
    final tags = TextEditingController(text: b.tags.join(', '));
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Düzenle'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextField(controller: title, decoration: const InputDecoration(labelText: 'Başlık')),
            TextField(
              controller: desc,
              minLines: 2,
              maxLines: 6,
              decoration: const InputDecoration(labelText: 'Açıklama'),
            ),
            TextField(controller: tags, decoration: const InputDecoration(labelText: 'Etiketler (virgülle)')),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Vazgeç')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Kaydet')),
        ],
      ),
    );
    if (ok == true) {
      try {
        final updated = await ref.read(apiClientProvider).update(b.id, {
          'baslik': title.text.trim(),
          'aciklama': desc.text.trim(),
          'tags': parseTags(tags.text),
        });
        ref.read(revisionProvider.notifier).bump();
        // Başlık değişince CSV deposunda kimlik değişebilir.
        if (updated.id != b.id && context.mounted) {
          context.pushReplacement('/kayit/${Uri.encodeComponent(updated.id)}');
        }
      } on ApiException catch (e) {
        if (context.mounted) showMessage(context, e.mesaj);
      }
    }
    title.dispose();
    desc.dispose();
    tags.dispose();
  }

  Future<void> _pickCategory(BuildContext context, WidgetRef ref, Bookmark b) async {
    BookmarkPage? page;
    try {
      page = await ref.read(bookmarkPageProvider.future);
    } on ApiException {
      // Liste alınamadıysa yalnızca yeni ad yazılabilir.
    }
    if (!context.mounted) return;
    final name = await pickCategory(context, bookmark: b, page: page);
    if (name == null || (name == b.kategori && !b.kategoriOtomatik)) return;
    try {
      await ref.read(apiClientProvider).update(b.id, {'kategori': name});
      ref.read(revisionProvider.notifier).bump();
    } on ApiException catch (e) {
      if (context.mounted) showMessage(context, e.mesaj);
    }
  }

  Future<void> _archive(BuildContext context, WidgetRef ref, Bookmark b) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Arşivlensin mi?'),
        content: const Text('Kayıt silinmez; aramada ve galakside gizlenir.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Vazgeç')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Arşivle')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ref.read(apiClientProvider).archive(b.id);
      ref.read(revisionProvider.notifier).bump();
      if (context.mounted) context.pop();
    } on ApiException catch (e) {
      if (context.mounted) showMessage(context, e.mesaj);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(detailProvider(id));
    final b = detail.value?.kayit;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Kayıt'),
        actions: [
          if (b != null) ...[
            IconButton(
              tooltip: 'Düzenle',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () => _edit(context, ref, b),
            ),
            if (!b.arsivde)
              IconButton(
                tooltip: 'Arşivle',
                icon: const Icon(Icons.archive_outlined),
                onPressed: () => _archive(context, ref, b),
              ),
          ],
        ],
      ),
      body: detail.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(detailProvider(id))),
        data: (d) => ListView(padding: const EdgeInsets.all(16), children: [
          if (d.cevrimdisi)
            const Padding(
              padding: EdgeInsets.only(bottom: 12),
              child: OfflineNotice('Çevrimdışı: kayıt önbellekten, yakın kayıtlar bağlantı gelince.'),
            ),
          Text(d.kayit.baslik, style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          if (d.kayit.link.isNotEmpty)
            InkWell(
              onTap: () => _openLink(context, d.kayit.link),
              child: Text(d.kayit.link, style: const TextStyle(color: kAccent)),
            ),
          const SizedBox(height: 12),
          SelectableText(d.kayit.aciklama),
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerLeft,
            child: ActionChip(
              avatar: const Icon(Icons.folder_outlined, size: 18),
              label: Text(d.kayit.grup),
              tooltip: 'Kategoriyi değiştir',
              onPressed: () => _pickCategory(context, ref, d.kayit),
            ),
          ),
          if (d.kayit.kategoriOtomatik)
            Text('Kategori açıklamasından tahmin edildi. Yanlışsa dokunup değiştir.',
                style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 8),
          Wrap(spacing: 6, runSpacing: 6, children: [
            for (final t in d.kayit.tags) Chip(label: Text(t)),
          ]),
          const SizedBox(height: 8),
          Text(
            'Eklendi: ${d.kayit.eklenmeTarihi}'
            '${d.kayit.hatirlamaSayisi > 0 ? ' · ${d.kayit.hatirlamaSayisi} kez hatırlandı' : ''}'
            '${d.kayit.arsivde ? ' · arşivde' : ''}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          if (d.komsular.isNotEmpty) ...[
            const Divider(height: 32),
            Text('En yakın kayıtlar', style: Theme.of(context).textTheme.titleMedium),
            for (final n in d.komsular)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(n.baslik, maxLines: 1, overflow: TextOverflow.ellipsis),
                trailing: Text('%${((n.benzerlik ?? 0) * 100).round()}'),
                onTap: () => context.push('/kayit/${Uri.encodeComponent(n.id)}'),
              ),
          ],
        ]),
      ),
    );
  }
}
