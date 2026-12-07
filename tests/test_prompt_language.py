"""Check language selection, frozen job text, and legacy run contracts."""
import hashlib
import io
from contextlib import redirect_stderr
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pipeline as p
import task_stage as tasks
from prompt_templates import template
from test_pipeline import TemporaryDirectory


class PromptLanguageTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'passages.jsonl'
        p.write_rows(self.source, [{'sample_id': 'example', 'text': 'Test passage.'}])

    def test_localized_cascade_snapshots_and_pending_jobs(self):
        for genre in ('academic', 'fiction'):
            for language in ('en', 'zh'):
                run = self.root / (genre + language)
                protocol = p.prompt_settings(genre, language)
                checksum = p.sha(self.source.read_bytes().decode('utf-8'))
                protocol.update(policy=p.POLICY, source_sha256=checksum,
                                tokenizer_sha256=checksum, code_sha256={})
                p.write(run / 'protocol.json', protocol)
                with patch.object(p.input_data, 'SOURCE_FILE', self.source), \
                        patch.object(p, 'TOKENIZER', self.source), \
                        patch.object(p, 'template', side_effect=AssertionError('Live template access')):
                    self.assertEqual(p.verify_protocol(run), protocol)
                    for stage in p.PROMPTS:
                        groups = [{'candidate_id': 'fixture'}]
                        p.make_jobs(run, stage, groups)
                        saved = p.read(run / 'jobs' / stage / (stage + '_001.json'))
                        expected = template('cascade_' + stage, language) + '\n\n' + template(genre, language)
                        self.assertEqual(saved['prompt'], expected)
                        self.assertEqual(saved['prompt_sha256'], p.sha(expected))
                        self.assertEqual(saved['execution_rules'], p.EXECUTION_RULES[language])
                        self.assertEqual(p.stage_results(run, stage, require_all=False), {})
                    protocol['prompt_snapshot']['boundary'] += 'tampered'
                    p.write(run / 'protocol.json', protocol)
                    with self.assertRaisesRegex(AssertionError, 'Prompt changed'):
                        p.verify_protocol(run)

    def test_checkpoint_from_before_unused_chapter_reader_was_removed(self):
        compatibility = p.read(p.ROOT / 'tools/corpus_compatibility.json')['chapter_reader_cleanup']
        self.assertNotIn('chapter_structure.py', [path.name for path in p.corpus_code_files()])
        source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        protocol = p.prompt_settings('academic', 'en')
        protocol.update(policy=p.POLICY, source_sha256=source_hash, tokenizer_sha256=source_hash,
                        sampling={'mode': 'pools'}, code_sha256={
                            'pipeline.py': compatibility['previous_runners'][0],
                            'chapter_structure.py': compatibility['retired_module'][0]})
        run = self.root / 'previous-corpus'
        with patch.object(p.input_data, 'SOURCE_FILE', self.source), patch.object(p, 'TOKENIZER', self.source):
            p.write(run / 'protocol.json', protocol)
            self.assertEqual(p.verify_protocol(run), protocol)
            protocol['code_sha256']['chapter_structure.py'] = 'unknown'
            p.write(run / 'protocol.json', protocol)
            with self.assertRaisesRegex(AssertionError, 'Unknown chapter reader'):
                p.verify_protocol(run)

    def test_reserve_upgrade_only_accepts_known_code_and_preserves_checkpoint(self):
        prior = p.read(p.ROOT / 'tools/corpus_compatibility.json')['reserve_v2']
        run = self.root / 'reserve-upgrade'
        checksum = hashlib.sha256(self.source.read_bytes()).hexdigest()
        protocol = p.prompt_settings('fiction', 'zh')
        protocol.update(policy=p.POLICY, source_sha256=checksum, tokenizer_sha256=checksum,
                        sampling={'mode': 'reviewed', 'extraction_unit_ids': ['u1']})
        with patch.object(p.input_data, 'SOURCE_FILE', self.source), patch.object(p, 'TOKENIZER', self.source):
            for runner in prior['previous_runners']:
                for sampler in prior['previous_samplers']:
                    hashes = {'pipeline.py': runner, 'sampling.py': sampler}
                    protocol['code_sha256'] = hashes
                    p.write(run / 'protocol.json', protocol)
                    self.assertEqual(p.verify_protocol(run), protocol)
                    self.assertEqual(p.read(run / 'protocol.json'), protocol)
            for name in ('pipeline.py', 'sampling.py', 'input_data.py'):
                protocol['code_sha256'] = hashes | {name: 'unknown'}
                p.write(run / 'protocol.json', protocol)
                with self.assertRaisesRegex(AssertionError, 'Code changed'):
                    p.verify_protocol(run)

    def test_code_hashes_allow_checkout_line_endings_only(self):
        file = self.root / 'module.py'
        file.write_bytes(b'number = 1\r\n')
        windows = p.code_file_hashes(file)
        file.write_bytes(b'number = 1\n')
        self.assertEqual(p.code_file_hashes(file), windows)
        file.write_bytes(b'number = 2\n')
        self.assertTrue(windows.isdisjoint(p.code_file_hashes(file)))

    def test_legacy_corpus_template_and_code_scope(self):
        protocol = {'genre': 'fiction'}
        self.assertEqual(p.review_prompt(protocol, 'sentence'),
                         template('cascade_sentence', 'zh') + '\n\n' + template('fiction', 'zh'))
        files = {path.relative_to(p.ROOT).as_posix() for path in p.corpus_code_files()}
        self.assertTrue({'prompt_templates.py', 'input_data.py', 'tools/segmentation_split_toll/profile.json',
                         'tools/segmentation_split_toll/backend.py', 'tools/segmentation_project/segmenter.py'} <= files)
        self.assertFalse({'browse.py', 'task_stage.py', 'tools/build_prompt_catalog.py',
                          'tools/argument_aware/pipeline.py'} & files)

    def test_fiction_inherits_language_and_resumes_saved_prompt(self):
        corpus = self.root / 'corpus'
        p.write(corpus / 'protocol.json', {'genre': 'fiction', 'prompt_language': 'en'})
        run = self.root / 'tasks'
        tasks.main(['init', '--corpus-run', str(corpus), '--source', str(self.source), '--run', str(run)])
        manifest = tasks.load(run / 'manifest.json')
        self.assertEqual(manifest['prompt_language'], 'en')
        self.assertEqual(manifest['prompts'], {stage: template('fiction_' + stage, 'en')
                                             for stage in ('map', 'task', 'audit', 'write')})
        job = tasks.load(run / 'jobs/01-map.json')
        self.assertEqual(job['output_format'], tasks.OUTPUT_FORMAT['en'])
        with patch.object(tasks, 'template', side_effect=AssertionError('Live template access')):
            tasks.main(['next', '--run', str(run), '--prompt-language', 'en'])
            self.assertEqual(tasks.load(run / 'jobs/01-map.json'), job)
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            tasks.main(['next', '--run', str(run), '--prompt-language', 'zh'])

    def test_legacy_fiction_job_hashes_survive_resume(self):
        run = self.root / 'legacy'
        record = {'id': 'F001', 'source_key': ['example'], 'source': 'Legacy passage.',
                  'source_sha256': tasks.digest('Legacy passage.')}
        tasks.save(run / 'manifest.json', {
            'schema': 'apt_fiction_task_v1', 'records': [record], 'write': False,
            'prompts': {stage: 'Legacy ' + stage for stage in ('map', 'task', 'audit', 'write')}
        })
        job = {'stage': 'map', 'prompt': 'Legacy map', 'items': [{'id': 'F001', 'source': record['source']}],
               'output_path': str((run / 'responses/01-map.json').resolve()),
               'output_format': 'JSON object with input_hash copied from this job and results array, one entry per id.'}
        job['input_hash'] = tasks.digest(job)
        tasks.save(run / 'jobs/01-map.json', job)
        tasks.main(['next', '--run', str(run)])
        self.assertEqual(tasks.load(run / 'jobs/01-map.json'), job)

    def test_academic_wrapper_prefers_explicit_language_to_corpus(self):
        corpus = self.root / 'corpus'
        p.write(corpus / 'protocol.json', {'genre': 'academic', 'prompt_language': 'en',
                                           'model_path': str(self.root)})
        run = self.root / 'tasks'
        with patch.object(tasks.subprocess, 'run') as dispatch:
            tasks.main(['init', '--corpus-run', str(corpus), '--run', str(run), '--prompt-language', 'zh'])
        command = dispatch.call_args.args[0]
        self.assertEqual(command[command.index('--prompt-language') + 1], 'zh')
