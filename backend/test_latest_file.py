import unittest

import chat_logic

FILES = [
    ("C:/d/Old Lecture.pptx", "Old Lecture.pptx"),
    ("C:/d/New Lecture.pptx", "New Lecture.pptx"),
    ("C:/d/Lab Report.docx", "Lab Report.docx"),
    ("C:/d/Notes.pdf", "Notes.pdf"),
]
MTIMES = {
    "C:/d/Old Lecture.pptx": 100,
    "C:/d/New Lecture.pptx": 300,
    "C:/d/Lab Report.docx": 500,
    "C:/d/Notes.pdf": 200,
}


def fake_mtime(path):
    if path not in MTIMES:
        raise OSError(path)
    return MTIMES[path]


class LatestFileTests(unittest.TestCase):
    def test_latest_phrases_are_detected(self):
        for text in (
            "What's in my latest lecture slides?",
            "summarize the newest pdf",
            "explain my most recent lecture",
            "go through the last lecture",
            "the new slides",
            "the file I just downloaded",
            "most recently added file",
        ):
            with self.subTest(text=text):
                self.assertTrue(chat_logic.wants_latest(text))

    def test_unrelated_phrases_are_not_latest(self):
        for text in (
            "explain the last slide",
            "what's new in lecture 5",
            "explain slide 7",
            "what is the latest version of TCP",
            "hello",
        ):
            with self.subTest(text=text):
                self.assertFalse(chat_logic.wants_latest(text))

    def test_slides_prefer_pptx_and_pdf(self):
        path = chat_logic.latest_file("my latest slides", FILES, mtime=fake_mtime)
        self.assertEqual(path, "C:/d/New Lecture.pptx")

    def test_pdf_means_pdf_only(self):
        path = chat_logic.latest_file("latest pdf", FILES, mtime=fake_mtime)
        self.assertEqual(path, "C:/d/Notes.pdf")

    def test_generic_file_picks_any_newest(self):
        path = chat_logic.latest_file("my latest file", FILES, mtime=fake_mtime)
        self.assertEqual(path, "C:/d/Lab Report.docx")

    def test_missing_files_are_skipped(self):
        files = FILES + [("C:/d/Gone.pptx", "Gone.pptx")]
        path = chat_logic.latest_file("latest slides", files, mtime=fake_mtime)
        self.assertEqual(path, "C:/d/New Lecture.pptx")

    def test_no_matching_type_returns_none(self):
        files = [("C:/d/Lab Report.docx", "Lab Report.docx")]
        self.assertIsNone(chat_logic.latest_file("latest pdf", files, mtime=fake_mtime))

    def test_explain_my_lecture_is_an_overview(self):
        self.assertTrue(chat_logic.is_overview("explain my latest lecture"))


if __name__ == "__main__":
    unittest.main()
