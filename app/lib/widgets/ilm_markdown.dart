import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:app/theme/ilm_theme.dart';

typedef CitationTap = void Function(String cite);
typedef CitationResolver = bool Function(String cite);

class IlmMarkdown extends StatelessWidget {
  final String text;
  final CitationTap? onCiteTap;
  final CitationResolver? canResolveCite;
  final bool animate;

  const IlmMarkdown({
    super.key,
    required this.text,
    this.onCiteTap,
    this.canResolveCite,
    this.animate = true,
  });

  @override
  Widget build(BuildContext context) {
    final lines = text.replaceAll('\r\n', '\n').split('\n');
    final blocks = <Widget>[];

    var i = 0;
    while (i < lines.length) {
      final line = lines[i];
      if (line.trim().isEmpty) {
        i++;
        continue;
      }

      if (RegExp(r'^\s*```').hasMatch(line)) {
        i++;
        final buf = <String>[];
        while (i < lines.length && !RegExp(r'^\s*```').hasMatch(lines[i])) {
          buf.add(lines[i++]);
        }
        if (i < lines.length) i++;
        blocks.add(_CodeBlock(code: buf.join('\n')));
        continue;
      }

      final hMatch = RegExp(r'^\s*(#{1,4})\s+(.*)$').firstMatch(line);
      if (hMatch != null) {
        final level = hMatch.group(1)!.length;
        final content = hMatch.group(2)!.replaceAll(RegExp(r'\s*#+\s*$'), '');
        final sizes = [19.0, 16.5, 15.0, 11.5];
        blocks.add(
          Padding(
            padding: const EdgeInsets.only(top: 10, bottom: 5),
            child: _richLine(
              content,
              baseStyle: TextStyle(
                fontSize: sizes[level - 1],
                fontWeight: FontWeight.w600,
                color: level == 4 ? IlmColors.teal : IlmColors.navy,
                letterSpacing: level == 4 ? 1.4 : -0.1,
              ),
            ),
          ),
        );
        i++;
        continue;
      }

      if (RegExp(r'^\s*([-*_])(\s*\1){2,}\s*$').hasMatch(line)) {
        blocks.add(const Divider(color: IlmColors.line, height: 20));
        i++;
        continue;
      }

      if (RegExp(r'^\s*>').hasMatch(line)) {
        final buf = <String>[];
        while (i < lines.length && RegExp(r'^\s*>').hasMatch(lines[i])) {
          buf.add(lines[i++].replaceFirst(RegExp(r'^\s*>\s?'), ''));
        }
        blocks.add(
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: const BoxDecoration(
              color: IlmColors.quoteBg,
              border: Border(
                left: BorderSide(color: IlmColors.teal, width: 2.5),
              ),
              borderRadius: BorderRadius.horizontal(right: Radius.circular(6)),
            ),
            child: IlmMarkdown(
              text: buf.join('\n'),
              onCiteTap: onCiteTap,
              canResolveCite: canResolveCite,
              animate: false,
            ),
          ),
        );
        continue;
      }

      final listMatch = RegExp(
        r'^(\s*)([-*+•]|\d+[.)])\s+(.*)$',
      ).firstMatch(line);
      if (listMatch != null) {
        final indent = listMatch.group(1)!.length;
        final marker = listMatch.group(2)!;
        final isOrdered = RegExp(r'\d').hasMatch(marker);
        blocks.add(
          Padding(
            padding: EdgeInsets.only(
              left: (indent * 6.0).clamp(0, 36),
              bottom: 5,
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  isOrdered ? '$marker ' : '•  ',
                  style: const TextStyle(
                    color: IlmColors.blue,
                    fontWeight: FontWeight.w600,
                    fontSize: 14,
                  ),
                ),
                Expanded(child: _richLine(listMatch.group(3)!)),
              ],
            ),
          ),
        );
        i++;
        continue;
      }

      final para = <String>[];
      while (i < lines.length &&
          lines[i].trim().isNotEmpty &&
          !RegExp(
            r'^\s*(#{1,4}\s|```|>|([-*+•]|\d+[.)])\s+)',
          ).hasMatch(lines[i])) {
        para.add(lines[i++]);
      }
      final joined = para.join('\n');
      final isAnswer = RegExp(
        r'^\s*\*\*\s*(Final\s+)?Answer:?',
        caseSensitive: false,
      ).hasMatch(joined);

      if (isAnswer) {
        blocks.add(
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: const BoxDecoration(
              color: IlmColors.amberSoft,
              border: Border(
                left: BorderSide(color: IlmColors.amber, width: 2.5),
              ),
              borderRadius: BorderRadius.horizontal(right: Radius.circular(6)),
            ),
            child: _richLine(
              joined,
              baseStyle: const TextStyle(
                color: IlmColors.navy,
                fontSize: 14,
                height: 1.5,
              ),
            ),
          ),
        );
      } else {
        blocks.add(
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: _richLine(joined),
          ),
        );
      }
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: blocks,
    );
  }

  Widget _richLine(String src, {TextStyle? baseStyle}) {
    final style =
        baseStyle ??
        const TextStyle(color: IlmColors.slate, fontSize: 14, height: 1.5);
    final spans = <InlineSpan>[];

    final pattern = RegExp(
      r'`([^`]+)`'
      r'|\*\*(.+?)\*\*'
      r'|__(.+?)__'
      r'|\*(?!\s)(.+?)\*'
      r'|_(?!\s)(.+?)_'
      r'|\[((?:Slides?|Pages?)\s[^\]]{1,120})\]',
      caseSensitive: false,
    );

    var last = 0;
    for (final m in pattern.allMatches(src)) {
      if (m.start > last) {
        spans.add(TextSpan(text: src.substring(last, m.start)));
      }
      if (m.group(1) != null) {
        spans.add(
          WidgetSpan(
            alignment: PlaceholderAlignment.middle,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
              decoration: BoxDecoration(
                color: IlmColors.codeBg,
                border: Border.all(color: IlmColors.line2),
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(
                m.group(1)!,
                style: const TextStyle(
                  fontFamily: 'monospace',
                  fontSize: 12.5,
                  color: IlmColors.navy2,
                ),
              ),
            ),
          ),
        );
      } else if (m.group(2) != null || m.group(3) != null) {
        spans.add(
          TextSpan(
            text: m.group(2) ?? m.group(3),
            style: const TextStyle(
              fontWeight: FontWeight.w600,
              color: IlmColors.navy,
            ),
          ),
        );
      } else if (m.group(4) != null || m.group(5) != null) {
        spans.add(
          TextSpan(
            text: m.group(4) ?? m.group(5),
            style: const TextStyle(fontStyle: FontStyle.italic),
          ),
        );
      } else if (m.group(6) != null) {
        final rawCite = m.group(6)!;
        final shortLabel = rawCite
            .replaceAll(RegExp(r'\s+of\s+.*$', caseSensitive: false), '')
            .replaceAll(RegExp(r'\s+-\s+.*$'), '');
        final active = canResolveCite?.call(rawCite) ?? false;

        spans.add(
          WidgetSpan(
            alignment: PlaceholderAlignment.middle,
            child: _CitePill(
              label: shortLabel,
              active: active,
              onTap: active ? () => onCiteTap?.call(rawCite) : null,
            ),
          ),
        );
      }
      last = m.end;
    }

    if (last < src.length) {
      spans.add(TextSpan(text: src.substring(last)));
    }

    return SelectableText.rich(TextSpan(style: style, children: spans));
  }
}

