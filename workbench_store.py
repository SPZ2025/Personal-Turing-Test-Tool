"""Persistent uploads, immutable engine results and local human annotations."""
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from input_data import markdown_sections, validate_input
from source_utils import restore
from task_stage import digest as fiction_digest
from tools.argument_aware.pipeline import digest as academic_digest


CORPUS_KINDS = ('passages', 'paragraphs', 'sentences')
DECISIONS = ('accept', 'reject', 'flag')


def _inside(root, relative):
    """A fixed artifact name must still resolve inside its owning directory."""
    root = Path(root).resolve()
    expected = root / relative
    path = expected.resolve()
    if path != expected or not path.is_relative_to(root):
        raise ValueError('Artifact path redirects away from its expected location')
    return path


def _json(path):
    with path.open(encoding='utf-8-sig') as stream:
        return json.load(stream)


def _rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def verify_source_spans(source, spans, expected):
    """Validate ordered Unicode offsets before using them for display or delivery."""
    if not isinstance(spans, list) or not spans:
        raise ValueError('Missing source coordinates')
    end = 0
    for pair in spans:
        if not isinstance(pair, list) or len(pair) != 2 or not all(type(v) is int for v in pair):
            raise ValueError('Invalid source span')
        start, stop = pair
        if not end <= start < stop <= len(source):
            raise ValueError('Unordered or out-of-range source span')
        end = stop
    if restore(source, spans) != expected or not expected.strip():
        raise ValueError('Source coordinates do not match the text')


def _verify_review_record(author, unit, record, choice, stage):
    text = record['text']
    if stage == 'boundary':
        matches = text.startswith(choice['head']) and text.endswith(choice['tail'])
    else:
        matches = text == choice['text']
    if (not matches or unit['scholar_id'] != author
            or any(unit[k] != record[k] for k in ('scholar_id', 'document_id'))):
        raise ValueError('Candidate differs from its assigned source')
    verify_source_spans(unit['text'], record['source_spans'], text)


