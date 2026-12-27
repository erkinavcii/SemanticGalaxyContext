import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:archive/archive_io.dart';

import 'import_models.dart';
import 'instagram_export.dart';

/// Kaydedilenler dosyası bundan büyük olamaz; daha büyüğü yanlış dosyadır.
const _maxEntryBytes = 200 * 1024 * 1024;

final _postsRe = RegExp(r'(^|[/\\])saved_posts[^/\\]*\.(json|html?)$', caseSensitive: false);
final _collectionsRe = RegExp(r'(^|[/\\])saved_collections[^/\\]*\.json$', caseSensitive: false);

/// Seçilen ya da paylaşılan dosyaları okur (zip parçaları birlikte seçilebilir).
///
/// Zip'in yalnızca kaydedilenler dosyaları açılır; mesajlar gibi diğer içerik okunmaz ve hiçbir yere gitmez.
/// Dosya sistemi ve büyük JSON işi olduğu için çağıran `Isolate.run` ile çalıştırır.
ImportPackage readExportFiles(List<String> paths) {
  final reader = InstagramExportReader();
  var found = false;
  var sawZip = false;
  final html = <String>[];

  void add(String name, Uint8List Function() read) {
    final isPosts = _postsRe.hasMatch(name);
    final isCollections = !isPosts && _collectionsRe.hasMatch(name);
    if (!isPosts && !isCollections) return;
    final text = utf8.decode(read(), allowMalformed: true);
    if (!name.toLowerCase().endsWith('.json')) {
      html.add(text);
    } else if (isPosts) {
      reader.addPostsJson(text);
    } else {
      reader.addCollectionsJson(text);
    }
    found = true;
  }

  for (final path in paths) {
    final file = File(path);
    final name = path.split(RegExp(r'[/\\]')).last;
    if (_isZip(file)) {
      sawZip = true;
      final input = InputFileStream(path);
      try {
        final archive = ZipDecoder().decodeStream(input);
        if (archive.isEmpty) throw ArchiveException('dizin okunamadı');
        for (final entry in archive) {
          if (!entry.isFile || entry.size > _maxEntryBytes) continue;
          add(entry.name, () => entry.readBytes() ?? Uint8List(0));
        }
      } on ArchiveException {
        throw const ImportFormatException('Zip açılamadı. Dosya yarım inmiş olabilir, yeniden indir.');
      } finally {
        input.closeSync();
      }
    } else if (file.lengthSync() <= _maxEntryBytes) {
      // Zip'ten elle çıkarılmış dosya: adı "saved_posts (1).json" olabilir, içeriğe göre ayrılır.
      final lower = name.toLowerCase();
      if (lower.endsWith('.json')) {
        add(lower.contains('collection') ? 'saved_collections.json' : 'saved_posts.json', file.readAsBytesSync);
      } else if (lower.endsWith('.html') || lower.endsWith('.htm')) {
        add('saved_posts.html', file.readAsBytesSync);
      }
    }
  }
  html.forEach(reader.addPostsHtml);

  if (!found) {
    throw ImportFormatException(sawZip
        ? 'Bu zip\'te kaydedilen gönderi yok. Instagram\'dan dışa aktarırken "Kaydedilenler"i seç.'
        : 'Bu dosyayı tanımadım. Instagram\'dan inen zip\'i ya da içindeki saved_posts.json dosyasını seç.');
  }
  final package = reader.build();
  if (package.kayitlar.isEmpty) {
    throw const ImportFormatException('Dosyada gönderi linki bulamadım. Tarih aralığını "Tüm zamanlar" seçip yeniden indir.');
  }
  return package;
}

bool _isZip(File file) {
  final f = file.openSync();
  try {
    final head = f.readSync(4);
    return head.length == 4 && head[0] == 0x50 && head[1] == 0x4B && head[2] < 0x08 && head[3] < 0x09;
  } finally {
    f.closeSync();
  }
}
