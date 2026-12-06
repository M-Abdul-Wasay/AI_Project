import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:uuid/uuid.dart';

import 'package:app/services/chat_api.dart';
import 'package:app/theme/ilm_theme.dart';
import 'package:app/widgets/ilm_markdown.dart';
import 'package:app/widgets/slide_viewer_sheet.dart';

class _Message {
  final bool fromUser;
  String text;
  String? error;
  bool pending;
  ChatProgress? progress;
  List<String> sources = const [];
  List<SlideRef> slides = const [];
  FocusFile? focusFile;
  String? filename;

  _Message({required this.fromUser, this.text = '', this.pending = false});
}

class ChatScreen extends StatefulWidget {
  final ChatApi? api;

  const ChatScreen({super.key, this.api});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  static const _followOutputThreshold = 88.0;

  static const _suggestions = [
    ('Summarize recent slides', "What's in my latest lecture slides?"),
    ('Explain a slide', 'Explain slide 5 of '),
    ('Quiz me', 'Quiz me on '),
  ];

  late final ChatApi _api;
  final _controller = TextEditingController();
  final _focusNode = FocusNode();
  final _scroll = ScrollController();
  final _messages = <_Message>[];

  Timer? _pollTimer;
  String _sessionId = const Uuid().v4();
  bool _busy = false;
  bool _strong = false;
  bool _followOutput = true;
  bool _scrollScheduled = false;
  bool _programmaticScroll = false;

  bool _isUnavailable = false;
  List<Folder> _folders = [];
  String _folderId = '';

  @override
  void initState() {
    super.initState();
    _api = widget.api ?? ChatApi();
    _focusNode.addListener(_onComposerFocusChanged);
    _scroll.addListener(_onScrollChanged);
    _refreshStatus();
    _pollTimer = Timer.periodic(
      const Duration(seconds: 8),
      (_) => _refreshStatus(),
    );
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _api.abortActiveRequest();
    _controller.dispose();
    _focusNode.removeListener(_onComposerFocusChanged);
    _focusNode.dispose();
    _scroll.removeListener(_onScrollChanged);
    _scroll.dispose();
    super.dispose();
  }

  void _onComposerFocusChanged() {
    if (mounted) setState(() {});
  }

  void _onScrollChanged() {
    if (_programmaticScroll || !_scroll.hasClients) return;
    final follow = _scroll.position.extentAfter <= _followOutputThreshold;
    if (follow != _followOutput && mounted) {
      setState(() => _followOutput = follow);
    }
  }

  Future<void> _refreshStatus() async {
    final h = await _api.health();
    if (!mounted) return;

    setState(() {
      _isUnavailable = !h.reachable || !h.llm;
    });

    if (h.reachable && h.rag) {
      final folders = await _api.folders();
      if (!mounted) return;
      setState(() {
        _folders = folders;
        if (_folderId.isNotEmpty && !folders.any((f) => f.id == _folderId)) {
          _folderId = '';
        }
      });
    }
  }

