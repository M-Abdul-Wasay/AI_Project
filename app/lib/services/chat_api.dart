import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

int _asInt(dynamic value, [int fallback = 0]) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse(value?.toString() ?? '') ?? fallback;
}

class SlideRef {
  final String fid;
  final int num;
  final String file;

  SlideRef({required this.fid, required this.num, required this.file});

  factory SlideRef.fromJson(Map<String, dynamic> j) => SlideRef(
    fid: j['fid'].toString(),
    num: _asInt(j['num']),
    file: (j['file'] ?? '').toString(),
  );
}

class FocusFile {
  final String fid;
  final String name;

  FocusFile({required this.fid, required this.name});

  factory FocusFile.fromJson(Map<String, dynamic> j) =>
      FocusFile(fid: j['fid'].toString(), name: (j['name'] ?? '').toString());
}

class ChatProgress {
  final int part;
  final int of;

  ChatProgress({required this.part, required this.of});

  factory ChatProgress.fromJson(Map<String, dynamic> j) =>
      ChatProgress(part: _asInt(j['part'], 1), of: _asInt(j['of'], 1));
}

class ChatEvent {
  final String? token;
  final String? error;
  final bool done;
  final ChatProgress? progress;
  final List<String> sources;
  final List<SlideRef> slides;
  final FocusFile? focusFile;
  final String? filename;
  final Map<String, dynamic>? stats;

  ChatEvent({
    this.token,
    this.error,
    this.done = false,
    this.progress,
    this.sources = const [],
    this.slides = const [],
    this.focusFile,
    this.filename,
    this.stats,
  });

  factory ChatEvent.fromJson(Map<String, dynamic> j) => ChatEvent(
    token: j['token'] as String?,
    error: j['error'] as String?,
    done: j['done'] == true,
    progress: j['progress'] is Map<String, dynamic>
        ? ChatProgress.fromJson(j['progress'] as Map<String, dynamic>)
        : null,
    sources: (j['sources'] as List?)?.map((e) => e.toString()).toList() ?? [],
    slides: [
      for (final e in (j['slides'] as List? ?? const []))
        if (e is Map) SlideRef.fromJson(Map<String, dynamic>.from(e)),
    ],
    focusFile: j['focus_file'] is Map<String, dynamic>
        ? FocusFile.fromJson(j['focus_file'] as Map<String, dynamic>)
        : null,
    filename: j['filename'] as String?,
    stats: j['stats'] as Map<String, dynamic>?,
  );
}

class Folder {
  final String id;
  final String name;
  final String state;
  final int done;
  final int total;

  Folder({
    required this.id,
    required this.name,
    required this.state,
    this.done = 0,
    this.total = 0,
  });

  String get displayLabel {
    if (state == 'indexing' && total > 0) {
      return '$name (learning $done/$total)';
    }
    return name;
  }

  factory Folder.fromJson(Map<String, dynamic> j) => Folder(
    id: j['id'].toString(),
    name: (j['name'] ?? j['path'] ?? j['id']).toString(),
    state: (j['state'] ?? '').toString(),
    done: _asInt(j['done'], 0),
    total: _asInt(j['total'], 0),
  );
}

class HealthStatus {
  final bool reachable;
  final bool llm;
  final bool indexing;
  final bool solver;
  final bool rag;

  HealthStatus({
    required this.reachable,
    this.llm = false,
    this.indexing = false,
    this.solver = false,
    this.rag = false,
  });

  factory HealthStatus.fromJson(Map<String, dynamic> j) => HealthStatus(
    reachable: true,
    llm: j['llm'] == true,
    indexing: j['indexing'] == true,
    solver: j['solver'] == true,
    rag: j['rag'] == true,
  );
}

class SlideInfo {
  final String file;
  final int num;
  final int count;
  final String kind;
  final String title;
  final String text;
  final bool image;