class Store:
    def __init__(self, root):
        self.folder = _inside(root, 'datasets')
        self.folder.mkdir(parents=True, exist_ok=True)

    def upload(self, raw: bytes, name: str):
        if not isinstance(raw, bytes) or not isinstance(name, str) or not name.strip():
            raise ValueError('Expected a named UTF-8 JSONL file')
        # The original filename is a display label only. Browsers can supply a path.
        name = PureWindowsPath(name.strip()).name
        if not name or any(ord(ch) < 32 for ch in name):
            raise ValueError('Invalid dataset name')
        did = uuid.uuid4().hex
        with TemporaryDirectory(prefix='.upload-', dir=self.folder) as tmp:
            staged = Path(tmp) / 'dataset'
            staged.mkdir()
            source = staged / 'source.jsonl'
            source.write_bytes(raw)
            authors = validate_input(source)
            meta = dict(id=did, name=name, authors=authors, bytes=len(raw),
                        sha256=hashlib.sha256(raw).hexdigest(),
                        created_at=datetime.now(timezone.utc).isoformat())
            (staged / 'dataset.json').write_text(_encoded(meta), encoding='utf-8')
            staged.rename(self.folder / did)
        return meta

    def _file(self, did, name):
        if not isinstance(did, str) or not re.fullmatch('[0-9a-f]{32}', did):
            raise KeyError('Unknown dataset')
        path = _inside(self.folder, Path(did) / name)
        if not path.is_file():
            raise KeyError('Unknown dataset')
        return path

    def source(self, did):
        return self._file(did, 'source.jsonl')

    def dataset(self, did):
        return _json(self._file(did, 'dataset.json'))

    def datasets(self):
        entries = (self.dataset(p.name) for p in self.folder.iterdir()
                   if re.fullmatch('[0-9a-f]{32}', p.name) and p.is_dir())
        return sorted(entries, key=lambda item: item['created_at'], reverse=True)

    def excerpt(self, did, author):
        """Preview the opening of the author's first chapter, in source order."""
        for offset, row in enumerate(_rows(self.source(did))):
            if row['scholar_id'] == author:
                start, end, _ = next(markdown_sections(row['text']))
                body = row['text'][start:end].strip()
                return {key: row[key] for key in ('scholar_id', 'document_title', 'unit_id', 'unit_title')} | {
                    'unit_offset': offset, 'excerpt': body[:220], 'truncated': len(body) > 220}
        raise KeyError('No chapter for this author')

    def units(self, did, query, offset, limit):
        query = query.casefold().strip()
        total, items = 0, []
        for row in _rows(self.source(did)):
            meta = {key:row[key] for key in ('scholar_id','document_id','document_title','unit_id','unit_title')}
            if query and not any(query in value.casefold() for value in meta.values()):
                continue
            if offset <= total < offset + limit:
                items.append(dict(meta, characters=len(row['text'])))
            total += 1
        return {'total':total,'items':items}

    def unit(self, did, uid):
        for row in _rows(self.source(did)):
            if row['unit_id'] == uid:
                return row
        raise KeyError('Unknown source chapter')

    def review_passages(self, config, engine, job):
        """Read just this boundary packet's targets, in the order shown to the reviewer."""
        if config['kind'] != 'corpus' or job['stage'] != 'boundary':
            raise KeyError('Full passages are available for corpus boundary reviews only')
        groups = job['packet']['groups']
        choices = {g['candidate_id']: g for g in groups}
        if len(choices) != len(groups):
            raise ValueError('Duplicate candidate in boundary packet')
        by_unit, texts = {}, {}
        for row in _rows(_inside(engine, 'passage_partition.jsonl')):
            cid = row['candidate_id']
            if cid in choices:
                if cid in texts:
                    raise ValueError('Duplicate passage candidate')
                by_unit.setdefault(row['unit_id'], []).append(row)
                texts[cid] = row['text']
        if texts.keys() != choices.keys():
            raise KeyError('Candidate source record is unavailable')
        for unit in _rows(self.source(config['dataset_id'])):
            for record in by_unit.pop(unit['unit_id'], []):
                choice = choices[record['candidate_id']]
                _verify_review_record(config['author'], unit, record, choice, 'boundary')
            if not by_unit:
                break
        if by_unit:
            raise KeyError('Unknown source chapter')
        return {'items': [{'candidate_id': cid, 'text': texts[cid]} for cid in choices]}

    def review_source(self, config, engine, job, candidate_id):
        """Resolve only a target carried by this corpus review packet."""
        stage = job['stage']
        files = {'boundary': ('passage_partition.jsonl', 'candidate_id'),
                 'paragraph': ('paragraph_options.jsonl', 'option_id'),
                 'sentence': ('sentence_candidates.jsonl', 'candidate_id')}
        if config['kind'] != 'corpus' or stage not in files:
            raise KeyError('Source lookup is available for corpus reviews only')
        groups = job['packet']['groups']
        choices = (s for g in groups for s in g['segments']) if stage == 'sentence' else iter(groups)
        choice = next((r for r in choices if r['candidate_id'] == candidate_id), None)
        if choice is None:
            raise KeyError('Candidate is not in this review')
        filename, id_field = files[stage]
        record = next((r for r in _rows(_inside(engine, filename)) if r[id_field] == candidate_id), None)
        if record is None:
            raise KeyError('Candidate source record is unavailable')
        unit = self.unit(config['dataset_id'], record['unit_id'])
        _verify_review_record(config['author'], unit, record, choice, stage)
        return {k: unit[k] for k in ('unit_id','unit_title','text')} | {'source_spans': record['source_spans']}


def _corpus_subdir(config):
    mode = config.get('mode')
    if mode not in ('pools', 'reviewed'):
        raise ValueError('Unknown corpus mode')
    return Path('pools' if mode == 'pools' else '.')


def boundary_counts(engine):
    selection = _json(_inside(engine, 'verification.json')).get('passage_selection') or {}
    n, k = selection.get('N'), selection.get('K')
    if type(n) is int and type(k) is int and 0 <= k <= n:
        return {'boundary_candidates': n, 'boundary_approved': k}
    return {}


def question_file(config, engine):
    """Only the automatic fiction protocol produces standalone masked questions."""
    if config.get('kind') != 'corpus' or config.get('genre') != 'fiction':
        return None
    protocol = _inside(engine, 'protocol.json')
    if not protocol.is_file() or 'fiction_sampling' not in _json(protocol):
        return None
    return _inside(engine, _corpus_subdir(config) / 'paragraph_questions.jsonl')


def paragraph_question(path, offset=0, sample_id=''):
    # Deliberately never read the answer-bearing paragraph records in this view.
    result = {'offset': offset, 'total': 0, 'items': []}
    for index, row in enumerate(_rows(path)):
        result['total'] += 1
        matches = row['sample_id'] == sample_id if sample_id else index == offset
        if matches:
            masked = row['masked_context']
            if not isinstance(masked, str) or masked.count('[MASK]') != 1 or result['items']:
                raise ValueError('Invalid or ambiguous paragraph question')
            result.update(offset=index, items=[{'masked_context': masked}])
    if not result['items'] and (sample_id or offset):
        raise KeyError('Question not found')
    return result


