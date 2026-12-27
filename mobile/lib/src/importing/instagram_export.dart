import 'dart:convert';

import 'import_models.dart';

/// Instagram'ın "Bilgilerini dışa aktar" dosyasındaki kaydedilenleri okur.
///
/// Bilinen iki JSON biçimi var, ikisi de desteklenir:
///  * yeni: `[{timestamp, label_values: [{label: URL, href}, {label: Caption, value}, {title: Owner, dict}…]}]`
///  * eski: `{"saved_saved_media": [{title: hesap, string_map_data: {"Saved on": {href, timestamp}}}]}`
///    (gönderi metni yok, yalnızca link + hesap + tarih)
///
/// Alan adları hesabın diline göre değişebildiği için ("Caption" / "Açıklama") önce bilinen adlara, yoksa
/// alanın yapısına bakılır.
class InstagramExportReader {
  final _posts = <String, _Post>{};
  final _collections = <String>[];
  int _skipped = 0;
  bool _htmlOnly = false;
  bool _sawJson = false;

  /// `saved_posts*.json` içeriği.
  void addPostsJson(String source) {
    _sawJson = true;
    for (final entry in _entries(_decode(source))) {
      if (_addPost(entry) == null) _skipped++;
    }
  }

  /// `saved_collections*.json` içeriği. Koleksiyon adı hem etiket hem kategori olur.
  void addCollectionsJson(String source) {
    _sawJson = true;
    String? current;
    for (final entry in _entries(_decode(source))) {
      final fields = _Fields.of(entry);
      if (fields.groups.isEmpty && fields.link != null) {
        // Eski biçim: başlık satırından sonra gelen gönderiler o koleksiyona ait.
        _addPost(entry, collection: current);
        continue;
      }
      current = _collectionName(fields);
      if (current != null && !_collections.contains(current)) _collections.add(current);
      for (final group in fields.groups) {
        for (final item in group.items) {
          _addPost(item, collection: current);
        }
      }
    }
  }

  /// HTML dışa aktarımı: yalnızca linkler ve (bulunursa) hesap adı güvenle okunabilir.
  void addPostsHtml(String source) {
    if (!_sawJson) _htmlOnly = true;
    var from = 0;
    for (final m in RegExp(r'href="([^"]+)"', caseSensitive: false).allMatches(source)) {
      final href = _unescapeHtml(m.group(1)!);
      final code = _postCode(href);
      if (code == null) continue;
      String? user;
      for (final h in RegExp(r'<h[1-4][^>]*>([^<]{1,60})</h[1-4]>', caseSensitive: false)
          .allMatches(source.substring(from, m.start))) {
        final text = _unescapeHtml(h.group(1)!).trim();
        // Sayfa başlıkları ("Kaydedilenler") hesap sanılmasın: hesap adları hep küçük harflidir.
        if (_userRe.hasMatch(text) && text == text.toLowerCase()) user = text;
      }
      from = m.end;
      _posts.putIfAbsent(code, () => _Post(_cleanLink(href)!)).user ??= user;
    }
  }

  ImportPackage build() {
    final posts = _posts.values.toList();
    final commonTags = _commonHashtags(posts);
    // Dosyada en yeni en üsttedir; sunucuya en eskiden başlayarak gider ki listede yine en yeni üstte olsun.
    final order = [for (var i = posts.length - 1; i >= 0; i--) i];
    final rank = {for (var i = 0; i < order.length; i++) order[i]: i};
    order.sort((a, b) {
      final byDate = (posts[a].savedAt ?? 0).compareTo(posts[b].savedAt ?? 0);
      return byDate != 0 ? byDate : rank[a]!.compareTo(rank[b]!);
    });
    return ImportPackage(
      kanal: 'import_instagram',
      kayitlar: [for (final i in order) posts[i].toItem(commonTags)],
      koleksiyonlar: List.unmodifiable(_collections),
      atlanan: _skipped,
      yalnizLink: _htmlOnly && !_sawJson,
    );
  }

