import unittest

import chat_logic


class QuizLogicTests(unittest.TestCase):
    def test_single_word_academic_topics_are_not_smalltalk(self):
        for text in ("photosynthesis", "integration", "photosynthesis?"):
            with self.subTest(text=text):
                self.assertFalse(chat_logic.is_smalltalk(text))

    def test_greetings_and_short_replies_are_smalltalk(self):
        for text in ("hello", "thanks", "yes", "okay"):
            with self.subTest(text=text):
                self.assertTrue(chat_logic.is_smalltalk(text))

    def test_bare_greeting_typos_are_smalltalk_without_matching_topics(self):
        self.assertTrue(chat_logic.is_smalltalk("heloo"))
        self.assertTrue(chat_logic.is_smalltalk("heloo!"))
        self.assertFalse(chat_logic.is_smalltalk("heloo network protocols"))
        self.assertFalse(chat_logic.is_smalltalk("network"))

    def test_course_context_intent_is_recognized(self):
        for text in (
            "What's in my latest lecture slides?",
            "Explain slide 7",
            "Solve the practice questions",
        ):
            with self.subTest(text=text):
                self.assertTrue(chat_logic.needs_course_context(text))
        self.assertFalse(chat_logic.needs_course_context("What is a network protocol?"))

    def test_interactive_quiz_phrases_are_recognized(self):
        for text in (
            "Quiz me on probability",
            "Can you test me on chapter 4?",
            "Test my knowledge of biology",
            "Ask me questions about these slides",
            "Give me a quiz",
        ):
            with self.subTest(text=text):
                self.assertTrue(chat_logic.is_quiz_request(text))

    def test_quiz_topic_is_extracted_or_left_empty(self):
        self.assertEqual(chat_logic.quiz_topic("Quiz me on probability"), "probability")
        self.assertEqual(chat_logic.quiz_topic("Test my knowledge of biology"), "biology")
        self.assertEqual(chat_logic.quiz_topic("Quiz me"), "")

    def test_quiz_stop_requires_an_explicit_stop_phrase(self):
        self.assertTrue(chat_logic.is_quiz_stop("Stop the quiz"))
        self.assertTrue(chat_logic.is_quiz_stop("Please end quiz"))
        self.assertFalse(chat_logic.is_quiz_stop("Quiz me on photosynthesis"))

    def test_quiz_skip_phrases_are_detected(self):
        for text in ("I don't know", "I do not know", "no idea", "idk", "pass", "skip"):
            with self.subTest(text=text):
                self.assertTrue(chat_logic.is_quiz_skip(text))
        self.assertFalse(chat_logic.is_quiz_skip("I think the answer is blue"))


if __name__ == "__main__":
    unittest.main()
