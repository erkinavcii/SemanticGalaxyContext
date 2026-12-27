import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../importing/bulk_import.dart';
import '../importing/import_models.dart';
import '../state.dart';

/// Instagram'da kaydedilenleri dosyadan topluca aktarma.
class ImportScreen extends ConsumerWidget {
  const ImportScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(bulkImportProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Instagram\'dan aktar')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: switch (s.asama) {
            ImportStage.bos => _intro(context, ref, s),
            ImportStage.okunuyor => [
                const SizedBox(height: 48),
                const Center(child: CircularProgressIndicator()),
                const SizedBox(height: 16),
                const Text('Dosya okunuyor…', textAlign: TextAlign.center),
              ],
            ImportStage.hazir => _preview(context, ref, s.paket!),
            ImportStage.gonderiliyor || ImportStage.yerlesiyor || ImportStage.durdu => _progress(context, ref, s),
            ImportStage.bitti => _result(context, ref, s),
          },
        ),
      ),
    );
  }

  List<Widget> _intro(BuildContext context, WidgetRef ref, ImportState s) => [
        if (s.mesaj.isNotEmpty) ...[
          _Notice(s.mesaj, icon: Icons.error_outline),
          const SizedBox(height: 16),
        ],
        const Text('Instagram kaydettiklerini bir dosya olarak veriyor. Dosyayı indirip burada seçmen yeterli.'),
        const SizedBox(height: 16),
        const _Step(1, 'Instagram\'da profilin > menü > Hesaplar Merkezi > Bilgilerin ve izinlerin > '
            'Bilgilerini dışa aktar.'),
        const _Step(2, 'Dışa aktarma oluştur, hesabını seç, "Cihaza aktar"ı seç.'),
        const _Step(3, 'Yalnızca "Kaydedilenler"i işaretle. Tarih: Tüm zamanlar. Biçim: JSON.'),
        const _Step(4, 'Hazır olunca Instagram haber verir. Aynı ekrandaki Mevcut indirmeler\'den zip\'i '
            'birkaç gün içinde indir ve aşağıdan seç.'),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: () => ref.read(bulkImportProvider.notifier).pick(),
          icon: const Icon(Icons.folder_open),
          label: const Text('Dosya seç'),
        ),
        const SizedBox(height: 12),
        Text('Dosyadan yalnızca kaydedilenler okunur. Instagram şifren istenmez.',
            style: Theme.of(context).textTheme.bodySmall),
      ];

  List<Widget> _preview(BuildContext context, WidgetRef ref, ImportPackage p) {
    final theme = Theme.of(context).textTheme;
    final withText = p.kayitlar.length - p.aciklamasiz;
    return [
      Text('${p.kayitlar.length} gönderi bulundu', style: theme.headlineSmall),
      const SizedBox(height: 8),
      Text(p.aciklamasiz == 0
          ? 'Hepsinin açıklaması var; anlamına göre aranabilirler.'
          : '$withText tanesinin açıklaması var. Kalan ${p.aciklamasiz} gönderi yalnızca hesap adıyla '
              'aranır; ne olduklarını Bugün Hatırla zamanla sorar.'),
      if (p.koleksiyonlar.isNotEmpty) ...[
        const SizedBox(height: 12),
        const Text('Koleksiyonların kendi adlarıyla kategori olacak:'),
        const SizedBox(height: 6),
        Wrap(spacing: 6, runSpacing: 6, children: [
          for (final k in p.koleksiyonlar) Chip(label: Text(k), visualDensity: VisualDensity.compact),
        ]),
      ],
      if (p.kategorisiz > 0) ...[
        const SizedBox(height: 12),
        Text(
          '${p.koleksiyonlar.isEmpty ? 'Gönderilerin' : 'Koleksiyonu olmayanların'} kategorisi açıklamasından '
          'bulunur (Yemek, Gezi, Yazılım gibi). Emin olunamayanlar $kKategorisiz\'de, açıklaması olmayanlar '
          '$kAciklamasiz\'da toplanır. Hepsini sonradan değiştirebilirsin.',
        ),
      ],
      if (p.yalnizLink) ...[
        const SizedBox(height: 12),
        const _Notice('Bu HTML dosyası; gönderi açıklamaları okunamıyor. Aramanın iyi çalışması için '
            'Instagram\'dan biçimi JSON seçerek yeniden iste.'),
      ],
      if (p.atlanan > 0) ...[
        const SizedBox(height: 12),
        Text('${p.atlanan} satırda gönderi linki yok, atlanacak.', style: theme.bodySmall),
      ],
      const SizedBox(height: 16),
      FilledButton.icon(
        onPressed: () => ref.read(bulkImportProvider.notifier).start(),
        icon: const Icon(Icons.auto_awesome),
        label: Text('${p.kayitlar.length} gönderiyi aktar'),
      ),
      TextButton(
        onPressed: () => ref.read(bulkImportProvider.notifier).reset(),
        child: const Text('Başka dosya seç'),
      ),
      const Divider(height: 32),
      Text('Son kaydettiklerin', style: theme.titleSmall),
      for (final k in p.kayitlar.reversed.take(5))
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(k.baslik, maxLines: 2, overflow: TextOverflow.ellipsis),
          subtitle: k.tags.isEmpty ? null : Text(k.tags.map((t) => '#$t').join(' ')),
        ),
    ];
  }

  List<Widget> _progress(BuildContext context, WidgetRef ref, ImportState s) {
    final notifier = ref.read(bulkImportProvider.notifier);
    final paused = s.asama == ImportStage.durdu;
    final settling = s.asama == ImportStage.yerlesiyor;
    return [
      Text(settling ? 'Yıldızlar yerleştiriliyor…' : '${s.sira} / ${s.toplam} gönderi',
          style: Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height: 12),
      LinearProgressIndicator(value: settling || s.toplam == 0 ? null : s.sira / s.toplam),
      const SizedBox(height: 12),
      Text(_counts(s)),
      if (paused) ...[
        const SizedBox(height: 16),
        _Notice(s.mesaj),
        const SizedBox(height: 16),
        FilledButton(onPressed: notifier.start, child: const Text('Devam et')),
        TextButton(onPressed: notifier.reset, child: const Text('Vazgeç')),
      ] else if (!settling) ...[
        const SizedBox(height: 16),
        OutlinedButton(onPressed: notifier.stop, child: const Text('Durdur')),
      ],
    ];
  }

  List<Widget> _result(BuildContext context, WidgetRef ref, ImportState s) {
    final notifier = ref.read(bulkImportProvider.notifier);
    return [
      const Icon(Icons.check_circle_outline, size: 48),
      const SizedBox(height: 12),
      Text(
          s.eklenen > 0
              ? '${s.eklenen} gönderi galaksine eklendi'
              : s.kategoriVerilen > 0
                  ? '${s.kategoriVerilen} gönderiye kategori verildi'
                  : 'Yeni gönderi yok',
          textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height: 8),
      Text(_counts(s), textAlign: TextAlign.center),
      if (s.kategoriler.isNotEmpty) ...[
        const SizedBox(height: 16),
        Wrap(alignment: WrapAlignment.center, spacing: 6, runSpacing: 6, children: [
          for (final k in s.siraliKategoriler)
            ActionChip(
              label: Text('${k.ad} ${k.adet}'),
              visualDensity: VisualDensity.compact,
              onPressed: () {
                ref.read(searchFilterProvider.notifier).setKategori(k.ad);
                notifier.reset();
                context.go('/');
              },
            ),
        ]),
      ],
      if (s.kategoriUyari.isNotEmpty) ...[
        const SizedBox(height: 16),
        _Notice(s.kategoriUyari),
      ],
      const SizedBox(height: 24),
      FilledButton.icon(
        onPressed: () {
          notifier.reset();
          context.go('/galaksi');
        },
        icon: const Icon(Icons.blur_on),
        label: const Text('Galaksiyi aç'),
      ),
      TextButton(
        onPressed: () {
          notifier.reset();
          context.go('/');
        },
        child: const Text('Listeye dön'),
      ),
    ];
  }

  static String _counts(ImportState s) => [
        '${s.eklenen} eklendi',
        '${s.zatenVar} zaten kayıtlıydı',
        if (s.hatali > 0) '${s.hatali} eklenemedi',
        if (s.eklenen > 0 && s.kategoriVerilen > 0) 'öncekilerden ${s.kategoriVerilen} tanesine kategori verildi',
      ].join(', ');
}

class _Step extends StatelessWidget {
  const _Step(this.no, this.text);
  final int no;
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          CircleAvatar(radius: 12, child: Text('$no', style: const TextStyle(fontSize: 12))),
          const SizedBox(width: 12),
          Expanded(child: Text(text)),
        ]),
      );
}

class _Notice extends StatelessWidget {
  const _Notice(this.text, {this.icon = Icons.info_outline});
  final String text;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: Theme.of(context).colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, size: 20),
          const SizedBox(width: 10),
          Expanded(child: Text(text)),
        ]),
      );
}
