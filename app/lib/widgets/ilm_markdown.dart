import 'package:flutter/material.dart';
import 'package:app/theme/ilm_theme.dart';

typedef CitationTap = void Function(String cite);
typedef CitationResolver = bool Function(String cite);

/// Lightweight Markdown renderer matching ilm-widget.js:
/// headings, fenced code, blockquotes, lists, bold/italic/inline code,
/// "Final Answer" amber callout, and clickable [Slide X] citation pills.
class IlmMarkdown extends StatelessWidget {
  final String text;
  final CitationTap? onCiteTap;
  final CitationResolver? canResolveCite;

  const IlmMarkdown({
    super.key,
    required this.text,
    this.onCiteTap,
    this.canResolveCite,
  });

  @override
  Widget build(BuildContext context) {
    final lines = text.replaceAll('\r\n', '\n').split('\n');
    final blocks = <Widget>[];
    int i = 0;

    while (i < lines.length) {
      final line = lines[i];
      if (line.trim().isEmpty) {
        i++;
        continue;
      }

      // Fenced code block
      if (RegExp(r'^\s*```').hasMatch(line)) {
        i++;
        final buf = <String>[];
        while (i < lines.length && !RegExp(r'^\s*```').hasMatch(lines[i])) {
          buf.add(lines[i++]);
        }
        if (i < lines.length) i++;
        blocks.add(
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              color: IlmColors.navy,
              borderRadius: BorderRadius.circular(8),
            ),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: SelectableText(
                buf.join('\n'),
                style: const TextStyle(
                  fontFamily: 'monospace',
                  fontSize: 13,
                  color: Color(0xFFDCE2F0),
                  height: 1.5,
                ),
              ),
            ),
          ),
        );
        continue;
      }

      // Headings (# to ####)
      final hMatch = RegExp(r'^\s*(#{1,4})\s+(.*)$').firstMatch(line);
      if (hMatch != null) {
        final level = hMatch.group(1)!.length;
        final content = hMatch.group(2)!.replaceAll(RegExp(r'\s*#+\s*$'), '');
        final sizes = [20.0, 17.0, 15.5, 11.0];
        blocks.add(
          Padding(
            padding: const EdgeInsets.only(top: 10, bottom: 6),
            child: _richLine(
              content,
              baseStyle: TextStyle(
                fontSize: sizes[level - 1],
                fontWeight: FontWeight.w600,
                color: level == 4 ? IlmColors.teal : IlmColors.navy,
                letterSpacing: level == 4 ? 1.8 : -0.1,
              ),
            ),
          ),
        );
        i++;
        continue;
      }

      // Horizontal rule
      if (RegExp(r'^\s*([-*_])(\s*\1){2,}\s*$').hasMatch(line)) {
        blocks.add(const Divider(color: IlmColors.line, height: 22));
        i++;
        continue;
      }

      // Blockquote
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
              border: Border(left: BorderSide(color: IlmColors.teal, width: 3)),
              borderRadius: BorderRadius.horizontal(right: Radius.circular(8)),
            ),
            child: IlmMarkdown(
              text: buf.join('\n'),
              onCiteTap: onCiteTap,
              canResolveCite: canResolveCite,
            ),
          ),
        );
        continue;
      }

      // List item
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
                    fontSize: 14.5,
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

      // Paragraph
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
                left: BorderSide(color: IlmColors.amber, width: 3),
              ),
              borderRadius: BorderRadius.horizontal(right: Radius.circular(8)),
            ),
            child: _richLine(
              joined,
              baseStyle: const TextStyle(
                color: IlmColors.navy,
                fontSize: 14.5,
                height: 1.55,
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
        const TextStyle(color: IlmColors.slate, fontSize: 14.5, height: 1.55);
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

    int last = 0;
    for (final m in pattern.allMatches(src)) {
      if (m.start > last) {
        spans.add(TextSpan(text: src.substring(last, m.start)));
      }
      if (m.group(1) != null) {
        // Inline code
        spans.add(
          WidgetSpan(
            alignment: PlaceholderAlignment.middle,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
              decoration: BoxDecoration(
                color: IlmColors.codeBg,
                border: Border.all(color: IlmColors.line2),
                borderRadius: BorderRadius.circular(5),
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
            child: GestureDetector(
              onTap: active ? () => onCiteTap?.call(rawCite) : null,
              child: Container(
                margin: const EdgeInsets.symmetric(horizontal: 2),
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
                decoration: BoxDecoration(
                  color: active ? IlmColors.blueSoft : IlmColors.line2,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  shortLabel,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                    color: active ? IlmColors.blue : IlmColors.slate,
                  ),
                ),
              ),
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
