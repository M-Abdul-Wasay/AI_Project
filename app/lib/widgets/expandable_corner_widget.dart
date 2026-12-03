import 'dart:ui' show lerpDouble;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:screen_retriever/screen_retriever.dart';
import 'package:window_manager/window_manager.dart';

/// A floating assistant pinned to the TOP-RIGHT corner of the screen's usable area
/// (the screen minus the taskbar). Tap the bubble and the real window grows out of the
/// corner (top and right edges stay fixed); tap the close button and it shrinks back.
///
/// Why the old version missed the corner:
///  * screen_retriever and window_manager both speak LOGICAL pixels, so multiplying by the
///    Windows scale factor pushed the window 50-200 px away from the corner at 125%-200%.
///  * a fixed "topOffset" was used instead of the real work area (taskbar-aware).
///  * the window jumped to its final size first and only the card inside animated.
class ExpandableCornerWidget extends StatefulWidget {
  /// Transparent margin around the card, inside the window. A window cannot paint outside
  /// itself, so this is the room the shadow and the glow need. IlmWindow.setup() uses it too.
  static const double windowPad = 20;

  final Widget child;
  final String title;
  final String logoAsset;
  final double expandedWidth;
  final double expandedHeight;
  final double bubbleSize;

  /// Gap between the card and the top / right edge of the usable screen area.
  final double cornerMargin;

  const ExpandableCornerWidget({
    super.key,
    required this.child,
    this.title = 'Ilm',
    this.logoAsset = 'assets/ilm-mark.png',
    this.expandedWidth = 420,
    this.expandedHeight = 600,
    this.bubbleSize = 64,
    this.cornerMargin = 16,
  });

  @override
  State<ExpandableCornerWidget> createState() => _ExpandableCornerWidgetState();
}

