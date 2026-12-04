"""Compare two completed fiction-writing experiments on their shared source passages."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from task_stage import digest, load


def read_completed(run):
    manifest = load(run / 'manifest.json')
    sources = {entry['id']: entry for entry in manifest['records']}
    drafts = load(run / 'drafts.json')
    by_id = {r['id']: r['text'] for r in drafts}
    with (run / 'tasks.jsonl').open(encoding='utf-8-sig') as stream:
        tasks = [json.loads(line) for line in stream if line.strip()]
    index = load(run / 'task_index.json')
    if (len(sources) != len(manifest['records']) or len(by_id) != len(drafts)
            or len(index) != len(by_id) or {r['id'] for r in index} != set(by_id)
            or sorted(r['row'] for r in index) != list(range(1, len(tasks) + 1))):
        raise ValueError(f'Incomplete or duplicate bindings in {run}')
    out = {}
    for row in index:
        local_id = row['id']
        record = sources[local_id]
        task = tasks[row['row'] - 1]
        key = tuple(row['source_key'])
        if (key in out or key != tuple(record['source_key']) or digest(record['source']) != row['source_sha256']
                or record['source_sha256'] != row['source_sha256'] or digest(task) != row['task_sha256']):
            raise ValueError(f'Source or task mismatch in {run}, {local_id}')
        if not isinstance(by_id[local_id], str) or not by_id[local_id].strip():
            raise ValueError(f'Missing draft in {run}, {local_id}')
        out[key] = (record['source'], task, by_id[local_id])
    return out


def render_runs(left, right, out, labels, passages=None):
    a, b = read_completed(left), read_completed(right)
    shared = [key for key in a if key in b]
    if not shared:
        raise ValueError('The two runs have no common completed source passages.')
    titles = {}
    if passages:
        for line in passages.read_text(encoding='utf-8-sig').split('\n'):
            if not line.strip():
                continue
            row = json.loads(line)
            key = tuple(row.get(k) for k in ('scholar_id', 'document_id', 'unit_id', 'sample_id'))
            if key in a and key in b:
                if row['text'] != a[key][0] or key in titles:
                    raise ValueError(f'Ambiguous or mismatched passage metadata: {key}')
                titles[key] = ' · '.join(str(row[k]) for k in
                                         ('scholar_name', 'document_title', 'chapter_title') if row.get(k))
    rows = []
    for key in shared:
        source, left_task, left_draft = a[key]
        right_source, right_task, right_draft = b[key]
        if source != right_source:
            raise ValueError(f'Source changed between runs: {key}')
        rows.append(dict(key=key, title=titles.get(key), source=source, tasks=[left_task, right_task], drafts=[left_draft, right_draft]))
    data = dict(rows=rows, labels=labels, left=len(a), right=len(b))
    encoded = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
    template = Path(__file__).with_name('compare_fiction_runs.html').read_text(encoding='utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    language_js = (Path(__file__).resolve().parents[1] / 'ui_language.js').read_text(encoding='utf-8')
    out.write_text(template.replace('/*LANGUAGE*/', language_js).replace('<!--DATA-->', encoded), encoding='utf-8')
    return len(rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('left', 'right', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--left-label', help='Display label for the first run')
    p.add_argument('--right-label', help='Display label for the second run')
    p.add_argument('--passages', type=Path, help='Optional reviewed passages.jsonl with book/chapter titles')
    args = p.parse_args()
    count = render_runs(args.left, args.right, args.out, [args.left_label or args.left.name, args.right_label or args.right.name], args.passages)
    print(f'{count} matched passages: {args.out}')

