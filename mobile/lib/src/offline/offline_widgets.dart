import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../state.dart';
import '../widgets.dart';
import 'add_queue.dart';

/// Ekranın üstünde ince "çevrimdışı" şeridi.
class OfflineNotice extends StatelessWidget {
  const OfflineNotice(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: Theme.of(context).colorScheme.surfaceContainerHighest,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Row(children: [
        const Icon(Icons.cloud_off, size: 18),
        const SizedBox(width: 8),
        Expanded(child: Text(text, style: Theme.of(context).textTheme.bodySmall)),
      ]),
    );
  }
}

/// "Önbellekteki liste, 3 saat önce" gibi kısa zaman metni.
String cacheAge(DateTime? at, {DateTime? now}) {
  if (at == null) return '';
  final d = (now ?? DateTime.now()).difference(at);
  if (d.inMinutes < 1) return 'az önce';
  if (d.inHours < 1) return '${d.inMinutes} dakika önce';
  if (d.inDays < 1) return '${d.inHours} saat önce';
  return '${d.inDays} gün önce';
}

/// Sırada bekleyen ekleme varsa görünen bant; dokununca listeyi açar.
class PendingQueueBanner extends ConsumerWidget {
  const PendingQueueBanner({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final queue = ref.watch(addQueueProvider);
    if (queue.isEmpty) return const SizedBox.shrink();
    final failed = queue.where((q) => q.sonHata.isNotEmpty).length;
    return Material(
      color: Theme.of(context).colorScheme.secondaryContainer,
      child: InkWell(
        onTap: () => showModalBottomSheet<void>(
          context: context,
          showDragHandle: true,
          builder: (_) => const _QueueSheet(),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          child: Row(children: [
            const Icon(Icons.schedule_send_outlined, size: 18),
            const SizedBox(width: 8),
            Expanded(
              child: Text(failed > 0
                  ? '${queue.length} kayıt sırada, $failed tanesi gönderilemedi'
                  : '${queue.length} kayıt gönderilmeyi bekliyor'),
            ),
            const Icon(Icons.chevron_right, size: 18),
          ]),
        ),
      ),
    );
  }
}

class _QueueSheet extends ConsumerStatefulWidget {
  const _QueueSheet();

  @override
  ConsumerState<_QueueSheet> createState() => _QueueSheetState();
}

class _QueueSheetState extends ConsumerState<_QueueSheet> {
  bool _busy = false;

  Future<void> _flush() async {
    setState(() => _busy = true);
    final report = await ref.read(addQueueProvider.notifier).flush(hepsi: true);
    if (!mounted) return;
    setState(() => _busy = false);
    if (report.gonderilen > 0) ref.read(revisionProvider.notifier).bump();
    final text = report.baglantiYok
        ? 'Hâlâ bağlantı yok; kayıtlar sırada bekliyor.'
        : (report.mesaj ?? 'Gönderilecek kayıt kalmadı.');
    showMessage(context, text);
    if (ref.read(addQueueProvider).isEmpty) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final queue = ref.watch(addQueueProvider);
    return SafeArea(
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Text('Gönderilmeyi bekleyenler', style: Theme.of(context).textTheme.titleMedium),
        ),
        Flexible(
          child: ListView(shrinkWrap: true, children: [
            for (final q in queue)
              ListTile(
                title: Text(q.baslik, maxLines: 1, overflow: TextOverflow.ellipsis),
                subtitle: Text(q.sonHata.isNotEmpty ? 'Gönderilemedi: ${q.sonHata}' : (q.link.isNotEmpty ? q.link : q.aciklama),
                    maxLines: 2, overflow: TextOverflow.ellipsis),
                trailing: IconButton(
                  tooltip: 'Sıradan çıkar',
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => ref.read(addQueueProvider.notifier).remove(q.yerelId),
                ),
              ),
          ]),
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: _busy || queue.isEmpty ? null : _flush,
              icon: const Icon(Icons.send_outlined),
              label: const Text('Şimdi gönder'),
            ),
          ),
        ),
      ]),
    );
  }
}