class _ExpandableCornerWidgetState extends State<ExpandableCornerWidget>
    with TickerProviderStateMixin, WindowListener {
  static const double _pad = ExpandableCornerWidget.windowPad;

  late final AnimationController _ctrl; // 0 = bubble, 1 = open panel
  late final CurvedAnimation _size;
  late final AnimationController _idle; // slow "breathing" of the collapsed bubble

  // Where the card's top-right corner lives, in logical screen pixels.
  double _anchorRight = 0;
  double _anchorTop = 0;

  bool _open = false;
  bool _hover = false;
  bool _pressed = false;

  bool _pushing = false;
  double? _pending;

  @override
  void initState() {
    super.initState();
    windowManager.addListener(this);

    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 460),
      reverseDuration: const Duration(milliseconds: 320),
    );
    _size = CurvedAnimation(
      parent: _ctrl,
      curve: Curves.easeOutCubic,
      reverseCurve: Curves.easeInCubic,
    )..addListener(_onSizeTick);

    _idle = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2600),
    )..repeat(reverse: true);

    WidgetsBinding.instance.addPostFrameCallback((_) => _snapToCorner());
  }

  @override
  void dispose() {
    windowManager.removeListener(this);
    _size.dispose();
    _ctrl.dispose();
    _idle.dispose();
    super.dispose();
  }

  // ------------------------------------------------------------------ window placement
  void _onSizeTick() => _pushBounds(_size.value);

  /// The real window rectangle for animation progress t (0..1). The card's top and right
  /// edges never move, so it always grows out of the corner.
  Rect _rectFor(double t) {
    final w = (lerpDouble(widget.bubbleSize, widget.expandedWidth, t)! + _pad * 2)
        .roundToDouble();
    final h = (lerpDouble(widget.bubbleSize, widget.expandedHeight, t)! + _pad * 2)
        .roundToDouble();
    final right = (_anchorRight + _pad).roundToDouble();
    final top = (_anchorTop - _pad).roundToDouble();
    return Rect.fromLTWH(right - w, top, w, h);
  }

  /// Sends window bounds to Windows, never more than one call at a time. If frames pile up
  /// only the newest one is sent, so the animation stays smooth instead of lagging behind.
  Future<void> _pushBounds(double t) async {
    _pending = t;
    if (_pushing) return;
    _pushing = true;
    try {
      while (_pending != null) {
        final v = _pending!;
        _pending = null;
        await windowManager.setBounds(_rectFor(v));
      }
    } finally {
      _pushing = false;
    }
  }

  /// Pins the card to the top-right corner of the primary display's usable area.
  Future<void> _snapToCorner() async {
    final display = await screenRetriever.getPrimaryDisplay();
    // Both plugins use logical pixels, so the DPI scale factor must NOT be applied here.
    final origin = display.visiblePosition ?? Offset.zero;
    final area = display.visibleSize ?? display.size;
    _anchorRight = origin.dx + area.width - widget.cornerMargin;
    _anchorTop = origin.dy + widget.cornerMargin;
    await _pushBounds(_size.value);
  }

  /// After you drag the panel somewhere else, collapsing keeps it where you put it.
  @override
  void onWindowMoved() {
    if (_ctrl.isAnimating || _pushing) return;
    windowManager.getBounds().then((b) {
      _anchorRight = b.right - _pad;
      _anchorTop = b.top + _pad;
    });
  }

  // ------------------------------------------------------------------ open / close
  Future<void> _expand() async {
    if (_open) return;
    setState(() => _open = true);
    _idle.stop();
    await _ctrl.forward();
  }

  Future<void> _collapse() async {
    if (!_open) return;
    setState(() => _open = false);
    await _ctrl.reverse();
    if (mounted && !_open) _idle.repeat(reverse: true);
  }

  // ------------------------------------------------------------------ UI
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;

    return CallbackShortcuts(
      bindings: {const SingleActivator(LogicalKeyboardKey.escape): _collapse},
      child: Padding(
        padding: const EdgeInsets.all(_pad),
        child: AnimatedBuilder(
          animation: Listenable.merge([_size, _idle]),
          builder: (context, _) {
            final t = _size.value.clamp(0.0, 1.0);
            final pulse = Curves.easeInOut.transform(_idle.value);
            final radius = lerpDouble(widget.bubbleSize / 2, 18, t)!;
            final glow = (1 - t) * (0.12 + 0.20 * pulse);

            return DecoratedBox(
              decoration: BoxDecoration(
                color: cs.surface,
                borderRadius: BorderRadius.circular(radius),
                border: Border.all(
                  color: cs.outlineVariant.withValues(alpha: 0.55),
                ),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.16 + 0.08 * t),
                    blurRadius: lerpDouble(8, 16, t)!,
                    offset: Offset(0, lerpDouble(3, 6, t)!),
                  ),
                  BoxShadow(
                    color: cs.primary.withValues(alpha: glow),
                    blurRadius: 10 + 6 * pulse,
                    spreadRadius: 1 + 2 * pulse * (1 - t),
                  ),
                ],
              ),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(radius),
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    _collapsedLayer(t, pulse),
                    _expandedLayer(theme, t),
                  ],
                ),
              ),
            );
          },
        ),
      ),
    );
  }

  Widget _logo(double size) {
    return Image.asset(
      widget.logoAsset,
      width: size,
      height: size,
      fit: BoxFit.contain,
      errorBuilder: (context, error, stack) => Icon(
        Icons.auto_awesome,
        size: size,
        color: Theme.of(context).colorScheme.primary,
      ),
    );
  }

  /// The round bubble: breathes while idle, grows on hover, squeezes on press,
  /// and spins away while the panel opens.
  Widget _collapsedLayer(double t, double pulse) {
    final visibility = (1 - t * 2.5).clamp(0.0, 1.0);
    if (visibility <= 0) return const SizedBox.shrink();

    return Opacity(
      opacity: visibility,
      child: IgnorePointer(
        ignoring: t > 0.15,
        child: MouseRegion(
          cursor: SystemMouseCursors.click,
          onEnter: (_) => setState(() => _hover = true),
          onExit: (_) => setState(() => _hover = false),
          child: GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTapDown: (_) => setState(() => _pressed = true),
            onTapUp: (_) => setState(() => _pressed = false),
            onTapCancel: () => setState(() => _pressed = false),
            onTap: _expand,
            onPanStart: (_) => windowManager.startDragging(),
            child: Center(
              child: AnimatedScale(
                scale: _pressed ? 0.86 : (_hover ? 1.14 : 1.0),
                duration: const Duration(milliseconds: 150),
                curve: Curves.easeOutBack,
                child: Transform.rotate(
                  angle: -0.6 * t,
                  child: Transform.scale(
                    scale: 1 + 0.05 * pulse - 0.45 * t,
                    child: _logo(36),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  /// The open panel: the header and your chat fade and rise in once the card is
  /// about a third open. The child stays alive while collapsed, so the chat is not lost.
  Widget _expandedLayer(ThemeData theme, double t) {
    final w = widget.expandedWidth;
    final h = widget.expandedHeight;
    final k = ((t - 0.3) / 0.7).clamp(0.0, 1.0);
    final fade = Curves.easeOut.transform(k);
    final rise = Curves.easeOutCubic.transform(k);

    return Visibility(
      visible: t > 0.01,
      maintainState: true,
      child: IgnorePointer(
        ignoring: !_open || t < 0.7,
        child: Opacity(
          opacity: fade,
          child: Transform.translate(
            offset: Offset(0, (1 - rise) * 16),
            child: OverflowBox(
              alignment: Alignment.topRight,
              minWidth: w,
              maxWidth: w,
              minHeight: h,
              maxHeight: h,
              child: SizedBox(
                width: w,
                height: h,
                child: Column(
                  children: [
                    _header(theme, k),
                    Expanded(child: widget.child),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _header(ThemeData theme, double k) {
    final cs = theme.colorScheme;
    final pop = Curves.easeOutBack.transform(k);

    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onPanStart: (_) => windowManager.startDragging(),
      onDoubleTap: _snapToCorner, // double-click the header to send it back to the corner
      child: Container(
        height: 44,
        padding: const EdgeInsets.only(left: 12, right: 4),
        decoration: BoxDecoration(
          color: cs.surfaceContainerHighest,
          border: Border(
            bottom: BorderSide(color: cs.outlineVariant.withValues(alpha: 0.5)),
          ),
        ),
        child: Row(
          children: [
            Transform.scale(scale: lerpDouble(0.5, 1, pop)!, child: _logo(20)),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                widget.title,
                style: theme.textTheme.titleSmall,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            Transform.rotate(
              angle: (1 - k) * 1.57,
              child: IconButton(
                icon: const Icon(Icons.close_rounded, size: 18),
                tooltip: 'Collapse (Esc)',
                onPressed: _collapse,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// One-time window setup. Call it in main() BEFORE runApp():
///
///   Future<void> main() async {
///     await IlmWindow.setup();
///     runApp(const IlmApp());
///   }
///
/// It makes the window frameless, transparent, always on top and hidden from the taskbar,
/// and sizes it to the collapsed bubble. ExpandableCornerWidget then places it in the corner.
class IlmWindow {
  IlmWindow._();

  static Future<void> setup({
    double bubbleSize = 64,
    bool alwaysOnTop = true,
    bool skipTaskbar = true,
  }) async {
    WidgetsFlutterBinding.ensureInitialized();
    await windowManager.ensureInitialized();

    final side = bubbleSize + ExpandableCornerWidget.windowPad * 2;
    final size = Size(side, side);
    final options = WindowOptions(
      size: size,
      minimumSize: size, // Windows would otherwise refuse a window this small
      backgroundColor: Colors.transparent,
      skipTaskbar: skipTaskbar,
      alwaysOnTop: alwaysOnTop,
      titleBarStyle: TitleBarStyle.hidden,
    );

    await windowManager.waitUntilReadyToShow(options, () async {
      await windowManager.setAsFrameless();
      await windowManager.show();
    });
  }
}
