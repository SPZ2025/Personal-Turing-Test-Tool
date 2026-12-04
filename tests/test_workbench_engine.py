"""Private temporary fixtures test transport and validation, never live reviews."""
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from unittest import TestCase

from tokenizers import Tokenizer, models, pre_tokenizers

import pipeline as cascade
import workbench_engine as engine
from test_pipeline import TemporaryDirectory


class EngineAdapterTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run = self.root/'native'
        self.model = self.root/'model'
        self.model.mkdir()
        tokenizer = Tokenizer(models.WordLevel({'[UNK]': 0}, unk_token='[UNK]'))
        tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
        tokenizer.save(str(self.model/'tokenizer.json'))
        self.source = self.root/'passages.jsonl'
        self.source.write_text(json.dumps({'sample_id': 'test', 'text': 'Private test text.'}), encoding='utf-8')

    def task_config(self, genre):
        return dict(kind='tasks', genre=genre, prompt_language='en', write=False, limit=1)

    def drive(self, conf):
        return engine.drive(conf, self.run, self.source, self.model)

    def test_academic_rejects_bad_schema_without_recording_rejection(self):
        conf = self.task_config('academic')
        self.assertEqual(self.drive(conf), 'waiting_review')
        job, = engine.jobs(conf, self.run)
        self.assertNotIn('output_path', job['packet'])
        native_state = self.run/'private/state.json'
        before = native_state.read_bytes()
        response = {'input_hash': job['packet']['input_hash'], 'job_id': job['id'], 'result': {}}
        envelope = dict(actor='test-context', model='test-fixture', response=response)
        with self.assertRaises(ValueError):
            engine.submit(conf, self.run, job['id'], envelope)
        self.assertEqual(native_state.read_bytes(), before)
        self.assertFalse((self.run/'private/rejected').exists())
        response['result'] = {'eligibility': {'status': 'ineligible', 'reason': 'fixture'}, 'argument_map': None}
        engine.submit(conf, self.run, job['id'], envelope)
        self.assertEqual(self.drive(conf), 'completed')
        self.assertEqual(engine.jobs(conf, self.run), [])
        receipt = cascade.read(self.run/'private/receipts'/(job['id'] + '.json'))
        self.assertEqual(receipt['actor'], 'test-context')
        self.assertEqual((self.run/'outputs/tasks.jsonl').read_bytes(), b'')

    def test_fiction_rejects_changed_hash_and_resumes_after_acceptance(self):
        conf = self.task_config('fiction')
        self.assertEqual(self.drive(conf), 'waiting_review')
        job, = engine.jobs(conf, self.run)
        self.assertNotIn('output_path', job['packet'])
        result = [{'id': 'F001', 'eligible': False, 'map': 'fixture'}]
        with self.assertRaises(ValueError):
            engine.submit(conf, self.run, job['id'], dict(input_hash='stale', results=result))
        self.assertEqual(engine.jobs(conf, self.run), [job])
        engine.submit(conf, self.run, job['id'], dict(input_hash=job['packet']['input_hash'], results=result))
        self.assertEqual(self.drive(conf), 'completed')
        self.assertEqual(cascade.read(self.run/'failures.json'), {'F001': 'ineligible'})

    def prepare_protocol(self):
        tokenizer = self.model/'tokenizer.json'
        cascade.write(self.run/'protocol.json', {
            **cascade.prompt_settings('fiction', 'en'), 'author': 'test', 'sentence_target': 1,
            'source_path': str(self.source), 'model_path': str(self.model), 'policy': cascade.POLICY,
            'code_sha256': {}, 'source_sha256': sha256(self.source.read_bytes()).hexdigest(),
            'tokenizer_sha256': sha256(tokenizer.read_bytes()).hexdigest(),
        })
        return dict(kind='corpus', author='test', genre='fiction', prompt_language='en',
                    sentence_target=1, mode='reviewed')

    def test_corpus_stages_and_validates_private_response_before_commit(self):
        # Start at a prepared boundary assignment. It uses the real native
        # protocol and hashes without needing a segmentation model in CI.
        conf = self.prepare_protocol()
        cascade.make_jobs(self.run, 'boundary', [{'candidate_id': 'test-candidate'}])
        job, = engine.jobs(conf, self.run)
        packet = job['packet']
        self.assertNotIn('output_path', packet)
        self.assertNotIn(str(self.run), json.dumps(packet))
        group, = packet['groups']
        row = dict(candidate_id=group['candidate_id'], input_hash=group['input_hash'], reason='fixture')
        with self.assertRaises(ValueError):
            engine.submit(conf, self.run, job['id'], {'results': [dict(row, decision='unknown')]})
        self.assertEqual(engine.jobs(conf, self.run), [job])
        engine.submit(conf, self.run, job['id'], {'results': [dict(row, decision='drop')]})
        self.assertEqual(engine.jobs(conf, self.run), [])

    def test_partial_exports_and_truncated_archive_recover(self):
        self.source.write_text(json.dumps(dict(scholar_id='test', document_id='d', document_title='D',
                                               unit_id='u', unit_title='U', text='Short fixture.')), encoding='utf-8')
        conf = self.prepare_protocol()
        for name in ('split_status.jsonl', 'chapters.jsonl', 'passage_partition.jsonl'):
            cascade.write_rows(self.run/name, [])
        pool = self.run/'pools'
        pool.mkdir()
        (pool/'passages.jsonl').write_bytes(b'partial')
        self.assertEqual(self.drive(dict(conf, mode='pools')), 'completed')
        for name in ('passages.jsonl', 'paragraphs.jsonl', 'sentences.jsonl'):
            self.assertEqual((pool/name).read_bytes(), b'')
        self.assertEqual(self.drive(conf), 'completed')
        archive = self.run/'cascade_dataset.zip'
        archive.write_bytes(b'partial')
        self.assertEqual(self.drive(conf), 'completed')
        self.assertTrue(engine._archive_complete(self.run))
        saved, = self.run.glob('cascade_dataset.zip.interrupted-*')
        self.assertEqual(saved.read_bytes(), b'partial')

    def test_paragraph_answer_from_over_quota_passage_is_accepted(self):
        conf = self.prepare_protocol()
        body = ' '.join(['detail'] * 110)
        before, after = 'Opening.\n', '\nClosing.'
        context = before + body + after
        parent = dict(candidate_id='CP2', boundary_review={'decision': 'keep'}, pool_reason='over_quota',
                      text=context, clean_start=0, clean_end=len(context), source_spans=[[0, len(context)]])
        option = dict(option_id='PQ2', passage_id='CP2', text=body, token_count=110,
                      complete_natural_paragraph=True, clean_start=len(before), clean_end=len(before)+len(body),
                      source_spans=[[len(before), len(before) + len(body)]])
        cascade.write_rows(self.run/'remaining_passages.jsonl', [parent])
        cascade.write_rows(self.run/'paragraph_options.jsonl', [option])
        group = dict(candidate_id='PQ2', passage_id='CP2', text=body, before=before, after=after,
                     token_count=110, kind='whole')
        cascade.make_jobs(self.run, 'paragraph', [group])
        job, = engine.jobs(conf, self.run)
        answer = dict(candidate_id='PQ2', input_hash=group['input_hash'], decision='keep', reason='fixture')
        engine.submit(conf, self.run, job['id'], {'results': [answer]})
        self.assertEqual(engine.jobs(conf, self.run), [])

    def test_surviving_worker_serializes_another_process(self):
        command = ('import sys; from pathlib import Path; import workbench_engine as e; '
                   'print("started",flush=True)\nwith e._worker_lock(Path(sys.argv[1])): print("acquired")')
        process = None
        try:
            with engine._worker_lock(self.run):
                process = subprocess.Popen([sys.executable, '-B', '-c', command, str(self.run)],
                                           stdout=subprocess.PIPE, text=True, cwd=engine.ROOT)
                self.assertEqual(process.stdout.readline().strip(), 'started')
                with self.assertRaises(subprocess.TimeoutExpired):
                    process.wait(timeout=0.2)
            self.assertEqual(process.communicate(timeout=10)[0].strip(), 'acquired')
            self.assertEqual(process.returncode, 0)
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.communicate()

