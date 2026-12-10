import unittest
from types import SimpleNamespace

import indexer


class IndexerTests(unittest.TestCase):
    def test_unchanged_successful_file_is_skipped(self):
        stat = SimpleNamespace(st_mtime=12.5, st_size=128)
        old = (12.5, 128, "ok")

        self.assertTrue(indexer._unchanged_file(old, stat))

    def test_unchanged_failed_file_is_retried(self):
        stat = SimpleNamespace(st_mtime=12.5, st_size=128)
        old = (12.5, 128, "error")

        self.assertFalse(indexer._unchanged_file(old, stat))

    def test_changed_file_is_reindexed(self):
        stat = SimpleNamespace(st_mtime=12.5, st_size=128)
        old = (12.5, 127, "ok")

        self.assertFalse(indexer._unchanged_file(old, stat))


if __name__ == "__main__":
    unittest.main()
