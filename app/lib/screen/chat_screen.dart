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
  List<String> sources;
  List<SlideRef> slides;
  FocusFile? focusFile;
  String? filename;
  String? statsLine;

  _Message({
    required this.fromUser,
    this.text = '',
    this.error,
    this.pending = false,
    this.progress,
    this.sources = const [],
    this.slides = const [],
    this.focusFile,
    this.filename,
    this.statsLine,
  });
}

class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  static const _suggestions = [
    ('OUTLINE', "What's in my latest lecture slides?"),
    ('EXPLAIN', 'Explain slide 5 of '),
    ('SOLVE', 'Solve the practice questions in '),
    ('NOTES', 'Make study notes from '),
    ('QUIZ', 'Quiz me on '),
  ];

  final _api = ChatApi();
  final _controller = TextEditingController();
  final _focusNode = FocusNode();
  final _scroll = ScrollController();
  final _messages = <_Message>[];

  Timer? _pollTimer;
  String _sessionId = const Uuid().v4();
  bool _busy = false;
  bool _strong = false;

  String _statusText = 'Connecting...';
  Color _ledColor = IlmColors.muted;
  List<Folder> _folders = [];
  String _folderId = '';

  @override
  void initState() {
    super.initState();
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
    _focusNode.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _refreshStatus() async {
    final h = await _api.health();
    if (!mounted) return;

    String text;
    Color led;
    if (!h.reachable) {
      text = 'Backend not running - run py ilm.py';
      led = IlmColors.red;
    } else if (!h.llm) {
      text = 'Model is offline - run py ilm.py';
      led = IlmColors.red;
    } else if (h.indexing) {
      text = 'Online · learning your files...';
      led = IlmColors.amber;
    } else {
      text = h.solver ? 'Online · ready to study' : 'Online';
      led = IlmColors.teal;
    }
    if (h.reachable && !h.rag) text += ' · slide search off';

    setState(() {
      _statusText = text;
      _ledColor = led;
    });

    if (h.reachable && h.rag) {
      final folders = await _api.folders();
      if (!mounted) return;
      setState(() {
        _folders = folders;
        if (_folderId.isNotEmpty && !folders.any((f) => f.id == _folderId)) {
          _folderId = '';
        }
        if (h.indexing) {
          final active = folders.where(
            (f) => f.state == 'indexing' && f.total > 0,
          );
          if (active.isNotEmpty) {
            final f = active.first;
            _statusText = 'Online · learning ${f.name} ${f.done}/${f.total}';
          }
        }
      });
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 160),
          curve: Curves.easeOut,
        );
      }
    });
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
          final s = ev.stats;
          if (s != null && (s['tokens'] ?? 0) > 0) {
            bot.statsLine = '${s['tokens']} tokens · ${s['tps']} tok/s';
          }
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
      body: Stack(
        children: [
          // Mint-to-periwinkle gradient background
          Container(
            decoration: const BoxDecoration(gradient: IlmColors.panelGradient),
          ),
          // Soft radial orb in top-right
          Positioned(
            right: -180,
            top: -140,
            child: IgnorePointer(
              child: Container(
                width: 440,
                height: 440,
                decoration: const BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [
                      Color(0xD9BECBFF),
                      Color(0x8CC7D2FE),
                      Color(0x00C7D2FE),
                    ],
                    stops: [0.0, 0.55, 0.72],
                  ),
                ),
              ),
            ),
          ),
          SafeArea(
            child: Column(
              children: [
                _buildHeader(),
                _buildFolderScope(),
                Expanded(
                  child: _messages.isEmpty
                      ? _buildWelcome()
                      : ListView.builder(
                          controller: _scroll,
                          padding: const EdgeInsets.fromLTRB(16, 6, 16, 18),
                          itemCount: _messages.length,
                          itemBuilder: (_, i) => _buildMessage(_messages[i]),
                        ),
                ),
                _buildInputBar(),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 12, 10, 6),
      child: Row(
        children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: IlmColors.card,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: IlmColors.line2),
            ),
            child: const Icon(
              Icons.auto_stories,
              color: IlmColors.blue,
              size: 20,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'ilm',
                  style: TextStyle(
                    fontSize: 24,
                    height: 1.0,
                    fontWeight: FontWeight.w600,
                    letterSpacing: -0.3,
                    color: IlmColors.navy,
                  ),
                ),
                const SizedBox(height: 3),
                Row(
                  children: [
                    Container(
                      width: 7,
                      height: 7,
                      decoration: BoxDecoration(
                        color: _ledColor,
                        shape: BoxShape.circle,
                        boxShadow: [
                          BoxShadow(
                            color: _ledColor.withValues(alpha: 0.28),
                            spreadRadius: 3,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        _statusText,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 12,
                          color: IlmColors.slate,
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: _strong ? 'Strong model (slower)' : 'Fast model',
            icon: Icon(
              _strong ? Icons.psychology : Icons.bolt,
              color: _strong ? IlmColors.blue : IlmColors.slate,
            ),
            onPressed: () => setState(() => _strong = !_strong),
          ),
          IconButton(
            tooltip: 'New chat',
            icon: const Icon(Icons.add, color: IlmColors.slate),
            onPressed: _newChat,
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
            'FROM',
            style: TextStyle(
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
              letterSpacing: 1.8,
              color: IlmColors.muted,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Container(
              height: 36,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              decoration: BoxDecoration(
                color: IlmColors.card,
                borderRadius: BorderRadius.circular(8),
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
        ],
      ),
    );
  }

  Widget _buildWelcome() {
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(18, 14, 18, 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'OFFLINE STUDY ASSISTANT',
            style: TextStyle(
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
              letterSpacing: 1.8,
              color: IlmColors.muted,
            ),
          ),
          const SizedBox(height: 6),
          const Text(
            'Ask your slides.',
            style: TextStyle(
              fontSize: 28,
              height: 1.15,
              fontWeight: FontWeight.w600,
              letterSpacing: -0.4,
              color: IlmColors.navy,
            ),
          ),
          const SizedBox(height: 6),
          const Text(
            'Explanations, worked examples and notes, cited to the exact slide.',
            style: TextStyle(fontSize: 14.5, color: IlmColors.slate),
          ),
          const SizedBox(height: 18),
          ..._suggestions.map((item) {
            final (label, prompt) = item;
            final isPrefix = prompt.endsWith(' ');
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Material(
                color: IlmColors.card,
                borderRadius: BorderRadius.circular(8),
                elevation: 0,
                child: InkWell(
                  borderRadius: BorderRadius.circular(8),
                  onTap: () {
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
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 12,
                    ),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: IlmColors.line2),
                    ),
                    child: Row(
                      children: [
                        SizedBox(
                          width: 64,
                          child: Text(
                            label,
                            style: const TextStyle(
                              fontSize: 10.5,
                              fontWeight: FontWeight.w600,
                              letterSpacing: 1.6,
                              color: IlmColors.teal,
                            ),
                          ),
                        ),
                        Expanded(
                          child: Text(
                            isPrefix ? '$prompt...' : prompt,
                            style: const TextStyle(
                              fontSize: 14,
                              color: IlmColors.slate,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            );
          }),
        ],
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
            color: IlmColors.blue,
            borderRadius: BorderRadius.circular(10),
            boxShadow: [
              BoxShadow(
                color: IlmColors.blue.withValues(alpha: 0.32),
                blurRadius: 16,
                offset: const Offset(0, 6),
              ),
            ],
          ),
          child: SelectableText(
            m.text,
            style: const TextStyle(
              color: Colors.white,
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
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: IlmColors.line2),
              boxShadow: [
                BoxShadow(
                  color: IlmColors.navy2.withValues(alpha: 0.08),
                  blurRadius: 18,
                  offset: const Offset(0, 6),
                ),
              ],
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
                    icon: const Icon(Icons.download, size: 16),
                    label: Text('DOWNLOAD ${m.filename!.toUpperCase()}'),
                    style: FilledButton.styleFrom(
                      backgroundColor: IlmColors.blue,
                      textStyle: const TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                        letterSpacing: 0.8,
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
                      'SOURCES',
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w600,
                        letterSpacing: 1.6,
                        color: IlmColors.teal,
                      ),
                    ),
                  ...m.sources.take(6).map((s) {
                    final ref = _resolveRef(m, s);
                    return GestureDetector(
                      onTap: ref != null ? () => _openSlide(ref) : null,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 3,
                        ),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.75),
                          borderRadius: BorderRadius.circular(999),
                          border: Border.all(color: IlmColors.line),
                        ),
                        child: Text(
                          s,
                          style: TextStyle(
                            fontSize: 12,
                            color: ref != null
                                ? IlmColors.blue
                                : IlmColors.slate,
                          ),
                        ),
                      ),
                    );
                  }),
                  if (m.text.isNotEmpty)
                    InkWell(
                      borderRadius: BorderRadius.circular(6),
                      onTap: () {
                        Clipboard.setData(ClipboardData(text: m.text));
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('Copied to clipboard'),
                            duration: Duration(seconds: 1),
                          ),
                        );
                      },
                      child: const Padding(
                        padding: EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 2,
                        ),
                        child: Text(
                          'Copy',
                          style: TextStyle(
                            fontSize: 12,
                            color: IlmColors.muted,
                          ),
                        ),
                      ),
                    ),
                  if (m.statsLine != null)
                    Text(
                      m.statsLine!,
                      style: const TextStyle(
                        fontSize: 12,
                        color: IlmColors.muted,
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
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 12),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.65),
        border: const Border(top: BorderSide(color: IlmColors.line)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(
            child: TextField(
              controller: _controller,
              focusNode: _focusNode,
              minLines: 1,
              maxLines: 5,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => _send(),
              decoration: InputDecoration(
                hintText: 'Ask about your slides...',
                hintStyle: const TextStyle(color: IlmColors.muted),
                filled: true,
                fillColor: IlmColors.card,
                contentPadding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 10,
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(color: IlmColors.line),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(
                    color: IlmColors.blue,
                    width: 1.5,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 44,
            height: 44,
            child: IconButton(
              onPressed: _busy ? _api.abortActiveRequest : _send,
              style: IconButton.styleFrom(
                backgroundColor: _busy ? IlmColors.navy2 : IlmColors.blue,
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
              ),
              icon: Icon(_busy ? Icons.stop : Icons.arrow_forward, size: 20),
            ),
          ),
        ],
      ),
    );
  }
}
