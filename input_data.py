"""Portable JSONL input adapter. Original text is never normalized."""
from pathlib import Path
import json
import re

from markdown_it import MarkdownIt

from source_utils import LINE_BREAK, paragraphs

SOURCE_FILE = None


def markdown_sections(text):
    """Yield nonempty body ranges and their heading ancestry in input coordinates."""
    lines = [0, *(m.end() for m in re.finditer(LINE_BREAK, text)), len(text)]
    # CommonMark uses LF internally. Map its line numbers back to the original
    # offsets even when an editor provided CRLF or a Unicode line separator.
    tokens = MarkdownIt('commonmark').disable('inline').parse(re.sub(LINE_BREAK, '\n', text))
    start, path = 0, []
    for i, token in enumerate(tokens):
        if token.type != 'heading_open' or token.level != 0:
            continue
        first, after = token.map
        end = lines[first]
        if text[start:end].strip():
            yield start, end, path
        level = int(token.tag[1:])
        path = [h for h in path if h['level'] < level]
        path.append({'level': level, 'title': tokens[i + 1].content})
        start = lines[after]
    if text[start:].strip():
        yield start, len(text), path


def load_units(source=None):
    path = source if source is not None else SOURCE_FILE
    if path is None:
        raise ValueError('Set a source JSONL using --source or an existing run.')
    result, documents = {}, {}
    for number, line in enumerate(Path(path).read_text(encoding='utf-8-sig').split('\n'), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f'Line {number}, column {error.colno}: {error.msg}') from error
        if not isinstance(row, dict):
            raise ValueError(f'Line {number}: expected a JSON object')
        fields = ('scholar_id', 'document_id', 'document_title', 'unit_id', 'unit_title', 'text')
        if any(not isinstance(row.get(k), str) or not row[k].strip() for k in fields):
            raise ValueError(f'Invalid source record on line {number}; required nonempty strings: {fields}')
        uid = row['unit_id']
        if not any(markdown_sections(row['text'])):
            raise ValueError(f'Line {number}, unit {uid}: chapter has headings but no body text.')

        if uid in result:
            raise ValueError(f'Line {number}: Duplicate unit_id: {uid}')
        doc = {'scholar_id': row['scholar_id'], 'document_id': row['document_id'], 'title': row['document_title']}
        if row['document_id'] in documents and documents[row['document_id']] != doc:
            raise ValueError(f'Line {number}: Inconsistent document metadata: {row["document_id"]}')
        documents[row['document_id']] = doc
        result[uid] = (doc, row)
    if not result:
        raise ValueError('Empty source file')
    return result


def validate_input(source, author=None):
    counts = {}
    for doc, unit in load_units(source).values():
        scholar = doc['scholar_id']
        if author is not None and scholar != author:
            continue
        row = counts.setdefault(scholar, dict(chapters=0, sections=0, paragraphs=0))
        row['chapters'] += 1
        for start, end, _ in markdown_sections(unit['text']):
            row['sections'] += 1
            row['paragraphs'] += len(paragraphs(unit['text'][start:end]))
    if not counts:
        raise ValueError(f'No input records for author {author!r}')
    return counts


def import_bundle(folder, output, author=None):
    """Convert existing APT exports_json documents to the standalone input format."""
    files = sorted(Path(folder).glob('exports_json/*.json'))
    if not files:
        raise ValueError('No exports_json/*.json in the supplied bundle')
    result = []
    for path in files:
        doc = json.loads(path.read_text(encoding='utf-8-sig'))
        if author is not None and doc['scholar_id'] != author:
            continue
        for unit in doc['units']:
            result.append({**unit, 'scholar_id': doc['scholar_id'], 'document_id': doc['document_id'],
                           'document_title': doc['title']})
    if not result:
        raise ValueError('No matching author in bundle')
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as f:
        for row in result:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return len(result)
