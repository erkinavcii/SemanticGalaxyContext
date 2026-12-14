import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:semantic_galaxy/src/widgets/galaxy_splash.dart';

void main() {
  testWidgets('açılış ışın animasyonu oynar ve bitince alt içeriği gösterir', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: GalaxySplashOverlay(
          child: Scaffold(body: Text('Ana Ekran')),
        ),
      ),
    );

    // Animasyon ortasında başlık ve CustomPaint görünür
    await tester.pump(const Duration(milliseconds: 1200));
    expect(find.text('Semantic Galaxy'), findsOneWidget);

    // Animasyon bitince overlay kapanır ve sadece ana ekran kalır
    await tester.pumpAndSettle();
    expect(find.text('Ana Ekran'), findsOneWidget);
    expect(find.text('Semantic Galaxy'), findsNothing);
  });
}