def _task_items(config, engine, kind):
    fiction = config.get('genre') == 'fiction'
    if not fiction and config.get('genre') != 'academic':
        raise ValueError('Unknown task genre')
    writing = fiction and config.get('write', False)
    if kind != 'tasks' and not (kind == 'drafts' and writing):
        raise ValueError('Unknown result kind for this task run')

    if fiction:
        tasks = list(_rows(_inside(engine, 'tasks.jsonl')))
        links = _json(_inside(engine, 'task_index.json'))
        sources = _json(_inside(engine, 'manifest.json'))['records']
        id_field, row_field, text_field = 'id', 'row', 'source'
        digest = fiction_digest
    else:
        tasks = list(_rows(_inside(engine, 'outputs/tasks.jsonl')))
        links = list(_rows(_inside(engine, 'private/task_index.jsonl')))
        sources = list(_rows(_inside(engine, 'private/sources.jsonl')))
        id_field, row_field, text_field = 'fragment_id', 'task_line', 'source_text'
        digest = academic_digest

    by_id = {source[id_field]: source for source in sources}
    ids = {link[id_field] for link in links}
    line_numbers = [link[row_field] for link in links]
    if (len(by_id) != len(sources) or len(ids) != len(links) or len(tasks) != len(links)
            or any(type(n) is not int for n in line_numbers)
            or set(line_numbers) != set(range(1, len(tasks) + 1))):
        raise ValueError('Task/source index is incomplete')
    drafts = {}
    if kind == 'drafts':
        path = _inside(engine, 'drafts.json')
        # No file is produced when every input was excluded.
        draft_rows = _json(path) if path.is_file() else []
        drafts = {row['id']: row for row in draft_rows}
        if len(drafts) != len(draft_rows) or set(drafts) != ids:
            raise ValueError('Draft index does not match approved tasks')
    for link in links:
        item_id = link[id_field]
        task = tasks[link[row_field] - 1]
        source = by_id.get(item_id)
        if (source is None or digest(task) != link['task_sha256']
                or digest(source[text_field]) != link['source_sha256']
                or source['source_sha256'] != link['source_sha256']
                or (fiction and source['source_key'] != link['source_key'])):
            raise ValueError('Source/task binding mismatch')
        yield dict(id=item_id, record=drafts[item_id] if kind == 'drafts' else task,
                   binding=link, source=source)


def _items(config, engine, kind):
    if config.get('kind') == 'tasks':
        yield from _task_items(config, engine, kind)
        return
    if config.get('kind') != 'corpus' or kind not in CORPUS_KINDS:
        raise ValueError('Unknown result kind for this run')
    folder = _corpus_subdir(config)
    id_field = 'sample_id'
    if config['mode'] == 'pools':
        id_field = 'option_id' if kind == 'paragraphs' else 'candidate_id'
    for row in _rows(_inside(engine, folder / (kind + '.jsonl'))):
        yield {'id': row[id_field], 'record': row}


def results(config, engine_dir, kind, q='', offset=0, limit=20, *, decision='', notes=()):
    if (not isinstance(q, str) or type(offset) is not int or offset < 0
            or type(limit) is not int or not 1 <= limit <= 100):
        raise ValueError('Expected text query, nonnegative offset and limit from 1 to 100')
    query = q.strip().casefold()
    judgments = {row['item_id']:row['decision'] for row in notes if row['kind']==kind}
    total, items = 0, []
    for item in _items(config, engine_dir, kind):
        if decision and judgments.get(item['id'],'unmarked') != decision:
            continue
        if query and query not in _encoded(item).casefold():
            continue
        if offset <= total < offset + limit:
            items.append(item)
        total += 1
    return {'total': total, 'items': items}


def result(config, engine_dir, kind, item_id):
    for item in _items(config, engine_dir, kind):
        if item['id'] == item_id:
            return item
    raise KeyError('Unknown result')


def list_annotations(run_folder):
    path = _inside(run_folder, 'annotations.json')
    return _json(path) if path.is_file() else []


