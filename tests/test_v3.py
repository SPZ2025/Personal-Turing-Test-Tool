"""Synthetic mechanics checks, not semantic quality evidence."""
import sys
from unittest import TestCase
import numpy as np
import pipeline as p

sys.path.insert(0, str(p.ROOT / 'tools'))
from segmentation_project.segmenter import LargeTextSegmenter, refine_offsets
from segmentation_project.algorithm import partition


class Backend:
    def count(self, text):
        return len(text.split())

    def count_many(self, texts):
        return [self.count(text) for text in texts]

    def encode(self, texts):
        return np.ones((len(texts), 3)) / np.sqrt(3)


class PassageTests(TestCase):
    def test_target_length_objective(self):
        solution = partition(np.ones((4, 3)), lambda end, starts: (end - starts) * 400)
        self.assertEqual(solution.cuts, (2,))

    def test_1100_exception_is_preserved(self):
        text = ' '.join(['word'] * 1100) + '.'
        result = LargeTextSegmenter(backend=Backend()).segment(text)
        self.assertEqual(''.join(f.text for f in result.fragments), text)
        self.assertEqual(len(result.fragments), 1)

    def test_refinement_uses_complete_sentences(self):
        text = 'Mr. Smith paid 2.5 pounds. Another claim follows.'
        cuts = refine_offsets(text, [0, len(text)], Backend())
        self.assertEqual(cuts, [0, 26, len(text)])

    def test_overlong_unbroken_sentence_is_not_cut_at_characters(self):
        text = ' '.join(['word'] * 1300) + '.'
        with self.assertRaises(ValueError):
            LargeTextSegmenter(backend=Backend()).segment(text)
