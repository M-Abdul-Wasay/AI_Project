import 'package:flutter/material.dart';
import 'package:app/screen/chat_screen.dart';
import 'package:app/theme/ilm_theme.dart';
import 'package:app/widgets/expandable_corner_widget.dart';

Future<void> main() async {
  await IlmWindow.setup(
    width: 420,
    height: 600,
    alwaysOnTop: true,
    skipTaskbar: false,
  );

  runApp(const IlmCornerApp());
}

class IlmCornerApp extends StatelessWidget {
  const IlmCornerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: buildIlmTheme(),
      home: const Scaffold(
        backgroundColor: Colors.transparent,
        body: ExpandableCornerWidget(
          title: 'Ilm',
          expandedWidth: 420,
          expandedHeight: 600,
          child: ChatScreen(),
        ),
      ),
    );
  }
}