def set_annotation(run_folder, kind, item_id, decision, note):
    """Upsert one sidecar row. The service serializes edits for a run."""
    if kind not in (*CORPUS_KINDS, 'tasks', 'drafts') or decision not in DECISIONS:
        raise ValueError('Unknown annotation kind or decision')
    if not isinstance(item_id, str) or not item_id or not isinstance(note, str):
        raise ValueError('Expected a result ID and text note')
    rows = list_annotations(run_folder)
    entry = dict(kind=kind, item_id=item_id, decision=decision, note=note,
                 updated_at=datetime.now(timezone.utc).isoformat())
    entries = {(row['kind'], row['item_id']): row for row in rows}
    entries[(kind, item_id)] = entry
    target = _inside(run_folder, 'annotations.json')
    with TemporaryDirectory(prefix='.annotation-', dir=run_folder) as tmp:
        path = Path(tmp) / 'annotations.json'
        path.write_text(_encoded(list(entries.values())) + '\n', encoding='utf-8')
        path.replace(target)
    return entry


def _export_corpus(archive, config, engine, run_folder):
    subdir = _corpus_subdir(config)
    names = [(subdir / (kind + '.jsonl')).as_posix() for kind in CORPUS_KINDS]
    names.extend(['protocol.json', 'split_status.jsonl'])
    protocol = _json(_inside(engine, 'protocol.json'))
    if 'fiction_sampling' in protocol:
        names.append((subdir / 'paragraph_questions.jsonl').as_posix())
    if _inside(engine,'sampling_report.json').is_file():
        names.append('sampling_report.json')
    if config['mode'] == 'reviewed':
        names.extend(['README.md', 'verification.json', 'source_units.jsonl',
                      'remaining_passages.jsonl', 'passage_selection.json',
                      'paragraph_selection.json', 'sentence_selection.json'])
        if 'fiction_sampling' in protocol:
            names.append('paragraph_contexts.jsonl')
        names.extend('audit/' + stage + '.jsonl' for stage in ('boundary', 'paragraph', 'sentence'))
    else:
        source = Store(run_folder.parents[1]).source(config['dataset_id'])
        if (source != Path(protocol['source_path']).resolve()
                or protocol['author'] != config['author']
                or hashlib.sha256(source.read_bytes()).hexdigest() != protocol['source_sha256']):
            raise ValueError('Pool source differs from the frozen protocol')
        with archive.open('source_units.jsonl', 'w') as out:
            for row in _rows(source):
                if row['scholar_id'] == config['author']:
                    out.write((_encoded(row) + '\n').encode())
    for name in names:
        archive.write(_inside(engine, name), name)


def _export_tasks(archive, config, engine):
    # Retain native accepted task/index files. Publish only their linked sources.
    kind = 'drafts' if config.get('write') else 'tasks'
    with archive.open('sources.jsonl', 'w') as out:
        for item in _task_items(config, engine, kind):
            out.write((_encoded(item['source']) + '\n').encode())
    if config['genre'] == 'academic':
        names = ['outputs/tasks.jsonl', 'private/task_index.jsonl', 'private/failed.jsonl', 'progress.json']
    else:
        names = ['tasks.jsonl', 'task_index.json', 'failures.json']
        if config.get('write') and _inside(engine, 'drafts.json').is_file():
            names.append('drafts.json')
    for name in names:
        archive.write(_inside(engine, name), name)


class EmptySelection(ValueError):
    """No currently accepted annotations exist for this run."""


_TASK_LABELS = {
    'scene_premise': '开场情境 / Opening situation', 'dramatic_pressure': '戏剧张力 / Dramatic tension',
    'narrative_progression': '情节推进 / Narrative progression', 'perspective': '叙述视角 / Perspective',
    'writing_constraints': '写作要求 / Writing constraints', 'writing_goal': '写作目标 / Writing goal',
    'central_question': '核心问题 / Central question', 'argumentative_throughline': '论证主线 / Line of argument',
    'conceptual_scope': '概念范围 / Conceptual scope', 'constraints': '写作要求 / Constraints',
}

_CONTEXT_FIELDS = {
    'paragraphs': ('context', 'context_source_spans', '所在篇幅 / Source passage'),
    'sentences': ('paragraph', 'paragraph_source_spans', '所在自然段 / Source paragraph'),
}


def _reading_copy(row):
    record = row['record']
    lines = [f"{row['kind']} · {row['id']}"]
    if record.get('chapter_title'):
        lines.append(record['chapter_title'])
    if row['kind'] == 'tasks':
        for key, label in _TASK_LABELS.items():
            if key in record:
                value = record[key]
                lines.extend(['', label, '\n'.join(value) if isinstance(value, list) else value])
    else:
        lines.extend(['', record['text']])
        if row['kind'] in _CONTEXT_FIELDS:
            field, _, label = _CONTEXT_FIELDS[row['kind']]
            if record.get('complete_natural_paragraph') and record.get('semantic_review') == 'unreviewed':
                label = '段落上下文（自动抽取，未经语义审核） / Paragraph context (automatically sampled without semantic review)'
            if record.get(field):
                lines.extend(['', label, record[field]])
    if row['annotation']['note']:
        lines.extend(['', '审阅备注 / Review note', row['annotation']['note']])
    return '\n'.join(lines)


