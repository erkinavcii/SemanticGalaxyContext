import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'config.dart';
import 'screens/add_screen.dart';
import 'screens/detail_screen.dart';
import 'screens/galaxy_screen.dart';
import 'screens/recall_screen.dart';
import 'screens/search_screen.dart';
import 'screens/settings_screen.dart';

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
      GoRoute(
        path: '/kayit/:id',
        builder: (_, state) => DetailScreen(id: state.pathParameters['id']!),
      ),
    ],
  );
});

class HomeShell extends StatelessWidget {
  const HomeShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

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
