import 'package:material_ui/material_ui.dart';

import 'api/models.dart';

const kBackground = Color(0xFF0E1117);
const kAccent = Color(0xFFFF4B4B);

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: kAccent,
    brightness: Brightness.dark,
    primary: kAccent,
    surface: kBackground,
  );
  return ThemeData(
    colorScheme: scheme,
    scaffoldBackgroundColor: kBackground,
    useMaterial3: true,
  );
}

/// Hata metni ve "Tekrar dene" düğmesi.
class ErrorView extends StatelessWidget {
  const ErrorView({super.key, required this.error, this.onRetry});

  final Object error;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final text = error is ApiException ? (error as ApiException).mesaj : 'Bir şeyler ters gitti: $error';
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.cloud_off, size: 40),
          const SizedBox(height: 12),
          Text(text, textAlign: TextAlign.center),
          if (onRetry != null) ...[
            const SizedBox(height: 12),
            OutlinedButton(onPressed: onRetry, child: const Text('Tekrar dene')),
          ],
        ]),
      ),
    );
  }
}

/// Arama ve listede bir kayıt satırı.
class BookmarkTile extends StatelessWidget {
  const BookmarkTile({super.key, required this.bookmark, this.onTap});

  final Bookmark bookmark;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final b = bookmark;
    final subtitle = [
      if (b.aciklama.isNotEmpty) b.aciklama,
      if (b.tags.isNotEmpty) b.tags.map((t) => '#$t').join(' '),
    ].join('\n');
    return ListTile(
      onTap: onTap,
      title: Text(b.baslik, maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text(subtitle, maxLines: 3, overflow: TextOverflow.ellipsis),
      isThreeLine: subtitle.contains('\n'),
      trailing: b.rozet != null
          ? Chip(
              label: Text(b.rozet!, style: const TextStyle(fontSize: 11)),
              visualDensity: VisualDensity.compact,
            )
          : (b.arsivde ? const Icon(Icons.archive_outlined, size: 18) : null),
    );
  }
}

void showMessage(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}
