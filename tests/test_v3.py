"""Synthetic mechanics checks, not semantic quality evidence."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from test_incremental import IncrementalFixture
import pipeline as p
import sentence_gate as gate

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


class EntropyTests(TestCase):
    def test_complete_link_and_entropy(self):
        matrix = np.eye(4)
        matrix[0, 3] = matrix[3, 0] = .9047
        matrix[0, 1] = matrix[1, 0] = .8195
        matrix[1, 3] = matrix[3, 1] = .7949
        result = gate.cluster_entropy(matrix, .20)
        self.assertEqual(result['sizes'], [2, 1, 1])
        self.assertAlmostEqual(result['entropy'], .75)
        self.assertAlmostEqual(gate.cluster_entropy(np.ones((4, 4)), .20)['entropy'], 0)

    def test_repeated_target_uses_coordinates(self):
        row = {'text': 'Same.', 'paragraph': 'Same. Same.', 'source_spans': [[6, 11]], 'paragraph_source_spans': [[0, 11]]}
        self.assertEqual(gate.masked_input(p, row), ('Same. ', ''))

    def test_low_entropy_cannot_override_failed_quality(self):
        assessment = {'checks': dict.fromkeys(gate.CRITERIA, True), 'core_meaning': 'fixture', 'function': 'fixture', 'reason': 'fixture'}
        assessment['checks']['stylistic_freedom'] = False
        review = {'candidate_id': 'g', 'input_hash': 'x', 'selected_ids': ['s'], 'reason': 'fixture', 'assessments': {'s': assessment}}
        with self.assertRaises(AssertionError):
            gate.validate_review(review, {'probe_evidence': {'s': {'valid': True}}})


class BlindWorkflowTests(IncrementalFixture):
    def test_no_context_spends_no_probe_calls_and_has_no_entropy(self):
        self.protocol.update(sentence_mode='blind_probe_v1')
        from test_pipeline import target
        p.write_rows(self.run / 'chapters.jsonl', [target('A solitary claim.')])
        p.write_rows(self.run / 'paragraphs.jsonl', [])
        p.sentence_jobs(self.run)
        self.assertEqual(list((self.run / 'jobs/sentence_probe').glob('*.json')), [])
        record = p.read(next((self.run / 'probe_cache').glob('*.json')))
        self.assertEqual(record['status'], 'no_context')
        self.assertIsNone(record['similarity'])
        self.assertEqual(record['threshold_results'], [])

    def test_empty_pool_creates_terminal_stage(self):
        self.protocol.update(sentence_mode='blind_probe_v1')
        p.write_rows(self.run / 'sentence_candidates.jsonl', [])
        p.write_rows(self.run / 'paragraphs.jsonl', [])
        p.sentence_jobs(self.run)
        self.assertTrue((self.run / 'jobs/sentence').exists())
        self.assertTrue(p.incremental.sentence_progress(p, self.run)['complete'])

    def test_probe_dispatch_resume_review_and_export(self):
        self.protocol.update(sentence_mode='blind_probe_v1', sentence_embedding_path=None)
        source = 'First supported claim. Second supported claim. Final supported claim.'
        from test_pipeline import target
        p.write_rows(self.run / 'chapters.jsonl', [target(source)])
        p.write_rows(self.run / 'paragraphs.jsonl', [])
        p.sentence_jobs(self.run)
        paths = sorted((self.run / 'jobs/sentence_probe').glob('*.json'))
        self.assertEqual(len(paths), 12)
        for path in paths:
            job = p.read(path)
            self.assertNotIn('real_sentence', job)
            self.assertNotIn('probe_evidence', job)
            p.write(job['output_path'], {'candidate_id': job['candidate_id'], 'input_hash': job['input_hash'],
                                       'text': 'A synthetic supported completion.', 'status': 'ok', 'actor': job['job_id'], 'model': 'synthetic'})
        self.assertEqual(gate.pending_action(p, self.run)['stage'], 'sentence-jobs')
        with patch.object(gate, 'similarities', return_value=np.ones((4, 4)).tolist()):
            p.sentence_jobs(self.run)
        self.assertIsNone(gate.pending_action(p, self.run))
        job = p.read(next((self.run / 'jobs/sentence').glob('*.json')))
        results = []
        for group in job['groups']:
            ids = list(group['probe_evidence'])
            results.append({'candidate_id': group['candidate_id'], 'input_hash': group['input_hash'], 'selected_ids': ids, 'reason': 'Synthetic',
                            'assessments': {sid: {'checks': dict.fromkeys(gate.CRITERIA, True), 'core_meaning': 'Synthetic', 'function': 'Synthetic', 'reason': 'Synthetic'} for sid in ids}})
        p.write(job['output_path'], {'results': results})
        self.assertEqual(len(p.incremental.sentence_progress(p, self.run)['chosen']), 3)
        gate.export_audit(p, self.run)
        self.assertEqual(len(p.rows(self.run / 'audit/sentence_probes.jsonl')), 3)

    def test_partial_dispatch_recovers(self):
        self.protocol.update(sentence_mode='blind_probe_v1')
        from test_pipeline import target
        p.write_rows(self.run / 'chapters.jsonl', [target('A claim. Another claim.')])
        p.write_rows(self.run / 'paragraphs.jsonl', [])
        p.sentence_jobs(self.run)
        path = next((self.run / 'jobs/sentence_probe').glob('*.json'))
        saved = path.read_bytes()
        path.unlink()
        p.sentence_jobs(self.run)
        self.assertEqual(path.read_bytes(), saved)
