"""Synthetic workflow fixtures; no semantic grades from this test enter pilot data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import task_stage as t


class FictionStageTests(TestCase):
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
