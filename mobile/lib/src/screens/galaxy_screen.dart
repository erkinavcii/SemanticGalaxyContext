import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../config.dart';
import '../state.dart';
import '../widgets.dart';

/// Three.js galaksisi. HTML token'lı istekle çekilir ve `loadHtmlString` ile açılır (token URL'ye yazılmaz).
/// Yıldıza dokununca sahne `GalaxyBridge` kanalına kayıt kimliğini gönderir (src/galaxy_3d.py).
class GalaxyScreen extends ConsumerStatefulWidget {
  const GalaxyScreen({super.key});

  @override
  ConsumerState<GalaxyScreen> createState() => _GalaxyScreenState();
}

class _GalaxyScreenState extends ConsumerState<GalaxyScreen> {
  late final WebViewController _web;
  String? _loadedQuery;
  bool _loading = false;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(kBackground)
      ..addJavaScriptChannel('GalaxyBridge', onMessageReceived: _onBridgeMessage)
      // Sahnedeki linkler WebView içinde açılmaz.
      ..setNavigationDelegate(NavigationDelegate(
        onNavigationRequest: (req) =>
            req.url.startsWith('about:') || req.url.startsWith('data:')
                ? NavigationDecision.navigate
                : NavigationDecision.prevent,
      ));
  }

  void _onBridgeMessage(JavaScriptMessage message) {
    try {
      final data = jsonDecode(message.message) as Map<String, dynamic>;
      final id = data['id'];
      if (id is String && id.isNotEmpty && mounted) {
        context.push('/kayit/${Uri.encodeComponent(id)}');
      }
    } catch (_) {
      // Bilinmeyen mesajlar yok sayılır.
    }
  }

  Future<void> _load(String query) async {
    setState(() {
      _loading = true;
      _error = null;
      _loadedQuery = query;
    });
    try {
      final html = await ref.read(apiClientProvider).galaxyHtml(q: query);
      await _web.loadHtmlString(html);
    } catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final query = ref.watch(searchFilterProvider).query;
    ref.listen(revisionProvider, (_, _) => _load(query));
    if (_loadedQuery != query && !_loading) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _load(query));
    }
    return Scaffold(
      appBar: AppBar(
        title: Text(query.isEmpty ? 'Galaksi' : 'Galaksi: "$query"'),
        actions: [
          IconButton(
            tooltip: 'Yenile',
            icon: const Icon(Icons.refresh),
            onPressed: _loading ? null : () => _load(query),
          ),
        ],
      ),
      body: _error != null
          ? ErrorView(error: _error!, onRetry: () => _load(query))
          : Stack(children: [
              WebViewWidget(controller: _web),
              if (_loading) const Center(child: CircularProgressIndicator()),
            ]),
    );
  }
}
