import 'package:flutter/material.dart';
import 'package:screen_retriever/screen_retriever.dart';
import 'package:window_manager/window_manager.dart';
import 'package:app/screen/chat_screen.dart';
import 'package:app/theme/ilm_theme.dart';
import 'package:app/widgets/expandable_corner_widget.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await windowManager.ensureInitialized();

  const collapsedSize = Size(64, 64);
  final display = await screenRetriever.getPrimaryDisplay();
  final topRight = Offset(display.size.width - collapsedSize.width - 16, 16);

  const windowOptions = WindowOptions(
    size: collapsedSize,
    alwaysOnTop: true,
    backgroundColor: Colors.transparent,
    skipTaskbar: false,
    titleBarStyle: TitleBarStyle.hidden,
    windowButtonVisibility: false,
  );

  await windowManager.waitUntilReadyToShow(windowOptions, () async {
    await windowManager.setAsFrameless();
    await windowManager.setResizable(false);
    await windowManager.setPosition(topRight);
    await windowManager.show();
  });

  runApp(const IlmApp());
}

class IlmApp extends StatelessWidget {
  const IlmApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Ilm',
      debugShowCheckedModeBanner: false,
      theme: buildIlmTheme(),
      home: const Scaffold(
        backgroundColor: Colors.transparent,
        body: ExpandableCornerWidget(
          title: 'Ilm',
          child: ChatScreen(),
        ),
      ),
    );
  }
}