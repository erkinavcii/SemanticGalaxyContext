import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'config.dart';
import 'offline/add_queue.dart';
import 'screens/add_screen.dart';
import 'screens/detail_screen.dart';
import 'screens/galaxy_screen.dart';
import 'screens/import_screen.dart';
import 'screens/recall_screen.dart';
import 'screens/search_screen.dart';
import 'screens/settings_screen.dart';
import 'state.dart';
import 'widgets.dart';

final routerProvider = Provider<GoRouter>((ref) {
  return GoRouter(
    initialLocation: '/',
    redirect: (context, state) {
      final ready = ref.read(configProvider).isReady;
      if (!ready && state.matchedLocation != '/ayarlar') return '/ayarlar';
      return null;
    },
    routes: [
      StatefulShellRoute.indexedStack(
        builder: (context, state, shell) => HomeShell(shell: shell),
        branches: [
          StatefulShellBranch(routes: [GoRoute(path: '/', builder: (_, _) => const SearchScreen())]),
          StatefulShellBranch(
              routes: [GoRoute(path: '/hatirla', builder: (_, _) => const RecallScreen())]),
          StatefulShellBranch(
              routes: [GoRoute(path: '/galaksi', builder: (_, _) => const GalaxyScreen())]),
        ],
      ),
      GoRoute(path: '/ayarlar', builder: (_, _) => const SettingsScreen()),
      GoRoute(
        path: '/ekle',
        builder: (_, state) => AddScreen(
          initialLink: state.uri.queryParameters['link'] ?? '',
          initialTitle: state.uri.queryParameters['baslik'] ?? '',
          fromShare: state.uri.queryParameters['paylas'] == '1',
        ),
      ),
      GoRoute(path: '/aktar', builder: (_, _) => const ImportScreen()),
      GoRoute(
        path: '/kayit/:id',
        builder: (_, state) => DetailScreen(id: state.pathParameters['id']!),
      ),
    ],
  );
});

/// Alt sekmeler. Açılışta ve uygulama öne gelince çevrimdışı sıradaki kayıtları gönderir.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: _flushQueue);
    WidgetsBinding.instance.addPostFrameCallback((_) => _flushQueue());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  Future<void> _flushQueue() async {
    final report = await ref.read(addQueueProvider.notifier).flush();
    if (!mounted) return;
    final wasOffline = ref.read(bookmarkPageProvider).value?.cevrimdisi ?? false;
    if (report.gonderilen > 0 || report.zatenKayitli > 0 || wasOffline) {
      ref.read(revisionProvider.notifier).bump();
    }
    final text = report.mesaj;
    if (text != null) showMessage(context, text);
  }

  StatefulNavigationShell get shell => widget.shell;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: shell,
      floatingActionButton: shell.currentIndex == 0
          ? FloatingActionButton(
              tooltip: 'Kayıt ekle',
              onPressed: () => context.push('/ekle'),
              child: const Icon(Icons.add),
            )
          : null,
      bottomNavigationBar: NavigationBar(
        selectedIndex: shell.currentIndex,
        onDestinationSelected: (i) => shell.goBranch(i, initialLocation: i == shell.currentIndex),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.search), label: 'Ara'),
          NavigationDestination(icon: Icon(Icons.wb_sunny_outlined), label: 'Bugün Hatırla'),
          NavigationDestination(icon: Icon(Icons.blur_on), label: 'Galaksi'),
        ],
      ),
    );
  }
}
