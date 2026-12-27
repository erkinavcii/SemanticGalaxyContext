import 'package:dio/dio.dart';

import 'models.dart';

/// Semantic Galaxy API istemcisi. Token yalnızca başlıkta gider, URL'ye yazılmaz.
class ApiClient {
  ApiClient({required String baseUrl, required String token, Dio? dio})
      : _dio = dio ??
            Dio(BaseOptions(
              baseUrl: baseUrl,
              connectTimeout: const Duration(seconds: 10),
              receiveTimeout: const Duration(seconds: 60),
              headers: {'Authorization': 'Bearer $token'},
            ));

  final Dio _dio;

  Future<T> _call<T>(Future<Response<dynamic>> Function() request,
      T Function(dynamic data) parse) async {
    try {
      final res = await request();
      return parse(res.data);
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  static ApiException _toApiException(DioException e) {
    final data = e.response?.data;
    if (data is Map<String, dynamic> && data['hata'] is String) {
      final ek = Map<String, dynamic>.from(data)
        ..remove('hata')
        ..remove('mesaj');
      return ApiException(data['hata'] as String, '${data['mesaj'] ?? ''}',
          status: e.response?.statusCode, ek: ek);
    }
    if (e.type == DioExceptionType.connectionError ||
        e.type == DioExceptionType.connectionTimeout) {
      return ApiException('baglanti', 'Sunucuya ulaşılamadı. Adresi ve interneti kontrol et.');
    }
    if (e.type == DioExceptionType.receiveTimeout) {
      return ApiException('zaman_asimi', 'Sunucu cevap vermekte gecikti. Biraz sonra yeniden dene.');
    }
    return ApiException('bilinmeyen', 'Beklenmeyen hata (${e.response?.statusCode ?? e.type.name}).',
        status: e.response?.statusCode);
  }

  Future<Map<String, dynamic>> health() =>
      _call(() => _dio.get('/health'), (d) => d as Map<String, dynamic>);

  Future<BookmarkPage> list({
    List<String> tags = const [],
    bool and = false,
    bool arsiv = false,
    String kategori = '',
    int limit = 100,
    int offset = 0,
  }) =>
      _call(
        () => _dio.get('/bookmarks', queryParameters: {
          if (tags.isNotEmpty) 'tags': tags,
          'mod': and ? 'and' : 'or',
          if (kategori.isNotEmpty) 'kategori': kategori,
          'arsiv': arsiv,
          'limit': limit,
          'offset': offset,
        }),
        (d) => BookmarkPage.fromJson(d as Map<String, dynamic>),
      );

  Future<List<Bookmark>> search(
    String q, {
    List<String> tags = const [],
    bool and = false,
    double minSkor = 0,
    String kategori = '',
    int k = 30,
  }) =>
      _call(
        () => _dio.get('/search', queryParameters: {
          'q': q,
          if (tags.isNotEmpty) 'tags': tags,
          'mod': and ? 'and' : 'or',
          if (kategori.isNotEmpty) 'kategori': kategori,
          'min_skor': minSkor,
          'k': k,
        }),
        (d) => ((d as Map<String, dynamic>)['sonuclar'] as List)
            .map((e) => Bookmark.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Future<BookmarkDetail> get(String id) => _call(
      () => _dio.get('/bookmarks/${Uri.encodeComponent(id)}'),
      (d) => BookmarkDetail.fromJson(d as Map<String, dynamic>));

  Future<Bookmark> add({
    required String baslik,
    required String aciklama,
    String link = '',
    List<String> tags = const [],
    String gorsel = '',
    bool force = false,
    bool paylasimdan = false,
  }) =>
      _call(
        () => _dio.post('/bookmarks', data: {
          'baslik': baslik,
          'aciklama': aciklama,
          'link': link,
          'tags': tags,
          'gorsel': gorsel,
          'force': force,
          'kanal': paylasimdan ? 'mobil_paylas' : 'mobil',
        }),
        (d) => Bookmark.fromJson(d as Map<String, dynamic>),
      );

  /// Toplu içe aktarma (en fazla 100 kayıt). Kayıtlı linkler atlanır; tekrar göndermek zararsızdır.
  Future<ImportCounts> importBatch(List<Map<String, dynamic>> kayitlar, {required String kanal}) => _call(
        () => _dio.post('/bookmarks/bulk',
            data: {'kayitlar': kayitlar, 'kanal': kanal},
            // İlk partide sunucu modeli belleğe yükler; yavaş bilgisayarda bir dakikayı geçebilir.
            options: Options(receiveTimeout: const Duration(minutes: 5))),
        (d) => ImportCounts.fromJson(d as Map<String, dynamic>),
      );

  /// 3D konumları baştan hesaplatır (yüzlerce yeni kayıttan sonra).
  Future<void> refitGalaxy() => _call(
        () => _dio.post('/galaxy/refit', options: Options(receiveTimeout: const Duration(minutes: 5))),
        (_) {},
      );

  Future<Bookmark> update(String id, Map<String, dynamic> fields) => _call(
      () => _dio.patch('/bookmarks/${Uri.encodeComponent(id)}', data: fields),
      (d) => Bookmark.fromJson(d as Map<String, dynamic>));

  Future<Bookmark> archive(String id) => _call(
      () => _dio.delete('/bookmarks/${Uri.encodeComponent(id)}'),
      (d) => Bookmark.fromJson(d as Map<String, dynamic>));

  Future<LinkPreview> enrich(String url) => _call(
      () => _dio.post('/enrich', data: {'url': url}),
      (d) => LinkPreview.fromJson(d as Map<String, dynamic>));

  Future<List<String>> suggestTags(String metin) => _call(
      () => _dio.post('/tags/suggest', data: {'metin': metin}),
      (d) => ((d as Map<String, dynamic>)['etiketler'] as List)
          .map((e) => '$e')
          .toList());

  Future<RecallDay> recallToday() => _call(() => _dio.get('/recall/today'),
      (d) => RecallDay.fromJson(d as Map<String, dynamic>));

  /// eylem: `hatirladim`, `arsivle` ya da `not`.
  Future<Bookmark> recallAction(String id, String eylem, {String not = ''}) =>
      _call(
        () => _dio.post('/recall/${Uri.encodeComponent(id)}/$eylem',
            data: eylem == 'not' ? {'not': not} : null),
        (d) => Bookmark.fromJson(d as Map<String, dynamic>),
      );

  /// Galaksi sahnesinin tam HTML'i. WebView'e `loadHtmlString` ile verilir.
  Future<String> galaxyHtml({String q = ''}) => _call(
        () => _dio.get('/galaxy',
            queryParameters: {if (q.isNotEmpty) 'q': q},
            options: Options(responseType: ResponseType.plain)),
        (d) => d as String,
      );
}
