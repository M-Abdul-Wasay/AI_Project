import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_acrylic/flutter_acrylic.dart' as acrylic;
import 'package:window_manager/window_manager.dart';
import 'package:app/theme/ilm_theme.dart';

const _windowChannel = MethodChannel('ilm/window');

class ExpandableCornerWidget extends StatefulWidget {
  static const double windowPad = 12;
  static const double defaultBubbleSize = 54;

  final Widget child;
  final String title;
  final String logoAsset;
  final double expandedWidth;
  final double expandedHeight;
  final double bubbleSize;
  final double cornerMargin;

  const ExpandableCornerWidget({
    super.key,
    required this.child,
    this.title = 'Ilm',
    this.logoAsset = 'assets/ilm-mark.png',
    this.expandedWidth = 420,
    this.expandedHeight = 600,
    this.bubbleSize = defaultBubbleSize,
    this.cornerMargin = 16,
  });

  @override
  State<ExpandableCornerWidget> createState() => _ExpandableCornerWidgetState();
}

class _ExpandableCornerWidgetState extends State<ExpandableCornerWidget>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final CurvedAnimation _curve;
  bool _open = false;
  bool _resizing = false;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 460),
      reverseDuration: const Duration(milliseconds: 300),
    );
    _curve = CurvedAnimation(
      parent: _ctrl,
      curve: Curves.easeOutCubic,
      reverseCurve: Curves.easeInOutCubic,
    );
  }

  @override
  void dispose() {
    _curve.dispose();
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _positionTopRight() async {
    await _windowChannel.invokeMethod<void>('positionTopRight');
    await acrylic.Window.setEffect(
      effect: acrylic.WindowEffect.transparent,
      color: Colors.transparent,
    );
    await windowManager.show();
    await windowManager.focus();
  }

  Size _windowSize({required bool expanded}) {
    final width = expanded ? widget.expandedWidth : widget.bubbleSize;
    final height = expanded ? widget.expandedHeight : widget.bubbleSize;
    return Size(
      width + ExpandableCornerWidget.windowPad * 2,
      height + ExpandableCornerWidget.windowPad * 2,
    );
  }

  Future<void> _resizePreservingPosition({required bool expanded}) async {
    final size = _windowSize(expanded: expanded);
    await _windowChannel.invokeMethod<void>('resizeAnchored', {
      'width': size.width,
      'height': size.height,
    });
  }

  Future<void> _expand() async {
    if (_open || _resizing) return;
    _resizing = true;
    try {
      await _resizePreservingPosition(expanded: true);
      await WidgetsBinding.instance.endOfFrame;
      if (!mounted) return;
      setState(() => _open = true);
      _ctrl.forward(from: 0);
    } finally {
      _resizing = false;
    }
  }

  Future<void> _collapse() async {
    if (!_open || _resizing) return;
    _resizing = true;
    try {
      await _ctrl.reverse();
      if (!mounted) return;
      setState(() => _open = false);
      await WidgetsBinding.instance.endOfFrame;
      if (!mounted) return;
      await _resizePreservingPosition(expanded: false);
    } finally {
      _resizing = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;

    return CallbackShortcuts(
      bindings: {const SingleActivator(LogicalKeyboardKey.escape): _collapse},
      child: Focus(
        autofocus: true,
        child: Padding(
          padding: const EdgeInsets.all(ExpandableCornerWidget.windowPad),
          child: Align(
            alignment: Alignment.topRight,
            child: AnimatedBuilder(
              animation: _curve,
              builder: (context, child) {
                final t = _curve.value;
                if (!_open && t <= 0.001) {
                  return _collapsedBubble(cs);
                }

                final panelW =
                    (widget.bubbleSize +
                            (widget.expandedWidth - widget.bubbleSize) * t)
                        .clamp(widget.bubbleSize, widget.expandedWidth);
                final panelH =
                    (widget.bubbleSize +
                            (widget.expandedHeight - widget.bubbleSize) * t)
                        .clamp(widget.bubbleSize, widget.expandedHeight);

                return SizedBox(
                  width: panelW,
                  height: panelH,
                  child: Container(
                    decoration: BoxDecoration(
                      color: IlmColors.card,
                      borderRadius: BorderRadius.circular(14 + (1 - t) * 13),
                      border: Border.all(color: IlmColors.line),
                      boxShadow: [
                        BoxShadow(
                          color: const Color(
                            0xFF0E1530,
                          ).withValues(alpha: 0.12),
                          blurRadius: 24,
                          offset: const Offset(0, 10),
                        ),
                      ],
                    ),
                    clipBehavior: Clip.antiAlias,
                    child: Stack(
                      fit: StackFit.expand,
                      children: [
                        if (t < 0.22)
                          Center(child: _logo(widget.bubbleSize * 0.58)),
                        if (t >= 0.22)
                          OverflowBox(
                            alignment: Alignment.topRight,
                            minWidth: widget.expandedWidth,
                            maxWidth: widget.expandedWidth,
                            minHeight: widget.expandedHeight,
                            maxHeight: widget.expandedHeight,
                            child: SizedBox(
                              width: widget.expandedWidth,
                              height: widget.expandedHeight,
                              child: Column(
                                children: [
                                  _header(theme, cs),
                                  Expanded(child: child!),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                );
              },
              child: widget.child,
            ),
          ),
        ),
      ),
    );
  }

  Widget _collapsedBubble(ColorScheme cs) {
    return MouseRegion(
      cursor: SystemMouseCursors.click,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: _expand,
        onPanStart: (_) => windowManager.startDragging(),
        child: Container(
          width: widget.bubbleSize,
          height: widget.bubbleSize,
          decoration: BoxDecoration(
            color: IlmColors.card,
            shape: BoxShape.circle,
            border: Border.all(color: IlmColors.line, width: 1),
            boxShadow: [
              BoxShadow(
                color: const Color(0xFF0E1530).withValues(alpha: 0.14),
                blurRadius: 18,
                offset: const Offset(0, 6),
              ),
              BoxShadow(
                color: IlmColors.teal.withValues(alpha: 0.10),
                blurRadius: 8,
                offset: const Offset(0, 2),
              ),
            ],
          ),
          child: Center(
            child: ClipOval(child: _logo(widget.bubbleSize * 0.58)),
          ),
        ),
      ),
    );
  }

  Widget _header(ThemeData theme, ColorScheme cs) {
    return Container(
      height: 46,
      padding: const EdgeInsets.only(left: 14, right: 6),
      decoration: const BoxDecoration(
        color: IlmColors.card,
        border: Border(bottom: BorderSide(color: IlmColors.line2)),
      ),
      child: Row(
        children: [
          Expanded(
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onPanStart: (_) => windowManager.startDragging(),
              onDoubleTap: _positionTopRight,
              child: Row(
                children: [
                  _logo(18),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      widget.title,
                      style: theme.textTheme.titleSmall?.copyWith(
                        color: IlmColors.navy,
                        fontWeight: FontWeight.w600,
                      ),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.close, size: 18, color: IlmColors.slate),
            tooltip: 'Collapse (Esc)',
            onPressed: _collapse,
          ),
        ],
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
}

class IlmWindow {
  IlmWindow._();

  static Future<void> setup({
    double width = 420,
    double height = 600,
    bool alwaysOnTop = true,
    bool skipTaskbar = false,
  }) async {
    WidgetsFlutterBinding.ensureInitialized();
    await acrylic.Window.initialize();
    await windowManager.ensureInitialized();

    final collapsedSize = Size(
      ExpandableCornerWidget.defaultBubbleSize +
          ExpandableCornerWidget.windowPad * 2,
      ExpandableCornerWidget.defaultBubbleSize +
          ExpandableCornerWidget.windowPad * 2,
    );
    final expandedSize = Size(
      width + ExpandableCornerWidget.windowPad * 2,
      height + ExpandableCornerWidget.windowPad * 2,
    );

    final options = WindowOptions(
      size: collapsedSize,
      minimumSize: collapsedSize,
      maximumSize: expandedSize,
      skipTaskbar: skipTaskbar,
      alwaysOnTop: alwaysOnTop,
      titleBarStyle: TitleBarStyle.hidden,
    );

    await windowManager.waitUntilReadyToShow(options);
    await windowManager.setAsFrameless();
    await acrylic.Window.setEffect(
      effect: acrylic.WindowEffect.transparent,
      color: Colors.transparent,
    );
    await windowManager.show();
    await _windowChannel.invokeMethod<void>('positionTopRight');
    await windowManager.focus();
  }
}
