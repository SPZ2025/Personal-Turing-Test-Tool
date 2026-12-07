"""Synthetic workflow fixtures; no semantic grades from this test enter pilot data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import task_stage as t


class FictionStageTests(TestCase):
    def test_language_is_optional_but_style_is_returned_for_revision(self):
        task = dict(scene_premise='客人登门', dramatic_pressure='主人不在', perspective='从客人的所见写起',
                    writing_constraints='用文言文写约500字。', narrative_progression=['客人叩门', '门房低声答话'])
        for text in ['用白话文写约800字。', '约500字。', 'Write 500 words in English.', '用文言文写约500字。',
                     '客人用诙谐的语气回答，门房却没有笑。', '他压低声音催促同伴。']:
            self.assertFalse(t.style_feedback(task | {'writing_constraints': text}, 'zh'))
        for text in ['用古雅的笔调叙述。', '文风不限。', '可用动作和视线写出诙谐。', 'Use a restrained tone.',
                     '用平实的语言写作。', '风格自选。', '全文采用短句。', 'Write in restrained prose.']:
            self.assertIn('narrative_progression', t.style_feedback(
                task | {'narrative_progression': ['客人叩门', text]}, 'en'))

        with TemporaryDirectory() as folder:
            source = Path(folder) / 'passages.jsonl'
            source.write_text(json.dumps({'sample_id':'p', 'text':'客人访友不遇。'}), encoding='utf-8')
            for legacy in (False, True):
                run = Path(folder) / str(legacy)
                t.init(source, run, 1, True)
                if legacy:
                    manifest = t.load(run/'manifest.json')
                    del manifest['language_policy']
                    t.save(run/'manifest.json', manifest)

                def submit(label, **answer):
                    job = t.load(run / 'jobs' / (label + '.json'))
                    t.save(Path(job['output_path']), {'input_hash': job['input_hash'],
                                                      'results': [dict(id='F001', **answer)]})
                    t.advance(run)

                submit('01-map', eligible=True, map='访友不遇')
                submit('02-task-1', task=task | {'writing_constraints': '语言古雅。'})
                submit('03-audit-1', scores=[5]*4, accept=True, reason='已通过')
                if not legacy:
                    self.assertFalse((run/'jobs/04-write-F001.json').exists())
                    revision = t.load(run/'jobs/02-task-2.json')['items'][0]
                    self.assertIn('writing_constraints', revision['revision_request'])
                    submit('02-task-2', task=task)
                    submit('03-audit-2', scores=[5]*4, accept=True, reason='已通过')
                expected = '语言古雅。' if legacy else task['writing_constraints']
                writer = t.load(run/'jobs/04-write-F001.json')['items'][0]
                self.assertEqual(writer['task']['writing_constraints'], expected)

    def test_blind_packets_and_audit_retry(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'passages.jsonl'
            run = root/'tasks'
            row = {'sample_id':'private-id','text':'某一条用于测试来源隔离的正文。'}
            source.write_text(json.dumps(row), encoding='utf-8')
            t.init(source, run, 1, True)

            def answer(label, result):
                job = t.load(run/'jobs'/(label+'.json'))
                t.save(Path(job['output_path']), {'input_hash':job['input_hash'],'results':[result | {'id':'F001'}]})
                t.advance(run)

            answer('01-map', {'eligible':True,'map':'测试场景'})
            job=t.load(run/'jobs/02-task-1.json')
            self.assertNotIn(row['text'], str(job))
            task=dict(scene_premise='处境',dramatic_pressure='压力',perspective='视角',
                      writing_constraints='限制',narrative_progression=['前','后'])
            answer('02-task-1', {'task':task})
            answer('03-audit-1', {'scores':[3,4,4,4],'accept':False,'reason':'补足处境'})
            self.assertFalse((run/'jobs/04-write-F001.json').exists())
            answer('02-task-2', {'task':task | {'scene_premise':'新处境'}})
            answer('03-audit-2', {'scores':[4]*4,'accept':True,'reason':'测试通过'})
            job=t.load(run/'jobs/04-write-F001.json')
            self.assertEqual(set(job['items'][0]), {'id','task'})
            self.assertNotIn('private-id', str(job))
            answer('04-write-F001', {'text':'测试写作响应'})
            self.assertEqual(t.load(run/'task_index.json')[0]['source_key'][-1], 'private-id')
            self.assertEqual(t.load(run/'drafts.json')[0]['text'], '测试写作响应')
            self.assertEqual(json.loads((run/'tasks.jsonl').read_text(encoding='utf-8'))['schema_version'],
                             'apt_fiction_task_v1')
            t.advance(run)
