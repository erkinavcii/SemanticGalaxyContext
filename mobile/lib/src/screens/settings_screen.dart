import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../config.dart';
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
    await ref.read(configProvider.notifier).save(_draft);
    if (!mounted) return;
    showMessage(context, 'Kaydedildi');
    context.go('/');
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
        ]),
      ),
    );
  }
}
