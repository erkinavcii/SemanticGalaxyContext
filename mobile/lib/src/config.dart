import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api/api_client.dart';

/// API adresi ve token. Adres SharedPreferences'ta, token güvenli depoda (Android Keystore) durur.
class ApiConfig {
  const ApiConfig({this.baseUrl = '', this.token = ''});

  final String baseUrl;
  final String token;

  bool get isReady => baseUrl.isNotEmpty && token.isNotEmpty;
}

class ConfigRepository {
  ConfigRepository({FlutterSecureStorage? secure}) : _secure = secure ?? const FlutterSecureStorage();

  static const _urlKey = 'api_base_url';
  static const _tokenKey = 'api_token';
  final FlutterSecureStorage _secure;

  Future<ApiConfig> load() async {
    final prefs = await SharedPreferences.getInstance();
    final url = prefs.getString(_urlKey) ?? '';
    final token = await _secure.read(key: _tokenKey) ?? '';
    return ApiConfig(baseUrl: url, token: token);
  }

  Future<void> save(ApiConfig config) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_urlKey, config.baseUrl);
    await _secure.write(key: _tokenKey, value: config.token);
  }
}

final configRepositoryProvider = Provider<ConfigRepository>((ref) => ConfigRepository());

class ConfigNotifier extends Notifier<ApiConfig> {
  ConfigNotifier([this._initial = const ApiConfig()]);

  final ApiConfig _initial;

  @override
  ApiConfig build() => _initial;

  Future<void> save(ApiConfig config) async {
    await ref.read(configRepositoryProvider).save(config);
    state = config;
  }
}

final configProvider = NotifierProvider<ConfigNotifier, ApiConfig>(ConfigNotifier.new);

/// Ayarlar değişince yeni istemci kurulur.
final apiClientProvider = Provider<ApiClient>((ref) {
  final config = ref.watch(configProvider);
  final base = config.baseUrl.endsWith('/')
      ? config.baseUrl.substring(0, config.baseUrl.length - 1)
      : config.baseUrl;
  return ApiClient(baseUrl: base, token: config.token);
});
