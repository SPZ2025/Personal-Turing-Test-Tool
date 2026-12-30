"""Synthetic jobs check dispatch and archiving. No model approvals are used as data."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import pipeline as p
import workbench_engine
from test_pipeline import TemporaryDirectory


def story(i):
    # Two Markdown sections form one long input unit. Each has five natural paragraphs.
    def section(start):
        return '\r\n\r\n'.join(f'The door opened. Guest{i} found parcel{j}. ' +
                            ' '.join([f'word{i}x{j}'] * 154) + '.' for j in range(start, start + 5))
    return dict(scholar_id='a', document_id='d', document_title='Stories', unit_id=f'u{i}',
                unit_title=f'Story {i}', text='# Opening\r\n' + section(0) + '\r\n## Ending\r\n' + section(5))


def submit_fixture(run, stage):
    step = p.incremental.next_step(p, run)
    assert (step['action'], step['stage']) == ('agent_review', stage)
    for path in step['job_files']:
        job = p.read(path)
        results = []
        for group in job['groups']:
            item = dict(candidate_id=group['candidate_id'], input_hash=group['input_hash'], reason='Fixture')
            if stage == 'boundary':
                item['decision'] = 'keep'
            else:
                item['selected_ids'] = [s['candidate_id'] for s in group['segments'] if s['candidate_id']]
            results.append(item)
        p.write(job['output_path'], dict(results=results))


class FictionPipelineTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / 'source.jsonl'
        p.write_rows(self.source, [story(i) for i in range(6)])
        for obj, name, value in ((p.input_data, 'SOURCE_FILE', self.source), (p, 'TOKENIZER', self.source),
                                 (p, 'count', lambda text: len(text.split()))):
            mocked = patch.object(obj, name, value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_workbench_drives_whole_story_to_archive_without_paragraph_jobs(self):
        for language in ('en', 'zh'):
            with self.subTest(language=language):
                run = self.root / language
                config = dict(author='a', genre='fiction', prompt_language=language,
                              sampling_policy=p.sampling.DENSITY, mode='reviewed')
                drive = workbench_engine._drive_corpus
                self.assertEqual(drive(p, run, config), 'waiting_review')
                protocol = p.verify_protocol(run)
                self.assertEqual(protocol['prompt_snapshot']['boundary'], p.template('fiction_boundary', language))
                self.assertEqual(protocol['sampling']['extraction_chapters'], 2)
                submit_fixture(run, 'boundary')
                self.assertEqual(drive(p, run, config), 'waiting_review')
                self.assertFalse((run / 'jobs' / 'paragraph').exists())
                self.assertFalse((run / 'paragraph_options.jsonl').exists())
                passage, = p.rows(run / 'passages.jsonl')
                self.assertEqual(passage['token_count'], 1600)
                self.assertNotIn('#', passage['text'])
                self.assertEqual(len(passage['section_ids']), 2)
                target, = p.rows(run / 'paragraphs.jsonl')
                question, = p.rows(run / 'paragraph_questions.jsonl')
                self.assertEqual(set(question), {'sample_id', 'masked_context'})
                self.assertEqual(question['sample_id'], target['sample_id'])
                self.assertNotIn(target['text'], question['masked_context'])
                self.assertEqual(question['masked_context'].replace('[MASK]', target['text']), target['context'])
                self.assertNotEqual(target['unit_id'], passage['unit_id'])
                self.assertEqual(target['context_token_count'], 800)
                self.assertNotIn('paragraph_review', target)
                self.assertEqual(p.read(run / 'paragraph_selection.json')['options_reviewed'], 0)
                for candidate in p.rows(run / 'sentence_candidates.jsonl'):
                    self.assertNotEqual(candidate['unit_id'], passage['unit_id'])
                    self.assertFalse(p.overlap(candidate['paragraph_source_spans'], target['context_source_spans']))
                submit_fixture(run, 'sentence')
                self.assertEqual(drive(p, run, config), 'completed')
                self.assertTrue(workbench_engine._archive_complete(run))
                self.assertEqual(p.incremental.next_step(p, run)['action'], 'complete')
                with ZipFile(run / 'cascade_dataset.zip') as archive:
                    self.assertEqual(archive.read('audit/paragraph.jsonl'), b'')
                    self.assertIn('paragraph_contexts.jsonl', archive.namelist())
                    self.assertIn('paragraph_questions.jsonl', archive.namelist())
                self.assertEqual(p.read(run / 'sampling_report.json')['shortfall'],
                                 {'passages': 0, 'paragraphs': 0, 'sentences': 0})
                self.assertEqual(len(p.rows(run / 'training_reserve.jsonl')), 4)

    def test_single_unit_shortfall_and_independent_preview(self):
        p.write_rows(self.source, [story(0)])
        run = self.root / 'one'
        p.prepare(run, 'a', 'fiction')
        p.boundary_jobs(run)
        submit_fixture(run, 'boundary')
        p.select_passages(run)
        self.assertEqual(p.incremental.next_step(p, run), {'action': 'run_stage', 'stage': 'select-paragraphs'})
        p.paragraph_jobs(run)
        self.assertEqual(p.rows(run / 'paragraphs.jsonl'), [])
        self.assertEqual(p.read(run / 'paragraph_selection.json')['shortfall'], 1)
        p.sentence_jobs(run)
        self.assertEqual(p.incremental.next_step(p, run)['stage'], 'finalize')
        p.finalize(run)
        p.export_pools(run)
        preview, = p.rows(run / 'pools' / 'paragraphs.jsonl')
        question, = p.rows(run / 'pools' / 'paragraph_questions.jsonl')
        self.assertEqual(question['sample_id'], preview['sample_id'])
        self.assertTrue(preview['complete_natural_paragraph'])
        self.assertEqual(preview['context_token_count'], 800)
        self.assertEqual(p.read(run / 'sampling_report.json')['selected']['paragraphs'], 0)

    def test_legacy_fiction_checkpoint_keeps_review_and_rejects_unknown_code(self):
        run = self.root / 'legacy'
        old = p.read(p.ROOT / 'tools/corpus_compatibility.json')['fiction_sampling']
        checksum = p.sha(self.source.read_bytes().decode())
        saved = dict(p.prompt_settings('fiction', 'en'), policy=p.POLICY,
                     source_sha256=checksum, tokenizer_sha256=checksum,
                     code_sha256={k: item['previous'][0] for k, item in old.items()},
                     sampling={'mode': 'reviewed'})
        p.write(run / 'protocol.json', saved)
        self.assertEqual(p.verify_protocol(run), saved)
        (run / 'jobs' / 'boundary').mkdir(parents=True)
        p.write_rows(run / 'passages.jsonl', [])
        self.assertEqual(p.incremental.next_step(p, run)['stage'], 'paragraph-jobs')
        saved['code_sha256']['sampling.py'] = 'unrecognized'
        p.write(run / 'protocol.json', saved)
        with self.assertRaisesRegex(AssertionError, 'Code changed'):
            p.verify_protocol(run)
