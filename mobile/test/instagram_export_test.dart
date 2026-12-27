import 'dart:convert';
import 'dart:io';

import 'package:archive/archive_io.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:semantic_galaxy/src/importing/export_files.dart';
import 'package:semantic_galaxy/src/importing/import_models.dart';
import 'package:semantic_galaxy/src/importing/instagram_export.dart';

// Bütün veriler uydurma; gerçek dışa aktarma repoya girmez.

/// Meta'nın yazdığı gibi: her UTF-8 baytı ayrı karakter.
String garbled(String s) => String.fromCharCodes(utf8.encode(s));

Map<String, Object?> newPost(String code, String caption,
        {String kind = 'reel',
        String user = 'ornek.hesap',
        int? ts = 1700000000,
        List<String> hashtags = const [],
        String captionLabel = 'Caption',
        String ownerTitle = 'Owner',
        String userLabel = 'Username'}) =>
    {
      'timestamp': ?ts,
      'media': <Object>[],
      'fbid': '1',
      'label_values': [
        {'label': 'URL', 'value': 'https://www.instagram.com/$kind/$code/', 'href': 'https://www.instagram.com/$kind/$code/'},
        {'label': captionLabel, 'value': garbled(caption)},
        {'label': 'Title', 'value': ''},
        {
          'title': 'Hashtags',
          'dict': [
            for (final h in hashtags)
              {
                'title': '',
                'dict': [
                  {'label': 'Name', 'value': garbled(h)},
                ],
              },
          ],
        },
        {
          'title': ownerTitle,
          'dict': [
            {
              'title': '',
              'dict': [
                {'label': 'URL', 'value': 'https://baska-site.example/'},
                {'label': 'Name', 'value': 'Örnek Hesap'},
                {'label': userLabel, 'value': user},
              ],
            },
          ],
        },
        {'title': 'Brand partner', 'dict': <Object>[]},
      ],
    };

Map<String, Object?> newCollection(String name, List<Map<String, Object?>> posts, {String type = 'MEDIA'}) => {
      'timestamp': 1700000000,
      'media': <Object>[],
      'label_values': [
        {'label': 'Name', 'value': garbled(name)},
        {'label': 'Type', 'value': type},
        {'label': 'Privacy', 'value': 'PRIVATE'},
        {'label': 'Update time', 'timestamp_value': 1700000000},
        {
          'title': 'Media',
          'dict': [
            for (final p in posts) {'title': '', 'dict': p['label_values']},
          ],
        },
      ],
    };

ImportPackage read({Object? posts, Object? collections}) {
  final r = InstagramExportReader();
  if (posts != null) r.addPostsJson(jsonEncode(posts));
  if (collections != null) r.addCollectionsJson(jsonEncode(collections));
  return r.build();
}

