import unittest

from paperlab.domain import CRITERIA
from paperlab.reading import (
    APPLICATION_CHECKLIST,
    CORPUS_SUGGESTIONS_BY_MODE,
    PASS_GROUPS,
    READING_MODES,
    SUGGESTIONS_BY_MODE,
    pass_label_for_criterion,
)


class ReadingFrameworkTest(unittest.TestCase):
    def test_passes_cover_all_summary_criteria(self):
        covered = [key for _, _, keys in PASS_GROUPS for key in keys]
        self.assertEqual(covered, [item.key for item in CRITERIA])
        self.assertEqual(set(READING_MODES), set(SUGGESTIONS_BY_MODE))
        self.assertEqual(set(READING_MODES), set(CORPUS_SUGGESTIONS_BY_MODE))
        self.assertGreaterEqual(len(APPLICATION_CHECKLIST), 5)
        self.assertEqual(pass_label_for_criterion("applicability"), "Lượt 3 · Điều kiện áp dụng")


if __name__ == "__main__":
    unittest.main()