  _Post? _addPost(Map<String, dynamic> entry, {String? collection}) {
    final fields = _Fields.of(entry);
    final link = fields.link;
    if (link == null) return null;
    final post = _posts.putIfAbsent(_postCode(link)!, () => _Post(link));
    final caption = fields.caption;
    if (caption.length > post.caption.length) post.caption = caption;
    post
      ..user ??= fields.username(isCollectionRow: collection != null)
      ..savedAt ??= fields.timestamp;
    post.hashtags.addAll(fields.hashtags);
    if (collection != null) post.collections.add(collection);
    return post;
  }

  static String? _collectionName(_Fields fields) {
    final type = fields.direct.where((f) => f.isLabel(_typeLabels)).map((f) => f.value).join();
    if (type.toUpperCase().startsWith('ALL')) return null;
    final named = fields.direct.where((f) => f.isLabel(_nameLabels) && f.value.isNotEmpty);
    final name = named.isNotEmpty
        ? named.first.value
        : fields.direct.where((f) => f.value.isNotEmpty && f.href.isEmpty).map((f) => f.value).firstOrNull;
    final clean = name?.replaceAll(',', ' ').replaceAll(RegExp(r'\s+'), ' ').trim() ?? '';
    // "Tüm gönderiler" Instagram'ın kendi listesi; etiket olarak hiçbir şey ayırmaz.
    return clean.isEmpty || _allPosts.contains(clean.toLowerCase()) ? null : clean;
  }

  static dynamic _decode(String source) {
    try {
      return jsonDecode(source.startsWith('\uFEFF') ? source.substring(1) : source);
    } on FormatException {
      throw const ImportFormatException('Dosya yarım inmiş ya da bozuk. Instagram\'dan yeniden indir.');
    }
  }

  static Iterable<Map<String, dynamic>> _entries(dynamic json) sync* {
    final lists = json is List ? [json] : (json is Map ? json.values.whereType<List<dynamic>>() : const <List<dynamic>>[]);
    for (final list in lists) {
      yield* list.whereType<Map<String, dynamic>>();
    }
  }

  /// Koleksiyonu olmayan gönderilere, aktarımda en az 3 kez geçen hashtag'ler etiket olur. Hepsi etiket
  /// yapılsaydı etiket listesi yüzlerce tek kullanımlık kelimeyle dolardı; metinde zaten aranabiliyorlar.
  static Set<String> _commonHashtags(List<_Post> posts) {
    final counts = <String, int>{};
    for (final p in posts) {
      for (final t in p.allHashtags) {
        counts[t] = (counts[t] ?? 0) + 1;
      }
    }
    final common = counts.entries.where((e) => e.value >= 3 && !_noise.contains(e.key)).toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    return {for (final e in common.take(30)) e.key};
  }
}

const _maxTitle = 80;
const _maxDescription = 4900;
const _captionLabels = {'caption', 'açıklama', 'alt yazı', 'altyazı', 'açıklama yazısı'};
const _nameLabels = {'name', 'ad', 'adı', 'isim'};
const _typeLabels = {'type', 'tür', 'türü'};
const _titleLabels = {'title', 'başlık'};
const _usernameLabels = {'username', 'kullanıcı adı'};
const _allPosts = {'all posts', 'tüm gönderiler', 'tümü', 'saved', 'kaydedilenler', 'kaydedilen'};
const _noise = {
  'reels', 'reel', 'instagram', 'instagood', 'insta', 'explore', 'explorepage', 'keşfet', 'kesfet', //
  'keşfetteyiz', 'fyp', 'foryou', 'viral', 'viralreels', 'trending', 'reelsinstagram', 'love', 'follow',
};

final _userRe = RegExp(r'^[A-Za-z0-9._]{1,30}$');
final _postRe = RegExp(
    r'^https?://(?:www\.|m\.)?instagram\.com/(?:[A-Za-z0-9._]+/)?(p|reels?|tv)/(?!audio(?:[/?#]|$))([A-Za-z0-9_-]+)',
    caseSensitive: false);
final _hashtagRe = RegExp(r'#([\p{L}\p{N}_]{2,30})', unicode: true);

String? _postCode(String url) => _postRe.firstMatch(url.trim())?.group(2);

String? _cleanLink(String url) {
  final m = _postRe.firstMatch(url.trim());
  if (m == null) return null;
  final kind = m.group(1)!.toLowerCase();
  return 'https://www.instagram.com/${kind == 'reels' ? 'reel' : kind}/${m.group(2)}/';
}

