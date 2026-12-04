from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from test_pipeline import TemporaryDirectory
from tools.argument_aware import pipeline as academic


class AcademicPromptTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root/'passages.jsonl'
        academic.jsonl(self.source, [{'sample_id': 'source', 'text': 'Synthetic source.'}])
        self.tokenizer = self.root/'tokenizer.json'
        self.tokenizer.write_text('{}', encoding='utf-8')

    def init(self, name, **settings):
        run = self.root/name
        with patch.object(academic, 'token_count', return_value=2):
            academic.init_run(self.source, run, tokenizer=self.tokenizer, **settings)
        return run

    def test_language_selects_and_freezes_all_stages_and_contract(self):
        for language, settings in [('en', {}), ('zh', {'prompt_language': 'zh'})]:
            with self.subTest(language=language):
                run = self.init(language, **settings)
                manifest = academic.read(run/'manifest.json')
                self.assertEqual(manifest['prompt_language'], language)
                for stage in academic.STAGES:
                    relative = academic.prompt_path(language, stage)
                    frozen = run/'protocol'/relative
                    self.assertEqual(frozen.read_bytes(), (academic.ROOT/relative).read_bytes())
                    self.assertEqual(manifest['protocol_files'][relative.as_posix()], academic.file_sha(frozen))
                job = academic.next_job(run)
                self.assertEqual(job, academic.next_job(run))
                packet = academic.read(job['job_path'])
                self.assertEqual(packet['prompt_language'], language)
                self.assertEqual(packet['prompt'], (academic.ROOT/academic.prompt_path(language, 'analyze')).read_text(encoding='utf-8'))
                self.assertEqual(packet['response_contract'], academic.RESPONSE_CONTRACT[language])

    def test_unicode_paragraphs_are_bound_verbatim_and_all_lengths_are_equal(self):
        text = 'Observations are incomplete.\u2028The sample covers a single week.'
        academic.jsonl(self.source, [{'sample_id':'source', 'text':text}])
        run = self.init('tasks')
        source, = academic.rows(run/'private/sources.jsonl')
        self.assertIsNone(source['length_note'])
        self.assertEqual(source['token_count'], 2)
        job = academic.read(academic.next_job(run)['job_path'])
        self.assertEqual(job['payload']['source_text'], text)

    def test_previous_version_requires_its_known_frozen_runner(self):
        run = self.init('tasks')
        manifest = academic.read(run/'manifest.json')
        academic.write(run/'manifest.json', manifest | {'version':'argument_aware_pipeline_1.2'})
        with self.assertRaisesRegex(ValueError, 'Runner changed'):
            academic.next_job(run)

    def test_mismatched_language_and_changed_frozen_prompt_rejected(self):
        run = self.init('tasks', prompt_language='zh')
        path = run/'manifest.json'
        manifest = academic.read(path)
        academic.write(path, manifest | {'prompt_language': 'en'})
        with self.assertRaisesRegex(ValueError, 'inventory'):
            academic.next_job(run)
        academic.write(path, manifest)
        packet_path = academic.next_job(run)['job_path']
        packet = academic.read(packet_path)
        (run/'protocol'/academic.prompt_path('zh', 'analyze')).write_text('Edited.', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'protocol changed'):
            academic.submit(run, packet['job_id'], self.root/'irrelevant', 'actor', 'model')

    def test_issued_packet_verified_on_resume_and_submit(self):
        run = self.init('tasks')
        path = Path(academic.next_job(run)['job_path'])
        packet = academic.read(path)
        academic.write(path, packet | {'prompt': 'Changed since issue.'})
        with self.assertRaisesRegex(ValueError, 'Issued packet changed'):
            academic.next_job(run)
        with self.assertRaisesRegex(ValueError, 'Issued packet changed'):
            academic.submit(run, packet['job_id'], self.root/'irrelevant', 'actor', 'model')

    def test_invalid_language_fails_before_writing_files(self):
        with self.assertRaisesRegex(ValueError, 'language'):
            self.init('tasks', prompt_language='fr')
        self.assertFalse((self.root/'tasks').exists())
