"""Assemble one author project's verified corpus, writing tasks and remaining text."""
from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from fiction_sampling import paragraph_questions
from source_utils import source_excerpt
from task_stage import check_row as check_fiction_row
from tools.argument_aware.pipeline import validate_task as validate_academic_task
from workbench_store import CORPUS_KINDS, _encoded, _inside, _json, _rows, _task_items, verify_source_spans


CORPUS_FILES = ('verification.json', 'sampling_report.json', 'protocol.json', 'chapters.jsonl',
                'passages.jsonl', 'paragraphs.jsonl', 'sentences.jsonl', 'training_reserve.jsonl', 'source_units.jsonl')
TASK_FILES = {
    'fiction': ('task_index.json', 'manifest.json', 'tasks.jsonl', 'failures.json'),
    'academic': ('progress.json', 'private/sources.jsonl', 'private/task_index.jsonl', 'outputs/tasks.jsonl'),
}
POOL_FILES = ('sampling_report.json', *(f'pools/{k}.jsonl' for k in CORPUS_KINDS))


def stamps(paths):
    """Cheap change detection for locally owned immutable artifacts (missing files included)."""
    result = []
    for path in paths:
        try:
            stat = path.stat()
        except FileNotFoundError:
            result.append(None)
        else:
            result.append([stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns])
    return result


def engine_paths(folder, names):
    engine = _inside(folder, 'engine')
    return [_inside(engine, name) for name in names]


def preview_counts(engine):
    files = [_inside(engine, f'pools/{k}.jsonl') for k in CORPUS_KINDS]
    require(all(path.is_file() for path in files), 'Candidate pool file is missing')
    report = _inside(engine, 'sampling_report.json')
    sampling = _json(report) if report.is_file() else {}
    if sampling.get('phase') == 'complete' and sampling.get('mode') == 'pools':
        values = {k:sampling['selected'][k] for k in CORPUS_KINDS}
    else:
        values = {}
        for kind, path in zip(CORPUS_KINDS, files):
            with path.open('rb') as stream:
                values[kind] = sum(1 for line in stream if line.strip())
    require(all(type(n) is int and n >= 0 for n in values.values()), 'Invalid candidate pool counts')
    return values


def require(condition, message):
    if not condition:
        raise ValueError(message)


def corpus_counts(engine):
    selected = _json(_inside(engine, 'verification.json'))['counts']
    counts = {k: selected[k] for k in CORPUS_KINDS}
    require(all(type(n) is int and n >= 0 for n in counts.values()), 'Invalid extraction counts')
    for name in (*CORPUS_KINDS, 'source_units'):
        require(_inside(engine, name + '.jsonl').is_file(), 'Missing reviewed output: ' + name)
    report = _inside(engine, 'sampling_report.json')
    if report.is_file():
        sampling = _json(report)
        require(sampling.get('phase') == 'complete' and sampling.get('selected') == counts,
                'Sampling report does not match reviewed results')
        reserve = sampling['reserve_chapters']
        require(type(reserve) is int and reserve >= 0, 'Invalid training reserve count')
        require(_inside(engine, 'training_reserve.jsonl').is_file(), 'Training reserve file is missing')
    else:
        # Before density sampling, every chapter of the author was used for extraction.
        require(not _json(_inside(engine, 'protocol.json')).get('sampling'), 'Final sampling report is missing')
        reserve = 0
    return dict(counts, tasks=None, training_reserve=reserve)


def task_count(child, engine):
    genre = child['config']['genre']
    require(all(_inside(engine, name).is_file() for name in TASK_FILES[genre]), 'Writing task file is missing')
    if genre == 'fiction':
        return len(_json(_inside(engine, 'task_index.json')))
    count = _json(_inside(engine, 'progress.json'))['approved']
    require(type(count) is int and count >= 0, 'Invalid task count')
    return count


def _write_rows(archive, name, rows):
    with archive.open(name + '.jsonl', 'w', force_zip64=True) as stream:
        for row in rows:
            stream.write((_encoded(row) + '\n').encode('utf-8'))


def _read_corpus(engine, units, expected):
    targets = {}
    occupied = defaultdict(list)
    ids = set()
    for kind in CORPUS_KINDS:
        targets[kind] = records = list(_rows(_inside(engine, kind + '.jsonl')))
        require(len(records) == expected[kind], 'Result count changed: ' + kind)
        for row in records:
            uid, sid = row['unit_id'], row['sample_id']
            unit = units.get(uid)
            require(unit and all(row[k] == unit[k] for k in ('scholar_id', 'document_id')),
                    'Corpus item does not belong to the original author and chapter')
            require(isinstance(sid, str) and sid and sid not in ids, 'Duplicate or missing sample ID')
            ids.add(sid)
            verify_source_spans(unit['text'], row['source_spans'], row['text'])
            occupied[uid].extend(row['source_spans'])
            if kind in ('paragraphs', 'sentences'):
                field = 'context' if kind == 'paragraphs' else 'paragraph'
                spans = row[field+'_source_spans']
                verify_source_spans(unit['text'], spans, row[field])
                require(source_excerpt(row[field], spans, row['source_spans']) == row['text'],
                        'Target is outside its recorded context')
    return targets, occupied


