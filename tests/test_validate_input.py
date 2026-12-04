import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from input_data import markdown_sections, validate_input
from source_utils import paragraphs


class InputPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'chapters.jsonl'
        self.row = dict(scholar_id='a', document_id='d', unit_id='u', document_title='Book',
                        unit_title='Chapter', text='A preface.\n\n## Section\nFirst.\n\nSecond.')

    def write(self, row):
        self.source.write_text(json.dumps(row, ensure_ascii=False) + '\n', encoding='utf-8')

    def test_counts_nonempty_sections_and_paragraphs(self):
        self.write(self.row)
        self.assertEqual(validate_input(self.source), {'a':dict(chapters=1, sections=2, paragraphs=3)})
        with self.assertRaisesRegex(ValueError, 'No input records'):
            validate_input(self.source, 'absent')

    def test_mixed_breaks_preserve_nested_headings_and_raw_offsets(self):
        text = '开篇😀。\r\n# 第一章\n## 小节\u2028第一段。\x85 \u2029　　第二段。\r收尾。'
        self.write(self.row | {'text': text})
        self.assertEqual(validate_input(self.source)['a'], dict(chapters=1, sections=2, paragraphs=4))
        (_, _, _), (start, end, path) = markdown_sections(text)
        self.assertEqual([node['title'] for node in path], ['第一章', '小节'])
        self.assertEqual([text[start+a:start+b] for a,b in paragraphs(text[start:end])], ['第一段。','第二段。','收尾。'])

    def test_nonobject_record_has_line_number(self):
        self.source.write_text('\n42\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Line 2: expected a JSON object'):
            validate_input(self.source)
