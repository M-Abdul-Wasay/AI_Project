import 'package:flutter/material.dart';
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

  @override
  void initState() {
    super.initState();
    _fid = widget.initialRef.fid;
    _num = widget.initialRef.num;
    _file = widget.initialRef.file;
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _notFound = false;
      _imageFailed = false;
    });
    final info = await widget.api.slideInfo(_fid, _num);
    if (!mounted) return;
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
    final title = _info == null
        ? 'Slide $_num'
        : '$kind ${_info!.num}${_info!.title.isNotEmpty ? ' · ${_info!.title}' : ''}';

    return Container(
      decoration: const BoxDecoration(
        gradient: IlmColors.panelGradient,
        borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
      ),
      child: SafeArea(
        top: false,
        child: Column(
          children: [
            Padding(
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
                        Text(
                          title,
                          style: const TextStyle(
                            fontSize: 19,
                            fontWeight: FontWeight.w600,
                            color: IlmColors.navy,
                          ),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close, color: IlmColors.slate),
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
            ),
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(18, 4, 18, 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Container(
                      constraints: const BoxConstraints(minHeight: 140),
                      decoration: BoxDecoration(
                        color: IlmColors.card,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: IlmColors.line2),
                      ),
                      clipBehavior: Clip.antiAlias,
                      child: _buildFrame(),
                    ),
                    if ((_info?.text.isNotEmpty ?? false) &&
                        (!(_info?.image ?? false) || _imageFailed)) ...[
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.75),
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
                    ],
                  ],
                ),
              ),
            ),
            Padding(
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
                  Text(
                    _count > 0 ? '$_num / $_count' : '',
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      letterSpacing: 1.4,
                      color: IlmColors.muted,
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: (_count > 0 && _num < _count)
                        ? () => _step(1)
                        : null,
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
            ),
          ],
        ),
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