def _remaining(units, occupied):
    for uid, unit in units.items():
        text = unit['text']
        start = 0
        for left, right in [*sorted(occupied[uid]), (len(text), len(text))]:
            require(left >= start, 'Reviewed targets overlap')
            excerpt = text[start:left]
            if excerpt.strip():
                yield {k: unit[k] for k in ('scholar_id', 'document_id', 'unit_id')} | {
                    'source_spans': [[start, left]], 'text': excerpt}
            start = right


def _reserve(engine, units, occupied, expected):
    report_file = _inside(engine, 'sampling_report.json')
    if not report_file.is_file():
        exposed = {row['unit_id'] for row in _rows(_inside(engine, 'chapters.jsonl'))}
        require(exposed == units.keys(), 'Cannot establish the training reserve for this older run')
        return []
    report = _json(report_file)
    active = set(report['extraction_unit_ids'])
    excluded = set(report['excluded_unit_ids'])
    reserve = list(_rows(_inside(engine, 'training_reserve.jsonl')))
    kept = {r['unit_id'] for r in reserve}
    require(len(kept) == len(reserve) == expected and active | excluded | kept == units.keys()
            and not (kept & (active | excluded) or active & excluded)
            and set(occupied).issubset(active), 'Training reserve does not match the extraction scope')
    require(all(r == units[r['unit_id']] for r in reserve), 'Training chapter differs from its original')
    return reserve


def _tasks(child, engine, passages, expected):
    by_passage = {row['sample_id']: row for row in passages}
    if not child:
        require(not passages, 'Writing tasks are incomplete')
        return [], []
    cfg = child['config']
    fiction = cfg['genre'] == 'fiction'
    sources = (_json(_inside(engine, 'manifest.json'))['records'] if fiction
               else _rows(_inside(engine, 'private/sources.jsonl')))
    inputs = {}
    passage_ids = set()
    for s in sources:
        if fiction:
            author, document, unit, passage_id = s['source_key']
            source_id, text = s['id'], s['source']
        else:
            provenance = s['provenance']
            author, document, unit, passage_id = (provenance[k] for k in ('scholar_id','document_id','unit_id','sample_id'))
            source_id, text = s['fragment_id'], s['source_text']
        passage = by_passage.get(passage_id)
        require(passage and text == passage['text'] and
                (author,document,unit) == tuple(passage[k] for k in ('scholar_id','document_id','unit_id')),
                'Writing task source does not match its parent passage')
        if not fiction:
            require(provenance.get('source_spans') == passage['source_spans'], 'Writing task passage offsets changed')
        require(source_id not in inputs and passage_id not in passage_ids, 'Duplicate writing task input')
        inputs[source_id] = passage_id
        passage_ids.add(passage_id)
    require(passage_ids == by_passage.keys(), 'Writing task run did not cover every parent passage')
    tasks, index = [], []
    for item in _task_items(cfg, engine, 'tasks'):
        binding = item['binding']
        passage_id = inputs[item['id']]
        task = item['record']
        if fiction:
            fields = {k:v for k,v in task.items() if k != 'schema_version'}
            require(task.get('schema_version') == 'apt_fiction_task_v1' and
                    check_fiction_row('task', dict(task=fields)), 'Invalid fiction task schema')
        else:
            validate_academic_task(task)
        tasks.append(task)
        index.append(dict(task_line=len(tasks), task_id=item['id'], passage_id=passage_id,
                          unit_id=by_passage[passage_id]['unit_id'], task_sha256=binding['task_sha256'],
                          source_sha256=binding['source_sha256']))
    require(len(tasks) == expected, 'Task output count changed')
    accepted = {row['task_id'] for row in index}
    if fiction:
        excluded = _json(_inside(engine, 'failures.json'))
        require(excluded.keys() == inputs.keys() - accepted and
                all(reason in ('ineligible','review_required') for reason in excluded.values()),
                'Writing tasks are missing a terminal review outcome')
    else:
        states = _json(_inside(engine, 'progress.json'))['states']
        require(states.keys() == inputs.keys() and {key for key, state in states.items() if state == 'approved'} == accepted
                and all(state in ('approved','ineligible','needs_human_review') for state in states.values()),
                'Writing tasks are missing a terminal review outcome')
    return tasks, index


