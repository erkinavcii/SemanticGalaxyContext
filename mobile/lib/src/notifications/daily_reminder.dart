import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

/// Günlük "Bugün Hatırla" bildirimi (PLAN_MOBIL M4.6).
///
/// Bildirim telefonda yerel olarak kurulur; sunucu push göndermez, sunucuya
/// hiçbir şey gitmez. Varsayılan kapalıdır; açınca bildirim izni istenir.
class ReminderSettings {
  const ReminderSettings({this.acik = false, this.saat = 20, this.dakika = 0});

  final bool acik;
  final int saat;
  final int dakika;

  ReminderSettings copyWith({bool? acik, int? saat, int? dakika}) => ReminderSettings(
        acik: acik ?? this.acik,
        saat: saat ?? this.saat,
        dakika: dakika ?? this.dakika,
      );

  /// "20:00" biçimi.
  String get saatMetni => '${saat.toString().padLeft(2, '0')}:${dakika.toString().padLeft(2, '0')}';
}

/// [now]'dan sonraki ilk saat:dakika anı (bugün geçtiyse yarın).
tz.TZDateTime nextInstanceOf(int saat, int dakika, tz.TZDateTime now) {
  var at = tz.TZDateTime(now.location, now.year, now.month, now.day, saat, dakika);
  if (!at.isAfter(now)) at = at.add(const Duration(days: 1));
  return at;
}

/// Bildirimi kuran taraf. Testlerde sahtesi verilir.
abstract class ReminderScheduler {
  /// Bildirim izni ister; verildiyse true.
  Future<bool> requestPermission();

  /// Ayara göre bildirimi kurar ya da kaldırır.
  Future<void> apply(ReminderSettings settings);
}

class LocalReminderScheduler implements ReminderScheduler {
  LocalReminderScheduler({FlutterLocalNotificationsPlugin? plugin})
      : _plugin = plugin ?? FlutterLocalNotificationsPlugin();

  static const _id = 1;
  static const payload = 'hatirla';
  static const _fallbackZone = 'Europe/Istanbul';

  final FlutterLocalNotificationsPlugin _plugin;
  bool _ready = false;

  FlutterLocalNotificationsPlugin get plugin => _plugin;

  /// Uygulama açılırken bir kez çağrılır. [onTap] bildirime dokunulunca çalışır.
  Future<void> init({required void Function() onTap}) async {
    if (_ready) return;
    tzdata.initializeTimeZones();
    try {
      final info = await FlutterTimezone.getLocalTimezone();
      tz.setLocalLocation(tz.getLocation(info.identifier));
    } on Object {
      tz.setLocalLocation(tz.getLocation(_fallbackZone));
    }
    await _plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        // İzin kullanıcı hatırlatmayı açınca istenir, açılışta değil.
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestSoundPermission: false,
          requestBadgePermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: (r) {
        if (r.payload == payload) onTap();
      },
    );
    _ready = true;
  }

  /// Uygulama bildirime dokunularak açıldıysa true.
  Future<bool> launchedFromReminder() async {
    final d = await _plugin.getNotificationAppLaunchDetails();
    return (d?.didNotificationLaunchApp ?? false) && d?.notificationResponse?.payload == payload;
  }

  @override
  Future<bool> requestPermission() async {
    if (defaultTargetPlatform == TargetPlatform.android) {
      final android =
          _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
      return await android?.requestNotificationsPermission() ?? false;
    }
    if (defaultTargetPlatform == TargetPlatform.iOS) {
      final ios = _plugin.resolvePlatformSpecificImplementation<IOSFlutterLocalNotificationsPlugin>();
      return await ios?.requestPermissions(alert: true, sound: true) ?? false;
    }
    return false;
  }

  @override
  Future<void> apply(ReminderSettings settings) async {
    if (!_ready) return;
    await _plugin.cancel(id: _id);
    if (!settings.acik) return;
    await _plugin.zonedSchedule(
      id: _id,
      title: 'Bugün Hatırla',
      body: 'Eski kayıtlarından birkaçı seni bekliyor.',
      scheduledDate: nextInstanceOf(settings.saat, settings.dakika, tz.TZDateTime.now(tz.local)),
      notificationDetails: const NotificationDetails(
        android: AndroidNotificationDetails(
          'gunluk_hatirlatma',
          'Günlük hatırlatma',
          channelDescription: 'Her gün seçtiğin saatte Bugün Hatırla listesini hatırlatır.',
        ),
        iOS: DarwinNotificationDetails(),
      ),
      // Tam zamanlı alarm izni istemiyoruz; Android bildirimi birkaç dakika kaydırabilir.
      androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
      matchDateTimeComponents: DateTimeComponents.time,
      payload: payload,
    );
  }
}

final reminderSchedulerProvider = Provider<ReminderScheduler>((ref) => LocalReminderScheduler());

class ReminderNotifier extends Notifier<ReminderSettings> {
  ReminderNotifier([this._initial = const ReminderSettings()]);

  final ReminderSettings _initial;

  static const _onKey = 'hatirlatma.acik';
  static const _hourKey = 'hatirlatma.saat';
  static const _minuteKey = 'hatirlatma.dakika';

  static Future<ReminderSettings> load() async {
    final p = await SharedPreferences.getInstance();
    return ReminderSettings(
      acik: p.getBool(_onKey) ?? false,
      saat: p.getInt(_hourKey) ?? 20,
      dakika: p.getInt(_minuteKey) ?? 0,
    );
  }

  @override
  ReminderSettings build() => _initial;

  /// Açarken izin istenir. İzin verilmezse kapalı kalır ve false döner.
  Future<bool> setEnabled(bool acik) async {
    if (acik && !await ref.read(reminderSchedulerProvider).requestPermission()) return false;
    await _update(state.copyWith(acik: acik));
    return true;
  }

  Future<void> setTime(int saat, int dakika) => _update(state.copyWith(saat: saat, dakika: dakika));

  Future<void> _update(ReminderSettings s) async {
    state = s;
    final p = await SharedPreferences.getInstance();
    await p.setBool(_onKey, s.acik);
    await p.setInt(_hourKey, s.saat);
    await p.setInt(_minuteKey, s.dakika);
    await ref.read(reminderSchedulerProvider).apply(s);
  }
}

final reminderProvider =
    NotifierProvider<ReminderNotifier, ReminderSettings>(ReminderNotifier.new);
