import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from task_stage import digest, save
from tools.compare_fiction_runs import render_runs


class CompareRunsTests(unittest.TestCase):
    def write_run(self, path, items):
        sources, drafts, index, tasks = [], [], [], []
        for n, (sample, text) in enumerate(items, 1):
            local = f'F{n:03}'
            key = ['author', 'book', 'chapter', sample]
            sources.append(dict(id=local, source_key=key, source=text, source_sha256=digest(text)))
            drafts.append(dict(id=local, text=f'New prose about {sample}.'))
            task = dict(scene_premise=sample)
            tasks.append(json.dumps(task))
            index.append(dict(id=local, source_key=key, source_sha256=digest(text),
                              task_sha256=digest(task), row=n))
        save(path/'manifest.json', dict(records=sources))
        save(path/'drafts.json', drafts)
        save(path/'task_index.json', index)
        (path/'tasks.jsonl').write_text('\n'.join(tasks), encoding='utf8')

    def test_matches_source_keys_across_different_local_ids(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            left, right, page = root/'a', root/'b', root/'out.html'
            self.write_run(left, [('one', 'First'), ('two', 'Second </script>')])
            self.write_run(right, [('two', 'Second </script>')])
            self.assertEqual(render_runs(left, right, page, ['a', 'b']), 1)
            payload = page.read_text(encoding='utf8').split('id="data">', 1)[1].split('</script>', 1)[0]
            result = json.loads(payload)
            self.assertEqual((result['left'], result['right']), (2, 1))
            self.assertEqual(result['rows'][0]['source'], 'Second </script>')
            self.write_run(right, [('two', 'Different edition')])
            with self.assertRaisesRegex(ValueError, 'Source changed'):
                render_runs(left, right, page, ['a', 'b'])
