import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../config.dart';
import '../importing/bulk_import.dart';
import '../notifications/daily_reminder.dart';
import '../offline/add_queue.dart';
import '../util/share_text.dart';
import '../widgets.dart';

class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  late final TextEditingController _url;
  late final TextEditingController _token;
  final _formKey = GlobalKey<FormState>();
  bool _busy = false;
  String? _status;

  @override
  void initState() {
    super.initState();
    final c = ref.read(configProvider);
    _url = TextEditingController(text: c.baseUrl);
    _token = TextEditingController(text: c.token);
  }

  @override
  void dispose() {
    _url.dispose();
    _token.dispose();
    super.dispose();
  }

  ApiConfig get _draft => ApiConfig(
        baseUrl: _url.text.trim().replaceAll(RegExp(r'/+$'), ''),
        token: _token.text.trim(),
      );

  /// Önce /health (adres doğru mu), sonra /bookmarks (token doğru mu).
  Future<bool> _test() async {
    if (!_formKey.currentState!.validate()) return false;
    setState(() {
      _busy = true;
      _status = null;
    });
    final client = ApiClient(baseUrl: _draft.baseUrl, token: _draft.token);
    try {
      final h = await client.health();
      final page = await client.list(limit: 1);
      setState(() => _status = 'Bağlandı: ${page.toplam} kayıt, model ${h['model'] ?? '-'}');
      return true;
    } on ApiException catch (e) {
      setState(() => _status = e.kod == 'yetkisiz' ? 'Token yanlış.' : e.mesaj);
      return false;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _save() async {
    if (!await _test()) return;
    final old = ref.read(configProvider);
    if (old.baseUrl.isNotEmpty && old.baseUrl != _draft.baseUrl) {
      // Başka sunucuya geçildi: eski sunucunun önbellekteki listesi gösterilmesin.
      await ref.read(offlineStoreProvider).clearCache();
    }
    await ref.read(configProvider.notifier).save(_draft);
    if (!mounted) return;
    showMessage(context, 'Kaydedildi');
    context.go('/');
    // Ayar yapılmadan paylaşılan dosya bekliyorsa oradan sürdür.
    if (ref.read(bulkImportProvider).asama != ImportStage.bos) context.push('/aktar');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Ayarlar')),
      body: Form(
        key: _formKey,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          const Text('Semantic Galaxy sunucunun adresini ve token\'ını gir. '
              'Token telefonun güvenli deposunda saklanır.'),
          const SizedBox(height: 16),
          TextFormField(
            controller: _url,
            keyboardType: TextInputType.url,
            autocorrect: false,
            decoration: const InputDecoration(
              labelText: 'API adresi',
              hintText: 'https://galaxy.ornek.com',
              border: OutlineInputBorder(),
            ),
            validator: (v) => validateBaseUrl(v ?? ''),
          ),
          const SizedBox(height: 12),
          TextFormField(
            controller: _token,
            obscureText: true,
            autocorrect: false,
            enableSuggestions: false,
            decoration: const InputDecoration(labelText: 'Token', border: OutlineInputBorder()),
            validator: (v) => (v ?? '').trim().isEmpty ? 'Token gerekli' : null,
          ),
          const SizedBox(height: 16),
          Row(children: [
            OutlinedButton(onPressed: _busy ? null : _test, child: const Text('Bağlantıyı test et')),
            const SizedBox(width: 12),
            FilledButton(onPressed: _busy ? null : _save, child: const Text('Kaydet')),
            if (_busy) ...[
              const SizedBox(width: 12),
              const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)),
            ],
          ]),
          if (_status != null) ...[const SizedBox(height: 12), Text(_status!)],
          const Divider(height: 40),
          const _ReminderSection(),
          const Divider(height: 24),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.move_to_inbox_outlined),
            title: const Text('Instagram\'dan aktar'),
            subtitle: const Text('Kaydettiğin gönderileri topluca ekle'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => ref.read(configProvider).isReady
                ? context.push('/aktar')
                : showMessage(context, 'Önce sunucu adresini kaydet.'),
          ),
        ]),
      ),
    );
  }
}

/// Günlük hatırlatma: aç/kapa ve saat.
class _ReminderSection extends ConsumerWidget {
  const _ReminderSection();

  Future<void> _toggle(BuildContext context, WidgetRef ref, bool on) async {
    final ok = await ref.read(reminderProvider.notifier).setEnabled(on);
    if (!context.mounted) return;
    if (!ok) {
      showMessage(context, 'Bildirim izni verilmedi. Telefonun ayarlarından açabilirsin.');
    } else if (on) {
      showMessage(context, 'Her gün ${ref.read(reminderProvider).saatMetni} civarı hatırlatacağım.');
    }
  }

  Future<void> _pickTime(BuildContext context, WidgetRef ref) async {
    final s = ref.read(reminderProvider);
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: s.saat, minute: s.dakika),
      builder: (ctx, child) => MediaQuery(
        data: MediaQuery.of(ctx).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );
    if (picked != null) await ref.read(reminderProvider.notifier).setTime(picked.hour, picked.minute);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(reminderProvider);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Günlük hatırlatma'),
        subtitle: const Text('Her gün Bugün Hatırla listesi için bildirim'),
        value: s.acik,
        onChanged: (v) => _toggle(context, ref, v),
      ),
      ListTile(
        contentPadding: EdgeInsets.zero,
        enabled: s.acik,
        title: const Text('Saat'),
        trailing: Text(s.saatMetni, style: Theme.of(context).textTheme.titleMedium),
        onTap: () => _pickTime(context, ref),
      ),
    ]);
  }
}
