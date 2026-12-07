from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pipeline as p
import sampling
from test_pipeline import TemporaryDirectory, target


class SamplingTests(TestCase):
    def test_mixed_literature_all_units_count_but_fiction_has_first_passage_choice(self):
        registry = {uid: ({}, {'literary_form': form}) for uid, form in
                    [('a', 'prose'), ('b', 'fiction'), ('c', 'prose'), ('d', 'prose')]}
        preferred = sampling.literary_priority(registry, 'fiction')
        self.assertEqual(preferred, {'b'})
        self.assertEqual(sampling.literary_priority(registry, 'academic'), set())
        chapters = [dict(unit_id=uid, document_id='book', token_count=125000, text='一次观察。') for uid in registry]
        with patch.object(p, 'count', return_value=150):
            plan = sampling.plan(p, chapters, 'reviewed', preferred=preferred)
        self.assertEqual(plan['total_tokens'], 500000)
        self.assertEqual(plan['targets'], {'passages': 40, 'paragraphs': 60, 'sentences': 80})
        self.assertEqual(plan['preferred_passage_units'], ['b'])
        self.assertLessEqual(plan['extraction_tokens'], 250000)
        self.assertEqual(set(plan['tokens_per_unit']), set(registry))
        self.assertEqual(sampling.literary_priority({'u': ({}, {})}, 'fiction'), set())
        with self.assertRaisesRegex(ValueError, 'literary_form'):
            sampling.literary_priority({'u': ({}, {'literary_form':'ficton'})}, 'fiction')

    def test_priority_preserves_prose_fallback_and_remaining_parents(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            scheme = {'targets': {'passages': 2}, 'preferred_passage_units': ['b','c']}
            p.write(run/'protocol.json', {'sampling': scheme})
            items = [target(word, candidate='CP'+uid, unit=uid)
                     for uid, word in zip('abcd', ('essay', 'novel', 'unusable', 'memoir'))]
            p.write_rows(run/'passage_partition.jsonl',items)
            reviews = {r['candidate_id']:{'decision':'drop' if r['unit_id']=='c' else 'keep'} for r in items}
            with patch.object(p,'stage_results',return_value=reviews):
                p.select_passages(run)
            self.assertEqual([r['unit_id'] for r in p.rows(run/'passages.jsonl')], ['b','a'])
            self.assertEqual([r['unit_id'] for r in p.rows(run/'remaining_passages.jsonl')], ['c','d'])

    def test_priority_does_not_override_budget_or_prevent_prose_only_runs(self):
        w = [('a','prose',300,4,4,4),('b','fiction',310,4,4,4)]
        self.assertEqual(sampling._scope(w,(2,2,2),310,{'fiction'}), ['fiction'])
        self.assertEqual(sampling._scope(w,(2,2,2),300,{'fiction'}), ['prose'])
        self.assertEqual(sampling._scope(w,(2,2,2),310), ['prose'])

    def test_additional_run_cannot_reintroduce_prior_review_material(self):
        with TemporaryDirectory() as tmp:
            run, prior = Path(tmp)/'new', Path(tmp)/'old'
            text = 'A distinctive line from the earlier review.'
            p.write_rows(prior/'chapters.jsonl',[{'text':text}])
            p.write_rows(run/'chapters.jsonl',[{'text':'Current chapter.'}])
            reg = {uid:({},dict(unit_id=uid,text=t)) for uid,t in
                   [('a',text),('b','Current chapter.'),('c','A copy of '+text),('d','Safe essay.')]}
            plan = dict(extraction_unit_ids=['a','b'],tokens_per_unit={u:1 for u in reg})
            kept, blocked = sampling.partition_reserve(p,run,'reviewed',{k:[] for k in sampling.RATES},
                                                        reg,plan,prior_runs=[prior])
            self.assertEqual([r['unit_id'] for r in kept],['d'])
            self.assertEqual(blocked, {'c':'exposed_text'})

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

    def _check_reserve(self, source, kept, *, groups=(), outputs=None, mode='reviewed'):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            total=sum(map(len,source.values()))
            frozen=dict(policy=sampling.DENSITY,mode=mode,extraction_unit_ids=['u1'],
                        tokens_per_unit={u:len(t) for u,t in source.items()},extraction_tokens=len(source['u1']),
                        total_tokens=total,targets=dict(passages=1,paragraphs=1,sentences=1))
            p.write(run/'protocol.json',{'sampling':frozen})
            p.write_rows(run/'chapters.jsonl',[{'text':source['u1']}])
            if groups:
                p.write(run/'jobs/boundary/b.json',{'groups':groups})
            registry={u:({},dict(unit_id=u,text=t)) for u,t in source.items()}
            outputs=outputs or {k:[] for k in sampling.RATES}
            sampling.finish(p,run,mode,outputs,registry)
            self.assertEqual([r['unit_id'] for r in p.rows(run/'training_reserve.jsonl')],kept)
            report=p.read(run/'sampling_report.json')
            self.assertEqual(report['excluded_unit_ids'],[u for u in source if u!='u1' and u not in kept])
            self.assertEqual(report['shortfall'],{k:n-len(outputs[k]) for k,n in frozen['targets'].items()})
            self.assertEqual(report['reserve_tokens']+report['extraction_tokens']+report['excluded_duplicate_tokens'],total)

    def test_reserve_excludes_seen_context_and_duplicate_training_units(self):
        source={'u1':'First part.\n\nSubstantive context.', 'u2':'Different, unused material.',
                'u3':'Citation: SUBSTANTIVE CONTEXT. ends here.', 'u4':'Extra SEEN OUTSIDE TARGET inside.',
                'u5':'Different, unused material.'}
        self._check_reserve(source,['u2'],groups=[{'before':'seen outside target'}])

    def test_reserve_counts_normalized_letters_and_digits_in_source_paragraphs(self):
        # The first numbered line has 14 letters/digits. NFKC expands ㍿ to 株式会社 on the next (15).
        source={'u1':'”\n……\n知道了。\n１２３４５６７８９０， 甲乙丙丁！\n１２３４５６７８９０， Ａ㍿。',
                'quote':'说完便走了。”', 'ellipsis':'等了很久……还没有消息。',
                'short':'他只说知道了。', 'fourteen':'例一 1234567890,甲乙丙丁! 完。',
                'fifteen':'例二 1234567890,a株式会社。完。'}
        for mode in ('pools','reviewed'):
            with self.subTest(mode=mode):
                self._check_reserve(source,['quote','ellipsis','short','fourteen'],mode=mode)

    def test_reserve_applies_the_same_cutoff_to_review_fragments(self):
        for field in ('head','tail','before','after','text','segments'):
            with self.subTest(field=field):
                fragments=['明白。','1234567890， 甲乙丙丁！','1234567890， 甲乙丙丁戊！']
                if field=='segments':
                    groups=[{'segments':[{'candidate_id':str(i),'text':s} for i,s in enumerate(fragments)]}]
                else:
                    groups=[{field:s} for s in fragments]
                source={'u1':'另一段取材原文。','short':'她回答明白。',
                        'fourteen':'引用 1234567890,甲乙丙丁!','fifteen':'引用 1234567890,甲乙丙丁戊!'}
                self._check_reserve(source,['short','fourteen'],groups=groups)

    def test_reserve_protects_short_selected_texts_and_full_contexts(self):
        # Distinct markers exercise each output field independently.
        outputs={'passages':[target('雾散了。')],
                 'paragraphs':[target('下雨了。') | {'context':'桥边有灯。'}],
                 'sentences':[target('出发！') | {'paragraph':'木船靠岸。'}]}
        source={'u1':'雾散了。\n下雨了。\n桥边有灯。\n出发！\n木船靠岸。\n再见。',
                'passage':'清晨雾散了。','paragraph':'忽然下雨了。','sentence':'现在出发！',
                'context':'那座桥边有灯。','parent':'一只木船靠岸。','unused':'说声再见。'}
        for mode in ('pools','reviewed'):
            with self.subTest(mode=mode):
                self._check_reserve(source,['unused'],outputs=outputs,mode=mode)

    def test_reserve_keeps_whole_chapter_checks_for_short_text(self):
        source={'u1':'前文\nＡＢＣ\n后文','copy':'前文 abc 后文','embedded':'a B c',
                'first':'Ｎｅｗ！','duplicate':'new!','different':'new! 的后续。'}
        self._check_reserve(source,['first','different'])
