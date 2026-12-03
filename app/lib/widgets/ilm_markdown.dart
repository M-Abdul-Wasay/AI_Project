import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:app/theme/ilm_theme.dart';

typedef CitationTap = void Function(String cite);
typedef CitationResolver = bool Function(String cite);

/// Lightweight Markdown renderer matching ilm-widget.js:
/// headings, fenced code, blockquotes, lists, bold/italic/inline code,
/// "Final Answer" amber callout, and clickable [Slide X] citation pills.
///
/// Motion: while a reply is being streamed in, each new block fades and rises into place
/// (blocks that are already on screen never replay). Code blocks have a copy button and
/// citation pills react to hover and press.
class IlmMarkdown extends StatefulWidget {
  final String text;
  final CitationTap? onCiteTap;
  final CitationResolver? canResolveCite;

  /// Set false to turn the reveal animation off.
  final bool animate;

  const IlmMarkdown({
    super.key,
    required this.text,
    this.onCiteTap,
    this.canResolveCite,
    this.animate = true,
  });

  @override
  State<IlmMarkdown> createState() => _IlmMarkdownState();
}

class _IlmMarkdownState extends State<IlmMarkdown> {
  /// A message that is still short when it first appears is being streamed in, so its
  /// blocks animate. A long finished message (chat history, scrolling back) just shows.
  late final bool _live = widget.animate && widget.text.length < 60;

  @override
  Widget build(BuildContext context) {
    final lines = widget.text.replaceAll('\r\n', '\n').split('\n');
    final blocks = <Widget>[];
    final scales = <double>[];
    void add(Widget w, {double scale = 1.0}) {
      blocks.add(w);
      scales.add(scale);
    }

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
        add(_CodeBlock(code: buf.join('\n')));
        continue;
      }

      // Headings (# to ####)
      final hMatch = RegExp(r'^\s*(#{1,4})\s+(.*)$').firstMatch(line);
      if (hMatch != null) {
        final level = hMatch.group(1)!.length;
        final content = hMatch.group(2)!.replaceAll(RegExp(r'\s*#+\s*$'), '');
        final sizes = [20.0, 17.0, 15.5, 11.0];
        add(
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
        add(const Divider(color: IlmColors.line, height: 22));
        i++;
        continue;
      }

      // Blockquote
      if (RegExp(r'^\s*>').hasMatch(line)) {
        final buf = <String>[];
        while (i < lines.length && RegExp(r'^\s*>').hasMatch(lines[i])) {
          buf.add(lines[i++].replaceFirst(RegExp(r'^\s*>\s?'), ''));
        }
        add(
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
              onCiteTap: widget.onCiteTap,
              canResolveCite: widget.canResolveCite,
              animate: false,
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
        add(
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
        add(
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
          scale: 0.96, // the answer callout "lands" with a little pop
        );
      } else {
        add(
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: _richLine(joined),
          ),
        );
      }
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var k = 0; k < blocks.length; k++)
          _live
              ? _Reveal(key: ValueKey('blk$k'), scale: scales[k], child: blocks[k])
              : blocks[k],
      ],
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
        final active = widget.canResolveCite?.call(rawCite) ?? false;

        spans.add(
          WidgetSpan(
            alignment: PlaceholderAlignment.middle,
            child: _CitePill(
              label: shortLabel,
              active: active,
              onTap: active ? () => widget.onCiteTap?.call(rawCite) : null,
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

/// Fades, rises and (optionally) scales its child into place, once.
class _Reveal extends StatefulWidget {
  final Widget child;
  final double scale;

  const _Reveal({super.key, required this.child, this.scale = 1.0});

  @override
  State<_Reveal> createState() => _RevealState();
}

class _RevealState extends State<_Reveal> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 380),
  )..forward();
  late final Animation<double> _a = CurvedAnimation(
    parent: _c,
    curve: Curves.easeOutCubic,
  );

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return FadeTransition(
      opacity: _a,
      child: SlideTransition(
        position: Tween<Offset>(
          begin: const Offset(0, 0.06),
          end: Offset.zero,
        ).animate(_a),
        child: ScaleTransition(
          scale: Tween<double>(begin: widget.scale, end: 1.0).animate(_a),
          alignment: Alignment.topLeft,
          child: widget.child,
        ),
      ),
    );
  }
}

/// Dark code block with a copy button that flips to a check mark for a moment.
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
    await Future.delayed(const Duration(milliseconds: 1400));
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
            padding: const EdgeInsets.fromLTRB(14, 12, 44, 12),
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
            top: 2,
            right: 2,
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 200),
              transitionBuilder: (child, anim) => ScaleTransition(
                scale: anim,
                child: FadeTransition(opacity: anim, child: child),
              ),
              child: IconButton(
                key: ValueKey(_copied),
                tooltip: _copied ? 'Copied' : 'Copy',
                iconSize: 16,
                visualDensity: VisualDensity.compact,
                color: _copied ? IlmColors.teal : const Color(0x99DCE2F0),
                icon: Icon(
                  _copied ? Icons.check_rounded : Icons.content_copy_rounded,
                ),
                onPressed: _copy,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// [Slide 3] style citation: lifts on hover, squeezes on press, only clickable when it resolves.
class _CitePill extends StatefulWidget {
  final String label;
  final bool active;
  final VoidCallback? onTap;

  const _CitePill({required this.label, required this.active, this.onTap});

  @override
  State<_CitePill> createState() => _CitePillState();
}

class _CitePillState extends State<_CitePill> {
  bool _hover = false;
  bool _down = false;

  @override
  Widget build(BuildContext context) {
    final active = widget.active;
    final bg = !active
        ? IlmColors.line2
        : (_hover ? IlmColors.blue.withValues(alpha: 0.22) : IlmColors.blueSoft);

    return MouseRegion(
      cursor: active ? SystemMouseCursors.click : SystemMouseCursors.basic,
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: GestureDetector(
        onTapDown: (_) => setState(() => _down = true),
        onTapUp: (_) => setState(() => _down = false),
        onTapCancel: () => setState(() => _down = false),
        onTap: active ? widget.onTap : null,
        child: AnimatedScale(
          scale: _down ? 0.93 : (_hover && active ? 1.06 : 1.0),
          duration: const Duration(milliseconds: 130),
          curve: Curves.easeOutBack,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 160),
            margin: const EdgeInsets.symmetric(horizontal: 2),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
            decoration: BoxDecoration(
              color: bg,
              borderRadius: BorderRadius.circular(999),
            ),
            child: Text(
              widget.label,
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
}
