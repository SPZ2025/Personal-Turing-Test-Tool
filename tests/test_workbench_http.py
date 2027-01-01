"""Loopback coverage of the HTTP contract with private, synthetic corpus records."""
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from threading import Event, Thread
import time
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import quote
from zipfile import ZipFile

from test_pipeline import TemporaryDirectory
from workbench import make_handler
import workbench_service as service


CHAPTER = dict(scholar_id='fixture', document_id='d1', document_title='Book',
               unit_id='章/一', unit_title='Chapter', text='One paragraph.\n\n第二段。')
CHAPTER_BYTES = (json.dumps(CHAPTER, ensure_ascii=False) + '\n').encode()
NDJSON = {'Content-Type': 'application/x-ndjson'}
POOL_ROWS = [dict(candidate_id='CP1', chapter_title='Passage', text='One paragraph.',
                  unit_id=CHAPTER['unit_id'], source_spans=[[0,14]]),
             dict(candidate_id='CP2', chapter_title='Passage', text='第二段。',
                  unit_id=CHAPTER['unit_id'], source_spans=[[16,20]])]


def make_pool_outputs(config, engine_dir, source, model):
    pools = engine_dir / 'pools'
    pools.mkdir(parents=True)
    (pools / 'passages.jsonl').write_text(
        ''.join(json.dumps(row) + '\n' for row in POOL_ROWS), encoding='utf-8')
    for empty in [pools / 'paragraphs.jsonl', pools / 'sentences.jsonl', engine_dir / 'split_status.jsonl']:
        empty.write_bytes(b'')
    service.save(engine_dir / 'protocol.json', dict(
        author=config['author'], source_path=str(source), source_sha256=sha256(source.read_bytes()).hexdigest()))
    return 'completed'


def seed_reviewed_passage(config, engine_dir, source, model):
    engine_dir.mkdir()
    (engine_dir / 'passages.jsonl').write_text(
        json.dumps(dict(sample_id='fixture', text=CHAPTER['text'])) + '\n', encoding='utf-8')
    return 'completed'


class WorkbenchHTTPTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.model = self.root / 'model'
        self.model.mkdir()
        # Only the corpus driver is replaced. Native fiction jobs need no tokenizer.
        (self.model / 'tokenizer.json').write_bytes(b'{}')
        (self.model / 'config.json').write_bytes(b'{}')
        (self.model / 'model.safetensors').write_bytes(b'fixture')
        self.start_service()
        self.addCleanup(self.stop_service)

    def start_service(self, provider=None):
        self.app = service.Workbench(self.root / 'workspace', self.model)
        handler = make_handler(self.app, provider)
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()

    def stop_service(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.app.close()

    def request(self, method, path, body=None, *, status=200, headers=None):
        request_headers = dict(headers or {})
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
            request_headers.setdefault('Content-Type', 'application/json')
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=15)
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, (method, path, data[:500]))
            if response.headers.get_content_type() == 'application/json':
                data = json.loads(data)
            return data, response.headers
        finally:
            connection.close()

    def api(self, method, path, body=None, **options):
        return self.request(method, '/api/v1' + path, body, **options)[0]

    def check_error(self, method, path, status, code, **options):
        error = self.api(method, path, status=status, **options)['error']
        self.assertEqual(error['code'], code)
        self.assertTrue(error['message'])

    def corpus_request(self, mode='pools'):
        data = self.api('POST', '/datasets?name=fixture.jsonl', CHAPTER_BYTES, status=201, headers=NDJSON)
        return dict(kind='corpus', genre='fiction', mode=mode, author=CHAPTER['scholar_id'], dataset_id=data['id'])

    def await_status(self, path, status):
        deadline = time.monotonic() + 15
        while True:
            row = self.api('GET', path)
            if row['status'] == status:
                return row
            self.assertIn(row['status'], ('queued', 'running'), row)
            self.assertLess(time.monotonic(), deadline, row)
            time.sleep(0.025)

    def test_session_model_is_explicit_and_secret_is_write_only(self):
        path='/model-connection'
        initial=self.api('GET',path)
        self.assertFalse(initial['configured'])
        body={'endpoint':'http://127.0.0.1:12345/private-deployment/v1','model':'fixture','key':'test-only'}
        saved=self.api('PUT',path,body)
        self.assertTrue(saved['version'])
        self.assertNotEqual(saved['version'],initial['version'])
        self.assertEqual(saved,{'service':'127.0.0.1','model':'fixture','configured':True,
                                'destination':'http://127.0.0.1:12345','version':saved['version']})
        self.assertEqual(self.api('GET',path),saved)
        self.assertNotIn('test-only',json.dumps(saved))
        self.assertNotIn('private-deployment',json.dumps(saved))
        self.assertTrue(self.api('GET','/health')['model_service'])
        self.check_error('PUT',path,422,'invalid_input',body={**body,'endpoint':'http://remote.invalid/v1'})
        self.assertEqual(self.api('GET',path),saved)
        cleared=self.api('DELETE',path)
        self.assertFalse(cleared['configured'])
        self.assertIsNone(cleared['destination'])
        self.assertNotEqual(cleared['version'],saved['version'])
        self.assertFalse(self.api('GET','/health')['model_service'])

    def test_old_connection_cannot_claim_or_send_a_job_after_another_tab_edits_it(self):
        path, job, _ = self.create_fiction_job()
        execute = path + '/jobs/' + job['id'] + '/execute'
        config = '/model-connection'
        settings = dict(endpoint='https://provider.invalid:8080/v1', model='fixture', key='first')
        current = self.api('PUT', config, settings)
        with patch('review_client.complete') as complete, patch.object(self.app, 'claim') as claim:
            for change in (dict(key='second'), dict(endpoint='https://provider.invalid:8080/other/v1'),
                           dict(endpoint='https://provider.invalid:8081/other/v1'), dict(model='other'), {}):
                previous = current
                settings.update(change)
                current = self.api('PUT', config, settings)
                self.check_error('POST', execute, 409, 'model_connection_changed',
                                 body={'connection_version': previous['version']})
            self.api('DELETE', config)
            self.check_error('POST', execute, 409, 'model_connection_changed',
                             body={'connection_version': current['version']})
            self.api('PUT', config, settings)
            self.check_error('POST', execute, 409, 'model_connection_changed',
                             body={'connection_version': current['version']})
            self.check_error('POST', execute, 409, 'model_connection_changed', body={'connection_version': None})
            claim.assert_not_called()
            complete.assert_not_called()
        self.assertEqual(self.api('GET', path + '/jobs')['items'], [job])

    def test_versioned_execute_keeps_the_verified_recipient_during_a_concurrent_change(self):
        path, job, answer = self.create_fiction_job()
        execute = path + '/jobs/' + job['id'] + '/execute'
        original = dict(endpoint='https://first.invalid/chat', model='first', key='key-one')
        saved = self.api('PUT', '/model-connection', original)
        claim = self.app.claim

        def claim_and_switch(*args):
            lease = claim(*args)
            self.api('PUT', '/model-connection', dict(endpoint='https://second.invalid/v1', model='second'))
            return lease

        with patch.object(self.app, 'claim', side_effect=claim_and_switch), \
                patch('review_client.complete', return_value=answer) as complete:
            self.api('POST', execute, {'connection_version': saved['version']})
            complete.assert_called_once_with(job['packet'], original['endpoint'], 'first', 'key-one', 120)
        self.assertEqual(self.api('GET', '/model-connection')['model'], 'second')

    def test_remote_http_consent_is_explicit_and_specific_to_each_save(self):
        path = '/model-connection'
        body = {'endpoint': 'http://provider.invalid:8080/v1', 'model': 'fixture'}
        with patch('review_client.urlopen') as send:
            for value in (False, 'true', 1, None):
                with self.subTest(value=value):
                    self.check_error('PUT', path, 422, 'invalid_input',
                                     body={**body, 'allow_remote_http': value})
            self.assertFalse(self.api('GET', path)['configured'])
            self.assertTrue(self.api('PUT', path, {**body, 'allow_remote_http': True})['configured'])
            self.check_error('PUT', path, 422, 'invalid_input',
                             body={**body, 'endpoint': 'http://another.invalid/v1'})
            self.assertEqual(self.api('GET', path)['service'], 'provider.invalid')
            send.assert_not_called()

    def test_execute_posts_to_completions_under_the_saved_provider_base(self):
        path, job, answer = self.create_fiction_job()
        body = {'endpoint': 'http://provider.invalid:8080/proxy/v1/', 'model': 'fixture',
                'key': 'test-only', 'allow_remote_http': True}
        response = {'choices': [{'message': {'content': json.dumps(answer)}}]}
        with patch('review_client.urlopen', return_value=BytesIO(json.dumps(response).encode())) as send:
            self.api('PUT', '/model-connection', body)
            send.assert_not_called()
            self.api('POST', path + '/jobs/' + job['id'] + '/execute')
            send.assert_called_once()
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, 'http://provider.invalid:8080/proxy/v1/chat/completions')
            self.assertEqual(request.get_header('Authorization'), 'Bearer test-only')
            self.assertEqual(json.loads(request.data)['model'], 'fixture')
        self.await_status(path, 'completed')

    def test_incomplete_model_cannot_start_an_extraction(self):
        body = self.corpus_request()
        (self.model/'model.safetensors').unlink()
        (self.model/'model.safetensors.index.json').write_text(
            json.dumps({'weight_map': {'fixture': 'part.safetensors'}}), encoding='utf-8')
        self.assertFalse(self.api('GET', '/health')['model_ready'])
        self.check_error('POST', '/runs', 409, 'model_not_configured', body=body)
        self.assertEqual(self.api('GET', '/runs')['items'], [])
        (self.model/'part.safetensors').write_bytes(b'fixture')
        self.assertTrue(self.api('GET', '/health')['model_ready'])

    def test_isolated_training_export_is_separate_from_targets(self):
        with patch('workbench_service.engine.drive',side_effect=seed_reviewed_passage):
            run=self.api('POST','/runs',self.corpus_request('reviewed'),status=202)
            path='/runs/'+run['id']
            self.await_status(path,'completed')
        self.assertIsNone(self.api('GET',path+'/sampling')['report'])
        self.check_error('GET',path+'/download?selection=training',409,'empty_selection')
        engine=self.app.folder(run['id'])/'engine'
        service.save(engine/'sampling_report.json',{'phase':'complete','reserve_chapters':1})
        (engine/'training_reserve.jsonl').write_bytes(CHAPTER_BYTES)
        self.assertEqual(self.api('GET',path+'/sampling')['report']['reserve_chapters'],1)
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(self.api('GET',path+'/download?selection=training'))) as bundle:
            self.assertEqual(set(bundle.namelist()),{'sampling_report.json','training_reserve.jsonl'})
            self.assertEqual(bundle.read('training_reserve.jsonl'),CHAPTER_BYTES)

    def test_only_pending_boundary_jobs_offer_a_complete_passage_list(self):
        corpus = self.corpus_request('reviewed')
        rows = [dict(row, scholar_id=corpus['author'], document_id='d1') for row in POOL_ROWS]
        def seed_boundary(config, engine_dir, source, model):
            engine_dir.mkdir()
            (engine_dir/'passage_partition.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
            return 'waiting_review'
        job = dict(id='B1', stage='boundary', packet={'groups': [
            dict(candidate_id=row['candidate_id'], head=row['text'][:1], tail=row['text'][-1:])
            for row in reversed(rows)]})
        with patch.object(service.engine, 'drive', side_effect=seed_boundary):
            run = self.api('POST', '/runs', corpus, status=202)
            path = '/runs/' + run['id']
            self.await_status(path, 'waiting_review')
        endpoint = path+'/jobs/B1/passages'
        with patch.object(service.engine,'jobs',return_value=[job]):
            self.assertEqual(self.api('GET',endpoint), {'items': [
                {k:row[k] for k in ('candidate_id','text')} for row in reversed(rows)]})
        with patch.object(service.engine,'jobs',return_value=[]):
            self.check_error('GET',endpoint,404,'not_found')

    def test_project_preview_cannot_be_downloaded_as_a_reviewed_delivery(self):
        with patch('workbench_service.engine.drive', side_effect=make_pool_outputs):
            run = self.api('POST', '/runs', self.corpus_request('pools'), status=202)
            path = '/runs/' + run['id']
            self.await_status(path, 'completed')
        self.assertEqual(self.api('GET', path + '/delivery')['stage'], 'preview')
        self.check_error('POST', path + '/delivery/prepare', 409, 'delivery_not_ready')
        self.check_error('GET', path + '/delivery/download', 409, 'delivery_not_ready')
        self.check_error('POST', path + '/delivery/tasks', 409, 'tasks_not_available')
        self.check_error('POST', path + '/delivery/tasks', 422, 'invalid_input', body={'limit': 1})

    def test_question_view_only_returns_masked_text_from_the_correct_pool(self):
        with patch('workbench_service.engine.drive', side_effect=make_pool_outputs):
            run = self.api('POST', '/runs', self.corpus_request(), status=202)
            path = '/runs/' + run['id']
            self.await_status(path, 'completed')
        engine = self.app.folder(run['id']) / 'engine'
        url = path + '/paragraph-questions'
        self.check_error('GET', url, 404, 'questions_unavailable')
        self.assertFalse(self.api('GET', path+'/delivery')['automatic_paragraphs'])
        service.save(engine / 'protocol.json', {'fiction_sampling': {'version': 1}})
        questions = engine / 'pools' / 'paragraph_questions.jsonl'
        questions.write_bytes(b'')
        state = self.api('GET', path+'/delivery')
        self.assertTrue(state['automatic_paragraphs'])
        self.assertFalse(state['has_paragraph_questions'])
        self.assertEqual(self.api('GET', url), dict(total=0, offset=0, items=[]))
        records = [dict(sample_id='CF1', masked_context='before [MASK] after'),
                   dict(sample_id='CF2', masked_context='开头\n[MASK]\n结尾', text='never show me')]
        lines = ''.join(json.dumps(row)+'\n' for row in records)
        questions.write_text(lines, encoding='utf-8')
        (questions.parent/'paragraphs.jsonl').write_text(lines, encoding='utf-8')
        self.assertTrue(self.api('GET', path+'/delivery')['has_paragraph_questions'])
        for query in ('?sample_id=CF2','?offset=1'):
            self.assertEqual(self.api('GET', url+query),
                             dict(total=2, offset=1, items=[{'masked_context': '开头\n[MASK]\n结尾'}]))
        for invalid in ('?offset=-1','?offset=1&sample_id=CF1','?q=answer'):
            self.check_error('GET', url+invalid, 422, 'invalid_input')
        self.api('GET', url+'?sample_id=missing', status=404)
        questions.write_text(json.dumps(dict(sample_id='CF1',masked_context='unmasked')),encoding='utf-8')
        self.check_error('GET', url, 422, 'invalid_input')

    def test_project_with_no_selected_targets_delivers_the_original_remaining_text(self):
        def finish_empty(config, engine_dir, source, model):
            engine_dir.mkdir()
            for name in ('source_units', 'chapters'):
                (engine_dir / (name + '.jsonl')).write_bytes(source.read_bytes())
            for name in ('passages', 'paragraphs', 'sentences'):
                (engine_dir / (name + '.jsonl')).write_bytes(b'')
            service.save(engine_dir / 'verification.json', {
                'counts': dict(passages=0, paragraphs=0, sentences=0), 'passage_selection': {'N': 1, 'K': 0}})
            service.save(engine_dir / 'protocol.json', {'author': config['author']})
            return 'completed'

        with patch('workbench_service.engine.drive', side_effect=finish_empty):
            run = self.api('POST', '/runs', self.corpus_request('reviewed'), status=202)
            path = '/runs/' + run['id']
            self.await_status(path, 'completed')
        state = self.api('GET', path + '/delivery')
        self.assertEqual((state['stage'], state['counts']['tasks']), ('ready', 0))
        self.assertEqual((state['boundary_candidates'],state['boundary_approved']), (1,0))
        self.assertEqual(self.api('POST', path + '/delivery/prepare'), {'ready': True})
        raw, headers = self.request('GET', '/api/v1' + path + '/delivery/download')
        self.assertEqual(headers.get_content_type(), 'application/zip')
        self.assertIn('project-' + run['id'] + '.zip', headers['Content-Disposition'])
        self.assertEqual(int(headers['Content-Length']), len(raw))
        with ZipFile(BytesIO(raw)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(json.loads(archive.read('remaining_text.jsonl'))['text'], CHAPTER['text'])
            self.assertEqual(json.loads(archive.read('manifest.json'))['corpus_run_id'], run['id'])
            self.assertEqual(archive.read('tasks.jsonl'), b'')

    def test_upload_preflight_and_http_errors(self):
        self.check_error('POST', '/datasets', 415, 'unsupported_media_type',
                         body=CHAPTER_BYTES, headers={'Content-Type': 'text/plain'})
        for raw in [b'invalid', b'{}\n', CHAPTER_BYTES * 2]:
            with self.subTest(raw=raw):
                self.check_error('POST', '/datasets', 422, 'invalid_input', body=raw, headers=NDJSON)
        self.assertEqual(self.api('GET', '/datasets')['items'], [])
        data, headers = self.request('POST', '/api/v1/datasets?name=fixture.jsonl', CHAPTER_BYTES,
                                     status=201, headers=NDJSON)
        self.assertEqual(data['authors']['fixture'], dict(chapters=1, paragraphs=2, sections=1))
        self.assertEqual(data['sha256'], sha256(CHAPTER_BYTES).hexdigest())
        self.assertEqual(self.request('GET', headers['Location'])[0], data)
        self.assertEqual(self.api('GET', '/datasets')['items'], [data])
        chapters = '/datasets/' + data['id'] + '/units'
        page = self.api('GET', chapters + '?q=BOOK&offset=0&limit=1')
        self.assertEqual(page['total'], 1)
        self.assertEqual(page['items'][0]['unit_id'], CHAPTER['unit_id'])
        self.assertEqual(page['items'][0]['characters'], len(CHAPTER['text']))
        self.assertNotIn('text', page['items'][0])
        self.assertEqual(self.api('GET', chapters + '/' + quote(CHAPTER['unit_id'], safe='')), CHAPTER)
        self.check_error('GET', chapters + '/absent', 404, 'not_found')
        self.check_error('GET', '/runs/missing', 404, 'not_found')
        self.check_error('GET', '/absent', 404, 'not_found')
        error, headers = self.request('DELETE', '/api/v1/datasets', status=405)
        self.assertEqual(headers['Allow'], 'GET, POST')
        self.assertEqual(error['error']['code'], 'method_not_allowed')
        self.check_error('POST', '/runs', 422, 'invalid_input', body=b'{"kind":"a","kind":"b"}',
                         headers={'Content-Type': 'application/json'})

    def test_cover_excerpt_scopes_author_and_preserves_the_source_opening(self):
        body = '𠀀河岸 ' * 80
        other = dict(CHAPTER, scholar_id='作者 乙', document_id='d2', unit_id='b',
                     text='# A heading\r\n\r\n' + body + '\r\n\r\n## Next\r\nLater.')
        raw = CHAPTER_BYTES + json.dumps(other).encode() + b'\n'
        dataset = self.api('POST','/datasets',raw,headers=NDJSON,status=201)
        path = '/datasets/' + dataset['id'] + '/excerpt'
        sample = self.api('GET',path + '?author=' + quote('作者 乙'))
        self.assertEqual(sample['excerpt'],body[:220])
        self.assertEqual((sample['unit_id'],sample['unit_offset'],sample['truncated']),('b',1,True))
        self.check_error('GET',path,422,'invalid_input')
        self.check_error('GET',path + '?author=absent',404,'not_found')

    def test_local_origin_and_service_discovery(self):
        origin = 'http://127.0.0.1:' + str(self.server.server_port)
        health = self.api('GET', '/health', headers={'Origin': origin})
        self.assertTrue(health['model_ready'])
        self.assertFalse(health['model_service'])
        artwork, headers = self.request('GET', '/library-desk.webp')
        self.assertEqual(headers['Content-Type'], 'image/webp')
        self.assertEqual((artwork[:4], artwork[8:12]), (b'RIFF', b'WEBP'))
        studio, headers = self.request('GET', '/pixel-studio.png')
        self.assertEqual(headers['Content-Type'], 'image/png')
        self.assertTrue(studio.startswith(b'\x89PNG\r\n\x1a\n'))
        icons, headers = self.request('GET', '/workbench_pixels.svg')
        self.assertEqual(headers['Content-Type'], 'image/svg+xml')
        for icon in ('terminal', 'import', 'inspect', 'pencil', 'parcel', 'pause', 'play'):
            self.assertIn(f'<symbol id="{icon}"'.encode(), icons)
        home, _ = self.request('GET', '/')
        for name in ('workbench', 'workbench_projects', 'workbench_review', 'workbench_studio'):
            path = f'/{name}.css'
            self.assertIn(f'href="{path}"'.encode(), home)
            sheet, headers = self.request('GET', path)
            self.assertEqual(headers.get_content_type(), 'text/css')
            self.assertIn(b'prefers-reduced-motion', sheet)
        spec, _ = self.request('GET', '/openapi.json')
        self.assertIn('post', spec['paths']['/api/v1/runs'])
        self.check_error('GET', '/health', 403, 'local_only', headers={'Host': 'example.invalid'})
        self.check_error('POST', '/datasets', 403, 'wrong_origin', body=CHAPTER_BYTES,
                         headers={**NDJSON, 'Origin': 'http://example.invalid'})
        self.check_error('POST', '/datasets', 403, 'local_only', body=CHAPTER_BYTES,
                         headers={**NDJSON, 'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(self.api('GET', '/datasets')['items'], [])

    def test_queue_restart_idempotency_and_annotated_download(self):
        body = self.corpus_request()
        key = {'Idempotency-Key': 'initial-import'}
        # Leave a queued journal entry as if the process exited before the worker started.
        with patch.object(self.app.pool, 'submit') as enqueue:
            initial, location = self.request('POST', '/api/v1/runs', body, status=202, headers=key)
            self.assertEqual(initial['status'], 'queued')
            self.assertEqual(self.api('POST', '/runs', body, status=202, headers=key), initial)
            enqueue.assert_called_once()
        path = '/runs/' + initial['id']
        self.assertEqual(location['Location'], '/api/v1' + path)
        self.check_error('POST', '/runs', 409, 'key_reused', body=dict(body, genre='academic'), headers=key)
        self.stop_service()
        self.start_service()
        restored = self.api('POST', '/runs', body, status=202, headers=key)
        self.assertEqual((restored['id'], restored['status']), (initial['id'], 'interrupted'))
        self.assertEqual(self.api('GET', '/runs')['items'], [restored])

        started, release = Event(), Event()
        def drive(*args):
            started.set()
            if not release.wait(10):
                raise RuntimeError('Test did not release the corpus worker')
            return make_pool_outputs(*args)
        with patch.object(service.engine, 'drive', side_effect=drive) as worker:
            try:
                resumed = self.api('POST', path + '/resume', status=202)
                self.assertEqual(resumed['status'], 'queued')
                self.assertTrue(started.wait(10))
                self.assertEqual(self.api('GET', path)['status'], 'running')
                self.check_error('GET', path + '/download', 409, 'outputs_not_ready')
                self.assertEqual(self.api('POST', path + '/resume', status=202)['status'], 'running')
            finally:
                release.set()
            self.await_status(path, 'completed')
            worker.assert_called_once()
        results = path + '/results/passages'
        item = dict(id='CP2', record=POOL_ROWS[1])
        self.assertEqual(self.api('GET', results + '?q=PASSAGE&offset=1&limit=1'), dict(total=2, items=[item]))
        self.assertEqual(self.api('GET', results + '?q=missing'), dict(total=0, items=[]))
        self.assertEqual(self.api('GET', results + '/CP2'), item)
        for params in ['limit=0', 'limit=101', 'limit=1&limit=2', 'offset=-1', 'offset=abc', 'decision=typo']:
            with self.subTest(params=params):
                self.check_error('GET', results + '?' + params, 422, 'invalid_input')
        self.check_error('GET', results + '/unknown', 404, 'not_found')
        notes = path + '/annotations'
        self.check_error('PUT', notes + '/passages/no-id', 404, 'not_found', body={'decision': 'accept'})
        self.check_error('PUT', notes + '/passages/CP2', 422, 'invalid_input', body={'decision': 'skip'})
        self.api('PUT', notes + '/passages/CP2', {'decision': 'flag'})
        note = self.api('PUT', notes + '/passages/CP2', {'decision': 'reject', 'note': '人工标注'})
        self.assertEqual(self.api('GET', notes)['items'], [note])
        self.assertEqual(self.api('GET', results+'?decision=reject&q=passage'), dict(total=1, items=[item]))
        self.assertEqual(self.api('GET', results+'?decision=unmarked')['items'][0]['id'], 'CP1')
        self.check_error('GET', path + '/download?selection=accepted', 409, 'empty_selection')
        self.check_error('GET', path + '/download?selection=invalid', 422, 'invalid_input')
        archive_bytes, headers = self.request('GET', '/api/v1' + path + '/download')
        self.assertEqual(headers.get_content_type(), 'application/zip')
        self.assertEqual(int(headers['Content-Length']), len(archive_bytes))
        with ZipFile(BytesIO(archive_bytes)) as archive:
            self.assertEqual(json.loads(archive.read('annotations.json')), [note])
            self.assertEqual(json.loads(archive.read('source_units.jsonl')), CHAPTER)
            self.assertEqual([json.loads(row) for row in archive.read('pools/passages.jsonl').splitlines()], POOL_ROWS)
        self.api('PUT', notes + '/passages/CP1', {'decision':'accept'})
        data, headers = self.request('GET','/api/v1'+path+'/download?selection=accepted')
        self.assertIn('-accepted.zip',headers['Content-Disposition'])
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(json.loads(archive.read('materials.jsonl'))['record'], POOL_ROWS[0])
            self.assertEqual(json.loads(archive.read('source_units.jsonl')), CHAPTER)

    def create_fiction_job(self):
        with patch.object(service.engine, 'drive', side_effect=seed_reviewed_passage):
            parent = self.api('POST', '/runs', self.corpus_request('reviewed'), status=202)
            self.await_status('/runs/' + parent['id'], 'completed')
        child = self.api('POST', '/runs', dict(kind='tasks', parent_run_id=parent['id']), status=202)
        path = '/runs/' + child['id']
        self.await_status(path, 'waiting_review')
        job, = self.api('GET', path + '/jobs')['items']
        answer = dict(input_hash=job['packet']['input_hash'],
                      results=[dict(id='F001', eligible=False, map='fixture')])
        return path, job, answer

    def test_native_job_lease_stale_response_and_duplicate_submission(self):
        path, job, answer = self.create_fiction_job()
        jobs = path + '/jobs'
        endpoint = jobs + '/' + job['id']
        self.assertEqual(self.api('GET', endpoint), job)
        self.check_error('GET', endpoint + '/passages', 404, 'not_found')
        claim = dict(owner='fixture-reviewer', ttl_seconds=60)
        self.check_error('POST', endpoint + '/execute', 409, 'model_service_unconfigured')
        lease = self.api('POST', endpoint + '/claim', claim)
        self.check_error('POST', endpoint + '/claim', 409, 'already_claimed', body=claim)
        self.assertEqual(self.api('GET', jobs)['items'][0]['claim'],
                         dict(owner=claim['owner'], expires_at=lease['expires_at']))
        with patch('workbench_service.time') as clock:
            clock.time.return_value = lease['expires_at'] + 1
            renewed = self.api('POST', endpoint + '/claim', dict(claim, owner='second-reviewer'))
        token = {'X-Review-Token': renewed['token']}
        self.check_error('PUT', endpoint, 409, 'lease_required', body=answer,
                         headers={'X-Review-Token': lease['token']})
        self.check_error('PUT', endpoint, 409, 'lease_required', body=answer)
        self.check_error('PUT', endpoint, 422, 'invalid_input', headers=token, body=dict(answer, input_hash='stale'))
        self.assertEqual(self.api('GET', jobs)['items'][0]['id'], job['id'])
        self.api('PUT', endpoint, answer, headers=token)
        completed = self.await_status(path, 'completed')
        self.assertEqual(self.api('GET', jobs)['items'], [])
        self.check_error('GET', endpoint, 404, 'not_found')
        self.assertEqual(self.api('PUT', endpoint, answer, headers=token), completed)
        self.check_error('PUT', endpoint, 409, 'already_submitted', headers=token, body=dict(answer, results=[]))

    def test_restart_after_last_answer_before_run_is_queued(self):
        path, job, answer = self.create_fiction_job()
        run_id = path.rsplit('/', 1)[-1]
        # The engine has accepted the result when the second pending check starts.
        with patch.object(self.app, 'pending', side_effect=[[job], SystemExit('service stopped')]):
            with self.assertRaises(SystemExit):
                self.app.submit(run_id, job['id'], answer, None)
        self.stop_service()
        self.start_service()
        self.assertEqual(self.api('GET', path)['status'], 'interrupted')
        self.api('POST', path+'/resume', status=202)
        finished = self.await_status(path, 'completed')
        self.assertEqual(self.api('PUT', path+'/jobs/'+job['id'], answer), finished)

    def test_model_execution_failure_releases_lease_for_retry(self):
        provider = dict(endpoint='https://fixture.invalid/chat', model='fixture-model', key=None)
        self.stop_service()
        self.start_service(provider)
        path, job, answer = self.create_fiction_job()
        execute = path + '/jobs/' + job['id'] + '/execute'
        with patch('workbench.review_client.complete', side_effect=[OSError('offline fixture'), answer]) as complete:
            self.check_error('POST', execute, 502, 'model_job_failed')
            self.assertEqual(self.api('GET', path + '/jobs')['items'], [job])
            self.api('POST', execute)
            self.assertEqual(complete.call_count, 2)
            complete.assert_called_with(job['packet'], provider['endpoint'], provider['model'], None, 120)
        self.await_status(path, 'completed')
        self.assertEqual(self.api('GET', path + '/jobs')['items'], [])
