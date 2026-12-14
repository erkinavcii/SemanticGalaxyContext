import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/models.dart';
import '../config.dart';
import 'offline_store.dart';

final offlineStoreProvider = Provider<OfflineStore>((ref) => OfflineStore());

/// Bir gönderim turunun özeti.
class FlushReport {
  const FlushReport({this.gonderilen = 0, this.zatenKayitli = 0, this.reddedilen = 0, this.baglantiYok = false});

  final int gonderilen;
  final int zatenKayitli;
  final int reddedilen;
  final bool baglantiYok;

  bool get bosMu => gonderilen == 0 && zatenKayitli == 0 && reddedilen == 0;

  /// Kullanıcıya gösterilecek tek satır; anlatacak bir şey yoksa null.
  String? get mesaj {
    if (bosMu) return null;
    final parts = <String>[
      if (gonderilen > 0) '$gonderilen bekleyen kayıt gönderildi',
      if (zatenKayitli > 0) '$zatenKayitli kayıt zaten vardı',
      if (reddedilen > 0) '$reddedilen kayıt gönderilemedi, sırada duruyor',
    ];
    return '${parts.join(', ')}.';
  }
}

/// Çevrimdışı ekleme sırası (PLAN_MOBIL M4.5).
///
/// Bağlantı yokken kayıt burada bekler; uygulama açılınca, öne gelince ya da
/// kullanıcı "Şimdi gönder" deyince sırayla gönderilir. Sunucunun kopya
/// kontrolü korunur: aynı link zaten varsa kayıt düşülür; yalnızca "çok benzer"
/// uyarısında kayıt yine de kaydedilir, çünkü kullanıcı eklerken uyarıyı göremedi.
class AddQueueNotifier extends Notifier<List<PendingAdd>> {
  bool _flushing = false;
  Future<void>? _loading;

  OfflineStore get _store => ref.read(offlineStoreProvider);

  @override
  List<PendingAdd> build() {
    _loading = _load();
    return const [];
  }

  Future<void> _load() async {
    final q = await _store.loadQueue();
    if (q.isNotEmpty) state = q;
  }

  Future<void> _save() => _store.saveQueue(state);

  Future<void> enqueue({
    required String baslik,
    required String aciklama,
    String link = '',
    List<String> tags = const [],
    String gorsel = '',
    bool paylasimdan = false,
  }) async {
    await _loading;
    final now = DateTime.now();
    state = [
      ...state,
      PendingAdd(
        yerelId: '${now.microsecondsSinceEpoch}',
        baslik: baslik,
        aciklama: aciklama,
        link: link,
        tags: tags,
        gorsel: gorsel,
        paylasimdan: paylasimdan,
        olusturma: now,
      ),
    ];
    await _save();
  }

  Future<void> remove(String yerelId) async {
    state = [for (final q in state) if (q.yerelId != yerelId) q];
    await _save();
  }

  /// Sıradakileri gönderir. Bağlantı yine yoksa durur, sıra olduğu gibi kalır.
  /// Otomatik turlar sunucunun daha önce reddettiği kayıtları atlar; [hepsi]
  /// true ise (kullanıcı "Şimdi gönder" dediğinde) onlar da yeniden denenir.
  Future<FlushReport> flush({bool hepsi = false}) async {
    await _loading;
    if (_flushing || state.isEmpty || !ref.read(configProvider).isReady) return const FlushReport();
    _flushing = true;
    var sent = 0, dup = 0, rejected = 0;
    var offline = false;
    try {
      final api = ref.read(apiClientProvider);
      for (final item in [...state]) {
        if (!hepsi && item.sonHata.isNotEmpty) continue;
        try {
          await _send(api.add, item, force: false);
          sent++;
          await remove(item.yerelId);
        } on ApiException catch (e) {
          if (e.baglantiYok) {
            offline = true;
            break;
          } else if (e.kod == 'kopya_link') {
            dup++;
            await remove(item.yerelId);
          } else if (e.kod == 'cok_benzer') {
            try {
              await _send(api.add, item, force: true);
              sent++;
              await remove(item.yerelId);
            } on ApiException catch (e2) {
              if (e2.baglantiYok) {
                offline = true;
                break;
              }
              rejected++;
              await _markError(item.yerelId, e2.mesaj);
            }
          } else {
            rejected++;
            await _markError(item.yerelId, e.mesaj);
          }
        }
      }
    } finally {
      _flushing = false;
    }
    return FlushReport(gonderilen: sent, zatenKayitli: dup, reddedilen: rejected, baglantiYok: offline);
  }

  Future<void> _markError(String yerelId, String hata) async {
    state = [for (final q in state) q.yerelId == yerelId ? q.withError(hata) : q];
    await _save();
  }

  Future<Bookmark> _send(AddFn add, PendingAdd item, {required bool force}) => add(
        baslik: item.baslik,
        aciklama: item.aciklama,
        link: item.link,
        tags: item.tags,
        gorsel: item.gorsel,
        force: force,
        paylasimdan: item.paylasimdan,
      );
}

typedef AddFn = Future<Bookmark> Function({
  required String baslik,
  required String aciklama,
  String link,
  List<String> tags,
  String gorsel,
  bool force,
  bool paylasimdan,
});

final addQueueProvider = NotifierProvider<AddQueueNotifier, List<PendingAdd>>(AddQueueNotifier.new);