String _unescapeHtml(String s) => s
    .replaceAll('&amp;', '&')
    .replaceAll('&quot;', '"')
    .replaceAll('&#039;', "'")
    .replaceAll('&#39;', "'")
    .replaceAll('&lt;', '<')
    .replaceAll('&gt;', '>');

/// Meta dosyaya UTF-8 baytlarını tek tek karakter olarak yazıyor ("ÅŸ" gibi). Metnin tamamı geçerli UTF-8
/// olarak geri okunabiliyorsa düzeltilir; zaten doğru yazılmış metne dokunulmaz.
String fixMojibake(String s) {
  var high = false;
  for (final u in s.codeUnits) {
    if (u > 0xFF) return s;
    if (u >= 0x80) high = true;
  }
  if (!high) return s;
  try {
    return utf8.decode(s.codeUnits);
  } on FormatException {
    return s;
  }
}

class _Field {
  _Field(String label, dynamic value, dynamic href, dynamic timestamp)
      : label = fixMojibake(label).trim().toLowerCase(),
        value = value is String ? fixMojibake(value).trim() : '',
        href = href is String ? href.trim() : '',
        timestamp = timestamp is num && timestamp > 0 ? timestamp.toInt() : null;

  final String label;
  final String value;
  final String href;
  final int? timestamp;

  bool isLabel(Set<String> names) => names.contains(label);
}

class _Group {
  _Group(this.title, this.items);
  final String title;

  /// Her öğe yeniden bir kayıt gibi okunabilir (`label_values` ile).
  final List<Map<String, dynamic>> items;
}

/// Bir satırın iki biçimden de aynı şekle getirilmiş alanları.
class _Fields {
  _Fields(this.title, this.direct, this.groups, this._timestamp);

  final String title;
  final List<_Field> direct;
  final List<_Group> groups;
  final int? _timestamp;

  factory _Fields.of(Map<String, dynamic> entry) {
    final direct = <_Field>[];
    final groups = <_Group>[];
    final map = entry['string_map_data'];
    if (map is Map) {
      map.forEach((k, v) {
        if (v is Map) direct.add(_Field('$k', v['value'], v['href'], v['timestamp']));
      });
    }
    final list = entry['string_list_data'];
    if (list is List) {
      for (final v in list.whereType<Map<dynamic, dynamic>>()) {
        direct.add(_Field('', v['value'], v['href'], v['timestamp']));
      }
    }
    final labels = entry['label_values'];
    if (labels is List) {
      for (final v in labels.whereType<Map<dynamic, dynamic>>()) {
        final dict = v['dict'];
        if (dict is List) {
          groups.add(_Group(fixMojibake('${v['title'] ?? ''}').trim().toLowerCase(), [
            for (final d in dict.whereType<Map<dynamic, dynamic>>())
              {'label_values': d['dict'] is List ? d['dict'] : [d]},
          ]));
        } else {
          direct.add(_Field('${v['label'] ?? ''}', v['value'], v['href'], v['timestamp_value'] ?? v['timestamp']));
        }
      }
    }
    final ts = entry['timestamp'];
    return _Fields(
      entry['title'] is String ? fixMojibake(entry['title'] as String).trim() : '',
      direct,
      groups,
      ts is num && ts > 0 ? ts.toInt() : null,
    );
  }

  String? get link {
    for (final f in direct) {
      final found = _cleanLink(f.href) ?? _cleanLink(f.value);
      if (found != null) return found;
    }
    return null;
  }

  int? get timestamp {
    final raw = _timestamp ?? direct.map((f) => f.timestamp).nonNulls.firstOrNull;
    if (raw == null) return null;
    return raw > 100000000000 ? raw ~/ 1000 : raw; // milisaniye gelirse saniyeye
  }

  /// Bilinen adla gelen en uzun metin; ad başka dildeyse link olmayan en uzun metin.
  String get caption {
    String longest(Iterable<_Field> fields) =>
        fields.map((f) => f.value).fold('', (a, b) => b.length > a.length ? b : a);
    final plain = direct.where((f) => f.href.isEmpty && !f.value.startsWith(RegExp('https?://')));
    final named = longest(plain.where((f) => f.isLabel(_captionLabels)));
    if (named.isNotEmpty) return named;
    // Eski biçimde Name alanı hesap adıdır; tek kelimelik kısa değerler gönderi metni sayılmaz.
    return longest(plain.where((f) =>
        !f.isLabel(_nameLabels) && !f.isLabel(_typeLabels) && !f.isLabel(_titleLabels) && !_userRe.hasMatch(f.value)));
  }

