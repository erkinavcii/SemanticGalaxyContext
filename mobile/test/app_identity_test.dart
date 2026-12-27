import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Uygulama kimliği birkaç dosyada ayrı ayrı yazılı ve mağazaya ilk
/// yüklemeden sonra değiştirilemiyor. Biri unutulursa uygulama açılışta
/// kapanır ya da iki platformda iki ayrı kimlik kalır.
const appId = 'com.arkintech.semanticgalaxy';

void main() {
  String read(String path) => File(path).readAsStringSync();

  test('Android: kimlik, namespace ve Kotlin paketi aynı', () {
    final gradle = read('android/app/build.gradle.kts');
    expect(gradle, contains('namespace = "$appId"'));
    expect(gradle, contains('applicationId = "$appId"'));

    final dir = 'android/app/src/main/kotlin/${appId.replaceAll('.', '/')}';
    expect(read('$dir/MainActivity.kt'), startsWith('package $appId'));
  });

  test('iOS: paket kimliği aynı', () {
    final ids = RegExp(r'PRODUCT_BUNDLE_IDENTIFIER = ([^;]+);')
        .allMatches(read('ios/Runner.xcodeproj/project.pbxproj'))
        .map((m) => m[1])
        .toSet();
    expect(ids, {appId, '$appId.RunnerTests'});
  });
}
