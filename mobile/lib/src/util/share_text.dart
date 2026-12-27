/// Paylaşılan metinden ilk http(s) linkini ayıklar.
///
/// Instagram, YouTube, X ve tarayıcılar paylaşırken linkin önüne/arkasına başlık veya açıklama koyar:
/// "Şuna bak https://youtu.be/abc?si=xyz" gibi. Sondaki noktalama işaretleri linke dahil edilmez.
String? extractUrl(String text) {
  final match = RegExp(r'https?://[^\s<>"]+', caseSensitive: false).firstMatch(text);
  if (match == null) return null;
  var url = match.group(0)!;
  while (url.isNotEmpty && '.,;:!?)]}\'”’»'.contains(url[url.length - 1])) {
    url = url.substring(0, url.length - 1);
  }
  return url.isEmpty ? null : url;
}

/// Paylaşılan metinde linkten kalan kısım (varsa başlık olarak önerilir).
String sharedTitle(String text, String? url) {
  var rest = url == null ? text : text.replaceFirst(url, '');
  rest = rest.replaceAll(RegExp(r'\s+'), ' ').trim();
  return rest.length > 120 ? '${rest.substring(0, 120)}…' : rest;
}

/// Kullanıcının yazdığı virgüllü etiket metnini listeye çevirir.
List<String> parseTags(String text) => text
    .split(',')
    .map((t) => t.trim())
    .where((t) => t.isNotEmpty)
    .toSet()
    .toList();

/// Ev ağı (10.x, 172.16-31.x, 192.168.x), bu cihaz ve Tailscale (100.64-127.x, trafiği kendisi şifreler).
final _privateIp = RegExp(r'^(?:127\.0\.0\.1'
    r'|10(?:\.\d{1,3}){3}'
    r'|192\.168(?:\.\d{1,3}){2}'
    r'|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}'
    r'|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])(?:\.\d{1,3}){2})$');

/// API adresi için temel kontrol: https zorunlu; yalnızca emülatör/yerel ağ için http'ye izin var.
String? validateBaseUrl(String value) {
  final uri = Uri.tryParse(value.trim());
  if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
    return 'Geçerli bir adres gir (ör. https://galaxy.ornek.com)';
  }
  final local = uri.host == 'localhost' || _privateIp.hasMatch(uri.host);
  if (uri.scheme != 'https' && !(uri.scheme == 'http' && local)) {
    return 'Adres https ile başlamalı (http yalnızca yerel ağda)';
  }
  return null;
}
