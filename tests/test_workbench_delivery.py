"""Public-domain synthetic inputs for the project-to-ZIP delivery contract."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from workbench_service import ApiError, Workbench, read, save, timestamp
from workbench_store import academic_digest, fiction_digest


def rows(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(v, ensure_ascii=False) + '\n' for v in values), encoding='utf-8')


def create_sample(app, genre='fiction', passage_count=1, approved=True):
    """Create linked engine outputs with inspectable text, contexts, and a held-out chapter."""
    fiction = genre == 'fiction'
    pid, cid = ('a'*32, 'b'*32) if fiction else ('c'*32, 'd'*32)
    author, language = ('渡口手记（合成示例）', 'zh') if fiction else ('Field Notes (synthetic)', 'en')
    p = ('涨潮时，守渡人把旧灯挂上木桩。等最后一条船靠了岸，她才去收灯。' if fiction else
         'A gauge measures water at one point. Its reading alone cannot show which fields flooded upstream.')
    before = '清晨，河岸上落了一层霜。' if fiction else 'The survey began with an empty notebook.'
    para = ('竹篙上每一道水痕都有日期。她只凭那几行字，就知道今年的水退得比往年慢。' if fiction else
            'Records from several sites can distinguish a change confined to one bend from a rise along the whole river.')
    after = '她把旧簿收回柜子。' if fiction else 'The recorder added the date below the table.'
    sent = '水位一落，河底那块青石又露了出来。' if fiction else 'By evening, the exposed marker placed an upper bound on the water level.'
    sent_context = ('午后停了雨。' + sent + '她扶正了石边的短桩。' if fiction else
                    'A stone marker stood in the river. ' + sent + ' The next observer noted its position.')
    tail = '远处的船铃又响了一声。' if fiction else 'The field notebook was closed for the night.'
    par_context = '\n'.join([before, para, after])
    unit_text = '\n\n'.join([p, par_context, sent_context, tail])
    unit = dict(scholar_id=author, document_id='field-notes', document_title=author,
                unit_id='bank', unit_title='河岸' if fiction else 'Measuring the bank', text=unit_text)
    holdout = dict(unit, unit_id='marsh', unit_title='芦苇荡' if fiction else 'The marsh',
                   text='北岸的芦苇一夜之间变黄了，船夫顺手折下一枝。' if fiction else
                   'At the far marsh, the reeds bent southward before the morning wind.')
    dataset = app.store.upload(('\n'.join(json.dumps(v, ensure_ascii=False) for v in
                               [unit, holdout])).encode(), author + '.jsonl')
    cfg = dict(kind='corpus', mode='reviewed', genre=genre, dataset_id=dataset['id'],
               author=author, prompt_language=language, sampling_policy='density-500k-v1', sentence_target=None)
    app.change(dict(id=pid, config=cfg, created_at=timestamp()), 'completed')
    engine = app.folder(pid) / 'engine'

    def coords(value):
        start = unit_text.index(value)
        return [[start, start+len(value)]]

    def target(sid, value):
        return {k:v for k,v in unit.items() if k != 'text'} | dict(sample_id=sid, text=value, source_spans=coords(value))

    passages = [target('CP001', p), target('CP002', tail)][:passage_count]
    parts = dict(passages=passages,
                 paragraphs=[dict(target('CF001', para), context=par_context, context_source_spans=coords(par_context))],
                 sentences=[dict(target('CS001', sent), paragraph=sent_context, paragraph_source_spans=coords(sent_context))])
    for kind, items in parts.items():
        rows(engine/(kind+'.jsonl'), items)
    rows(engine/'source_units.jsonl', [unit, holdout])
    rows(engine/'training_reserve.jsonl', [holdout])
    counts = {k:len(v) for k,v in parts.items()}
    save(engine/'verification.json', dict(counts=counts))
    save(engine/'sampling_report.json',dict(phase='complete', selected=counts, targets=counts,
         reserve_chapters=1, extraction_unit_ids=['bank'], excluded_unit_ids=[],
         extraction_chapters=1, total_chapters=2, shortfall=dict.fromkeys(counts, 0)))
    if not passages:
        return pid, None

    tc = dict(kind='tasks', parent_run_id=pid, genre=genre, limit=len(passages),
              prompt_language=language, write=False)
    app.change(dict(id=cid, config=tc, created_at=timestamp()), 'completed')
    ce = app.folder(cid)/'engine'
    task = (dict(schema_version='apt_fiction_task_v1', scene_premise='渡船将靠岸，守渡人准备收灯。',
                 dramatic_pressure='潮位变化影响靠岸时间。', perspective='守渡人的所见所闻。',
                 writing_constraints='让时间从人物行动中显出。', narrative_progression=['临水挂灯','收船后取灯'])
            if fiction else dict(schema_version='apt_task_v1_1', writing_goal='Explain the limits of a point observation.',
                 central_question='What does one water gauge establish?', argumentative_throughline='Move from measurement to scope.',
                 conceptual_scope=['point measurements','spatial variation'], constraints=['Use the river as the example.']))
    sources, index, tasks, failures, states = [], [], [], {}, {}
    digest = fiction_digest if fiction else academic_digest
    for i, passage in enumerate(passages, 1):
        source_id = 'F'+str(i).zfill(3 if fiction else 6)
        sha = digest(passage['text'])
        if fiction:
            key = [passage[k] for k in ('scholar_id','document_id','unit_id','sample_id')]
            sources.append(dict(id=source_id, source_key=key, source=passage['text'], source_sha256=sha))
            link = dict(id=source_id, source_key=key, row=i)
        else:
            sources.append(dict(fragment_id=source_id, source_text=passage['text'], source_sha256=sha,
                                provenance={k:v for k,v in passage.items() if k!='text'}))
            link = dict(fragment_id=source_id, task_line=i)
        states[source_id] = 'approved' if approved else 'ineligible'
        if approved:
            tasks.append(task)
            index.append(dict(link, source_sha256=sha, task_sha256=digest(task)))
        else:
            failures[source_id] = 'ineligible'
    if fiction:
        save(ce/'manifest.json', dict(schema='apt_fiction_task_v1', records=sources))
        save(ce/'task_index.json', index)
        save(ce/'failures.json', failures)
        rows(ce/'tasks.jsonl', tasks)
    else:
        save(ce/'progress.json', dict(input_count=len(passages), approved=len(tasks), states=states))
        rows(ce/'private/sources.jsonl', sources)
        rows(ce/'private/task_index.jsonl', index)
        rows(ce/'outputs/tasks.jsonl', tasks)
    return pid, cid


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = Workbench(temp.name)
        self.addCleanup(self.app.close)

    def test_full_project_all_five_outputs_source_and_two_kinds_of_remainder(self):
        for genre in ('fiction','academic'):
            with self.subTest(genre=genre):
                pid, cid = create_sample(self.app, genre)
                state = self.app.delivery(cid)
                self.assertEqual(state, self.app.delivery(pid))
                self.assertEqual(state['stage'], 'ready')
                self.assertEqual(state['counts'], dict(passages=1, paragraphs=1, sentences=1, tasks=1, training_reserve=1))
                self.assertEqual(self.app.start_delivery_tasks(cid)['id'], cid)
                with ZipFile(self.app.delivery_zip(cid)) as z:
                    self.assertIsNone(z.testzip())
                    def records(name):
                        return [json.loads(line) for line in z.read(name+'.jsonl').splitlines()]
                    manifest = json.loads(z.read('manifest.json'))
                    expected = set(manifest['counts']) | {'task_index'}
                    self.assertEqual(set(z.namelist()), {k+'.jsonl' for k in expected} | {'manifest.json'})
                    for name, count in manifest['counts'].items():
                        self.assertEqual(len(records(name)), count)
                    self.assertEqual(manifest['passages_without_approved_task'], [])
                    self.assertEqual(records('task_index')[0]['passage_id'], records('passages')[0]['sample_id'])
                    self.assertEqual(records('tasks')[0]['schema_version'],'apt_fiction_task_v1' if genre=='fiction' else 'apt_task_v1_1')
                    units = {r['unit_id']: r['text'] for r in records('source_units')}
                    remaining = records('remaining_text')
                    self.assertIn(records('training_reserve')[0]['text'], [r['text'] for r in remaining])
                    for uid, source in units.items():
                        covered = [False]*len(source)
                        excerpts = [r for k in ('passages','paragraphs','sentences') for r in records(k)] + remaining
                        for row in (r for r in excerpts if r['unit_id'] == uid):
                            a, b = row['source_spans'][0]
                            self.assertEqual(row['text'], source[a:b])
                            self.assertFalse(any(covered[a:b]))
                            covered[a:b] = [True]*(b-a)
                        self.assertTrue(all(was_kept or c.isspace() for was_kept,c in zip(covered,source)))

    def test_automatic_fiction_paragraphs_keep_their_unreviewed_status(self):
        pid, _ = create_sample(self.app, passage_count=0)
        engine = self.app.folder(pid)/'engine'
        save(engine/'protocol.json', dict(fiction_sampling={'version': 1}))
        path = engine/'paragraphs.jsonl'
        paragraph = dict(read(path), complete_natural_paragraph=True, semantic_review='unreviewed')
        rows(path, [paragraph])
        with ZipFile(self.app.delivery_zip(pid)) as archive:
            manifest = json.loads(archive.read('manifest.json'))
            self.assertIn('without semantic review', manifest['selection'])
            self.assertEqual(manifest['counts']['paragraph_questions'], 1)
            self.assertEqual(json.loads(archive.read('paragraphs.jsonl')), paragraph)
            question = json.loads(archive.read('paragraph_questions.jsonl'))
            before, after = paragraph['context'].split(paragraph['text'])
            self.assertEqual(question, dict(sample_id=paragraph['sample_id'], masked_context=before+'[MASK]'+after))
            rows(engine/'paragraph_questions.jsonl', [question])
            self.assertTrue(self.app.delivery(pid)['has_paragraph_questions'])
        repeated = paragraph['source_spans'][0][0] + paragraph['text'].index('。')
        rows(path, [dict(paragraph, text='。', source_spans=[[repeated, repeated+1]])])
        with self.assertRaisesRegex(ApiError, 'Cannot mask a unique paragraph'):
            self.app.delivery_zip(pid)
        rows(path, [dict(paragraph, paragraph_review={})])
        with self.assertRaisesRegex(ApiError, 'Invalid review status'):
            self.app.delivery_zip(pid)

    def test_parent_with_no_passages_and_failed_task_audits_are_valid_empty_results(self):
        pid, _ = create_sample(self.app, passage_count=0)
        with self.assertRaises(ApiError):
            self.app.start_delivery_tasks(pid)
        with ZipFile(self.app.delivery_zip(pid)) as z:
            self.assertEqual(z.read('tasks.jsonl'), b'')
        pid, _ = create_sample(self.app, 'academic', approved=False)
        with ZipFile(self.app.delivery_zip(pid)) as z:
            self.assertEqual(z.read('tasks.jsonl'), b'')
            self.assertEqual(json.loads(z.read('manifest.json'))['passages_without_approved_task'], ['CP001'])
        progress = self.app.folder('d'*32)/'engine/progress.json'
        save(progress,dict(approved=0, input_count=1, states={'F000001':'audit'}))
        with self.assertRaisesRegex(ApiError, 'terminal review outcome'):
            self.app.delivery_zip(pid)

    def test_changed_binding_and_overlap_fail_without_replacing_previous_archive(self):
        pid, cid = create_sample(self.app)
        archive = self.app.delivery_zip(pid)
        original = archive.read_bytes()
        ce = self.app.folder(cid)/'engine'
        path = ce/'manifest.json'
        source = read(path)
        source['records'][0]['source_key'][-1] = 'elsewhere'
        save(path,source)
        with self.assertRaisesRegex(ApiError, 'parent passage'):
            self.app.delivery_zip(pid)
        self.assertEqual(archive.read_bytes(), original)
        source['records'][0]['source_key'][-1] = 'CP001'
        save(path,source)
        e = self.app.folder(pid)/'engine'
        passage = read(e/'passages.jsonl')
        record = read(e/'paragraphs.jsonl')
        rows(e/'paragraphs.jsonl', [dict(record, text=passage['text'], source_spans=passage['source_spans'],
                                         context=passage['text'], context_source_spans=passage['source_spans'])])
        with self.assertRaisesRegex(ApiError, 'overlap'):
            self.app.delivery_zip(pid)
        self.assertEqual(archive.read_bytes(), original)

    def test_task_with_a_matching_digest_still_has_to_meet_the_genre_schema(self):
        for genre in ('fiction', 'academic'):
            with self.subTest(genre=genre):
                pid, cid = create_sample(self.app, genre)
                engine = self.app.folder(cid) / 'engine'
                invalid_task = {'schema_version': 'incomplete'}
                if genre == 'fiction':
                    rows(engine / 'tasks.jsonl', [invalid_task])
                    links = read(engine / 'task_index.json')
                    links[0]['task_sha256'] = fiction_digest(invalid_task)
                    save(engine / 'task_index.json', links)
                else:
                    rows(engine / 'outputs/tasks.jsonl', [invalid_task])
                    link = read(engine / 'private/task_index.jsonl')
                    rows(engine / 'private/task_index.jsonl', [dict(link, task_sha256=academic_digest(invalid_task))])
                with self.assertRaises(ApiError) as failure:
                    self.app.delivery_zip(pid)
                self.assertEqual(failure.exception.code, 'delivery_artifacts_incomplete')

    def test_preview_missing_files_and_partial_task_retries(self):
        pid, partial = create_sample(self.app, passage_count=2)
        child = self.app.get(partial)
        child['config']['limit'] = 1
        self.app.change(child, 'completed')
        self.assertEqual(self.app.delivery(partial)['stage'], 'tasks_needed')
        with patch.object(self.app.pool,'submit') as schedule, ThreadPoolExecutor(max_workers=4) as clients:
            children = list(clients.map(self.app.start_delivery_tasks, [pid,partial,pid,partial]))
        self.assertEqual(len({r['id'] for r in children}), 1)
        self.assertEqual(children[0]['config']['limit'], 2)
        self.assertEqual(schedule.call_count, 1)
        self.app.change(children[0], 'interrupted')
        self.assertEqual(self.app.start_delivery_tasks(pid)['id'], children[0]['id'])
        self.assertEqual(self.app.delivery(pid)['task_status'], 'interrupted')
        parent = self.app.get(pid)
        parent['config']['mode'] = 'pools'
        self.app.change(parent, 'completed')
        for kind in ('passages','paragraphs','sentences'):
            rows(self.app.folder(pid)/'engine/pools'/(kind+'.jsonl'), [{'text':kind}])
        preview = self.app.delivery(pid)
        self.assertEqual(preview['stage'], 'preview')
        self.assertEqual(preview['counts'], dict(passages=1, paragraphs=1, sentences=1, tasks=None, training_reserve=None))
        with self.assertRaises(ApiError):
            self.app.delivery_zip(pid)
        parent['config']['mode'] = 'reviewed'
        self.app.change(parent, 'completed')
        (self.app.folder(pid)/'engine/training_reserve.jsonl').unlink()
        with self.assertRaisesRegex(ApiError, 'reserve file'):
            self.app.delivery(pid)

    def test_zip_cache_survives_restart_and_detects_changed_download(self):
        pid, _ = create_sample(self.app)
        archive = self.app.delivery_zip(pid)
        reopened = Workbench(self.app.root)
        self.addCleanup(reopened.close)
        with patch('workbench_delivery._read_corpus', side_effect=AssertionError('Archive was rebuilt')):
            self.assertEqual(archive, reopened.delivery_zip(pid))
        archive.write_bytes(b'damaged archive')
        with ZipFile(reopened.delivery_zip(pid)) as z:
            self.assertIsNone(z.testzip())
