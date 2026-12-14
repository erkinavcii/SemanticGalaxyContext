import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:semantic_galaxy/src/notifications/daily_reminder.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

class FakeScheduler implements ReminderScheduler {
  FakeScheduler({this.granted = true});
  final bool granted;
  final applied = <ReminderSettings>[];

  @override
  Future<bool> requestPermission() async => granted;

  @override
  Future<void> apply(ReminderSettings settings) async => applied.add(settings);
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('nextInstanceOf: saat geçmediyse bugün, geçtiyse yarın', () {
    tzdata.initializeTimeZones();
    final ist = tz.getLocation('Europe/Istanbul');
    final morning = tz.TZDateTime(ist, 2026, 12, 14, 9);
    expect(nextInstanceOf(20, 0, morning), tz.TZDateTime(ist, 2026, 12, 14, 20));
    final night = tz.TZDateTime(ist, 2026, 12, 14, 20, 0);
    expect(nextInstanceOf(20, 0, night), tz.TZDateTime(ist, 2026, 12, 15, 20));
  });

  test('açınca izin istenir, ayar kaydedilir ve bildirim kurulur', () async {
    final fake = FakeScheduler();
    final c = ProviderContainer(overrides: [reminderSchedulerProvider.overrideWithValue(fake)]);
    addTearDown(c.dispose);

    expect(c.read(reminderProvider).acik, isFalse);
    expect(await c.read(reminderProvider.notifier).setEnabled(true), isTrue);
    await c.read(reminderProvider.notifier).setTime(8, 30);

    expect(fake.applied.last.acik, isTrue);
    expect(fake.applied.last.saatMetni, '08:30');
    final loaded = await ReminderNotifier.load();
    expect((loaded.acik, loaded.saat, loaded.dakika), (true, 8, 30));
  });

  test('izin verilmezse kapalı kalır', () async {
    final fake = FakeScheduler(granted: false);
    final c = ProviderContainer(overrides: [reminderSchedulerProvider.overrideWithValue(fake)]);
    addTearDown(c.dispose);
    expect(await c.read(reminderProvider.notifier).setEnabled(true), isFalse);
    expect(c.read(reminderProvider).acik, isFalse);
    expect(fake.applied, isEmpty);
  });
}
