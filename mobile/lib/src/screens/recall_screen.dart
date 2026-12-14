import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../config.dart';
import '../offline/offline_widgets.dart';
import '../state.dart';
import '../widgets.dart';

class RecallScreen extends ConsumerWidget {
  const RecallScreen({super.key});

  Future<void> _act(BuildContext context, WidgetRef ref, Bookmark b, String eylem, {String not = ''}) async {
    try {
      await ref.read(apiClientProvider).recallAction(b.id, eylem, not: not);
      ref.read(revisionProvider.notifier).bump();
      if (context.mounted) {
        showMessage(context, switch (eylem) {
          'hatirladim' => 'Güzel, aklında kalmış.',
          'arsivle' => 'Arşivlendi.',
          _ => 'Not eklendi.',
        });
      }
    } on ApiException catch (e) {
      if (context.mounted) showMessage(context, e.mesaj);
    }
  }

  Future<void> _addNote(BuildContext context, WidgetRef ref, Bookmark b) async {
    final controller = TextEditingController();
    final note = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Not ekle'),
        content: TextField(
          controller: controller,
          autofocus: true,
          minLines: 2,
          maxLines: 5,
          decoration: const InputDecoration(hintText: 'Bu kayıt neden önemliydi?'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Vazgeç')),
          FilledButton(onPressed: () => Navigator.pop(ctx, controller.text), child: const Text('Ekle')),
        ],
      ),
    );
    controller.dispose();
    if (note != null && note.trim().isNotEmpty && context.mounted) {
      await _act(context, ref, b, 'not', not: note.trim());
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final day = ref.watch(recallProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Bugün Hatırla')),
      body: day.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(recallProvider)),
        data: (d) {
          if (d.kayitlar.isEmpty) {
            return Center(
              child: Text(d.bugunEleAlinan > 0
                  ? 'Bugünlük bu kadar, ${d.bugunEleAlinan} kaydı ele aldın.'
                  : 'Hatırlanacak kayıt yok.'),
            );
          }
          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(recallProvider),
            child: ListView(padding: const EdgeInsets.all(12), children: [
              if (d.cevrimdisi)
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child: OfflineNotice('Çevrimdışı: en son yüklenen liste. Hatırladım ve not için bağlantı gerekir.'),
                ),
              for (final b in d.kayitlar)
                Card(
                  shape: b.buNeydi
                      ? RoundedRectangleBorder(
                          side: const BorderSide(color: kAccent),
                          borderRadius: BorderRadius.circular(12),
                        )
                      : null,
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      if (b.buNeydi)
                        const Text('Bu neydi? Açıklaması kısa, bir not ekleyebilirsin.',
                            style: TextStyle(color: kAccent)),
                      InkWell(
                        onTap: () => context.push('/kayit/${Uri.encodeComponent(b.id)}'),
                        child: Text(b.baslik, style: Theme.of(context).textTheme.titleMedium),
                      ),
                      const SizedBox(height: 6),
                      Text(b.aciklama, maxLines: 4, overflow: TextOverflow.ellipsis),
                      if (b.tags.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(b.tags.map((t) => '#$t').join(' '),
                            style: Theme.of(context).textTheme.bodySmall),
                      ],
                      const SizedBox(height: 8),
                      Wrap(spacing: 8, children: [
                        FilledButton.tonal(
                          onPressed: () => _act(context, ref, b, 'hatirladim'),
                          child: const Text('Hatırladım'),
                        ),
                        OutlinedButton(
                          onPressed: () => _addNote(context, ref, b),
                          child: const Text('Not ekle'),
                        ),
                        TextButton(
                          onPressed: () => _act(context, ref, b, 'arsivle'),
                          child: const Text('Arşivle'),
                        ),
                      ]),
                    ]),
                  ),
                ),
            ]),
          );
        },
      ),
    );
  }
}
