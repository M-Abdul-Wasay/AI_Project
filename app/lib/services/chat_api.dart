import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

/// One event from the backend's /chat stream.
class ChatEvent {
  final String? token;
  final String? error;
  final bool done;
  final List<String> sources;
  final String? filename;
  final Map<String, dynamic>? stats;

  ChatEvent({
    this.token,
    this.error,
    this.done = false,
    this.sources = const [],
    this.filename,
    this.stats,
  });

  factory ChatEvent.fromJson(Map<String, dynamic> j) => ChatEvent(
        token: j['token'] as String?,
        error: j['error'] as String?,
        done: j['done'] == true,
        sources: (j['sources'] as List?)?.map((e) => e.toString()).toList() ?? [],
        filename: j['filename'] as String?,
        stats: j['stats'] as Map<String, dynamic>?,
      );
}

class Folder {
  final String id;
  final String name;
  final String state;
  Folder({required this.id, required this.name, required this.state});

  factory Folder.fromJson(Map<String, dynamic> j) => Folder(
        id: j['id'].toString(),
        name: (j['name'] ?? j['path'] ?? j['id']).toString(),
        state: (j['state'] ?? '').toString(),
      );
}

class ChatApi {
  /// Android emulator reaches your PC at 10.0.2.2. Everything else uses localhost.
  /// On a real phone, replace with your PC's IP (e.g. http://192.168.1.5:8000).
  /// Set at launch with:  flutter run --dart-define=BACKEND=http://192.168.1.5:8000
  static const String _override = String.fromEnvironment('BACKEND');

  static String get baseUrl {
    if (_override.isNotEmpty) return _override;
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  /// Streams the reply token by token.
  Stream<ChatEvent> send({
    required String sessionId,
    required String text,
    String? folderId,
    String? model, // "strong" or "main"
  }) async* {
    final client = http.Client();
    try {
      final req = http.Request('POST', Uri.parse('$baseUrl/chat'))
        ..headers['Content-Type'] = 'application/json'
        ..body = jsonEncode({
          'session_id': sessionId,
          'text': text,
          if (folderId != null) 'folder_id': folderId,
          if (model != null) 'model': model,
        });
      final res = await client.send(req);
      if (res.statusCode != 200) {
        yield ChatEvent(error: 'Server error (${res.statusCode})', done: true);
        return;
      }
      await for (final line in res.stream
          .transform(utf8.decoder)
          .transform(const LineSplitter())) {
        if (!line.startsWith('data:')) continue;
        final data = jsonDecode(line.substring(5).trim());
        yield ChatEvent.fromJson(data as Map<String, dynamic>);
      }
    } catch (_) {
      yield ChatEvent(
        error: 'Cannot reach the backend. Is it running on port 8000?',
        done: true,
      );
    } finally {
      client.close();
    }
  }

  Future<bool> isAlive() async {
    try {
      final r = await http
          .get(Uri.parse('$baseUrl/health'))
          .timeout(const Duration(seconds: 3));
      return r.statusCode == 200 && jsonDecode(r.body)['llm'] == true;
    } catch (_) {
      return false;
    }
  }

  Future<List<Folder>> folders() async {
    try {
      final r = await http.get(Uri.parse('$baseUrl/folders'));
      final list = (jsonDecode(r.body)['folders'] as List?) ?? [];
      return list.map((e) => Folder.fromJson(e as Map<String, dynamic>)).toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> reset(String sessionId) async {
    try {
      await http.post(Uri.parse('$baseUrl/reset/$sessionId'));
    } catch (_) {}
  }
}
