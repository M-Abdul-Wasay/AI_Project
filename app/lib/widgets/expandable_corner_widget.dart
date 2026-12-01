import 'package:flutter/material.dart';
import 'package:screen_retriever/screen_retriever.dart';
import 'package:window_manager/window_manager.dart';

class ExpandableCornerWidget extends StatefulWidget {
  final Widget child;
  final String title;
  final String logoAsset;
  final double expandedWidth;
  final double expandedHeight;

  const ExpandableCornerWidget({
    super.key,
    required this.child,
    this.title = 'Ilm',
    this.logoAsset = 'assets/ilm-mark.png',
    this.expandedWidth = 420,
    this.expandedHeight = 600,
  });

  @override
  State<ExpandableCornerWidget> createState() => _ExpandableCornerWidgetState();
}

class _ExpandableCornerWidgetState extends State<ExpandableCornerWidget> {
  static const _collapsedSize = Size(64, 64);
  static const _animDuration = Duration(milliseconds: 240);

  bool _expanded = false;
  bool _isAnimating = false;

  Future<void> _moveToTopRight(Size targetSize) async {
    final display = await screenRetriever.getPrimaryDisplay();
    final scale = display.scaleFactor ?? 1.0;

    final screenW = display.size.width;
    final screenH = display.size.height;

    // Account for Windows DPI scaling and top bar offset (~40px)
    final scaledW = targetSize.width * scale;
    final scaledH = targetSize.height * scale;
    final margin = 16.0 * scale;
    final topOffset = 44.0 * scale;

    final rawX = screenW - scaledW - margin;
    final rawY = topOffset;

    final clampedX = rawX.clamp(0.0, (screenW - scaledW).clamp(0.0, screenW));
    final clampedY = rawY.clamp(0.0, (screenH - scaledH).clamp(0.0, screenH));

    await windowManager.setSize(targetSize);
    await windowManager.setPosition(Offset(clampedX, clampedY));
  }

  Future<void> _expand() async {
    if (_expanded || _isAnimating) return;
    _isAnimating = true;

    await _moveToTopRight(Size(widget.expandedWidth, widget.expandedHeight));
    if (mounted) setState(() => _expanded = true);

    await Future.delayed(_animDuration);
    _isAnimating = false;
  }

  Future<void> _collapse() async {
    if (!_expanded || _isAnimating) return;
    _isAnimating = true;

    if (mounted) setState(() => _expanded = false);
    await Future.delayed(_animDuration);

    await _moveToTopRight(_collapsedSize);
    _isAnimating = false;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Align(
      alignment: Alignment.topRight,
      child: AnimatedContainer(
        duration: _animDuration,
        curve: Curves.easeOutCubic,
        width: _expanded ? widget.expandedWidth : _collapsedSize.width,
        height: _expanded ? widget.expandedHeight : _collapsedSize.height,
        decoration: BoxDecoration(
          color: theme.colorScheme.surface,
          borderRadius: BorderRadius.circular(_expanded ? 16 : 32),
          boxShadow: const [
            BoxShadow(
              color: Colors.black26,
              blurRadius: 12,
              offset: Offset(0, 4),
            ),
          ],
        ),
        clipBehavior: Clip.antiAlias,
        child: Material(
          color: Colors.transparent,
          child: _expanded ? _buildExpanded(theme) : _buildCollapsed(),
        ),
      ),
    );
  }

  Widget _buildCollapsed() {
    return InkWell(
      onTap: _expand,
      child: Center(
        child: Image.asset(
          widget.logoAsset,
          width: 36,
          height: 36,
          fit: BoxFit.contain,
        ),
      ),
    );
  }

  Widget _buildExpanded(ThemeData theme) {
    return OverflowBox(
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
            GestureDetector(
              onPanStart: (_) => windowManager.startDragging(),
              child: Container(
                height: 44,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                color: theme.colorScheme.surfaceContainerHighest,
                child: Row(
                  children: [
                    Image.asset(
                      widget.logoAsset,
                      width: 20,
                      height: 20,
                      fit: BoxFit.contain,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        widget.title,
                        style: theme.textTheme.titleSmall,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close, size: 18),
                      tooltip: 'Collapse',
                      onPressed: _collapse,
                    ),
                  ],
                ),
              ),
            ),
            Expanded(child: widget.child),
          ],
        ),
      ),
    );
  }
}