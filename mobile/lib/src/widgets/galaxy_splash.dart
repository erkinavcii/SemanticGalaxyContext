import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

/// Açılışta bir noktadan diğer noktalara uzanan ve birleşen ışınlarla
/// semantik takımyıldız oluşturan koyu mavi galaksi animasyonu.
class GalaxySplashOverlay extends StatefulWidget {
  const GalaxySplashOverlay({
    super.key,
    required this.child,
    this.enabled = true,
  });

  final Widget child;
  final bool enabled;

  @override
  State<GalaxySplashOverlay> createState() => _GalaxySplashOverlayState();
}

class _GalaxySplashOverlayState extends State<GalaxySplashOverlay>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  bool _done = false;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2100),
    );
    if (!widget.enabled) {
      _done = true;
    } else {
      _controller.addStatusListener((status) {
        if (status == AnimationStatus.completed && mounted) {
          setState(() => _done = true);
        }
      });
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_done) return widget.child;

    return Stack(
      children: [
        widget.child,
        Positioned.fill(
          child: AnimatedBuilder(
            animation: _controller,
            builder: (context, _) {
              final t = _controller.value;
              final fadeOut = t < 0.82
                  ? 1.0
                  : (1.0 - ((t - 0.82) / 0.18)).clamp(0.0, 1.0);
              final scale = t < 0.82 ? 1.0 : 1.0 + ((t - 0.82) / 0.18) * 0.04;
              final titleAlpha = ((t - 0.48) / 0.24).clamp(0.0, 1.0);

              return IgnorePointer(
                ignoring: fadeOut < 0.1,
                child: Opacity(
                  opacity: Curves.easeOut.transform(fadeOut),
                  child: Transform.scale(
                    scale: scale,
                    child: DecoratedBox(
                      decoration: const BoxDecoration(
                        gradient: RadialGradient(
                          center: Alignment(0, -0.08),
                          radius: 0.95,
                          colors: [
                            Color(0xFF0E2148),
                            Color(0xFF071127),
                            Color(0xFF030712),
                          ],
                        ),
                      ),
                      child: Stack(
                        children: [
                          Positioned.fill(
                            child: CustomPaint(
                              painter: _ConstellationRaysPainter(progress: t),
                            ),
                          ),
                          Align(
                            alignment: const Alignment(0, 0.44),
                            child: Opacity(
                              opacity: Curves.easeOut.transform(titleAlpha),
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Text(
                                    'Semantic Galaxy',
                                    style: TextStyle(
                                      color: Color(0xFFE0F2FE),
                                      fontSize: 26,
                                      fontWeight: FontWeight.w700,
                                      letterSpacing: 1.1,
                                      decoration: TextDecoration.none,
                                    ),
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    'Anlamsal Bilgi Uzayın',
                                    style: TextStyle(
                                      color: const Color(0xFF7DD3FC)
                                          .withValues(alpha: 0.78),
                                      fontSize: 13,
                                      fontWeight: FontWeight.w400,
                                      letterSpacing: 0.6,
                                      decoration: TextDecoration.none,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _StarNode {
  const _StarNode(this.offset, this.radius, this.color, this.igniteAt);

  final Offset offset;
  final double radius;
  final Color color;
  final double igniteAt;
}

class _RayEdge {
  const _RayEdge(this.from, this.to, this.start, this.end, this.color);

  final int from;
  final int to;
  final double start;
  final double end;
  final Color color;
}

class _ConstellationRaysPainter extends CustomPainter {
  const _ConstellationRaysPainter({required this.progress});

  final double progress;

  // Merkez etrafında normalize (-1..1) konumlanmış yıldız noktaları.
  static const List<_StarNode> _nodes = [
    _StarNode(Offset(0.0, -0.04), 7.5, Color(0xFF38BDF8), 0.04), // 0: Merkez çekirdek
    _StarNode(Offset(-0.62, -0.44), 5.2, Color(0xFF60A5FA), 0.34), // 1: Sol üst
    _StarNode(Offset(0.56, -0.50), 5.4, Color(0xFF818CF8), 0.38), // 2: Sağ üst
    _StarNode(Offset(0.74, 0.08), 5.0, Color(0xFF38BDF8), 0.42), // 3: Sağ orta
    _StarNode(Offset(0.32, 0.52), 5.2, Color(0xFF2DD4BF), 0.46), // 4: Sağ alt
    _StarNode(Offset(-0.46, 0.46), 4.8, Color(0xFFA78BFA), 0.48), // 5: Sol alt
    _StarNode(Offset(-0.74, 0.04), 4.4, Color(0xFF7DD3FC), 0.50), // 6: Sol orta
  ];

  // 1. dalga: merkezden dış noktalara fırlayan ışınlar
  // 2. dalga: dış noktalar arasında birleşen takımyıldız ışınları
  static const List<_RayEdge> _edges = [
    _RayEdge(0, 1, 0.12, 0.34, Color(0xFF38BDF8)),
    _RayEdge(0, 2, 0.16, 0.38, Color(0xFF818CF8)),
    _RayEdge(0, 3, 0.20, 0.42, Color(0xFF38BDF8)),
    _RayEdge(0, 4, 0.24, 0.46, Color(0xFF2DD4BF)),
    _RayEdge(0, 5, 0.26, 0.48, Color(0xFFA78BFA)),
    _RayEdge(0, 6, 0.28, 0.50, Color(0xFF60A5FA)),
    // Birleşen dış ışınlar
    _RayEdge(1, 2, 0.42, 0.64, Color(0xFF7DD3FC)),
    _RayEdge(2, 3, 0.46, 0.68, Color(0xFF818CF8)),
    _RayEdge(3, 4, 0.50, 0.72, Color(0xFF38BDF8)),
    _RayEdge(4, 5, 0.52, 0.74, Color(0xFF60A5FA)),
    _RayEdge(5, 6, 0.54, 0.76, Color(0xFFA78BFA)),
    _RayEdge(6, 1, 0.56, 0.78, Color(0xFF7DD3FC)),
  ];

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height * 0.44);
    final span = math.min(size.width, size.height) * 0.34;

    _paintBackgroundDust(canvas, size);

    final pts = [
      for (final n in _nodes)
        Offset(center.dx + n.offset.dx * span, center.dy + n.offset.dy * span),
    ];

    // Işınları çiz
    for (final edge in _edges) {
      if (progress <= edge.start) continue;
      final localT =
          ((progress - edge.start) / (edge.end - edge.start)).clamp(0.0, 1.0);
      final eased = Curves.easeOutCubic.transform(localT);
      final a = pts[edge.from];
      final b = pts[edge.to];
      final head = Offset.lerp(a, b, eased)!;

      // Dış parıltı (glow)
      final glowPaint = Paint()
        ..color = edge.color.withValues(alpha: 0.22 + 0.16 * (1.0 - localT))
        ..strokeWidth = 4.2
        ..strokeCap = StrokeCap.round
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 4);
      canvas.drawLine(a, head, glowPaint);

      // Ana keskin ışın
      final linePaint = Paint()
        ..shader = LinearGradient(
          colors: [
            edge.color.withValues(alpha: 0.35),
            const Color(0xFFE0F2FE).withValues(alpha: 0.92),
          ],
        ).createShader(Rect.fromPoints(a, head))
        ..strokeWidth = 1.65
        ..strokeCap = StrokeCap.round;
      canvas.drawLine(a, head, linePaint);

      // Hareket halindeyken parlak ışın ucu
      if (localT < 0.99) {
        final headGlow = Paint()
          ..color = const Color(0xFFFFFFFF).withValues(alpha: 0.95)
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 3);
        canvas.drawCircle(head, 3.0, headGlow);
      }
    }

    // Yıldız noktalarını (✦) ve tutuşma halkalarını çiz
    for (var i = 0; i < _nodes.length; i++) {
      final node = _nodes[i];
      if (progress < node.igniteAt) continue;
      final since = ((progress - node.igniteAt) / 0.18).clamp(0.0, 1.0);
      final bloom = Curves.easeOutBack.transform(since).clamp(0.0, 1.25);
      final pos = pts[i];

      // Tutuşma anındaki genişleyen enerji halkası
      if (since < 1.0) {
        final ringRadius = node.radius * (1.4 + since * 3.0);
        final ringPaint = Paint()
          ..color = node.color.withValues(alpha: (1.0 - since) * 0.65)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.4;
        canvas.drawCircle(pos, ringRadius, ringPaint);
      }

      _paintStar(canvas, pos, node.radius * bloom, node.color);
    }
  }

  void _paintStar(Canvas canvas, Offset pos, double r, Color color) {
    // Yumuşak hale
    final haloPaint = Paint()
      ..color = color.withValues(alpha: 0.38)
      ..maskFilter = MaskFilter.blur(BlurStyle.normal, r * 1.6);
    canvas.drawCircle(pos, r * 1.5, haloPaint);

    // 4 yönlü yıldız ışını (✦)
    final spikeLen = r * 2.7;
    final spikePaint = Paint()
      ..color = const Color(0xFFE0F2FE).withValues(alpha: 0.85)
      ..strokeWidth = math.max(1.1, r * 0.24)
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(
      Offset(pos.dx - spikeLen, pos.dy),
      Offset(pos.dx + spikeLen, pos.dy),
      spikePaint,
    );
    canvas.drawLine(
      Offset(pos.dx, pos.dy - spikeLen),
      Offset(pos.dx, pos.dy + spikeLen),
      spikePaint,
    );

    // Parlak beyaz çekirdek
    canvas.drawCircle(pos, r * 0.68, Paint()..color = const Color(0xFFFFFFFF));
  }

  void _paintBackgroundDust(Canvas canvas, Size size) {
    final dustAlpha = (progress / 0.25).clamp(0.0, 1.0);
    final paint = Paint();
    var seed = 4219;
    double next() {
      seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF;
      return seed / 0xFFFFFFFF;
    }

    for (var i = 0; i < 42; i++) {
      final x = next() * size.width;
      final y = next() * size.height;
      final r = 0.7 + next() * 1.4;
      final phase = next() * math.pi * 2;
      final twinkle = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(progress * 8 + phase));
      paint.color = const Color(0xFFBAE6FD).withValues(alpha: 0.35 * dustAlpha * twinkle);
      canvas.drawCircle(Offset(x, y), r, paint);
    }
  }

  @override
  bool shouldRepaint(_ConstellationRaysPainter oldDelegate) =>
      oldDelegate.progress != progress;
}
