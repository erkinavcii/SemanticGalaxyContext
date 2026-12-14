import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:semantic_galaxy/src/api/api_client.dart';
import 'package:semantic_galaxy/src/api/models.dart';

/// Ağ yerine sabit yanıt döndüren dio adaptörü; son isteği saklar.
class FakeAdapter implements HttpClientAdapter {
  FakeAdapter(this.status, this.body);

  final int status;
  final Object body;
  RequestOptions? last;

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    last = options;
    return ResponseBody.fromString(
      body is String ? body as String : jsonEncode(body),
      status,
      headers: {
        Headers.contentTypeHeader: [body is String ? 'text/html' : 'application/json'],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

ApiClient clientWith(FakeAdapter adapter) {
  final dio = Dio(BaseOptions(baseUrl: 'https://api.test', headers: {'Authorization': 'Bearer t'}))
    ..httpClientAdapter = adapter;
  return ApiClient(baseUrl: 'https://api.test', token: 't', dio: dio);
}

const kayit = {
  'id': '7',
  'baslik': 'Kedi bakımı',
  'link': 'https://ornek.com/kedi',
  'aciklama': 'Tüy bakımı',
  'tags': ['hayvan'],
  'kaynak': 'Web',
  'gorsel': '',
  'eklenme_tarihi': '2026-12-14',
  'son_gosterim': '',
  'hatirlama_sayisi': 0,
  'durum': 'hazir',
  'konum': [0.1, 0.2, 0.3],
};

void main() {
  test('arama sonuçlarını ve rozeti çözer, token başlıkta gider', () async {
    final adapter = FakeAdapter(200, {
      'sorgu': 'kedi',
      'sonuclar': [
        {...kayit, 'skor': 0.71, 'rozet': 'Yüksek'},
      ],
    });
    final results = await clientWith(adapter).search('kedi', tags: ['hayvan']);
    expect(results.single.baslik, 'Kedi bakımı');
    expect(results.single.skor, 0.71);
    expect(results.single.rozet, 'Yüksek');
    expect(adapter.last!.headers['Authorization'], 'Bearer t');
    expect(adapter.last!.uri.toString(), isNot(contains('Bearer')));
    expect(adapter.last!.queryParameters['q'], 'kedi');
  });

  test('409 kopya_link ApiException olur ve kayıtlı kaydı taşır', () async {
    final adapter = FakeAdapter(409, {'hata': 'kopya_link', 'mesaj': 'Bu link zaten kayıtlı.', 'kayit': kayit});
    try {
      await clientWith(adapter).add(baslik: 'a', aciklama: 'b', link: 'https://ornek.com/kedi');
      fail('hata bekleniyordu');
    } on ApiException catch (e) {
      expect(e.kod, 'kopya_link');
      expect(e.status, 409);
      expect(e.kopyaKayit!.id, '7');
    }
  });

  test('paylaşımdan gelen kayıt mobil_paylas kanalıyla gider', () async {
    final adapter = FakeAdapter(201, kayit);
    await clientWith(adapter).add(baslik: 'a', aciklama: 'b', paylasimdan: true);
    expect((adapter.last!.data as Map)['kanal'], 'mobil_paylas');
  });

  test('galaksi HTML düz metin olarak gelir', () async {
    final adapter = FakeAdapter(200, '<html>galaksi</html>');
    expect(await clientWith(adapter).galaxyHtml(q: 'kedi'), '<html>galaksi</html>');
  });

  test('detay komşularla çözülür', () async {
    final adapter = FakeAdapter(200, {
      ...kayit,
      'komsular': [
        {...kayit, 'id': '8', 'benzerlik': 0.9},
      ],
    });
    final d = await clientWith(adapter).get('7');
    expect(d.komsular.single.benzerlik, 0.9);
  });
}
