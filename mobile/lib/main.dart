import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:receive_sharing_intent/receive_sharing_intent.dart';

import 'src/config.dart';
import 'src/importing/bulk_import.dart';
import 'src/notifications/daily_reminder.dart';
import 'src/router.dart';
import 'src/util/share_text.dart';
import 'src/widgets.dart';
import 'src/widgets/galaxy_splash.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final config = await ConfigRepository().load();
  final reminder = await ReminderNotifier.load();
  final scheduler = LocalReminderScheduler();
  final container = ProviderContainer(overrides: [
    configProvider.overrideWith(() => ConfigNotifier(config)),
    reminderProvider.overrideWith(() => ReminderNotifier(reminder)),
    reminderSchedulerProvider.overrideWithValue(scheduler),
  ]);
  void openRecall() => container.read(routerProvider).go('/hatirla');
  try {
    await scheduler.init(onTap: openRecall);
    // Saat dilimi ya da uygulama güncellendiyse bildirimi yeniden kur.
    await scheduler.apply(reminder);
    if (await scheduler.launchedFromReminder()) {
      WidgetsBinding.instance.addPostFrameCallback((_) => openRecall());
    }
  } on Object catch (e) {
    debugPrint('Hatırlatma kurulamadı: $e');
  }
  runApp(UncontrolledProviderScope(container: container, child: const SemanticGalaxyApp()));
}

class SemanticGalaxyApp extends ConsumerStatefulWidget {
  const SemanticGalaxyApp({
    super.key,
    this.listenToShares = true,
    this.showSplash = true,
  });

  /// Testlerde paylaşım eklentisi devre dışı bırakılır.
  final bool listenToShares;

  /// Açılışta ışınlı takımyıldız animasyonu gösterilsin mi.
  final bool showSplash;

  @override
  ConsumerState<SemanticGalaxyApp> createState() => _SemanticGalaxyAppState();
}

class _SemanticGalaxyAppState extends ConsumerState<SemanticGalaxyApp> {
  StreamSubscription<List<SharedMediaFile>>? _shareSub;

  @override
  void initState() {
    super.initState();
    if (widget.listenToShares) _listenToShares();
  }

  /// Android paylaş menüsü: gelen metindeki linkle Ekle, gelen dosyayla toplu aktarma ekranını açar.
  void _listenToShares() {
    final sharing = ReceiveSharingIntent.instance;
    _shareSub = sharing.getMediaStream().listen(_handleShared, onError: (_) {});
    sharing.getInitialMedia().then((files) {
      _handleShared(files);
      sharing.reset();
    }).catchError((_) {});
  }

  void _handleShared(List<SharedMediaFile> files) {
    final documents = [for (final f in files) if (f.type == SharedMediaType.file) f.path];
    if (documents.isNotEmpty) {
      // Dosyalar uygulamasından paylaşılan Instagram zip'i
      ref.read(bulkImportProvider.notifier).load(documents);
      final router = ref.read(routerProvider);
      if (router.routerDelegate.currentConfiguration.uri.path != '/aktar') router.push('/aktar');
      return;
    }
    final text = files
        .where((f) => f.type == SharedMediaType.text || f.type == SharedMediaType.url)
        .map((f) => f.path)
        .join(' ')
        .trim();
    if (text.isEmpty) return;
    final url = extractUrl(text);
    final params = {
      'paylas': '1',
      'link': ?url,
      'baslik': sharedTitle(text, url),
    };
    ref.read(routerProvider).push(Uri(path: '/ekle', queryParameters: params).toString());
  }

  @override
  void dispose() {
    _shareSub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'Semantic Galaxy',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      darkTheme: buildTheme(),
      themeMode: ThemeMode.dark,
      routerConfig: ref.watch(routerProvider),
      builder: (context, child) => GalaxySplashOverlay(
        enabled: widget.showSplash,
        child: child ?? const SizedBox.shrink(),
      ),
    );
  }
}
