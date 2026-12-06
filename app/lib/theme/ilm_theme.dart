import 'package:flutter/material.dart';

class IlmColors {
  static const navy = Color(0xFF0E1530);
  static const navy2 = Color(0xFF1B2A5B);
  static const slate = Color(0xFF4B5675);
  static const muted = Color(0xFF8A94AB);
  static const line = Color(0xFFDCE2F0);
  static const line2 = Color(0xFFE8ECF5);
  static const blue = Color(0xFF3B5BFF);
  static const blueSoft = Color(0xFFDDE4FF);
  static const teal = Color(0xFF0EA5A0);
  static const amber = Color(0xFFF5A524);
  static const amberSoft = Color(0xFFFFF7E9);
  static const red = Color(0xFFB23A48);
  static const card = Color(0xFFFFFFFF);
  static const canvas = Color(0xFFF6F7F9);
  static const codeBg = Color(0xFFF1F4FB);
  static const quoteBg = Color(0xFFF3FAFA);
}

ThemeData buildIlmTheme() {
  return ThemeData(
    useMaterial3: true,
    colorScheme: ColorScheme.fromSeed(
      seedColor: IlmColors.blue,
      primary: IlmColors.blue,
      surface: IlmColors.card,
    ),
    scaffoldBackgroundColor: IlmColors.canvas,
    textTheme: const TextTheme(
      bodyMedium: TextStyle(
        color: IlmColors.navy,
        fontSize: 14.5,
        height: 1.55,
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: IlmColors.navy,
      contentTextStyle: const TextStyle(color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
    ),
  );
}