  String? username({required bool isCollectionRow}) {
    // Yeni biçim: Owner grubunda URL, Name, Username. Dil farklıysa en az iki alanlı ilk grup sahiptir.
    final owners = groups.where((g) => g.title == 'owner' || g.title == 'sahibi' || g.title == 'hesap sahibi');
    for (final g in owners.isNotEmpty ? owners : groups) {
      for (final item in g.items) {
        final fields = _Fields.of(item).direct;
        if (owners.isEmpty && fields.length < 2) continue;
        final named = fields.where((f) => f.isLabel(_usernameLabels) && _userRe.hasMatch(f.value));
        final any = fields.where((f) => _userRe.hasMatch(f.value));
        final hit = named.isNotEmpty ? named.first : any.lastOrNull;
        if (hit != null) return hit.value;
      }
    }
    if (_userRe.hasMatch(title) && !isCollectionRow) return title;
    final byName = direct.where((f) => f.href.isNotEmpty && _userRe.hasMatch(f.value));
    return byName.isEmpty ? null : byName.first.value;
  }

  Iterable<String> get hashtags sync* {
    for (final g in groups.where((g) => g.title.contains('hashtag') || g.title.contains('etiket'))) {
      for (final item in g.items) {
        for (final f in _Fields.of(item).direct) {
          final tag = f.value.replaceFirst('#', '');
          if (RegExp(r'^[\p{L}\p{N}_]{2,30}$', unicode: true).hasMatch(tag)) yield tag.toLowerCase();
        }
      }
    }
  }
}

class _Post {
  _Post(this.link);

  final String link;
  String caption = '';
  String? user;
  int? savedAt;
  final collections = <String>{};
  final hashtags = <String>{};

  Set<String> get allHashtags =>
      {...hashtags, for (final m in _hashtagRe.allMatches(caption)) m.group(1)!.toLowerCase()};

  ImportItem toItem(Set<String> commonTags) {
    final account = user == null ? '' : '@$user';
    var text = caption;
    if (text.length > _maxDescription) text = '${_cut(text, _maxDescription)}…';
    return ImportItem(
      link: link,
      baslik: _title(account),
      // Hesap adı metnin sonunda durur ki "@hesap" araması gönderiyi bulsun; metin yoksa zaten başlıkta.
      aciklama: text.isEmpty ? '' : (account.isEmpty ? text : '$text\n\n$account'),
      tags: collections.isNotEmpty ? collections.toList() : allHashtags.where(commonTags.contains).take(5).toList(),
      // Birden çok koleksiyondaysa kategori ilk koleksiyondur, hepsi etiket olarak durur.
      kategori: collections.firstOrNull ?? '',
      tarih: savedAt == null ? null : DateTime.fromMillisecondsSinceEpoch(savedAt! * 1000),
    );
  }

  String _title(String account) {
    for (final line in caption.split('\n')) {
      final clean = line
          .replaceAll(_hashtagRe, '')
          .replaceAll(RegExp(r'\s+'), ' ')
          .replaceAll(RegExp(r'^[\s.·•\-–—|:]+|[\s·•\-–—|:]+$'), '');
      if (!RegExp(r'[\p{L}\p{N}]', unicode: true).hasMatch(clean)) continue; // yalnızca emoji/nokta
      if (clean.length <= _maxTitle) return clean;
      final cut = _cut(clean, _maxTitle);
      final space = cut.lastIndexOf(' ');
      return '${space > _maxTitle ~/ 2 ? cut.substring(0, space) : cut}…';
    }
    final kind = link.contains('/p/') ? 'Instagram gönderisi' : 'Instagram Reels';
    return account.isEmpty ? kind : '$account · $kind';
  }

  /// Emojinin ortasından kesmeden kısaltır.
  static String _cut(String s, int max) {
    final last = s.codeUnitAt(max - 1);
    return s.substring(0, last >= 0xD800 && last <= 0xDBFF ? max - 1 : max);
  }
}