  void _scrollToBottom() {
    if (!_followOutput || _scrollScheduled) return;
    _scrollScheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _scrollScheduled = false;
      if (!mounted || !_scroll.hasClients || !_followOutput) return;
      final position = _scroll.position;
      if (position.extentAfter == 0) return;
      _programmaticScroll = true;
      _scroll.jumpTo(position.maxScrollExtent);
      _programmaticScroll = false;
    });
  }

  void _jumpToLatest() {
    setState(() => _followOutput = true);
    _scrollToBottom();
  }

  Future<void> _send([String? overrideText]) async {
    final text = (overrideText ?? _controller.text).trim();
    if (text.isEmpty || _busy) return;
    _controller.clear();

    final bot = _Message(fromUser: false, pending: true);
    setState(() {
      _messages.add(_Message(fromUser: true, text: text));
      _messages.add(bot);
      _busy = true;
      _followOutput = true;
    });
    _scrollToBottom();

    await for (final ev in _api.send(
      sessionId: _sessionId,
      text: text,
      folderId: _folderId.isEmpty ? null : _folderId,
      model: _strong ? 'strong' : 'main',
    )) {
      if (!mounted) return;
      setState(() {
        if (ev.token != null) bot.text += ev.token!;
        if (ev.progress != null) bot.progress = ev.progress;
        if (ev.error != null) bot.error = ev.error;
        if (ev.done) {
          bot.sources = ev.sources;
          bot.slides = ev.slides;
          bot.focusFile = ev.focusFile;
          bot.filename = ev.filename;
        }
      });
      _scrollToBottom();
    }

    if (!mounted) return;
    setState(() {
      bot.pending = false;
      _busy = false;
    });
  }

  Future<void> _newChat() async {
    _api.abortActiveRequest();
    await _api.reset(_sessionId);
    if (!mounted) return;
    setState(() {
      _sessionId = const Uuid().v4();
      _messages.clear();
      _busy = false;
      _followOutput = true;
    });
  }

  SlideRef? _resolveRef(_Message msg, String cite) {
    final m = RegExp(
      r'(?:slides?|pages?)\s*(\d+)',
      caseSensitive: false,
    ).firstMatch(cite);
    if (m == null) return null;
    final num = int.parse(m.group(1)!);

    final fileMatch =
        RegExp(
          r'^(.*?),\s*(?:slide|page)\s*\d+',
          caseSensitive: false,
        ).firstMatch(cite) ??
        RegExp(
          r'\bof\s+(.+?)(?:\s+-\s+.*)?$',
          caseSensitive: false,
        ).firstMatch(cite);
    final file = fileMatch?.group(1)?.trim().toLowerCase();

    bool sameFile(SlideRef s) => file == null || s.file.toLowerCase() == file;

    for (final s in msg.slides) {
      if (s.num == num && sameFile(s)) {
        return SlideRef(fid: s.fid, num: num, file: s.file);
      }
    }
    final ff = msg.focusFile;
    if (ff != null && (file == null || ff.name.toLowerCase() == file)) {
      return SlideRef(fid: ff.fid, num: num, file: ff.name);
    }
    for (final s in msg.slides) {
      if (sameFile(s)) return SlideRef(fid: s.fid, num: num, file: s.file);
    }
    return null;
  }

  void _openSlide(SlideRef ref) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => FractionallySizedBox(
        heightFactor: 0.86,
        child: SlideViewerSheet(api: _api, initialRef: ref),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: IlmColors.canvas,
      body: SafeArea(
        child: Column(
          children: [
            _buildFolderScope(),
            _buildConnectionNotice(),
            Expanded(
              child: _messages.isEmpty
                  ? _buildWelcome()
                  : Stack(
                      children: [
                        ListView.builder(
                          controller: _scroll,
                          padding: const EdgeInsets.fromLTRB(16, 6, 16, 18),
                          itemCount: _messages.length,
                          itemBuilder: (_, i) => _buildMessage(_messages[i]),
                        ),
                        if (!_followOutput)
                          Positioned(
                            right: 16,
                            bottom: 12,
                            child: FilledButton.tonalIcon(
                              onPressed: _jumpToLatest,
                              icon: const Icon(Icons.arrow_downward, size: 16),
                              label: const Text('Latest reply'),
                              style: FilledButton.styleFrom(
                                visualDensity: VisualDensity.compact,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 8,
                                ),
                                shape: const StadiumBorder(),
                              ),
                            ),
                          ),
                      ],
                    ),
            ),
            _buildInputBar(),
          ],
        ),
      ),
    );
  }

  Widget _buildConnectionNotice() {
    if (!_isUnavailable) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 0, 14, 8),
      child: Row(
        children: [
          const Icon(Icons.info_outline, size: 16, color: IlmColors.muted),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Ilm isn’t available right now.',
              style: const TextStyle(fontSize: 12, color: IlmColors.slate),
            ),
          ),
          TextButton(
            onPressed: _refreshStatus,
            style: TextButton.styleFrom(
              visualDensity: VisualDensity.compact,
              foregroundColor: IlmColors.blue,
            ),
            child: const Text('Retry'),
          ),
        ],
      ),
    );
  }

  Widget _buildFolderScope() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 2, 18, 10),
      child: Row(
        children: [
          const Text(
            'Files',
            style: TextStyle(fontSize: 12.5, color: IlmColors.slate),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Container(
              height: 40,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              decoration: BoxDecoration(
                color: IlmColors.card,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: IlmColors.line),
              ),
              child: DropdownButtonHideUnderline(
                child: DropdownButton<String>(
                  value: _folderId,
                  isExpanded: true,
                  style: const TextStyle(fontSize: 13.5, color: IlmColors.navy),
                  onChanged: (v) => setState(() => _folderId = v ?? ''),
                  items: [
                    const DropdownMenuItem(
                      value: '',
                      child: Text('All my files'),
                    ),
                    ..._folders.map(
                      (f) => DropdownMenuItem(
                        value: f.id,
                        child: Text(
                          f.displayLabel,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_messages.isNotEmpty) ...[
            const SizedBox(width: 6),
            IconButton(
              tooltip: 'New chat',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.add_comment_outlined),
              onPressed: _newChat,
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildWelcome() {
    return LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        child: ConstrainedBox(
          constraints: BoxConstraints(minHeight: constraints.maxHeight),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 360),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'What are you working on?',
                      style: TextStyle(
                        fontSize: 23,
                        height: 1.15,
                        fontWeight: FontWeight.w600,
                        letterSpacing: -0.4,
                        color: IlmColors.navy,
                      ),
                    ),
                    const SizedBox(height: 7),
                    const Text(
                      'Choose a file above, or ask about a topic.',
                      style: TextStyle(fontSize: 13.5, color: IlmColors.slate),
                    ),
                    const SizedBox(height: 20),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      children: _suggestions.map((item) {
                        final (label, prompt) = item;
                        final isPrefix = prompt.endsWith(' ');
                        return ActionChip(
                          label: Text(label),
                          onPressed: () {
                            if (isPrefix) {
                              _controller.text = prompt;
                              _controller.selection = TextSelection.collapsed(
                                offset: prompt.length,
                              );
                              _focusNode.requestFocus();
                            } else {
                              _send(prompt);
                            }
                          },
                          backgroundColor: IlmColors.card,
                          side: const BorderSide(color: IlmColors.line2),
                          shape: const StadiumBorder(),
                          labelStyle: const TextStyle(
                            fontSize: 12.5,
                            color: IlmColors.slate,
                          ),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 7,
                            vertical: 5,
                          ),
                          visualDensity: VisualDensity.compact,
                        );
                      }).toList(),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildMessage(_Message m) {
    if (m.fromUser) {
      return Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(bottom: 14),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          constraints: BoxConstraints(
            maxWidth: MediaQuery.of(context).size.width * 0.84,
          ),
          decoration: BoxDecoration(
            color: const Color(0xFFE9EDF4),
            borderRadius: BorderRadius.circular(14),
          ),
          child: SelectableText(
            m.text,
            style: const TextStyle(
              color: IlmColors.navy,
              fontSize: 14.5,
              height: 1.5,
            ),
          ),
        ),
      );
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            decoration: BoxDecoration(
              color: IlmColors.card,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: IlmColors.line2),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (m.pending && m.progress != null && m.progress!.of > 1) ...[
                  LinearProgressIndicator(
                    value: m.progress!.part / m.progress!.of,
                    backgroundColor: IlmColors.line2,
                    color: IlmColors.blue,
                    minHeight: 3,
                    borderRadius: BorderRadius.circular(3),
                  ),
                  const SizedBox(height: 10),
                ],
                if (m.error != null)
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.only(left: 10),
                    margin: const EdgeInsets.only(bottom: 8),
                    decoration: const BoxDecoration(
                      border: Border(
                        left: BorderSide(color: IlmColors.red, width: 3),
                      ),
                    ),
                    child: Text(
                      m.error!,
                      style: const TextStyle(color: IlmColors.red),
                    ),
                  ),
                if (m.text.isNotEmpty)
                  IlmMarkdown(
                    text: m.text,
                    canResolveCite: (c) =>
                        !m.pending && _resolveRef(m, c) != null,
                    onCiteTap: (c) {
                      final ref = _resolveRef(m, c);
                      if (ref != null) _openSlide(ref);
                    },
                  )
                else if (m.pending && m.error == null)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 4),
                    child: SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: IlmColors.blue,
                      ),
                    ),
                  ),
                if (m.filename != null) ...[
                  const SizedBox(height: 10),
                  FilledButton.icon(
                    onPressed: () {
                      Clipboard.setData(
                        ClipboardData(text: _api.outputFileUrl(m.filename!)),
                      );
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text('Copied link for ${m.filename}'),
                        ),
                      );
                    },
                    icon: const Icon(Icons.link, size: 16),
                    label: Text('Copy link for ${m.filename}'),
                    style: FilledButton.styleFrom(
                      backgroundColor: IlmColors.blue,
                      textStyle: const TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (!m.pending && (m.text.isNotEmpty || m.error != null))
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Wrap(
                spacing: 6,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (m.sources.isNotEmpty)
                    const Text(
                      'Sources',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: IlmColors.teal,
                      ),
                    ),
                  ...m.sources.take(6).map((s) {
                    final ref = _resolveRef(m, s);
                    return ActionChip(
                      label: Text(
                        s,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      onPressed: ref != null ? () => _openSlide(ref) : null,
                      backgroundColor: IlmColors.card,
                      side: BorderSide(
                        color: ref != null
                            ? IlmColors.blueSoft
                            : IlmColors.line2,
                      ),
                      labelStyle: TextStyle(
                        fontSize: 12,
                        color: ref != null ? IlmColors.blue : IlmColors.slate,
                      ),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 6,
                        vertical: 1,
                      ),
                      visualDensity: VisualDensity.compact,
                    );
                  }),
                  if (m.text.isNotEmpty)
                    TextButton.icon(
                      onPressed: () {
                        Clipboard.setData(ClipboardData(text: m.text));
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('Copied to clipboard'),
                            duration: Duration(seconds: 1),
                          ),
                        );
                      },
                      icon: const Icon(Icons.copy, size: 14),
                      label: const Text('Copy'),
                      style: TextButton.styleFrom(
                        foregroundColor: IlmColors.muted,
                        visualDensity: VisualDensity.compact,
                        padding: const EdgeInsets.symmetric(horizontal: 6),
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildInputBar() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 8, 18, 12),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 140),
        padding: const EdgeInsets.fromLTRB(8, 4, 5, 4),
        decoration: BoxDecoration(
          color: IlmColors.card,
          borderRadius: BorderRadius.circular(13),
          border: Border.all(
            color: _focusNode.hasFocus
                ? IlmColors.blue.withValues(alpha: 0.30)
                : IlmColors.line2,
          ),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Expanded(
              child: TextField(
                key: const ValueKey('composer-input'),
                controller: _controller,
                focusNode: _focusNode,
                minLines: 1,
                maxLines: 5,
                textAlignVertical: TextAlignVertical.center,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _send(),
                style: const TextStyle(
                  color: IlmColors.navy,
                  fontSize: 14.5,
                  height: 1.4,
                ),
                decoration: const InputDecoration(
                  hintText: 'Write a message…',
                  hintStyle: TextStyle(color: IlmColors.muted, fontSize: 14.5),
                  isDense: true,
                  contentPadding: EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 11,
                  ),
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                ),
              ),
            ),
            PopupMenuButton<bool>(
              key: const ValueKey('response-mode'),
              tooltip: _strong
                  ? 'Response mode: Strong'
                  : 'Response mode: Fast',
              onSelected: (strong) => setState(() => _strong = strong),
              padding: EdgeInsets.zero,
              itemBuilder: (_) => [
                CheckedPopupMenuItem(
                  value: false,
                  checked: !_strong,
                  child: const Text('Fast response'),
                ),
                CheckedPopupMenuItem(
                  value: true,
                  checked: _strong,
                  child: const Text('Strong response'),
                ),
              ],
              child: SizedBox(
                width: 38,
                height: 42,
                child: Icon(
                  Icons.tune,
                  size: 19,
                  color: _strong ? IlmColors.blue : IlmColors.muted,
                ),
              ),
            ),
            const SizedBox(width: 4),
            ValueListenableBuilder<TextEditingValue>(
              valueListenable: _controller,
              builder: (context, value, _) {
                final canSend = value.text.trim().isNotEmpty;
                return SizedBox(
                  width: 42,
                  height: 42,
                  child: IconButton(
                    key: const ValueKey('send-button'),
                    tooltip: _busy ? 'Stop generating' : 'Send message',
                    onPressed: _busy
                        ? _api.abortActiveRequest
                        : canSend
                        ? _send
                        : null,
                    style: IconButton.styleFrom(
                      backgroundColor: _busy
                          ? IlmColors.navy2
                          : canSend
                          ? IlmColors.navy2
                          : const Color(0xFFF0F2F5),
                      foregroundColor: canSend || _busy
                          ? Colors.white
                          : IlmColors.muted,
                      fixedSize: const Size(42, 42),
                      padding: EdgeInsets.zero,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    icon: Icon(
                      _busy ? Icons.stop : Icons.arrow_upward,
                      size: 20,
                    ),
                  ),
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}
