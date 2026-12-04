from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pipeline as p
import sampling
from test_pipeline import TemporaryDirectory, target


class SamplingTests(TestCase):
    def test_targets_and_halves(self):
        self.assertEqual(list(sampling.targets_for_tokens(500000).values()), [40,60,80])
        self.assertEqual(list(sampling.targets_for_tokens(250000).values()), [20,30,40])
        self.assertEqual(list(sampling.targets_for_tokens(6250).values()), [1,1,1])
        self.assertEqual(list(sampling.targets_for_tokens(0).values()), [0,0,0])
        # Over half the source is one large unit. Other units must be preferred.
        w = [('a','u1',700,8,8,8),('a','u2',100,2,2,2),('a','u3',100,3,3,3)]
        self.assertEqual(sampling._scope(w,(2,2,2),450),['u2'])
        self.assertEqual(sampling._scope(w,(4,4,4),450),['u2','u3'])
        self.assertEqual(sampling._scope([w[0]],(2,2,2),700),['u1'])

    def test_approved_passages_beyond_quota_become_available(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            p.write(run/'protocol.json',{'sampling':{'targets':{'passages':1}}})
            items=[target(word,candidate='CP'+str(i),unit='u'+str(i)) for i,word in enumerate(('alpha','beta','beta'))]
            p.write_rows(run/'passage_partition.jsonl',items)
            with patch.object(p,'stage_results',return_value={r['candidate_id']:{'decision':'keep'} for r in items}):
                p.select_passages(run)
            self.assertEqual(len(p.rows(run/'passages.jsonl')),1)
            self.assertEqual([r['pool_reason'] for r in p.rows(run/'remaining_passages.jsonl')],['over_quota','duplicate'])
            self.assertEqual(p.read(run/'passage_selection.json')['duplicates'],1)

    def test_quick_export_caps_each_independent_pool(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            caps=dict(passages=1,paragraphs=2,sentences=3)
            p.write(run/'protocol.json',{'sampling':{'targets':caps}})
            words=['blue','yellow','green','purple']
            passages=[target(word,candidate='CP'+str(i),unit='u'+str(i)) for i,word in enumerate(words)]
            paras=[r|{'passage_id':r['candidate_id'],'option_id':'O'+str(i)} for i,r in enumerate(passages)]
            p.write_rows(run/'passage_partition.jsonl',passages)
            with patch.object(p,'chapter_contexts',return_value=[]), patch.object(p,'prepare_paragraph_options'), \
                    patch.object(p,'nominate_paragraphs',return_value=paras), \
                    patch.object(p,'prepare_sentence_candidates',return_value=passages), \
                    patch.object(p,'load_units',return_value={}), patch.object(sampling,'finish'):
                p.export_pools(run)
            for kind,n in caps.items():
                records=p.rows(run/'pools'/(kind+'.jsonl'))
                self.assertEqual(len(records),n)
                self.assertTrue(all(r['semantic_review']=='unreviewed' for r in records))

    def test_paragraph_jobs_stop_at_global_budget(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            p.write(run/'protocol.json',{'sampling':{'targets':{'paragraphs':1}}})
            rows=[target(word,candidate='CP'+str(i),unit='u'+str(i))|
                  {'boundary_review':{'decision':'keep'},'pool_reason':'over_quota'}
                  for i,word in enumerate(('alpha','beta'))]
            p.write_rows(run/'passages.jsonl',[])
            p.write_rows(run/'remaining_passages.jsonl',rows)
            p.write_rows(run/'paragraph_options.jsonl',[r|{'option_id':r['candidate_id'],'passage_id':r['candidate_id'],
                'complete_natural_paragraph':True} for r in rows])
            with patch.object(p,'stage_results',return_value={}):
                first=p.incremental.paragraph_progress(p,run)
                self.assertEqual(len(first['next_options']),1)
            with patch.object(p,'stage_results',return_value={'CP0':{'decision':'keep'}}):
                second=p.incremental.paragraph_progress(p,run)
                self.assertTrue(second['complete'])
                self.assertEqual(len(second['chosen']),1)

    def test_reserve_excludes_seen_context_and_duplicate_training_units(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            source={'u1':'First part.\n\nSubstantive context.', 'u2':'Different, unused material.',
                    'u3':'Citation: SUBSTANTIVE CONTEXT. ends here.', 'u4':'Extra SEEN OUTSIDE TARGET inside.',
                    'u5':'Different, unused material.'}
            total=sum(map(len,source.values()))
            frozen=dict(policy=sampling.DENSITY,mode='reviewed',extraction_unit_ids=['u1'],
                        tokens_per_unit={u:len(t) for u,t in source.items()},extraction_tokens=len(source['u1']),
                        total_tokens=total,targets=dict(passages=1,paragraphs=1,sentences=1))
            p.write(run/'protocol.json',{'sampling':frozen})
            p.write_rows(run/'chapters.jsonl',[{'text':source['u1']}])
            p.write(run/'jobs/boundary/b.json',{'groups':[{'before':'seen outside target'}]})
            registry={u:({},dict(unit_id=u,text=t)) for u,t in source.items()}
            sampling.finish(p,run,'reviewed',{k:[] for k in sampling.RATES},registry)
            self.assertEqual([r['unit_id'] for r in p.rows(run/'training_reserve.jsonl')],['u2'])
            report=p.read(run/'sampling_report.json')
            self.assertEqual(report['shortfall'],frozen['targets'])
            self.assertEqual(report['reserve_tokens']+report['extraction_tokens']+report['excluded_duplicate_tokens'],total)
