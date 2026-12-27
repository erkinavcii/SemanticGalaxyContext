import 'package:flutter_test/flutter_test.dart';
import 'package:semantic_galaxy/src/util/share_text.dart';

void main() {
  group('extractUrl', () {
    test('YouTube paylaşımındaki linki ayıklar', () {
      expect(extractUrl('Şuna bak https://youtu.be/abc123?si=xyz'), 'https://youtu.be/abc123?si=xyz');
    });

    test('sondaki noktalama linke girmez', () {
      expect(extractUrl('Okudun mu (https://ornek.com/yazi).'), 'https://ornek.com/yazi');
    });

    test('Instagram metni: açıklama + link', () {
      const text = 'Harika bir tarif 🍝\nhttps://www.instagram.com/reel/C1abc/?igsh=MTc4';
      expect(extractUrl(text), 'https://www.instagram.com/reel/C1abc/?igsh=MTc4');
    });

    test('link yoksa null', () {
      expect(extractUrl('sadece bir not'), isNull);
    });
  });

  test('sharedTitle linki çıkarıp kalanı döndürür', () {
    const text = 'Güzel yazı https://ornek.com/a';
    expect(sharedTitle(text, extractUrl(text)), 'Güzel yazı');
  });

  test('parseTags boşlukları ve tekrarları temizler', () {
    expect(parseTags(' python, Veri ,, python '), ['python', 'Veri']);
  });

  group('validateBaseUrl', () {
    test('https kabul', () => expect(validateBaseUrl('https://galaxy.ornek.com'), isNull));
    test('emülatör için http kabul', () => expect(validateBaseUrl('http://10.0.2.2:8000'), isNull));
    test('ev ağı ve Tailscale için http kabul', () {
      for (final ip in ['192.168.1.34', '10.0.0.5', '172.16.0.2', '172.31.9.9', '100.101.102.103']) {
        expect(validateBaseUrl('http://$ip:8000'), isNull, reason: ip);
      }
    });
    test('ev ağına benzeyen genel adreste http red', () {
      for (final host in ['172.32.0.1', '100.63.0.1', '100.128.0.1', '8.8.8.8', '192.168.1.1.ornek.com', '10.ornek.com']) {
        expect(validateBaseUrl('http://$host'), isNotNull, reason: host);
      }
    });
    test('internette http red', () => expect(validateBaseUrl('http://galaxy.ornek.com'), isNotNull));
    test('anlamsız adres red', () => expect(validateBaseUrl('galaxy'), isNotNull));
  });
}