def write_archive(folder, parent, child, source, state):
    """Publish atomically under the corpus run lock (also held while HTTP streams it)."""
    engine = _inside(folder, 'engine')
    cfg = parent['config']
    inputs = [source, _inside(folder, 'run.json'), *engine_paths(folder, CORPUS_FILES)]
    child_folder = folder.parent / child['id'] if child else None
    if child:
        inputs.extend([_inside(child_folder, 'run.json'), *engine_paths(child_folder, TASK_FILES[child['config']['genre']])])
    target, receipt = (_inside(folder, name) for name in ('project.zip','project-cache.json'))
    # A cache is local to this workspace. After a restart both the produced ZIP
    # and its immutable engine inputs must still be the same files.
    key = dict(version=2, corpus=parent['id'], child=state['task_run_id'], inputs=stamps(inputs))
    if target.is_file() and receipt.is_file():
        try:
            cached = _json(receipt)
        except (OSError, ValueError):
            cached = None
        if cached == dict(key, archive=stamps([target])):
            return target
    units = {}
    for unit in _rows(source):
        if unit['scholar_id'] == cfg['author']:
            uid = unit['unit_id']
            require(uid not in units, 'Duplicate source chapter in upload')
            units[uid] = unit
    snapshot_ids = set()
    for row in _rows(_inside(engine, 'source_units.jsonl')):
        uid = row['unit_id']
        require(uid not in snapshot_ids and units.get(uid) == row,
                'The corpus source snapshot differs from the uploaded chapters')
        snapshot_ids.add(uid)
    require(units and snapshot_ids == units.keys(), 'The corpus source snapshot is incomplete')
    counts = state['counts'].copy()
    targets, occupied = _read_corpus(engine, units, counts)
    protocol = _inside(engine, 'protocol.json')
    automatic = protocol.is_file() and 'fiction_sampling' in _json(protocol)
    if automatic:
        require(all(row.get('semantic_review') == 'unreviewed' and 'paragraph_review' not in row
                    for row in targets['paragraphs']), 'Invalid review status for automatically sampled paragraphs')
    reserve = _reserve(engine, units, occupied, counts['training_reserve'])
    child_engine = _inside(child_folder, 'engine') if child else None
    tasks, index = _tasks(child, child_engine, targets['passages'], counts['tasks'])
    paired = {r['passage_id'] for r in index}
    missing = [r['sample_id'] for r in targets['passages'] if r['sample_id'] not in paired]
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / 'project.zip'
        with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
            for name, rows in targets.items():
                _write_rows(archive, name, rows)
            if automatic:
                _write_rows(archive, 'paragraph_questions', paragraph_questions(targets['paragraphs']))
                counts['paragraph_questions'] = len(targets['paragraphs'])
            _write_rows(archive, 'tasks', tasks)
            _write_rows(archive, 'task_index', index)
            _write_rows(archive, 'training_reserve', reserve)
            _write_rows(archive, 'source_units', units.values())
            remaining_count = 0
            with archive.open('remaining_text.jsonl', 'w', force_zip64=True) as stream:
                for row in _remaining(units, occupied):
                    stream.write((_encoded(row) + '\n').encode('utf-8'))
                    remaining_count += 1
            manifest = dict(format='workbench-project-v1', corpus_run_id=parent['id'],
                            task_run_id=state['task_run_id'], dataset_id=cfg['dataset_id'],
                            author=cfg['author'], genre=cfg['genre'],
                            counts=dict(counts, remaining_text=remaining_count, source_units=len(units)),
                            passages_without_approved_task=missing,
                            selection=('All pipeline outputs, independently of reader annotations. '
                                       'Fiction paragraphs are sampled automatically without semantic review.'
                                       if automatic else 'All pipeline-approved outputs, independently of reader annotations.'),
                            task_binding='Join task_index.task_line (one-based) to tasks.jsonl and passage_id to passages.sample_id.',
                            remaining_text='Nonblank contiguous regions of original chapters after subtracting only target spans. May contain review context or whole training chapters.',
                            training_reserve='Whole chapters held out from extraction and screened for exposure by the sampling pipeline.',
                            coordinates='Zero-based half-open Unicode character offsets in source_units.text.')
            archive.writestr('manifest.json', _encoded(manifest) + '\n')
        require(key['inputs'] == stamps(inputs), 'Project files changed during export')
        path.replace(target)
        cache = Path(temp) / 'cache.json'
        cache.write_text(json.dumps(dict(key, archive=stamps([target]))), encoding='utf-8')
        cache.replace(receipt)
    return target