  SlideInfo({
    required this.file,
    required this.num,
    required this.count,
    required this.kind,
    required this.title,
    required this.text,
    required this.image,
  });

  factory SlideInfo.fromJson(Map<String, dynamic> j) => SlideInfo(
    file: (j['file'] ?? '').toString(),
    num: _asInt(j['num'], 1),
    count: _asInt(j['count'], 0),
    kind: (j['kind'] ?? 'slide').toString(),
    title: (j['title'] ?? '').toString(),
    text: (j['text'] ?? '').toString(),
    image: j['image'] == true,
  );
}

class ChatApi {
  static String get baseUrl {
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  http.Client? _activeClient;

  void abortActiveRequest() {
    _activeClient?.close();
    _activeClient = null;
  }

  Stream<ChatEvent> send({
    required String sessionId,
    required String text,
    String? folderId,
    String? model,
  }) async* {
    abortActiveRequest();
    final client = http.Client();
    _activeClient = client;

    try {
      final req = http.Request('POST', Uri.parse('$baseUrl/chat'))
        ..headers['Content-Type'] = 'application/json'
        ..body = jsonEncode({
          'session_id': sessionId,
          'text': text,
          'folder_id': folderId,
          if (model != null) 'model': model,
        });

      final res = await client.send(req);
      if (res.statusCode != 200) {
        yield ChatEvent(error: 'Backend error ${res.statusCode}', done: true);
        return;
      }

      await for (final line
          in res.stream
              .transform(utf8.decoder)
              .transform(const LineSplitter())) {
        if (!line.startsWith('data:')) continue;
        final raw = line.substring(5).trim();
        if (raw.isEmpty) continue;
        try {
          final data = jsonDecode(raw) as Map<String, dynamic>;
          yield ChatEvent.fromJson(data);
        } catch (_) {
          // Ignore malformed SSE chunks
        }
      }
    } catch (e) {
      if (_activeClient == null) {
        // Manually aborted by user
        yield ChatEvent(token: '\n\n_(stopped)_', done: true);
      } else {
        yield ChatEvent(
          error: "Can't reach Ilm. Is it running? Start it with: py ilm.py",
          done: true,
        );
      }
    } finally {
      if (_activeClient == client) {
        _activeClient = null;
      }
      client.close();
    }
  }

  Future<HealthStatus> health() async {
    try {
      final r = await http
          .get(Uri.parse('$baseUrl/health'))
          .timeout(const Duration(seconds: 3));
      if (r.statusCode == 200) {
        return HealthStatus.fromJson(
          jsonDecode(r.body) as Map<String, dynamic>,
        );
      }
    } catch (_) {}
    return HealthStatus(reachable: false);
  }

  Future<List<Folder>> folders() async {
    try {
      final r = await http
          .get(Uri.parse('$baseUrl/folders'))
          .timeout(const Duration(seconds: 4));
      if (r.statusCode != 200) return [];
      final list = (jsonDecode(r.body)['folders'] as List?) ?? [];
      return [
        for (final e in list)
          if (e is Map) Folder.fromJson(Map<String, dynamic>.from(e)),
      ];
    } catch (_) {
      return [];
    }
  }

  Future<SlideInfo?> slideInfo(String fid, int num) async {
    try {
      final r = await http
          .get(Uri.parse('$baseUrl/slide/$fid/$num/info'))
          .timeout(const Duration(seconds: 5));
      if (r.statusCode != 200) return null;
      return SlideInfo.fromJson(jsonDecode(r.body) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  String slideImageUrl(String fid, int num) => '$baseUrl/slide/$fid/$num.png';

  String outputFileUrl(String filename) =>
      '$baseUrl/outputs/${Uri.encodeComponent(filename)}';

  Future<void> reset(String sessionId) async {
    try {
      await http.post(
        Uri.parse('$baseUrl/reset/${Uri.encodeComponent(sessionId)}'),
      );
    } catch (_) {}
  }
}