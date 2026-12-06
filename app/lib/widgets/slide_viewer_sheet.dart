import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:app/services/chat_api.dart';
import 'package:app/theme/ilm_theme.dart';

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
  int _loadToken = 0;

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
    setState(() => _num = next);
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final kind = _info?.kind == 'page' ? 'Page' : 'Slide';
    final title = (_info == null || _loading)
        ? '$kind $_num'
        : '$kind ${_info!.num}${_info!.title.isNotEmpty ? ' · ${_info!.title}' : ''}';

    final showText =
        (_info?.text.isNotEmpty ?? false) &&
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
        child: Container(
          decoration: const BoxDecoration(
            color: IlmColors.card,
            borderRadius: BorderRadius.vertical(top: Radius.circular(14)),
            border: Border(top: BorderSide(color: IlmColors.line2)),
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
                            if (v < -250) _step(1);
                            if (v > 250) _step(-1);
                          },
                          child: Container(
                            constraints: const BoxConstraints(minHeight: 160),
                            decoration: BoxDecoration(
                              color: IlmColors.quoteBg,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: IlmColors.line2),
                            ),
                            clipBehavior: Clip.antiAlias,
                            child: _buildFrame(),
                          ),
                        ),
                        if (showText)
                          Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                color: IlmColors.quoteBg,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: IlmColors.line2),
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
    );
  }

  Widget _header(String title) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 14, 10, 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _file,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w500,
                    letterSpacing: 0.2,
                    color: IlmColors.muted,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w600,
                    color: IlmColors.navy,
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

  Widget _progress() {
    final frac = _count > 0 ? (_num / _count).clamp(0.0, 1.0) : 0.0;
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 0, 18, 4),
      child: LinearProgressIndicator(
        value: frac,
        minHeight: 3,
        borderRadius: BorderRadius.circular(2),
        backgroundColor: IlmColors.line2,
        color: IlmColors.blue,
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
          ),
          Text(
            _count > 0 ? '$_num of $_count' : '',
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w500,
              color: IlmColors.slate,
            ),
          ),
          OutlinedButton.icon(
            onPressed: (_count > 0 && _num < _count) ? () => _step(1) : null,
            icon: const Icon(Icons.arrow_forward, size: 16),
            label: const Text('Next'),
          ),
        ],
      ),
    );
  }

  Widget _buildFrame() {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(strokeWidth: 2.5, color: IlmColors.blue),
            SizedBox(height: 12),
            Text('Opening slide...', style: TextStyle(color: IlmColors.slate)),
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
          'Slide image unavailable. Showing text below:',
          textAlign: TextAlign.center,
          style: TextStyle(color: IlmColors.slate),
        ),
      );
    }

    return Image.network(
      widget.api.slideImageUrl(_fid, _num),
      fit: BoxFit.contain,
      errorBuilder: (context, _, __) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && !_imageFailed) setState(() => _imageFailed = true);
        });
        return const Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            "Couldn't draw this slide. Showing text below:",
            textAlign: TextAlign.center,
            style: TextStyle(color: IlmColors.slate),
          ),
        );
      },
    );
  }
}