def _export_accepted(archive, config, engine, folder, notes):
    wanted = {(n['kind'], n['item_id']): n for n in notes}
    if not wanted:
        raise EmptySelection('Mark an item as kept in the results reader before exporting.')
    kept = []
    chapter_ids = set()
    draft_tasks = {}
    if any(kind == 'drafts' for kind, _ in wanted):
        draft_tasks = {t['id']: t['record'] for t in _task_items(config, engine, 'tasks')
                       if ('drafts', t['id']) in wanted}
    for kind in dict.fromkeys(kind for kind, _ in wanted):
        for item in _items(config, engine, kind):
            note = wanted.pop((kind, item['id']), None)
            if note is None:
                continue
            row = dict(kind=kind, id=item['id'], record=item['record'], annotation=note)
            if config['kind'] == 'corpus':
                chapter_ids.add(row['record']['unit_id'])
            else:
                row.update(source=item['source'], source_run_binding=item['binding'])
                if kind == 'drafts':
                    row['source_task'] = draft_tasks[item['id']]
            kept.append(row)
    if wanted:
        raise ValueError('A kept item no longer matches a generated result')
    if chapter_ids:
        storage = Store(folder.parents[1])
        chapters = {u['unit_id']: u for u in _rows(storage.source(config['dataset_id']))
                    if u['unit_id'] in chapter_ids and u['scholar_id'] == config['author']}
        if chapters.keys() != chapter_ids:
            raise ValueError('A kept item has no matching source chapter')
        for row in kept:
            rec = row['record']
            text = chapters[rec['unit_id']]['text']
            if restore(text, rec['source_spans']) != rec['text']:
                raise ValueError('A kept item does not match the original at its recorded offsets')
            if row['kind'] in _CONTEXT_FIELDS:
                field, spans, _ = _CONTEXT_FIELDS[row['kind']]
                if spans in rec and restore(text, rec[spans]) != rec.get(field):
                    raise ValueError('The context of a kept item does not match its source coordinates')
        archive.writestr('source_units.jsonl', ''.join(_encoded(u)+'\n' for u in chapters.values()))
    archive.writestr('materials.jsonl', ''.join(_encoded(row)+'\n' for row in kept))
    archive.writestr('阅读材料 - Reading copy.txt', '\n\n────────\n\n'.join(_reading_copy(row) for row in kept)+'\n')
    archive.writestr('selection.json', _encoded(dict(run_id=folder.name, config=config, selection='accepted',
        count=len(kept), source_binding_scope='original run', chapter_offsets='zero-based half-open Unicode code points'))+'\n')


def download(config, engine_dir, run_folder, selection='all'):
    """Build a fresh portable snapshot, keeping the previous ZIP intact on error."""
    run_folder = Path(run_folder)
    if selection not in ('all', 'accepted', 'training'):
        raise ValueError('Unknown export selection')
    target = _inside(run_folder, 'results.zip' if selection=='all' else selection+'.zip')
    with TemporaryDirectory(prefix='.export-', dir=run_folder) as tmp:
        path = Path(tmp) / 'results.zip'
        with ZipFile(path, 'x', compression=ZIP_DEFLATED) as archive:
            notes = list_annotations(run_folder)
            if selection == 'training':
                report_path = _inside(engine_dir, 'sampling_report.json')
                reserve = _inside(engine_dir, 'training_reserve.jsonl')
                if config.get('kind')!='corpus' or not report_path.is_file() or not reserve.is_file():
                    raise EmptySelection('This run has no isolated training reserve.')
                report = _json(report_path)
                if report.get('phase')!='complete' or not report.get('reserve_chapters'):
                    raise EmptySelection('No full chapters are available in the isolated training reserve.')
                archive.write(report_path,'sampling_report.json')
                archive.write(reserve,'training_reserve.jsonl')
            elif selection == 'accepted':
                notes = [n for n in notes if n['decision'] == 'accept']
                _export_accepted(archive, config, engine_dir, run_folder, notes)
            elif config.get('kind') == 'tasks':
                _export_tasks(archive, config, engine_dir)
            elif config.get('kind') == 'corpus':
                _export_corpus(archive, config, engine_dir, run_folder)
            else:
                raise ValueError('Unknown run kind')
            if selection!='training':
                archive.writestr('annotations.json', _encoded(notes) + '\n')
        path.replace(target)
    return target
