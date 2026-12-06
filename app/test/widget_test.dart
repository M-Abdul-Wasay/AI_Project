import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:app/screen/chat_screen.dart';
import 'package:app/services/chat_api.dart';
import 'package:app/theme/ilm_theme.dart';

class _FakeChatApi extends ChatApi {
  final events = StreamController<ChatEvent>();

  @override
  Future<HealthStatus> health() async =>
      HealthStatus(reachable: true, llm: true, rag: true);

  @override
  Future<List<Folder>> folders() async => [];

  @override
  Stream<ChatEvent> send({
    required String sessionId,
    required String text,
    String? folderId,
    String? model,
  }) => events.stream;

  @override
  void abortActiveRequest() {
    if (!events.isClosed) events.close();
  }
}

void main() {
  testWidgets('renders the polished welcome screen and model selector', (
    WidgetTester tester,
  ) async {
    final api = _FakeChatApi();
    await tester.pumpWidget(
      MaterialApp(
        theme: buildIlmTheme(),
        home: Scaffold(body: ChatScreen(api: api)),
      ),
    );
    await tester.pump();

    expect(find.text('Ilm'), findsNothing);
    expect(find.text('What are you working on?'), findsOneWidget);
    expect(
      find.text('Choose a file above, or ask about a topic.'),
      findsOneWidget,
    );
    expect(find.text('Summarize recent slides'), findsOneWidget);
    expect(find.text('Explain a slide'), findsOneWidget);
    expect(find.text('Quiz me'), findsOneWidget);
    expect(find.byTooltip('Response mode: Fast'), findsOneWidget);
    expect(find.text('Fast'), findsNothing);
    expect(find.text('Solve the practice questions in '), findsNothing);

    final inputCenter = tester.getCenter(
      find.byKey(const ValueKey('composer-input')),
    );
    final modeCenter = tester.getCenter(
      find.byKey(const ValueKey('response-mode')),
    );
    final sendCenter = tester.getCenter(
      find.byKey(const ValueKey('send-button')),
    );
    expect((inputCenter.dy - modeCenter.dy).abs(), lessThan(1));
    expect((inputCenter.dy - sendCenter.dy).abs(), lessThan(1));

    final sendButton = find.byKey(const ValueKey('send-button'));
    expect(tester.widget<IconButton>(sendButton).onPressed, isNull);
    await tester.enterText(find.byType(TextField), 'Review this lecture');
    await tester.pump();
    expect(tester.widget<IconButton>(sendButton).onPressed, isNotNull);

    await tester.tap(find.byTooltip('Response mode: Fast'));
    await tester.pumpAndSettle();
    expect(find.text('Fast response'), findsOneWidget);
    await tester.tap(
      find.byWidgetPredicate(
        (widget) =>
            widget is CheckedPopupMenuItem<bool> && widget.value == true,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byTooltip('Response mode: Strong'), findsOneWidget);
  });

  testWidgets(
    'stops following when reading older content and jumps on request',
    (WidgetTester tester) async {
      final api = _FakeChatApi();
      await tester.pumpWidget(
        MaterialApp(
          theme: buildIlmTheme(),
          home: Scaffold(body: ChatScreen(api: api)),
        ),
      );
      await tester.pump();
      await tester.enterText(
        find.byKey(const ValueKey('composer-input')),
        'Summarize this lecture',
      );
      await tester.pump();
      await tester.tap(find.byKey(const ValueKey('send-button')));
      await tester.pump();

      final reply = List.filled(
        32,
        'A response line with enough content to fill the conversation pane.',
      ).join('\n');
      api.events.add(ChatEvent(token: reply));
      await tester.pump();
      await tester.pump();

      final scrollable = tester
          .stateList<ScrollableState>(
            find.descendant(
              of: find.byType(ListView),
              matching: find.byType(Scrollable),
            ),
          )
          .first;
      final position = scrollable.position;
      expect(position.extentAfter, lessThanOrEqualTo(1));

      position.jumpTo(0);
      await tester.pump();
      expect(find.text('Latest reply'), findsOneWidget);

      api.events.add(ChatEvent(token: '\nAdditional reply content.'));
      await tester.pump();
      await tester.pump();
      expect(position.pixels, 0);

      await tester.tap(find.text('Latest reply'));
      await tester.pump();
      await tester.pump();
      expect(position.extentAfter, lessThanOrEqualTo(1));
      expect(find.text('Latest reply'), findsNothing);
    },
  );
}
