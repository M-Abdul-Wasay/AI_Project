import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:app/services/chat_api.dart';
import 'package:app/theme/ilm_theme.dart';

/// Bottom sheet that shows one slide (picture or text) and lets you step through the deck.
///
/// Controls: Prev / Next buttons, Left / Right arrow keys, or swipe the slide. Esc closes.
class SlideViewerSheet extends StatefulWidget {
  final ChatApi api;
  final SlideRef initialRef;

  const SlideViewerSheet({
    super.key,
    required this.api,
    required this.initialRef,
  });

  @override
  State<SlideViewerSheet> createState() => _SlideViewerSheetState();
}

class _SlideViewerSheetState extends State<SlideViewerSheet> {
  late String _fid;
  late int _num;
  String _file = '';
  int _count = 0;
  SlideInfo? _info;
  bool _loading = true;
  bool _notFound = false;
  bool _imageFailed = false;

  int _dir = 1; // +1 = moving forward, -1 = moving back: decides which side slides come from
  int _loadToken = 0; // so a slow answer for an old slide can never overwrite a newer one

  @override
  void initState() {
    super.initState();
    _fid = widget.initialRef.fid;
    _num = widget.initialRef.num;
    _file = widget.initialRef.file;
    _load();
  }

  Future<void> _load() async {
    final token = ++_loadToken;
    setState(() {
      _loading = true;
      _notFound = false;
      _imageFailed = false;
    });
    final info = await widget.api.slideInfo(_fid, _num);
    if (!mounted || token != _loadToken) return;
    if (info == null) {
      setState(() {
        _loading = false;
        _notFound = true;
      });
      return;
    }
    setState(() {
      _info = info;
      _file = info.file;
      _count = info.count;
      _loading = false;
    });
  }

