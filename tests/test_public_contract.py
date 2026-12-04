"""Public chapter input, independent pools and reviewer request contracts."""
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from io import BytesIO

import pipeline as p
from review_client import complete
from test_pipeline import TemporaryDirectory, target


class PublicContractTests(TestCase):
    def test_pool_overlap_containment_and_touching_boundaries(self):
        whole = target('Alpha Bravo', start=0)
        nested = target('Alpha', start=0)
        partial = target('Bravo Charlie', start=6)
        adjacent = target(' Delta', start=11)
        copied = target('ALPHA', unit='another')
        self.assertEqual(p.nonconflicting([whole, nested, partial, adjacent, copied]), [whole, adjacent])

    def test_unallocated_short_chapter_supplies_a_paragraph(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            middle = ' '.join('detail' for _ in range(120)) + '.'
            text = 'Earlier context.\n\n' + middle + '\n\nLater context.'
            p.write_rows(run / 'chapters.jsonl', [target(text)])
            p.write_rows(run / 'passage_partition.jsonl', [])
            with patch.object(p, 'count', side_effect=lambda s: len(s.split())):
                p.select_passages(run)
                p.prepare_paragraph_options(run)
                parent, = p.rows(run / 'remaining_passages.jsonl')
                option, = p.rows(run / 'paragraph_options.jsonl')
                self.assertEqual(parent['pool_reason'], 'no_passage')
                self.assertEqual(option['text'], middle)
                p.export_pools(run)
                sample, = p.rows(run / 'pools/paragraphs.jsonl')
                self.assertEqual(sample['semantic_review'], 'unreviewed')
                self.assertEqual(sample['context'], text)
                self.assertEqual(p.restore(text, sample['source_spans']), middle)

    def test_paragraph_context_leak_in_either_direction(self):
        a = target('Answer A', unit='u') | {'passage_id': 'p1'}
        b = target('Answer B', unit='v') | {'passage_id': 'p2'}
        left = 'First. Answer A. Last.'
        right = 'First. Answer B. Last.'
        self.assertFalse(p.paragraph_conflict(a, left, b, right))
        self.assertTrue(p.paragraph_conflict(a, left, b, right + ' ANSWER   A'))
        self.assertTrue(p.paragraph_conflict(a, left + ' Answer B', b, right))
        self.assertTrue(p.paragraph_conflict(a, left, b | {'passage_id': 'p1'}, right))

    def test_markdown_hierarchy_and_crlf_source_coordinates(self):
        text = '序言。\r\n# 总章\r\n## 甲\r\nCHAPTER II\r\n\r\n第一节 内容。\r\n### 子节\r\n乙。\r\n## 乙\r\n丙。'
        regions = list(p.input_data.markdown_sections(text))
        self.assertEqual([text[a:b].strip() for a,b,_ in regions],
                         ['序言。', 'CHAPTER II\r\n\r\n第一节 内容。', '乙。', '丙。'])
        self.assertEqual([[h['title'] for h in path] for _,_,path in regions],
                         [[], ['总章', '甲'], ['总章', '甲', '子节'], ['总章', '乙']])

    def test_setext_and_literal_heading_examples(self):
        text = 'Part One\n========\nBody.\n\nSection\n-------\n#NoSpace\n\n> # quote\n\n```\n# code\n```'
        sections = list(p.input_data.markdown_sections(text))
        self.assertEqual(len(sections), 2)
        self.assertEqual(sections[-1][2], [{'level': 1, 'title': 'Part One'}, {'level': 2, 'title': 'Section'}])
        self.assertTrue(text[sections[-1][0]:].startswith('#NoSpace'))

    def test_client_sends_only_semantic_input_to_the_given_endpoint(self):
        result = {'results': []}
        response = {'choices': [{'message': {'content': json.dumps(result)}}]}
        job = {'prompt': 'review criteria', 'groups': [{'candidate_id': 'A'}], 'output_path': 'private-local-path'}
        endpoint = 'https://example.test/review'
        with patch('review_client.urlopen', return_value=BytesIO(json.dumps(response).encode())) as send:
            self.assertEqual(complete(job, endpoint, 'demo-model', None, 5), result)
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, endpoint)
            body = json.loads(request.data)
            self.assertEqual(body['model'], 'demo-model')
            self.assertEqual(json.loads(body['messages'][1]['content']), job['groups'])
            self.assertNotIn('private-local-path', request.data.decode())
