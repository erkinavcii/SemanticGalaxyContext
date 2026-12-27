import 'dart:io';
import 'dart:isolate';

import 'package:file_picker/file_picker.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/models.dart';
import '../config.dart';
import '../state.dart';
import 'export_files.dart';
import 'import_models.dart';

enum ImportStage { bos, okunuyor, hazir, gonderiliyor, yerlesiyor, durdu, bitti }

class ImportState {
  const ImportState({
    this.asama = ImportStage.bos,
    this.paket,
    this.sira = 0,
    this.eklenen = 0,
    this.zatenVar = 0,
    this.hatali = 0,
    this.kategoriVerilen = 0,
    this.kategoriler = const {},
    this.kategoriUyari = '',
    this.mesaj = '',
  });

  final ImportStage asama;
  final ImportPackage? paket;

  /// Sunucunun cevapladığı kayıt sayısı; yarıda kalırsa buradan sürer.
  final int sira;
  final int eklenen;
  final int zatenVar;
  final int hatali;

  /// Daha önce aktarılmış olup kategorisi şimdi doldurulanlar.
  final int kategoriVerilen;

  /// Bu aktarımda işlenen gönderilerin kategorilere dağılımı.
  final Map<String, int> kategoriler;
  final String kategoriUyari;

  /// Okuma hatası ya da durma nedeni.
  final String mesaj;

  int get toplam => paket?.kayitlar.length ?? 0;
  bool get calisiyor =>
      asama == ImportStage.okunuyor || asama == ImportStage.gonderiliyor || asama == ImportStage.yerlesiyor;

  /// En kalabalık önce, boş kategori grupları en sonda (sunucudaki sıralamayla aynı).
  List<CategoryCount> get siraliKategoriler {
    int bos(CategoryCount k) => k.ad == kKategorisiz || k.ad == kAciklamasiz ? 1 : 0;
    return [for (final e in kategoriler.entries) CategoryCount(e.key, e.value)]..sort((a, b) {
        final byGroup = bos(a).compareTo(bos(b));
        return byGroup != 0 ? byGroup : b.adet.compareTo(a.adet);
      });
  }

  /// Listede değişiklik oldu mu (yeni kayıt ya da yeni kategori).
  bool get degisti => eklenen > 0 || kategoriVerilen > 0;

  ImportState copyWith({
    ImportStage? asama,
    int? sira,
    int? eklenen,
    int? zatenVar,
    int? hatali,
    int? kategoriVerilen,
    Map<String, int>? kategoriler,
    String? kategoriUyari,
    String? mesaj,
  }) =>
      ImportState(
        asama: asama ?? this.asama,
        paket: paket,
        sira: sira ?? this.sira,
        eklenen: eklenen ?? this.eklenen,
        zatenVar: zatenVar ?? this.zatenVar,
        hatali: hatali ?? this.hatali,
        kategoriVerilen: kategoriVerilen ?? this.kategoriVerilen,
        kategoriler: kategoriler ?? this.kategoriler,
        kategoriUyari: kategoriUyari ?? this.kategoriUyari,
        mesaj: mesaj ?? this.mesaj,
      );
}

typedef ExportReader = Future<ImportPackage> Function(List<String> paths);

/// Okuma ayrı isolate'te: büyük dosyada ekran donmasın. Testte değiştirilir.
final exportReaderProvider =
    Provider<ExportReader>((ref) => (paths) => Isolate.run(() => readExportFiles(paths)));

/// Dosya seçici; seçim yapılmazsa boş liste. Testte değiştirilir.
final exportPickerProvider = Provider<Future<List<String>> Function()>((ref) => () async {
      // Uzantıyla süzülmez: bazı telefonlarda inen zip'in türü yanlış görünür ve seçilemez olur.
      final files = await FilePicker.pickFiles(dialogTitle: 'Instagram dosyasını seç');
      return [for (final f in files) ?f.path];
    });