void main() {
  group('yeni biçim', () {
    test('açıklama, hesap, tarih ve Türkçe karakterler okunur', () {
      final p = read(posts: [
        newPost('AAA', 'Fırında mücver 🌙\nMalzemeler: 3 kabak #tarif #kabak'),
      ]);
      final k = p.kayitlar.single;
      expect(k.link, 'https://www.instagram.com/reel/AAA/');
      expect(k.baslik, 'Fırında mücver 🌙');
      expect(k.aciklama, 'Fırında mücver 🌙\nMalzemeler: 3 kabak #tarif #kabak\n\n@ornek.hesap');
      expect(k.tarih, DateTime.fromMillisecondsSinceEpoch(1700000000000));
      expect(k.toApiJson()['tarih'], matches(r'^2023-11-1[45]$'));
      expect(p.aciklamasiz, 0);
    });

    test('alan adları başka dilde olsa da açıklama ve hesap bulunur', () {
      final p = read(posts: [
        newPost('AAA', 'Bu yaz görülecek beş koy', captionLabel: 'Beschriftung', ownerTitle: 'Inhaber', userLabel: 'Nutzername'),
        newPost('BBB', 'Evde kahve demleme', captionLabel: garbled('Açıklama')),
      ]);
      expect(p.kayitlar.map((k) => k.aciklama),
          containsAll(['Bu yaz görülecek beş koy\n\n@ornek.hesap', 'Evde kahve demleme\n\n@ornek.hesap']));
    });

    test('koleksiyon etiket olur, iki koleksiyondaki gönderi tek kayıttır', () {
      final a = newPost('AAA', 'Bir'), b = newPost('BBB', 'İki'), c = newPost('CCC', 'Üç', ts: null);
      final p = read(posts: [
        a,
        b,
      ], collections: [
        newCollection('Yemek, tatlı', [a, c]),
        newCollection('Gezi', [a]),
        newCollection('All posts', [a, b], type: 'ALL_MEDIA_AUTO_COLLECTION'),
      ]);
      expect(p.koleksiyonlar, ['Yemek tatlı', 'Gezi']);
      final byTitle = {for (final k in p.kayitlar) k.baslik: k.tags};
      expect(byTitle, {
        'Bir': ['Yemek tatlı', 'Gezi'],
        'İki': isEmpty,
        'Üç': ['Yemek tatlı'], // yalnızca koleksiyon dosyasında olan gönderi de gelir
      });
      // Koleksiyon adı kategori olarak sunucuya gider; koleksiyonsuz gönderinin kategorisini sunucu bulur
      final kategoriler = {for (final k in p.kayitlar) k.baslik: k.toApiJson()['kategori']};
      expect(kategoriler, {'Bir': 'Yemek tatlı', 'İki': null, 'Üç': 'Yemek tatlı'});
      expect(p.kategorisiz, 1);
    });

    test('koleksiyonsuz gönderide yalnızca sık geçen hashtag etiket olur', () {
      final p = read(posts: [
        for (var i = 0; i < 3; i++) newPost('T$i', 'Tarif $i #tarif #tek$i #reels'),
        newPost('T9', 'Sessiz tarif', hashtags: ['tarif']),
      ]);
      expect(p.kayitlar.expand((k) => k.tags).toSet(), {'tarif'});
      expect(p.kayitlar.every((k) => k.tags.length == 1), isTrue);
    });

    test('aynı gönderi iki link biçimiyle gelirse bir kez alınır, linksiz satır sayılır', () {
      final p = read(posts: [
        newPost('AAA', 'Kısa', kind: 'p'),
        newPost('AAA', 'Daha uzun açıklama', kind: 'reels'),
        {
          'timestamp': 1700000000,
          'label_values': [
            {'label': 'URL', 'href': 'https://www.instagram.com/reels/audio/123/'},
          ],
        },
      ]);
      expect(p.kayitlar.single.baslik, 'Daha uzun açıklama');
      expect(p.kayitlar.single.link, 'https://www.instagram.com/p/AAA/');
      expect(p.atlanan, 1);
    });
  });

  group('eski biçim', () {
    final posts = {
      'saved_saved_media': [
        {
          'title': 'kahve_evi',
          'string_map_data': {
            garbled('Kaydedilme tarihi'): {'href': 'https://www.instagram.com/p/YENI/', 'timestamp': 1700000000},
          },
        },
        {
          'title': 'gezgin',
          'string_map_data': {
            'Saved on': {'href': 'https://www.instagram.com/reel/ESKI/', 'timestamp': 1600000000},
          },
        },
      ],
    };

    test('metin yoksa başlık hesap adıdır, açıklama boş kalır, en eski önce gelir', () {
      final p = read(posts: posts);
      expect(p.kayitlar.map((k) => k.baslik), ['@gezgin · Instagram Reels', '@kahve_evi · Instagram gönderisi']);
      expect(p.aciklamasiz, 2);
      expect(p.kayitlar.first.toApiJson()['aciklama'], '');
    });

    test('koleksiyon başlığından sonra gelen satırlar o koleksiyona aittir', () {
      final p = read(posts: posts, collections: {
        'saved_saved_collections': [
          {
            'title': 'Collection',
            'string_map_data': {
              'Name': {'value': garbled('Köy gezisi')},
              'Creation Time': {'timestamp': 1},
            },
          },
          {
            'string_map_data': {
              'Name': {'href': 'https://www.instagram.com/reel/ESKI/', 'value': 'gezgin'},
              'Added Time': {'timestamp': 1600000001},
            },
          },
        ],
      });
      expect(p.kayitlar.first.tags, ['Köy gezisi']);
      expect(p.kayitlar.last.tags, isEmpty);
      expect(p.kayitlar.length, 2);
    });
  });

  test('uzun başlık kelime sonunda kesilir, emoji bölünmez', () {
    final p = read(posts: [
      newPost('A', '🎉🎉\n${'kelime ' * 30}'),
      newPost('B', 'x' * 79 + '🌙' * 10),
      newPost('C', 'a' * 6000),
    ]);
    final titles = {for (final k in p.kayitlar) k.link: k.baslik};
    expect(titles['https://www.instagram.com/reel/A/'], endsWith('kelime…'));
    for (final t in titles.values) {
      expect(t.length, lessThanOrEqualTo(81));
      expect(t.runes.any((r) => r >= 0xD800 && r <= 0xDFFF), isFalse);
    }
    expect(p.kayitlar.map((k) => k.aciklama.length).reduce((a, b) => a > b ? a : b), lessThan(5000));
  });

  test('fixMojibake doğru yazılmış metne dokunmaz', () {
    expect(fixMojibake(garbled('şeker, ığdır 🌙')), 'şeker, ığdır 🌙');
    for (final ok in ['şeker', 'café', 'düz', '雪', '']) {
      expect(fixMojibake(ok), ok);
    }
  });

  group('dosyalar', () {
    late Directory dir;
    setUp(() => dir = Directory.systemTemp.createTempSync('aktarim_test'));
    tearDown(() => dir.deleteSync(recursive: true));

    String zip(Map<String, String> files, {String name = 'instagram-ornek.zip'}) {
      final a = Archive();
      files.forEach((path, text) => a.add(ArchiveFile.string(path, text)));
      final f = File('${dir.path}/$name')..writeAsBytesSync(ZipEncoder().encode(a));
      return f.path;
    }

    String file(String name, String text) => (File('${dir.path}/$name')..writeAsStringSync(text)).path;
    const saved = 'your_instagram_activity/saved';

    test('zip parçaları birlikte okunur, mesajlar açılmaz', () {
      final p = readExportFiles([
        zip({
          '$saved/saved_posts.json': jsonEncode([newPost('AAA', 'Bir')]),
          'your_instagram_activity/messages/inbox/x/message_1.json': 'bozuk {{{',
        }, name: 'p1.zip'),
        zip({'$saved/saved_collections.json': jsonEncode([newCollection('Gezi', [newPost('AAA', 'Bir')])])}, name: 'p2.zip'),
      ]);
      expect(p.kayitlar.single.tags, ['Gezi']);
    });

    test('zip\'ten çıkarılmış JSON adı değişmiş olsa da okunur', () {
      expect(readExportFiles([file('saved_posts (1).json', jsonEncode([newPost('AAA', 'Bir')]))]).kayitlar.length, 1);
    });

    test('HTML dosyasından link ve hesap alınır, uyarı verilir', () {
      const html = '<div><h2 class="x">kahve_evi</h2><a target="_blank" href="https://www.instagram.com/p/AAA/">l</a></div>'
          '<div><h2>Kaydedilenler</h2><a href="https://www.instagram.com/reel/BBB/?a=1&amp;b=2">l</a></div>'
          '<a href="https://www.instagram.com/kahve_evi/">profil</a>';
      final p = readExportFiles([zip({'$saved/saved_posts.html': html})]);
      expect(p.yalnizLink, isTrue);
      expect(p.kayitlar.map((k) => k.baslik), ['Instagram Reels', '@kahve_evi · Instagram gönderisi']);
    });

    test('yanlış dosyada ne yapılacağı söylenir', () {
      Matcher says(String part) => throwsA(isA<ImportFormatException>().having((e) => e.mesaj, 'mesaj', contains(part)));
      expect(() => readExportFiles([zip({'profil.json': '{}'})]), says('Kaydedilenler'));
      expect(() => readExportFiles([file('tatil.txt', 'x')]), says('tanımadım'));
      expect(() => readExportFiles([file('saved_posts.json', '[{"a":')]), says('yarım'));
      expect(() => readExportFiles([file('saved_posts.json', '[]')]), says('Tüm zamanlar'));
      final whole = File(zip({'$saved/saved_posts.json': jsonEncode([for (var i = 0; i < 50; i++) newPost('A$i', 'Bir $i')])}));
      final bytes = whole.readAsBytesSync();
      whole.writeAsBytesSync(bytes.sublist(0, bytes.length ~/ 2));
      expect(() => readExportFiles([whole.path]), says('yarım'));
    });
  });
}
