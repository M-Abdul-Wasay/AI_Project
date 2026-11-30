import 'package:flutter/material.dart';
import 'package:uuid/uuid.dart';

import 'package:app/services/chat_api.dart';

class _Message {
  final bool fromUser;
  String text;
  List<String> sources;
  String? filename;
  String? statsLine;
  bool isError;

  _Message({
    required this.fromUser,
    this.text = '',
    this.sources = const [],
    this.filename,
    this.statsLine,
    this.isError = false,
  });
}

class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _api = ChatApi();
  final _controller = TextEditingController();
  final _scroll = ScrollController();
  final _messages = <_Message>[];

  String _sessionId = const Uuid().v4();
  bool _sending = false;
  bool _alive = false;
  bool _strong = true; // the backend falls back to the fast model by itself if the strong one is not running
  List<Folder> _folders = [];
  Folder? _folder;

  // Stand-in for "All folders": a null menu value would count as a cancelled menu.
  static final Folder _allFolders = Folder(id: '', name: 'All folders', state: '');

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void dispose() {
    _controller.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    final alive = await _api.isAlive();
    final folders = await _api.folders();
    if (!mounted) return;
    setState(() {
      _alive = alive;
      _folders = folders;
    });
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 150),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _sending) return;
    _controller.clear();

    final reply = _Message(fromUser: false);
    setState(() {
      _messages.add(_Message(fromUser: true, text: text));
      _messages.add(reply);
      _sending = true;
    });
    _scrollToBottom();

    await for (final ev in _api.send(
      sessionId: _sessionId,
      text: text,
      folderId: _folder?.id,
      model: _strong ? 'strong' : 'main',
    )) {
      if (!mounted) return;
      setState(() {
        if (ev.token != null) reply.text += ev.token!;
        if (ev.error != null) {
          reply.text = reply.text.isEmpty ? ev.error! : '${reply.text}\n\n${ev.error}';
          reply.isError = true;
        }
        if (ev.done) {
          reply.sources = ev.sources;
          reply.filename = ev.filename;
          final s = ev.stats;
          if (s != null && (s['tokens'] ?? 0) > 0) {
            reply.statsLine = '${s['tps']} tok/s · ${s['tokens']} tokens';
          }
        }
      });
      _scrollToBottom();
    }

    if (!mounted) return;
    setState(() => _sending = false);
  }

  Future<void> _newChat() async {
    await _api.reset(_sessionId);
    setState(() {
      _sessionId = const Uuid().v4();
      _messages.clear();
    });
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            const Text('Ilm', style: TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(width: 8),
            Tooltip(
              message: _alive ? 'Model online' : 'Model offline',
              child: Icon(Icons.circle, size: 10, color: _alive ? Colors.green : Colors.red),
            ),
          ],
        ),
        actions: [
          PopupMenuButton<Folder>(
            tooltip: 'Lecture folder',
            icon: Icon(_folder == null ? Icons.folder_open : Icons.folder),
            onOpened: _refresh,
            onSelected: (f) => setState(() => _folder = f.id.isEmpty ? null : f),
            itemBuilder: (_) => [
              PopupMenuItem<Folder>(value: _allFolders, child: const Text('All folders')),
              ..._folders.map((f) => PopupMenuItem<Folder>(value: f, child: Text(f.name))),
            ],
          ),
          IconButton(
            tooltip: _strong ? 'Strong model (slower)' : 'Fast model',
            icon: Icon(_strong ? Icons.psychology : Icons.bolt),
            onPressed: () => setState(() => _strong = !_strong),
          ),
          IconButton(
            tooltip: 'New chat',
            icon: const Icon(Icons.add_comment_outlined),
            onPressed: _newChat,
          ),
        ],
        bottom: _folder == null
            ? null
            : PreferredSize(
                preferredSize: const Size.fromHeight(28),
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text('Using: ${_folder!.name}',
                      style: TextStyle(fontSize: 12, color: cs.primary)),
                ),
              ),
      ),
      body: Column(
        children: [
          Expanded(
            child: _messages.isEmpty
                ? _emptyState(cs)
                : ListView.builder(
                    controller: _scroll,
                    padding: const EdgeInsets.all(12),
                    itemCount: _messages.length,
                    itemBuilder: (_, i) => _bubble(_messages[i], cs),
                  ),
          ),
          _inputBar(cs),
        ],
      ),
    );
  }

  Widget _emptyState(ColorScheme cs) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.school_outlined, size: 56, color: cs.primary),
              const SizedBox(height: 12),
              const Text('Ask me about your lectures',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w500)),
              const SizedBox(height: 6),
              Text(
                _alive ? 'Try: "make a docx study guide of <file name>" or "my name is ..."' : 'Backend or model is offline. Start it, then tap the folder icon to refresh.',
                textAlign: TextAlign.center,
                style: TextStyle(color: cs.onSurfaceVariant),
              ),
            ],
          ),
        ),
      );

  Widget _bubble(_Message m, ColorScheme cs) {
    final bg = m.fromUser
        ? cs.primaryContainer
        : (m.isError ? cs.errorContainer : cs.surfaceContainerHighest);
    final waiting = !m.fromUser && m.text.isEmpty && _sending;

    return Align(
      alignment: m.fromUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.82),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(m.fromUser ? 16 : 4),
            bottomRight: Radius.circular(m.fromUser ? 4 : 16),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (waiting)
              const SizedBox(
                  width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
            else
              SelectableText(m.text, style: const TextStyle(fontSize: 15, height: 1.4)),
            if (m.sources.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: m.sources
                    .map((s) => Chip(
                          label: Text(s, style: const TextStyle(fontSize: 11)),
                          avatar: const Icon(Icons.description_outlined, size: 14),
                          visualDensity: VisualDensity.compact,
                        ))
                    .toList(),
              ),
            ],
            if (m.filename != null) ...[
              const SizedBox(height: 8),
              Chip(
                label: Text('Saved: ${m.filename}', style: const TextStyle(fontSize: 12)),
                avatar: const Icon(Icons.download_done, size: 16),
              ),
            ],
            if (m.statsLine != null) ...[
              const SizedBox(height: 4),
              Text(m.statsLine!, style: TextStyle(fontSize: 11, color: cs.onSurfaceVariant)),
            ],
          ],
        ),
      ),
    );
  }

  Widget _inputBar(ColorScheme cs) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 10),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _controller,
                  minLines: 1,
                  maxLines: 5,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => _send(),
                  decoration: InputDecoration(
                    hintText: 'Message Ilm...',
                    filled: true,
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(24),
                      borderSide: BorderSide.none,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _sending ? null : _send,
                icon: _sending
                    ? const SizedBox(
                        width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.send),
              ),
            ],
          ),
        ),
      );
}
