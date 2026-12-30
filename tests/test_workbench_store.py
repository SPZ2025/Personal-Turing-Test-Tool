"""Workbench artifacts use synthetic records and never advance engine reviews."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import workbench_store as store
from task_stage import digest as fiction_digest
from tools.argument_aware.pipeline import digest as academic_digest


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def write_rows(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(v, ensure_ascii=False) + '\n' for v in values), encoding='utf-8')


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / 'runs' / 'example'
        self.engine = self.run / 'engine'
        self.engine.mkdir(parents=True)
        self.store = store.Store(self.root)
        self.chapter = dict(document_id='d', document_title='Book', unit_id='u', unit_title='Chapter',
                            scholar_id='A', text='First.\r\n\r\n第二段。')
        self.other = dict(self.chapter, scholar_id='B', unit_id='v', document_id='e')
        self.raw = ('\ufeff' + '\r\n'.join(json.dumps(x, ensure_ascii=False)
                    for x in [self.chapter, self.other])).encode()

    def test_upload_preflight_raw_bytes_and_restart(self):
        data = self.store.upload(self.raw, r'C:\fakepath\章节.jsonl')
        self.assertEqual(data['name'], '章节.jsonl')
        self.assertEqual(data['authors']['A'], dict(chapters=1, sections=1, paragraphs=2))
        reopened = store.Store(self.root)
        self.assertEqual(reopened.datasets(), [data])
        self.assertEqual(reopened.source(data['id']).read_bytes(), self.raw)
        bad = dict(self.chapter, text='# Only a heading')
        with self.assertRaisesRegex(ValueError, 'Line 1'):
            reopened.upload(json.dumps(bad).encode(), 'bad.jsonl')
        self.assertEqual([p.name for p in reopened.folder.iterdir()], [data['id']])
        with self.assertRaises(KeyError):
            reopened.source('../runs/example')

    def test_pending_candidate_location_is_bound_to_the_review_and_author(self):
        ds = self.store.upload(self.raw, 'source.jsonl')
        cfg = dict(kind='corpus', dataset_id=ds['id'], author='A')
        candidate = dict(scholar_id='A', document_id='d', unit_id='u', text='First.第二段。',
                         source_spans=[[0,6],[10,14]])
        for stage, filename, field in [('boundary','passage_partition','candidate_id'),
                                       ('paragraph','paragraph_options','option_id'),
                                       ('sentence','sentence_candidates','candidate_id')]:
            with self.subTest(stage=stage):
                write_rows(self.engine / (filename+'.jsonl'), [dict(candidate, **{field:'x'})])
                target = dict(candidate_id='x', text=candidate['text'])
                if stage == 'sentence':
                    group = dict(candidate_id='block', segments=[dict(candidate_id=None, text=' '),target])
                elif stage == 'boundary':
                    group = dict(candidate_id='x', head='First.', tail='第二段。')
                else:
                    group = target
                job = dict(stage=stage, packet=dict(groups=[group]))
                source = self.store.review_source(cfg,self.engine,job,'x')
                self.assertEqual(source, dict(text=self.chapter['text'], unit_id='u', unit_title='Chapter',
                                              source_spans=candidate['source_spans']))
                with self.assertRaises(KeyError):
                    self.store.review_source(cfg,self.engine,job,'outside')
                with self.assertRaises(ValueError):
                    self.store.review_source(dict(cfg,author='B'),self.engine,job,'x')
                write_rows(self.engine / (filename+'.jsonl'), [dict(candidate, source_spans=[[0,4]], **{field:'x'})])
                with self.assertRaisesRegex(ValueError,'coordinates'):
                    self.store.review_source(cfg,self.engine,job,'x')
        with self.assertRaises(KeyError):
            self.store.review_source(dict(cfg,kind='tasks'),self.engine,job,'x')

    def test_boundary_packet_reads_complete_assigned_text_in_packet_order(self):
        middle = '🙂保留原文中间这一句。'
        first, last = '首' * 1000, '尾' * 900
        long_text = first + '\n' + middle + '\n' + last
        chapter = dict(self.chapter, text='短篇。\r\n\r\n' + long_text)
        ds = self.store.upload(json.dumps(chapter).encode(), 'book.jsonl')
        cfg = dict(kind='corpus', author='A', dataset_id=ds['id'])
        base = dict(scholar_id='A', document_id='d', unit_id='u')
        short = dict(base, candidate_id='short', text='短篇。', source_spans=[[0,3]])
        large = dict(base, candidate_id='large', text=long_text, source_spans=[[7,len(chapter['text'])]])
        groups = [dict(candidate_id='large', head=first, tail=last),
                  dict(candidate_id='short', head='短篇。', tail='短篇。')]
        job = dict(stage='boundary', packet=dict(groups=groups))
        partition = self.engine/'passage_partition.jsonl'
        write_rows(partition, [short, dict(short, candidate_id='not-offered'), large])
        self.assertEqual(self.store.review_passages(cfg,self.engine,job), {'items': [
            dict(candidate_id='large', text=long_text), dict(candidate_id='short', text='短篇。')]})
        with self.assertRaises(KeyError):
            self.store.review_passages(cfg,self.engine,dict(job,stage='paragraph'))
        with self.assertRaises(KeyError):
            self.store.review_passages(dict(cfg,kind='tasks'),self.engine,job)
        with self.assertRaises(ValueError):
            self.store.review_passages(dict(cfg,author='B'),self.engine,job)
        write_rows(partition, [short, dict(large, text=long_text.replace(middle, 'X'))])
        with self.assertRaisesRegex(ValueError,'coordinates'):
            self.store.review_passages(cfg,self.engine,job)
        write_rows(partition, [short])
        with self.assertRaises(KeyError):
            self.store.review_passages(cfg,self.engine,job)

    def test_pool_export_search_and_scoped_source(self):
        ds = self.store.upload(self.raw, 'two-authors.jsonl')
        cfg = dict(kind='corpus', mode='pools', author='A', dataset_id=ds['id'])
        protocol = dict(author='A', source_path=str(self.store.source(ds['id'])), source_sha256=ds['sha256'])
        write_json(self.engine / 'protocol.json', protocol)
        write_rows(self.engine / 'split_status.jsonl', [])
        write_rows(self.engine / 'pools/sentences.jsonl', [])
        write_rows(self.engine / 'pools/passages.jsonl', [])
        options = [dict(option_id='PQ1', text='中文', semantic_review='unreviewed'),
                   dict(option_id='PQ2', text='更多中文', semantic_review='unreviewed')]
        write_rows(self.engine / 'pools/paragraphs.jsonl', options)
        write_rows(self.engine / 'paragraphs.jsonl', [dict(sample_id='not-in-pool')])
        page = store.results(cfg, self.engine, 'paragraphs', '中文', 1, 1)
        self.assertEqual(page, dict(total=2, items=[dict(id='PQ2', record=options[1])]))
        with self.assertRaises(ValueError):
            store.results(cfg, self.engine, '../protocol')
        store.set_annotation(self.run, 'paragraphs', 'PQ2', 'flag', '检查')
        note = store.set_annotation(self.run, 'paragraphs', 'PQ2', 'reject', '已复核')
        notes = [note, dict(note, kind='sentences', item_id='PQ1')]
        for decision, expected in [('unmarked','PQ1'), ('reject','PQ2')]:
            filtered = store.results(cfg, self.engine, 'paragraphs', '中文', 0, 1,
                                     decision=decision, notes=notes)
            self.assertEqual((filtered['total'], filtered['items'][0]['id']), (1, expected))
        with ZipFile(store.download(cfg, self.engine, self.run)) as archive:
            self.assertEqual(json.loads(archive.read('source_units.jsonl')), self.chapter)
            self.assertEqual(json.loads(archive.read('annotations.json')), [note])
            self.assertNotIn('paragraphs.jsonl', archive.namelist())
            self.assertNotIn('pools/paragraph_questions.jsonl', archive.namelist())
            self.assertEqual(archive.read('pools/paragraphs.jsonl'),
                             (self.engine / 'pools/paragraphs.jsonl').read_bytes())

        write_json(self.engine/'protocol.json', dict(protocol, fiction_sampling={'version': 1}))
        question = dict(sample_id='CF001', masked_context='Before [MASK] After')
        write_rows(self.engine/'pools/paragraph_questions.jsonl', [question])
        with ZipFile(store.download(dict(cfg, genre='fiction'), self.engine, self.run)) as archive:
            self.assertNotIn('paragraph_questions.jsonl', archive.namelist())
            self.assertEqual(json.loads(archive.read('pools/paragraph_questions.jsonl')), question)

    def test_kept_export_scopes_chapters_and_reflects_latest_decisions(self):
        ds = self.store.upload(self.raw, 'chapters.jsonl')
        cfg = dict(kind='corpus', mode='pools', author='A', dataset_id=ds['id'])
        rows = [dict(option_id='P1', unit_id='u', source_spans=[[0,6]], text='First.'),
                dict(option_id='P2', unit_id='u', source_spans=[[10,14]], text='第二段。')]
        write_rows(self.engine / 'pools/paragraphs.jsonl', rows)
        store.set_annotation(self.run,'paragraphs','P1','flag','check')
        note = store.set_annotation(self.run,'paragraphs','P2','accept','保留原因')
        with ZipFile(store.download(cfg,self.engine,self.run,'accepted')) as archive:
            self.assertEqual(json.loads(archive.read('source_units.jsonl')),self.chapter)
            self.assertEqual(json.loads(archive.read('materials.jsonl')),
                dict(id='P2',kind='paragraphs',record=rows[1],annotation=note))
            reading = archive.read('阅读材料 - Reading copy.txt').decode()
            self.assertIn('第二段。', reading)
            self.assertNotIn('First.', reading)
        store.set_annotation(self.run,'paragraphs','P2','reject','updated')
        with self.assertRaises(store.EmptySelection):
            store.download(cfg,self.engine,self.run,'accepted')

    def test_reviewed_results_and_export_keep_audit_separate(self):
        cfg = dict(kind='corpus', mode='reviewed')
        final = dict(sample_id='final', candidate_id='old', text='source', source_spans=[[0, 6]])
        write_rows(self.engine / 'passages.jsonl', [final])
        write_rows(self.engine / 'pools/passages.jsonl', [dict(candidate_id='pool')])
        for name in ['paragraphs', 'sentences', 'split_status', 'remaining_passages', 'source_units',
                     'audit/boundary', 'audit/paragraph', 'audit/sentence', 'audit/unrelated']:
            write_rows(self.engine / (name + '.jsonl'), [])
        for name in ['protocol', 'verification', 'passage_selection', 'paragraph_selection', 'sentence_selection']:
            write_json(self.engine / (name + '.json'), {})
        (self.engine / 'README.md').write_text('engine readme', encoding='utf-8')
        self.assertEqual(store.result(cfg, self.engine, 'passages', 'final')['record'], final)
        with self.assertRaises(KeyError):
            store.result(cfg, self.engine, 'passages', 'pool')
        with ZipFile(store.download(cfg, self.engine, self.run)) as archive:
            self.assertIn('verification.json', archive.namelist())
            self.assertIn('audit/boundary.jsonl', archive.namelist())
            self.assertNotIn('audit/unrelated.jsonl', archive.namelist())
            self.assertNotIn('pools/passages.jsonl', archive.namelist())
            self.assertNotIn('paragraph_contexts.jsonl', archive.namelist())
            self.assertNotIn('paragraph_questions.jsonl', archive.namelist())

        write_json(self.engine/'protocol.json', dict(fiction_sampling={'version': 1}))
        parent = dict(candidate_id='FP00001', text='A context')
        write_rows(self.engine/'paragraph_contexts.jsonl', [parent])
        question = dict(sample_id='CF001', masked_context='A [MASK]')
        write_rows(self.engine/'paragraph_questions.jsonl', [question])
        with ZipFile(store.download(dict(cfg, genre='fiction'), self.engine, self.run)) as archive:
            self.assertEqual(json.loads(archive.read('paragraph_contexts.jsonl')), parent)
            self.assertEqual(json.loads(archive.read('paragraph_questions.jsonl')), question)
            self.assertEqual(archive.read('audit/paragraph.jsonl'), b'')

    def test_reading_copy_includes_original_context_and_checks_its_coordinates(self):
        ds = self.store.upload(self.raw, 'chapters.jsonl')
        cfg = dict(kind='corpus', mode='reviewed', author='A', dataset_id=ds['id'])
        context = self.chapter['text']
        for kind, field, span_field in [('paragraphs', 'context', 'context_source_spans'),
                                        ('sentences', 'paragraph', 'paragraph_source_spans')]:
            row = dict(sample_id='kept', unit_id='u', text='第二段。', source_spans=[[10,14]])
            row.update({field: context, span_field: [[0, len(context)]]})
            write_rows(self.engine/(kind+'.jsonl'), [row])
            store.set_annotation(self.run, kind, 'kept', 'accept', '')
        path = store.download(cfg, self.engine, self.run, 'accepted')
        expected = path.read_bytes()
        with ZipFile(path) as archive:
            reading = archive.read('阅读材料 - Reading copy.txt').decode('utf-8')
            self.assertIn('所在篇幅 / Source passage\n'+context, reading)
            self.assertIn('所在自然段 / Source paragraph\n'+context, reading)

        write_rows(self.engine/'sentences.jsonl', [dict(row, paragraph='Mismatched context.')])
        with self.assertRaisesRegex(ValueError, 'context'):
            store.download(cfg, self.engine, self.run, 'accepted')
        self.assertEqual(path.read_bytes(), expected)

    def test_fiction_bindings_drafts_and_failed_refresh(self):
        cfg = dict(kind='tasks', genre='fiction', write=True)
        task = dict(schema_version='apt_fiction_task_v1', perspective='observer')
        source = dict(id='F002', source='submitted text', source_sha256=fiction_digest('submitted text'),
                      source_key=['s', 'd', 'u', 'CP2'])
        link = dict(id='F002', row=1, source_key=source['source_key'], source_sha256=source['source_sha256'],
                    task_sha256=fiction_digest(task))
        draft = dict(id='F002', text='blind draft')
        write_json(self.engine / 'manifest.json', dict(records=[dict(source, id='F001'), source], prompts={}))
        write_rows(self.engine / 'tasks.jsonl', [task])
        write_json(self.engine / 'task_index.json', [link])
        write_json(self.engine / 'drafts.json', [draft])
        write_json(self.engine / 'failures.json', {'F001': 'ineligible'})
        self.assertEqual(store.result(cfg, self.engine, 'drafts', 'F002'),
                         dict(id='F002', record=draft, binding=link, source=source))
        store.set_annotation(self.run,'drafts','F002','accept','readable')
        store.set_annotation(self.run,'tasks','F002','flag','independent decision')
        with ZipFile(store.download(cfg,self.engine,self.run,'accepted')) as archive:
            kept = json.loads(archive.read('materials.jsonl'))
            self.assertEqual((kept['id'],kept['kind'],kept['record']), ('F002','drafts',draft))
            self.assertEqual((kept['source_task'],kept['source'],kept['source_run_binding']), (task,source,link))
            self.assertEqual(json.loads(archive.read('selection.json'))['count'], 1)
        path = store.download(cfg, self.engine, self.run)
        original = path.read_bytes()
        with ZipFile(path) as archive:
            self.assertEqual(json.loads(archive.read('sources.jsonl')), source)
            self.assertIn('drafts.json', archive.namelist())
            self.assertNotIn('manifest.json', archive.namelist())
        write_rows(self.engine / 'tasks.jsonl', [dict(task, perspective='changed')])
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            store.download(cfg, self.engine, self.run)
        self.assertEqual(original, path.read_bytes())

    def test_academic_line_binding_and_source_provenance(self):
        cfg = dict(kind='tasks', genre='academic')
        task = dict(schema_version='apt_task_v1_1', central_question='Question?')
        source = dict(fragment_id='F000002', source_text='material',
                      source_sha256=academic_digest('material'), provenance=dict(sample_id='CP9'))
        link = dict(fragment_id='F000002', task_line=1, task_sha256=academic_digest(task),
                    source_sha256=source['source_sha256'], audit_job_id='j9')
        write_rows(self.engine / 'outputs/tasks.jsonl', [task])
        write_rows(self.engine / 'private/task_index.jsonl', [link])
        write_rows(self.engine / 'private/sources.jsonl', [source])
        write_rows(self.engine / 'private/failed.jsonl', [])
        write_json(self.engine / 'progress.json', {})
        write_json(self.engine / 'private/state.json', {'jobs': []})
        self.assertEqual(store.result(cfg, self.engine, 'tasks', 'F000002'),
                         dict(id='F000002', record=task, binding=link, source=source))
        with ZipFile(store.download(cfg, self.engine, self.run)) as archive:
            self.assertEqual(json.loads(archive.read('sources.jsonl')), source)
            self.assertIn('private/task_index.jsonl', archive.namelist())
            self.assertNotIn('private/state.json', archive.namelist())