class _CodeBlock extends StatefulWidget {
  final String code;
  const _CodeBlock({required this.code});

  @override
  State<_CodeBlock> createState() => _CodeBlockState();
}

class _CodeBlockState extends State<_CodeBlock> {
  bool _copied = false;

  Future<void> _copy() async {
    await Clipboard.setData(ClipboardData(text: widget.code));
    if (!mounted) return;
    setState(() => _copied = true);
    await Future.delayed(const Duration(milliseconds: 1200));
    if (mounted) setState(() => _copied = false);
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: IlmColors.navy,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Stack(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 42, 12),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: SelectableText(
                widget.code,
                style: const TextStyle(
                  fontFamily: 'monospace',
                  fontSize: 13,
                  color: Color(0xFFDCE2F0),
                  height: 1.5,
                ),
              ),
            ),
          ),
          Positioned(
            top: 4,
            right: 4,
            child: IconButton(
              tooltip: _copied ? 'Copied' : 'Copy',
              iconSize: 16,
              visualDensity: VisualDensity.compact,
              color: _copied ? IlmColors.teal : const Color(0xB3DCE2F0),
              icon: Icon(_copied ? Icons.check : Icons.content_copy),
              onPressed: _copy,
            ),
          ),
        ],
      ),
    );
  }
}

class _CitePill extends StatelessWidget {
  final String label;
  final bool active;
  final VoidCallback? onTap;

  const _CitePill({required this.label, required this.active, this.onTap});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: InkWell(
        onTap: active ? onTap : null,
        borderRadius: BorderRadius.circular(6),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 1),
          decoration: BoxDecoration(
            color: active ? IlmColors.blueSoft : IlmColors.line2,
            borderRadius: BorderRadius.circular(6),
            border: Border.all(
              color: active
                  ? IlmColors.blue.withValues(alpha: 0.35)
                  : IlmColors.line,
            ),
          ),
          child: Text(
            label,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w500,
              color: active ? IlmColors.blue : IlmColors.slate,
            ),
          ),
        ),
      ),
    );
  }
}