  void _step(int delta) {
    final next = _num + delta;
    if (next < 1 || (_count > 0 && next > _count)) return;
    setState(() {
      _dir = delta > 0 ? 1 : -1;
      _num = next;
    });
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final kind = _info?.kind == 'page' ? 'Page' : 'Slide';
    final title = (_info == null || _loading)
        ? '${_info?.kind == 'page' ? 'Page' : 'Slide'} $_num'
        : '$kind ${_info!.num}${_info!.title.isNotEmpty ? ' · ${_info!.title}' : ''}';

    final showText = (_info?.text.isNotEmpty ?? false) &&
        !_loading &&
        (!(_info?.image ?? false) || _imageFailed);

    return CallbackShortcuts(
      bindings: {
        const SingleActivator(LogicalKeyboardKey.arrowLeft): () => _step(-1),
        const SingleActivator(LogicalKeyboardKey.arrowRight): () => _step(1),
        const SingleActivator(LogicalKeyboardKey.escape): () =>
            Navigator.of(context).pop(),
      },
      child: Focus(
        autofocus: true,
        child: TweenAnimationBuilder<double>(
          tween: Tween<double>(begin: 0, end: 1),
          duration: const Duration(milliseconds: 380),
          curve: Curves.easeOutCubic,
          builder: (context, v, child) => Opacity(
            opacity: v,
            child: Transform.translate(
              offset: Offset(0, (1 - v) * 22),
              child: child,
            ),
          ),
          child: Container(
            decoration: const BoxDecoration(
              gradient: IlmColors.panelGradient,
              borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
            ),
            child: SafeArea(
              top: false,
              child: Column(
                children: [
                  _header(title),
                  Expanded(
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.fromLTRB(18, 4, 18, 12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          GestureDetector(
                            onHorizontalDragEnd: (d) {
                              final v = d.primaryVelocity ?? 0;
                              if (v < -250) {
                                _step(1);
                              } else if (v > 250) {
                                _step(-1);
                              }
                            },
                            child: Container(
                              constraints: const BoxConstraints(minHeight: 140),
                              decoration: BoxDecoration(
                                color: IlmColors.card,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: IlmColors.line2),
                              ),
                              clipBehavior: Clip.antiAlias,
                              child: AnimatedSize(
                                duration: const Duration(milliseconds: 260),
                                curve: Curves.easeOutCubic,
                                alignment: Alignment.topCenter,
                                child: _slideSwitcher(),
                              ),
                            ),
                          ),
                          AnimatedSwitcher(
                            duration: const Duration(milliseconds: 260),
                            transitionBuilder: (child, anim) => FadeTransition(
                              opacity: anim,
                              child: SizeTransition(
                                sizeFactor: anim,
                                axisAlignment: -1,
                                child: child,
                              ),
                            ),
                            child: showText
                                ? Padding(
                                    key: ValueKey('text$_num'),
                                    padding: const EdgeInsets.only(top: 12),
                                    child: Container(
                                      padding: const EdgeInsets.all(14),
                                      decoration: BoxDecoration(
                                        color: Colors.white.withValues(
                                          alpha: 0.75,
                                        ),
                                        borderRadius: BorderRadius.circular(8),
                                        border: Border.all(
                                          color: IlmColors.line2,
                                        ),
                                      ),
                                      child: SelectableText(
                                        _info!.text,
                                        style: const TextStyle(
                                          color: IlmColors.slate,
                                          fontSize: 13.5,
                                          height: 1.5,
                                        ),
                                      ),
                                    ),
                                  )
                                : const SizedBox.shrink(key: ValueKey('none')),
                          ),
                        ],
                      ),
                    ),
                  ),
                  _progress(),
                  _controls(),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _header(String title) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 16, 10, 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _file.toUpperCase(),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 10.5,
                    fontWeight: FontWeight.w600,
                    letterSpacing: 1.8,
                    color: IlmColors.muted,
                  ),
                ),
                const SizedBox(height: 4),
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 220),
                  transitionBuilder: (child, anim) => FadeTransition(
                    opacity: anim,
                    child: SlideTransition(
                      position: Tween<Offset>(
                        begin: Offset(0, 0.25 * _dir),
                        end: Offset.zero,
                      ).animate(anim),
                      child: child,
                    ),
                  ),
                  layoutBuilder: (current, previous) => Stack(
                    alignment: Alignment.centerLeft,
                    children: [...previous, if (current != null) current],
                  ),
                  child: Text(
                    title,
                    key: ValueKey(title),
                    style: const TextStyle(
                      fontSize: 19,
                      fontWeight: FontWeight.w600,
                      color: IlmColors.navy,
                    ),
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            icon: const Icon(Icons.close, color: IlmColors.slate),
            tooltip: 'Close (Esc)',
            onPressed: () => Navigator.of(context).pop(),
          ),
        ],
      ),
    );
  }

  /// Thin bar that glides to show how far through the deck you are.
  Widget _progress() {
    final frac = _count > 0 ? (_num / _count).clamp(0.0, 1.0) : 0.0;
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 0, 18, 4),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(3),
        child: SizedBox(
          height: 3,
          child: Stack(
            children: [
              Container(color: IlmColors.line2),
              TweenAnimationBuilder<double>(
                tween: Tween<double>(begin: 0, end: frac),
                duration: const Duration(milliseconds: 320),
                curve: Curves.easeOutCubic,
                builder: (context, v, _) => FractionallySizedBox(
                  alignment: Alignment.centerLeft,
                  widthFactor: v,
                  child: Container(color: IlmColors.blue),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _controls() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 8, 18, 14),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          OutlinedButton.icon(
            onPressed: _num > 1 ? () => _step(-1) : null,
            icon: const Icon(Icons.arrow_back, size: 16),
            label: const Text('Prev'),
            style: OutlinedButton.styleFrom(
              backgroundColor: IlmColors.card,
              foregroundColor: IlmColors.navy,
              side: const BorderSide(color: IlmColors.line),
            ),
          ),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 200),
            transitionBuilder: (child, anim) => FadeTransition(
              opacity: anim,
              child: SlideTransition(
                position: Tween<Offset>(
                  begin: Offset(0, 0.4 * _dir),
                  end: Offset.zero,
                ).animate(anim),
                child: child,
              ),
            ),
            child: Text(
              _count > 0 ? '$_num / $_count' : '',
              key: ValueKey('$_num/$_count'),
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                letterSpacing: 1.4,
                color: IlmColors.muted,
              ),
            ),
          ),
          OutlinedButton.icon(
            onPressed: (_count > 0 && _num < _count) ? () => _step(1) : null,
            icon: const Icon(Icons.arrow_forward, size: 16),
            label: const Text('Next'),
            style: OutlinedButton.styleFrom(
              backgroundColor: IlmColors.card,
              foregroundColor: IlmColors.navy,
              side: const BorderSide(color: IlmColors.line),
            ),
          ),
        ],
      ),
    );
  }

  /// Outer switcher: a new slide number pushes the old slide out and slides the new one in
  /// from the side you are heading to.
  Widget _slideSwitcher() {
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 320),
      switchInCurve: Curves.easeOutCubic,
      switchOutCurve: Curves.easeInCubic,
      transitionBuilder: (child, anim) {
        final incoming = child.key == ValueKey<int>(_num);
        final begin = Offset((incoming ? 0.14 : -0.14) * _dir, 0);
        return FadeTransition(
          opacity: anim,
          child: SlideTransition(
            position: Tween<Offset>(begin: begin, end: Offset.zero).animate(anim),
            child: child,
          ),
        );
      },
      layoutBuilder: (current, previous) => Stack(
        alignment: Alignment.topCenter,
        children: [...previous, if (current != null) current],
      ),
      child: KeyedSubtree(
        key: ValueKey<int>(_num),
        child: _frameStates(),
      ),
    );
  }

  /// Inner switcher: loading, picture, text hint and "not found" cross-fade into each other.
  Widget _frameStates() {
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 240),
      child: KeyedSubtree(
        key: ValueKey('$_loading-$_notFound-${_info?.image}-$_imageFailed'),
        child: _buildFrame(),
      ),
    );
  }

  Widget _buildFrame() {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(34),
        child: Column(
          children: [
            CircularProgressIndicator(strokeWidth: 3, color: IlmColors.blue),
            SizedBox(height: 12),
            Text(
              'Opening the slide...',
              style: TextStyle(color: IlmColors.slate),
            ),
          ],
        ),
      );
    }
    if (_notFound) {
      return const Padding(
        padding: EdgeInsets.all(24),
        child: Text(
          "Couldn't find this slide. The file may have been moved or deleted.",
          textAlign: TextAlign.center,
          style: TextStyle(color: IlmColors.slate),
        ),
      );
    }
    if (!(_info?.image ?? false)) {
      return const Padding(
        padding: EdgeInsets.all(24),
        child: Text(
          "Install Microsoft PowerPoint or LibreOffice to see slide pictures. Here is the slide's text:",
          textAlign: TextAlign.center,
          style: TextStyle(color: IlmColors.slate),
        ),
      );
    }

    return Image.network(
      widget.api.slideImageUrl(_fid, _num),
      fit: BoxFit.contain,
      // the picture fades in once it has decoded, instead of popping in
      frameBuilder: (context, child, frame, wasSynchronouslyLoaded) {
        if (wasSynchronouslyLoaded) return child;
        return AnimatedOpacity(
          opacity: frame == null ? 0 : 1,
          duration: const Duration(milliseconds: 320),
          curve: Curves.easeOut,
          child: child,
        );
      },
      loadingBuilder: (context, child, progress) {
        if (progress == null) return child;
        return const Padding(
          padding: EdgeInsets.all(34),
          child: Column(
            children: [
              CircularProgressIndicator(strokeWidth: 3, color: IlmColors.blue),
              SizedBox(height: 12),
              Text(
                'Rendering the slide...',
                style: TextStyle(color: IlmColors.slate),
              ),
            ],
          ),
        );
      },
      errorBuilder: (context, _, __) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && !_imageFailed) setState(() => _imageFailed = true);
        });
        return const Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            "Couldn't draw this slide. Here is its text:",
            textAlign: TextAlign.center,
            style: TextStyle(color: IlmColors.slate),
          ),
        );
      },
    );
  }
}
