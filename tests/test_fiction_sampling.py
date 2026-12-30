"""Fiction fill-ins use the original paragraph boundaries without a review stage."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pipeline as engine
from fiction_sampling import sample_paragraphs
from test_pipeline import TemporaryDirectory


def section(uid, lengths, book='book', offset=0):
    text = '\r\n\r\n'.join(
        (' '.join([f'{uid}-{i}'] * length) if isinstance(length, int) else length)
        for i, length in enumerate(lengths))
    return dict(unit_id=uid, document_id=book, chapter_id=f'{uid}@{offset}',
                scholar_id='writer', chapter_title=uid, text=text,
                source_spans=[[offset, offset + len(text)]])


class FictionSamplingTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run = Path(folder.name)
        counter = patch.object(engine, 'count', side_effect=lambda text: len(text.split()))
        counter.start()
        self.addCleanup(counter.stop)

    def test_frozen_disjoint_windows_preserve_tail_and_roundtrip(self):
        chapter = section('a', [140] * 10, offset=23)
        engine.write_rows(self.run / 'chapters.jsonl', [chapter])
        eligible = set()
        for seed in range(25):
            parents, selected = sample_paragraphs(engine, self.run, [], None, seed)
            self.assertEqual(len(selected), 2)
            self.assertEqual([r['token_count'] for r in parents], [700, 700])
            self.assertFalse(engine.overlap(*[p['source_spans'] for p in parents]))
            for parent, row in zip(parents, selected):
                self.assertEqual(row['passage_id'], parent['candidate_id'])
                source = ' ' * 23 + chapter['text']
                self.assertEqual(engine.restore(source, row['source_spans']), row['text'])
                self.assertEqual(engine.restore(source, row['context_source_spans']), row['context'])
                self.assertEqual(row['context'], parent['text'])
                self.assertEqual(row['semantic_review'], 'unreviewed')
                self.assertNotIn('paragraph_review', row)
                self.assertGreaterEqual(min(row['before_tokens'], row['after_tokens']), 100)
                eligible.add(row['block_id'])
        self.assertEqual(eligible, {f'NB{i:05d}' for i in (2, 3, 4, 7, 8, 9)})
        self.assertFalse((self.run / 'jobs').exists())

    def test_round_robin_exclusions_budget_and_seed(self):
        chapters = [section('a', [160] * 10), section('b', [160] * 5),
                    section('c', [160] * 5, 'other'), section('taken', [160] * 5)]
        engine.write_rows(self.run / 'chapters.jsonl', chapters)
        excluded = [chapters[-1]]
        sample = sample_paragraphs(engine, self.run, excluded, 2, 70)
        self.assertEqual(sample, sample_paragraphs(engine, self.run, excluded, 2, 70))
        self.assertEqual({r['document_id'] for r in sample[1]}, {'book', 'other'})
        _, all_rows = sample_paragraphs(engine, self.run, excluded, 20, 70)
        self.assertEqual(len(all_rows), 4)
        self.assertEqual({r['unit_id'] for r in all_rows[:3]}, {'a', 'b', 'c'})
        self.assertEqual(all_rows[:2], sample[1])
        self.assertEqual(sample_paragraphs(engine, self.run, excluded, 0, 70), ([], []))

    def test_no_partial_target_or_crossing_scene_or_section(self):
        chapters = [section('short', [100, 150, 300]),
                    section('too_long', [250, 300, 250]),
                    section('edge', [99, 140, 370]),
                    section('right', [370, 140, 99]),
                    section('m', [220, 130, '* * *', 180, 280]),
                    section('n', [220, 130, '第二章', 180, 280]),
                    section('split', [250, 140]), section('split', [160, 240], offset=9000)]
        engine.write_rows(self.run / 'chapters.jsonl', chapters)
        self.assertEqual(sample_paragraphs(engine, self.run, [], None, 0), ([], []))

    def test_dialogue_allowed_and_answer_leakage_blocked(self):
        quote = '“他' + ' 说' * 198 + ' 。”'
        material = ' '.join(['scene'] * 150)
        chapters = [section('one', [230, quote, 230]), section('two', [210, quote, 220]),
                    section('three', [210, material, 220]),
                    section('four', [210, 120, 250, material])]
        engine.write_rows(self.run / 'chapters.jsonl', chapters)
        _, rows = sample_paragraphs(engine, self.run, [dict(unit_id='other', text=material)], None, 7)
        self.assertEqual([row['text'] for row in rows], [quote])
        self.assertEqual(sample_paragraphs(engine, self.run, [
            dict(unit_id='other', text='earlier ' + quote), dict(unit_id='p', text=material)
        ], None, 7), ([], []))