/// Toplu içe aktarma: dosyayı oku, önizle, sunucuya parti parti gönder.
///
/// Çevrimdışı ekleme sırasını (add_queue) kullanmaz: orada kayıtlar tek tek gider ve her biri için sunucu
/// yeniden hesap yapar; yüzlerce kayıtta dakikalar sürer. Burada kopan aktarım kaldığı yerden sürer,
/// aynı dosyayı baştan göndermek de zararsızdır (sunucu kayıtlı linkleri atlar).
class BulkImportNotifier extends Notifier<ImportState> {
  static const batchSize = 40;
  bool _stop = false;

  @override
  ImportState build() => const ImportState();

  Future<void> pick() async {
    final paths = await ref.read(exportPickerProvider)();
    if (paths.isNotEmpty) await load(paths);
  }

  /// Seçici ve paylaş menüsü dosyayı uygulamanın önbelleğine kopyalar; kişisel veri içerdiği için o kopya
  /// okunduktan sonra silinir. İndirilenler klasöründeki asıl dosyaya dokunulmaz.
  Future<void> load(List<String> paths) async {
    if (state.calisiyor) return;
    state = const ImportState(asama: ImportStage.okunuyor);
    try {
      final package = await ref.read(exportReaderProvider)(paths);
      state = ImportState(asama: ImportStage.hazir, paket: package);
    } on ImportFormatException catch (e) {
      state = ImportState(mesaj: e.mesaj);
    } on Object {
      state = const ImportState(mesaj: 'Dosya okunamadı. Yeniden indirip dene.');
    } finally {
      for (final p in paths.where(isAppCacheCopy)) {
        try {
          await File(p).delete();
        } on FileSystemException {
          // Kopya zaten yoksa yapılacak bir şey yok.
        }
      }
    }
  }

  void reset() {
    if (!state.calisiyor) state = const ImportState();
  }

  /// Süren parti bitince durur.
  void stop() => _stop = true;

  Future<void> start() async {
    final package = state.paket;
    if (package == null || state.calisiyor) return;
    _stop = false;
    state = state.copyWith(asama: ImportStage.gonderiliyor, mesaj: '');
    final api = ref.read(apiClientProvider);
    final items = package.kayitlar;
    try {
      while (state.sira < items.length) {
        if (_stop) {
          _pause('Durdurdun. İstediğinde kaldığı yerden sürdürebilirsin.');
          return;
        }
        final batch = items.skip(state.sira).take(batchSize).toList();
        final r = await api.importBatch([for (final i in batch) i.toApiJson()], kanal: package.kanal);
        state = state.copyWith(
          sira: state.sira + batch.length,
          eklenen: state.eklenen + r.eklendi,
          zatenVar: state.zatenVar + r.zatenVar,
          hatali: state.hatali + r.hata,
          kategoriVerilen: state.kategoriVerilen + r.kategoriVerilen,
          kategoriUyari: r.kategoriUyari.isEmpty ? null : r.kategoriUyari,
          kategoriler: {
            ...state.kategoriler,
            for (final MapEntry(:key, :value) in r.kategoriler.entries) key: (state.kategoriler[key] ?? 0) + value,
          },
        );
      }
    } on ApiException catch (e) {
      _pause(e.status == 404 || e.status == 405
          ? 'Sunucudaki sürüm toplu aktarmayı bilmiyor. Bilgisayarda projeyi güncelleyip sunucuyu yeniden başlat.'
          : e.mesaj);
      return;
    }
    if (state.eklenen > 0) {
      state = state.copyWith(asama: ImportStage.yerlesiyor);
      try {
        await api.refitGalaxy();
      } on ApiException {
        // Kayıtlar kaydedildi; konumlar galaksi ilk açıldığında hesaplanır.
      }
    }
    if (state.degisti) ref.read(revisionProvider.notifier).bump();
    state = state.copyWith(asama: ImportStage.bitti);
  }

  void _pause(String reason) {
    if (state.degisti) ref.read(revisionProvider.notifier).bump();
    state = state.copyWith(asama: ImportStage.durdu, mesaj: reason);
  }
}

/// Android'de uygulamanın kendi önbelleğindeki dosya mı (`/data/user/0/<paket>/cache/...`).
bool isAppCacheCopy(String path) => path.startsWith('/data/') && path.contains('/cache/');

final bulkImportProvider = NotifierProvider<BulkImportNotifier, ImportState>(BulkImportNotifier.new);
