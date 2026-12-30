"""Select passages, paragraphs and sentences from chapter-level input."""
from pathlib import Path
from functools import lru_cache
from collections import Counter
from itertools import groupby
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
import re
import sys
import input_data
import incremental
import sampling
import fiction_sampling
from source_utils import MIN_TOKENS, MAX_TOKENS, TARGET_TOKENS

from source_utils import paragraphs, trim, map_spans, restore, overlap, text_key
from source_utils import compact_blank_lines, source_excerpt
from sentence_utils import reject_sentence, sentence_spans
from input_data import load_units
from prompt_templates import LANGUAGES, template

ROOT = Path(__file__).resolve().parent
PROMPTS = {kind: ROOT / f'prompts/cascade_{kind}.md' for kind in ('boundary', 'paragraph', 'sentence')}
EXECUTION_RULES = {
    'en': ['Read only this assignment. No web, no source modifications.',
           'Return the JSON object described by the prompt.',
           'Write complete UTF-8 JSON to output_path. Reply only job_id.'],
    'zh': ['只读本次派单，不联网，不修改原文。',
           '按提示词要求返回 JSON 对象。',
           '将完整的 UTF-8 JSON 写入 output_path，回复中只给出 job_id。']
}
COUNTER = None
TOKENIZER = None
SENTENCE_TARGET = 200
SENTENCE_PREFERRED = (30, 50)
POLICY = {'version': '4.0', 'paragraph_search': 'first_acceptable', 'sentence_review': 'regex_then_agent', 'passage_selection': 'keep_unique', 'paragraph_limit_per_parent': 1,
          'paragraph_search_limit': 20, 'sentence_context_limit': 1, 'paragraph_pool': 'all_unused', 'sentence_scope': 'all_source_minus_selected_targets'}
FICTION_POLICY = {**POLICY, 'version': 'fiction-1', 'passage_selection': 'whole_unit',
                  'paragraph_search': 'seeded_natural_paragraph', 'paragraph_search_limit': None,
                  'paragraph_pool': 'windows_from_unused_units', 'paragraph_review': False,
                  'sentence_scope': 'exclude_passage_units_and_paragraph_windows'}


def fiction_settings(run):
    """Only new fiction runs opt in. Never reinterpret an existing checkpoint."""
    path = run / 'protocol.json'
    return read(path).get('fiction_sampling') if path.exists() else None


def read(path):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('Duplicate JSON key: ' + key)
            value[key] = item
        return value
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)


def rows(path):
    with Path(path).open(encoding='utf-8-sig') as source:
        return [json.loads(line) for line in source if line.strip()]


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


def write_rows(path, values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(''.join(json.dumps(v, ensure_ascii=False) + '\n' for v in values), encoding='utf-8')
    temp.replace(path)


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def digest(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def code_file_hashes(path):
    """Recognize both Git checkout line endings for the same source file."""
    data = path.read_bytes()
    lf = data.replace(b'\r\n', b'\n')
    return {hashlib.sha256(version).hexdigest() for version in (data, lf, lf.replace(b'\n', b'\r\n'))}


@lru_cache(maxsize=80000)
def count(text):
    global COUNTER
    if COUNTER is None:
        from tokenizers import Tokenizer
        COUNTER = Tokenizer.from_file(str(TOKENIZER))
    return len(COUNTER.encode(text, add_special_tokens=False).ids)


def verify_protocol(run):
    protocol = read(run / 'protocol.json')
    fiction = 'fiction_sampling' in protocol
    assert protocol['policy'] == (FICTION_POLICY if fiction else POLICY), 'Policy changed; use a new run.'
    if fiction:
        assert protocol['genre'] == 'fiction' and protocol['fiction_sampling'] == fiction_sampling.SETTINGS
        assert 'fiction_sampling.py' in protocol['code_sha256']
    templates = run_templates(protocol)
    if 'genre' in protocol:
        assert digest(templates[protocol['genre']]) == protocol['genre_prompt_hash'], 'Genre prompt changed.'
    for stage in PROMPTS:
        assert sha(templates[stage]) == protocol['prompts'][stage], 'Prompt changed; use a new run.'
    assert hashlib.sha256(input_data.SOURCE_FILE.read_bytes()).hexdigest() == protocol['source_sha256'], 'Source changed.'
    assert hashlib.sha256(TOKENIZER.read_bytes()).hexdigest() == protocol['tokenizer_sha256'], 'Tokenizer changed.'
    checksums = protocol['code_sha256'].copy()
    migration = None
    if 'sampling.py' in checksums and checksums['sampling.py'] not in code_file_hashes(ROOT / 'sampling.py'):
        # Both audited upgrades preserve the frozen window and decisions. Mixed
        # literary forms only affect plans made for a new input. Match release
        # pairs and keep all other checks, including the retired reader, intact.
        migration = read(ROOT / 'tools/corpus_compatibility.json')
        retired = 'chapter_structure.py' in checksums
        releases = [migration['reserve_v2']] if retired else [migration['reserve_v2'], migration['mixed_literature']]
        known = any(checksums['sampling.py'] in prior['previous_samplers']
                    and checksums.get('pipeline.py') in (migration['chapter_reader_cleanup']['previous_runners']
                                                         if retired else prior['previous_runners'])
                    for prior in releases)
        if (known
                and migration['sampling_sha256'] in code_file_hashes(ROOT / 'sampling.py')
                and migration['chapter_reader_cleanup']['current_runner'] in code_file_hashes(ROOT / 'pipeline.py')):
            checksums.pop('sampling.py')
            if not retired:
                checksums.pop('pipeline.py')
    if 'chapter_structure.py' in checksums:
        # The public runner imported this module but never called it. Older
        # checkpoints may omit it only for an explicitly approved runner.
        migration = read(ROOT / 'tools/corpus_compatibility.json')
        cleanup = migration['chapter_reader_cleanup']
        assert checksums.pop('chapter_structure.py') in cleanup['retired_module'], 'Unknown chapter reader.'
        assert sha((ROOT / 'pipeline.py').read_text(encoding='utf-8')) == cleanup['current_runner'], 'Code changed; use a new run.'
        runner = checksums.pop('pipeline.py')
        if runner not in cleanup['previous_runners']:
            assert ('sampling' not in protocol and runner == migration['pairs']['pipeline.py'][0]
                    and migration['sampling_sha256'] in code_file_hashes(ROOT / 'sampling.py')), 'Unknown previous runner.'
    for relative, expected in checksums.items():
        actual = code_file_hashes(ROOT / relative)
        if expected in actual:
            continue
        if not fiction and relative in ('pipeline.py', 'incremental.py', 'sampling.py'):
            # Only the listed pre-upgrade files can resume on the legacy path.
            migration = migration or read(ROOT / 'tools/corpus_compatibility.json')
            upgrade = migration['fiction_sampling'][relative]
            if expected in upgrade['previous'] and upgrade['current'] in actual:
                continue
        if 'sampling' not in protocol:
            # Allow only the audited previous release -> this release transition.
            # Its runs keep the original E5 source, scope, selection, counts and prompts.
            if migration is None:
                migration = read(ROOT/'tools/corpus_compatibility.json')
            pair = migration['pairs'].get(relative)
            if (pair and pair[0] == expected and pair[1] in actual
                    and migration['sampling_sha256'] in code_file_hashes(ROOT / 'sampling.py')):
                continue
        raise AssertionError('Code changed; use a new run: ' + relative)
    return protocol


def source_row(chapter, start, end, kind):
    start, end = trim(chapter['text'], start, end)
    assert start < end
    spans = map_spans(chapter['source_spans'], start, end)
    text = chapter['text'][start:end]
    if kind in ('whole_chapter', 'semantic_split'):
        text, spans = compact_blank_lines(text, spans)
    return {k: chapter[k] for k in ('scholar_id', 'document_id', 'unit_id', 'chapter_id', 'chapter_title')} | {
        'heading_path': chapter.get('heading_path', []),
        'source_spans': spans, 'start': spans[0][0], 'end': spans[-1][1],
        'text': text, 'token_count': count(text),
        'clean_start': start, 'clean_end': end, 'source_kind': kind,
    }


@lru_cache(maxsize=20000)
def normalized(text):
    return text_key(text)


def conflicts(left, right):
    if left['unit_id'] == right['unit_id'] and overlap(left['source_spans'], right['source_spans']):
        return True
    a, b = normalized(left['text']), normalized(right['text'])
    return a in b or b in a


def sentence_ranges(text, chinese=False):
    if chinese or (re.search(r'[\u3400-\u9fff]', text) and re.search(r'[。！？]', text)):
        from sentence_utils import global_sentences, quote_ranges
        return global_sentences(text, quote_ranges(text))
    return sentence_spans(text)


def genre_prompt(genre, language='zh'):
    return template(genre, language)


def review_templates(genre, language):
    values = {stage: template(f'cascade_{stage}', language) for stage in PROMPTS}
    if genre:
        values[genre] = genre_prompt(genre, language)
    return values


def prompt_settings(genre, language):
    templates = review_templates(genre, language)
    return {'genre': genre, 'prompt_language': language, 'prompt_snapshot': templates,
            'genre_prompt_hash': digest(templates[genre]),
            'prompts': {stage: sha(templates[stage]) for stage in PROMPTS},
            'execution_rules': EXECUTION_RULES[language]}


def run_templates(protocol):
    if 'prompt_language' in protocol:
        assert protocol['prompt_language'] in LANGUAGES, 'Invalid protocol prompt language.'
        return protocol['prompt_snapshot']
    # Runs predating snapshots verified the original Chinese files by hash.
    return review_templates(protocol.get('genre'), 'zh')


def review_prompt(protocol, stage):
    templates = run_templates(protocol)
    prompt = templates[stage]
    if 'genre' in protocol:
        prompt += '\n\n' + templates[protocol['genre']]
    return prompt


def corpus_code_files(whole_units=False):
    names = ('pipeline.py', 'incremental.py', 'input_data.py',
             'sentence_utils.py', 'source_utils.py', 'prompt_templates.py', 'sampling.py')
    files = [ROOT / name for name in names]
    if whole_units:
        files.append(ROOT / 'fiction_sampling.py')
    for package in ('segmentation_project', 'segmentation_split_toll'):
        files.extend(sorted((ROOT / 'tools' / package).rglob('*.py')))
    files.append(ROOT / 'tools/segmentation_split_toll/profile.json')
    return files


def whole_passages(chapters, registry):
    """Keep one body per input unit. Markdown headings still partition local contexts."""
    for i, (uid, group) in enumerate(groupby(chapters, key=lambda c: c['unit_id']), 1):
        sections = list(group)
        unit = registry[uid][1]
        # Retain the original line break before each omitted heading.
        spans = [[s['source_spans'][0][0], s['chapter_end']] for s in sections]
        spans[-1][1] = sections[-1]['source_spans'][-1][1]
        body = restore(unit['text'], spans)
        chapter = dict(sections[0], chapter_title=unit['unit_title'], heading_path=[],
                       source_spans=spans, text=body)
        row = source_row(chapter, 0, len(body), 'whole_chapter')
        yield dict(row, candidate_id=f'CP{i:05d}', refined_candidates=False, length_exception=False,
                   crosses_subsections=len(sections) > 1, section_ids=[s['chapter_id'] for s in sections])


def prepare(run, author, genre='academic', prompt_language=None, *, density=True, mode='reviewed', sentence_cap=None):
    protocol = verify_protocol(run) if run.exists() else None
    if protocol:
        assert protocol['author'] == author
        if prompt_language and prompt_language != protocol.get('prompt_language', 'zh'):
            raise ValueError('Prompt language differs from the existing run')
        density = bool(protocol.get('sampling'))
    registry = {uid: value for uid, value in load_units().items() if value[0]['scholar_id'] == author}
    chapters = []
    for uid, (doc, unit) in (registry.items() if density else sorted(registry.items())):
        source = unit['text']
        for start, end, path in input_data.markdown_sections(source):
            a, b = trim(source, start, end)
            chapters.append({'scholar_id': author, 'document_id': doc['document_id'], 'unit_id': uid,
                             'chapter_id': f'{uid}@{start}:{end}', 'heading_path': path,
                             'chapter_title': path[-1]['title'] if path else unit['unit_title'],
                             'chapter_start': start, 'chapter_end': end, 'source_spans': [[a, b]],
                             'text': source[a:b], 'removed_subheadings': [], 'review_flags': []})
    for c in chapters:
        c['token_count'] = count(c['text'])
        assert restore(registry[c['unit_id']][1]['text'], c['source_spans']) == c['text']
    if not registry:
        raise ValueError('Unknown author')
    if protocol is None:
        settings = prompt_settings(genre, prompt_language or 'zh')
        fiction = genre == 'fiction'
        if fiction:
            boundary = template('fiction_boundary', settings['prompt_language'])
            settings['prompt_snapshot']['boundary'] = boundary
            settings['prompts']['boundary'] = sha(boundary)
        preferred = sampling.literary_priority(registry, genre)
        scheme = sampling.plan(sys.modules[__name__], chapters, mode, sentence_cap,
                               preferred=preferred, whole_units=fiction) if density else None
        run.mkdir(parents=True)
        protocol = {'author': author, 'policy': POLICY, **settings,
            'source_path': str(input_data.SOURCE_FILE), 'source_sha256': hashlib.sha256(input_data.SOURCE_FILE.read_bytes()).hexdigest(),
            'model_path': str(TOKENIZER.parent), 'tokenizer_sha256': hashlib.sha256(TOKENIZER.read_bytes()).hexdigest(),
            'code_sha256': {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in corpus_code_files(fiction)},
            'passage_tokens': [MIN_TOKENS, MAX_TOKENS], 'passage_target': TARGET_TOKENS, 'passage_preferred': [600, 1000],
            'sentence_preferred_tokens': list(SENTENCE_PREFERRED), 'paragraph_tokens': [100, 300],
            'paragraph_preferred_tokens': [100, 200], 'sentence_target': scheme['targets']['sentences'] if scheme else SENTENCE_TARGET,
            'uniform_method': 'midpoint quantiles within the preferred sentence length tier, then within the remaining tier',
            'created_at': datetime.now(timezone.utc).isoformat()}
        if fiction:
            protocol.update(policy=FICTION_POLICY, fiction_sampling=fiction_sampling.SETTINGS,
                            passage_tokens=None, passage_target=None, passage_preferred=None,
                            paragraph_tokens=fiction_sampling.SETTINGS['paragraph_tokens'])
        if scheme:
            protocol['sampling'] = scheme
        write(run/'protocol.json', protocol)
    scheme = protocol.get('sampling')
    if scheme:
        scope = set(scheme['extraction_unit_ids'])
        chapters = [c for c in chapters if c['unit_id'] in scope]
        write(run/'sampling_report.json',scheme)
    path = run / 'chapters.jsonl'
    if path.exists():
        if rows(path) != chapters:
            assert not (run / 'jobs').exists(), 'Prepared chapters changed after reviews; use a new run.'
            write_rows(path, chapters)
    else:
        write_rows(path, chapters)
    if 'fiction_sampling' in protocol:
        candidates = list(whole_passages(chapters, registry))
        write_rows(run / 'passage_partition.jsonl', candidates)
        write_rows(run / 'split_status.jsonl', [
            {**{k: row[k] for k in ('unit_id', 'chapter_id', 'token_count', 'section_ids')},
             'status': 'whole_chapter'} for row in candidates])
        print(json.dumps({'chapters': len(chapters), 'whole_passages': len(candidates)}), flush=True)
        return
    sys.path.insert(0, str(ROOT / 'tools'))
    from segmentation_project import LargeTextSegmenter
    from segmentation_project.algorithm import InfeasibleSegmentationError
    import torch
    torch.set_num_threads(4)
    splitter = LargeTextSegmenter(model_path=TOKENIZER.parent, local_files_only=True, device='cpu', batch_size=16)
    candidates, status = [], []
    cache_index = {read(p)['input_hash']: p for p in (run / 'split_cache').glob('*.json')}
    for i, c in enumerate(chapters, 1):
        binding = digest({'chapter': c, 'method': 'E5_DP_density_v1' if scheme else 'E5_DP_target800_v3'})
        cache = cache_index.get(binding, run / 'split_cache' / (binding + '.json'))
        if cache.exists():
            result = read(cache); assert result['input_hash'] == binding
        else:
            print(f"SPLIT {i}/{len(chapters)} {c['chapter_id']} {c['token_count']}", flush=True)
            try:
                positions = [sum(max(0, min(y, h['start']) - x) for x, y in c['source_spans'] if x < h['start']) for h in c['removed_subheadings']]
                split = splitter.segment(c['text'], unit_id=c['chapter_id'], boundary_positions=positions)
                assert ''.join(f.text for f in split.fragments) == c['text']
                result = {'input_hash': binding, 'status': split.status, 'refined': split.refined_candidates,
                          'parts': [[f.start, f.end] for f in split.fragments]}
            except InfeasibleSegmentationError as error:
                result = {'input_hash': binding, 'status': 'no_feasible_partition', 'error': f'{type(error).__name__}: {error}', 'parts': []}
            write(cache, result)
        status.append({'chapter_id': c['chapter_id'], 'token_count': c['token_count'], **result})
        for a, b in result['parts']:
            r = source_row(c, a, b, 'whole_chapter' if len(result['parts']) == 1 else 'semantic_split')
            if not MIN_TOKENS <= r['token_count'] <= MAX_TOKENS:
                assert result['status'] == 'below_minimum'
                continue
            r['candidate_id'] = f"CP{len(candidates) + 1:05d}"
            r['refined_candidates'] = result.get('refined', False)
            r['length_exception'] = not 600 <= r['token_count'] <= 1000
            r['crosses_subsections'] = any(r['start'] < h['start'] < r['end'] for h in c['removed_subheadings'])
            r['removed_subheadings'] = [h for h in c['removed_subheadings'] if r['start'] < h['start'] < r['end']]
            candidates.append(r)
    if not scheme:
        candidates.sort(key=lambda p: (p['document_id'], p['unit_id'], p['start']))
    for i, p in enumerate(candidates, 1):
        p['candidate_id'] = f'CP{i:05d}'
    write_rows(run / 'passage_partition.jsonl', candidates)
    write_rows(run / 'split_status.jsonl', status)
    print(json.dumps({'chapters': len(chapters), 'passages': len(candidates), 'split_status': dict(Counter(s['status'] for s in status))}), flush=True)


def make_jobs(run, stage, groups, char_budget=54000, round_id=None):
    protocol = read(run / 'protocol.json') if (run / 'protocol.json').exists() else {}
    prompt = review_prompt(protocol, stage)
    batches, batch, size = [], [], 0
    for group in groups:
        group['input_hash'] = digest({'stage': stage, 'prompt': sha(prompt), 'input': group})
        n = len(json.dumps(group, ensure_ascii=False))
        if batch and size + n > char_budget:
            batches.append(batch); batch, size = [], 0
        batch.append(group); size += n
    if batch:
        batches.append(batch)
    (run / 'jobs' / stage).mkdir(parents=True, exist_ok=True)
    (run / 'results' / stage).mkdir(parents=True, exist_ok=True)
    prefix = stage + (f'_r{round_id:04d}' if round_id is not None else '')
    expected_names = {f'{prefix}_{i:03d}.json' for i in range(1, len(batches) + 1)}
    assert {p.name for p in (run / 'jobs' / stage).glob(prefix + '_*.json')} <= expected_names, 'Unexpected old job files'
    for i, batch in enumerate(batches, 1):
        jobid = f'{prefix}_{i:03d}'
        path = run / 'jobs' / stage / f'{jobid}.json'
        value = {
            'job_id': jobid, 'stage': stage, 'round': round_id, 'prompt': prompt, 'prompt_sha256': sha(prompt), 'groups': batch,
            'output_path': str(run / 'results' / stage / f'{jobid}.json'),
            'execution_rules': protocol.get('execution_rules', EXECUTION_RULES['en'])}
        if path.exists():
            assert read(path) == value, 'Existing job differs; do not invalidate completed reviews.'
        else:
            write_rows(path, [value])
    print({'stage': stage, 'groups': len(groups), 'jobs': len(batches)})


def boundary_jobs(run):
    cs = {c['chapter_id']: c for c in rows(run / 'chapters.jsonl')}
    whole = bool(fiction_settings(run))
    groups = []
    for p in rows(run / 'passage_partition.jsonl'):
        c = cs[p['chapter_id']]; a, b = p['clean_start'], p['clean_end']
        groups.append({'candidate_id': p['candidate_id'], 'chapter_title': p['chapter_title'],
            'head': p['text'][:1000], 'tail': p['text'][-900:],
            'before': '' if whole else c['text'][max(0, a - 500):a],
            'after': '' if whole else c['text'][b:b + 500],
            'refined_candidates': p['refined_candidates'], 'token_count': p['token_count']})
        if whole:
            groups[-1]['whole_unit'] = True
    make_jobs(run, 'boundary', groups)


def stage_results(run, stage, require_all=True):
    output = {}
    paragraph_options = {r['option_id']: r for r in rows(run / 'paragraph_options.jsonl')} if stage == 'paragraph' and (run / 'paragraph_options.jsonl').exists() else {}
    paragraph_parents = {r['candidate_id']: r for r in rows(run / 'remaining_passages.jsonl')} if stage == 'paragraph' and (run / 'remaining_passages.jsonl').exists() else {}
    sentence_options = {r['candidate_id']: r for r in rows(run / 'sentence_candidates.jsonl')} if stage == 'sentence' and (run / 'sentence_candidates.jsonl').exists() else {}
    for path in sorted((run / 'jobs' / stage).glob('*.json')):
        job = read(path)
        protocol = verify_protocol(run)
        if 'genre' in protocol:
            expected = review_prompt(protocol, stage)
            assert job['prompt'] == expected and job['prompt_sha256'] == sha(expected)
        else:
            assert job['prompt_sha256'] == protocol['prompts'][stage]
        answer_path = Path(job['output_path'])
        if not answer_path.exists():
            if require_all:
                raise ValueError('Missing real agent result: ' + job['job_id'])
            continue
        response = read(answer_path)
        assert set(response) == {'results'}
        index = {g['candidate_id']: g for g in job['groups']}
        assert len(response['results']) == len(index)
        assert {r['candidate_id'] for r in response['results']} == set(index)
        for r in response['results']:
            g = index[r['candidate_id']]
            original = {k: v for k, v in g.items() if k != 'input_hash'}
            assert g['input_hash'] == digest({'stage': stage, 'prompt': job['prompt_sha256'], 'input': original})
            assert r['input_hash'] == g['input_hash'] and r['candidate_id'] not in output
            assert isinstance(r['reason'], str) and r['reason'].strip()
            if stage == 'boundary':
                assert set(r) == {'candidate_id', 'input_hash', 'decision', 'reason'}
                assert r['decision'] in ('keep', 'drop')
            elif stage == 'paragraph':
                assert set(r) == {'candidate_id', 'input_hash', 'decision', 'reason'}
                assert r['decision'] in ('keep', 'drop')
                option = paragraph_options[r['candidate_id']]
                parent = paragraph_parents[g['passage_id']]
                assert parent.get('pool_reason') in ('duplicate', 'over_quota') or parent['boundary_review']['decision'] != 'keep'
                assert option['passage_id'] == g['passage_id'] and option['text'] == g['text']
                assert option['token_count'] == g['token_count'] == count(g['text'])
                assert 100 <= g['token_count'] <= 300
                assert (g['kind'] == 'whole') == option['complete_natural_paragraph']
                assert parent['clean_start'] <= option['clean_start'] < option['clean_end'] <= parent['clean_end']
                assert source_excerpt(parent['text'], parent['source_spans'], option['source_spans']) == option['text']
            else:
                assert set(r) == {'candidate_id', 'input_hash', 'selected_ids', 'reason'}
                assert isinstance(r['selected_ids'], list)
                choices = {s['candidate_id'] for s in g['segments'] if s['candidate_id'] is not None}
                assert len(r['selected_ids']) == len(set(r['selected_ids'])) and set(r['selected_ids']) <= choices
                described = {s['candidate_id']: s['text'] for s in g['segments'] if s['candidate_id'] is not None}
                for sid in r['selected_ids']:
                    assert sentence_options[sid]['text'] == described[sid]
                    assert sentence_options[sid]['paragraph_id'] == g['paragraph_id']
                    assert sentence_options[sid]['paragraph'] == ''.join(s['text'] for s in g['segments'])
            output[r['candidate_id']] = {**r, 'job_id': job['job_id'], 'prompt_sha256': job['prompt_sha256'],
                                        'reviewer': 'agent_assignment:' + job['job_id']}
            if stage == 'sentence':
                output[r['candidate_id']]['reviewed_ids'] = sorted(choices)
                output[r['candidate_id']]['paragraph_id'] = g['paragraph_id']
    return output


def uniform(values, limit):
    if len(values) <= limit:
        return values
    if limit == 0:
        return []
    return [values[((2 * i + 1) * len(values)) // (2 * limit)] for i in range(limit)]


def chapter_contexts(run, passages):
    """Use a chapter as background only if it produced no passage candidates."""
    covered = {p['chapter_id'] for p in passages}
    for chapter in rows(run / 'chapters.jsonl'):
        if chapter['chapter_id'] not in covered:
            parent = source_row(chapter, 0, len(chapter['text']), 'chapter_context')
            yield {**parent, 'candidate_id': 'CTX:' + chapter['chapter_id']}


def paragraph_conflict(left, left_context, right, right_context):
    return (left['passage_id'] == right['passage_id'] or conflicts(left, right)
            or normalized(left['text']) in normalized(right_context)
            or normalized(right['text']) in normalized(left_context))


def select_passages(run):
    reviews = stage_results(run, 'boundary')
    ps = rows(run / 'passage_partition.jsonl')
    assert set(reviews) == {p['candidate_id'] for p in ps}
    plan = read(run/'protocol.json').get('sampling') if (run/'protocol.json').exists() else None
    approved = [p for p in ps if reviews[p['candidate_id']]['decision'] == 'keep']
    chosen = []
    for candidate in sampling.passage_order(approved, plan):
        if not any(conflicts(candidate, previous) for previous in chosen):
            chosen.append(candidate)
    duplicates = len(approved) - len(chosen)
    unique_ids = {p['candidate_id'] for p in chosen}
    if plan:
        chosen = chosen[:plan['targets']['passages']]
    selected = [{**p, 'sample_id': p['candidate_id'], 'boundary_review': reviews[p['candidate_id']],
                 'coherence_reviewed': False, 'self_containment_reviewed': False} for p in chosen]
    ids = {p['candidate_id'] for p in chosen}
    write_rows(run / 'passages.jsonl', selected)
    remaining = []
    for candidate in ps:
        cid = candidate['candidate_id']
        if cid not in ids:
            reason = 'over_quota' if cid in unique_ids else ('duplicate' if reviews[cid]['decision'] == 'keep' else 'boundary_rejected')
            remaining.append({**candidate, 'boundary_review': reviews[cid], 'pool_reason': reason})
    # Short or structurally unsplittable chapters still supply paragraph context.
    if (run / 'chapters.jsonl').exists() and not fiction_settings(run):
        remaining.extend({**row, 'boundary_review': {'decision': 'unreviewed'}, 'pool_reason': 'no_passage'}
                         for row in chapter_contexts(run, ps))
    write_rows(run / 'remaining_passages.jsonl', remaining)
    write(run / 'passage_selection.json', {'N': len(ps), 'K': len(approved),
          'selection_policy': ('fiction_first_then_source_order' if (plan or {}).get('preferred_passage_units')
                               else 'keep_unique_in_source_order'), 'selected': len(chosen), 'remaining': len(remaining),
          'duplicates': duplicates, 'over_quota': len(approved)-duplicates-len(chosen), 'decisions': dict(Counter(r['decision'] for r in reviews.values()))})
    print(read(run / 'passage_selection.json'))


def natural_blocks(run):
    path = run / 'natural_blocks.jsonl'
    if path.exists():
        return rows(path)
    result = []
    sentence_index = 0
    for c in rows(run / 'chapters.jsonl'):
        for a, b in paragraphs(c['text']):
            r = source_row(c, a, b, 'natural_paragraph')
            r['block_id'] = f'NB{len(result) + 1:05d}'
            r['sentences'] = []
            for x, y in sentence_ranges(r['text']):
                sentence_index += 1
                r['sentences'].append({'candidate_id': f'CS{sentence_index:06d}', 'start': a + x, 'end': a + y})
            result.append(r)
    write_rows(path, result)
    return result


def annotated_segments(chapter_text, block, a, b):
    pieces, cursor = [], a
    for s in block['sentences']:
        if not a <= s['start'] < s['end'] <= b:
            continue
        if cursor < s['start']:
            pieces.append({'sentence_id': None, 'text': chapter_text[cursor:s['start']]})
        pieces.append({'sentence_id': s['candidate_id'], 'text': chapter_text[s['start']:s['end']]})
        cursor = s['end']
    if cursor < b:
        pieces.append({'sentence_id': None, 'text': chapter_text[cursor:b]})
    assert ''.join(s['text'] for s in pieces) == chapter_text[a:b]
    return pieces


def nonconflicting(records, occupied=()):
    chosen = []
    for row in records:
        if any(conflicts(row, earlier) for earlier in occupied):
            continue
        if not any(conflicts(row, earlier) for earlier in chosen):
            chosen.append(row)
    return chosen


def nominate_paragraphs(options, parents, accepted=(), occupied=()):
    """Choose one non-leaking option per parent for export or the next review round."""
    reserved = list(accepted)
    used_parents = {row['passage_id'] for row in reserved}
    nominees = []
    for option in sorted(options, key=incremental.paragraph_order):
        pid = option['passage_id']
        if pid in used_parents or any(conflicts(option, row) for row in occupied):
            continue
        if any(paragraph_conflict(option, parents[pid]['text'], row, parents[row['passage_id']]['text'])
               for row in reserved):
            continue
        nominees.append(option)
        reserved.append(option)
        used_parents.add(pid)
    return nominees


def prepare_paragraph_options(run, parents=None):
    chapters = {c['chapter_id']: c for c in rows(run / 'chapters.jsonl')}
    blocks = natural_blocks(run)
    options = []
    for p in (rows(run / 'remaining_passages.jsonl') if parents is None else parents):
        c = chapters[p['chapter_id']]
        for block in blocks:
            if block['chapter_id'] != p['chapter_id']:
                continue
            a, b = max(p['clean_start'], block['clean_start']), min(p['clean_end'], block['clean_end'])
            if a >= b:
                continue
            complete = a == block['clean_start'] and b == block['clean_end']
            block_tokens = count(c['text'][a:b])
            def option(x, y, kind, first=None, last=None):
                left = c['text'][p['clean_start']:x]
                right = c['text'][y:p['clean_end']]
                if not all(any(ch.isalnum() for ch in side) for side in (left, right)):
                    return
                r = source_row(c, x, y, kind)
                if len(r['text'].splitlines()) != 1:
                    return
                r.update(option_id=f'PQ{len(options) + 1:06d}', passage_id=p['candidate_id'],
                         block_id=block['block_id'], complete_natural_paragraph=kind == 'whole_natural_paragraph')
                assert 100 <= r['token_count'] <= 300
                options.append(r)
            if complete and 100 <= block_tokens <= 300:
                option(a, b, 'whole_natural_paragraph')
            ss = [s for s in block['sentences'] if a <= s['start'] < s['end'] <= b]
            for i, first in enumerate(ss):
                for last in ss[i:]:
                    n = count(c['text'][first['start']:last['end']])
                    if n > 320:
                        break
                    if not 100 <= n <= 300:
                        continue
                    if complete and first['start'] == a and last['end'] == b and 100 <= block_tokens <= 300:
                        continue
                    option(first['start'], last['end'], 'continuous_sentences_within_paragraph', first['candidate_id'], last['candidate_id'])
    occupied = rows(run / 'passages.jsonl') if parents is None else []
    options = nonconflicting(sorted(options, key=incremental.paragraph_order), occupied)
    options.sort(key=lambda row: row['option_id'])
    if parents is not None:
        return options
    write_rows(run / 'paragraph_options.jsonl', options)



def preview_paragraphs(run, passages):
    available = passages + list(chapter_contexts(run, passages))
    parents = {p['candidate_id']: p for p in available}
    options = prepare_paragraph_options(run, available)
    selected = nominate_paragraphs(options, parents)
    for option in selected:
        parent = parents[option['passage_id']]
        option.update(context=parent['text'], context_source_spans=parent['source_spans'])
    selected.sort(key=lambda row: row['option_id'])
    return selected


def export_pools(run):
    passages = rows(run / 'passage_partition.jsonl')
    protocol = read(run/'protocol.json') if (run/'protocol.json').exists() else {}
    plan = protocol.get('sampling')
    if 'fiction_sampling' in protocol:
        # In preview mode the three pools are independent and no passage is occupied.
        limit = plan['targets']['paragraphs'] if plan else None
        _, selected = fiction_sampling.sample_paragraphs(sys.modules[__name__], run, [], limit,
                                                         protocol['fiction_sampling']['seed'])
    else:
        selected = preview_paragraphs(run, passages)
    pools = {'passages': passages, 'paragraphs': selected,
             'sentences': prepare_sentence_candidates(run, independent=True)}
    for name, records in pools.items():
        if name == 'passages':
            records = sampling.passage_order(records, plan)
        retained = records if name == 'paragraphs' else nonconflicting(records)
        if plan:
            limit = plan['targets'][name]
            retained = choose_sentences(retained,limit) if name == 'sentences' else retained[:limit]
        pools[name] = retained
        write_rows(run / 'pools' / (name + '.jsonl'),
                   [{**row, 'semantic_review': 'unreviewed'} for row in retained])
    if 'fiction_sampling' in protocol:
        write_rows(run / 'pools' / 'paragraph_questions.jsonl', fiction_sampling.paragraph_questions(pools['paragraphs']))
    if plan:
        sampling.finish(sys.modules[__name__],run,'pools',pools,load_units())
    print({name: str(run / 'pools' / (name + '.jsonl')) for name in pools})


def review_reference(review):
    return {key: review[key] for key in ('job_id', 'input_hash', 'prompt_sha256', 'reviewer', 'reason')}


def select_paragraphs(run):
    settings = fiction_settings(run)
    if not settings:
        return incremental.select_paragraphs(sys.modules[__name__], run)
    plan = read(run / 'protocol.json').get('sampling')
    limit = plan['targets']['paragraphs'] if plan else None
    parents, chosen = fiction_sampling.sample_paragraphs(sys.modules[__name__], run, rows(run / 'passages.jsonl'),
                                                          limit, settings['seed'])
    stats = {'selected': len(chosen), 'whole_natural_paragraphs': len(chosen), 'preferred_100_200': len(chosen),
             'options_reviewed': 0, 'semantic_review': 'unreviewed', 'sampling': settings,
             'target': limit, 'shortfall': limit - len(chosen) if limit is not None else None}
    write_rows(run / 'paragraph_contexts.jsonl', parents)
    write_rows(run / 'paragraph_questions.jsonl', fiction_sampling.paragraph_questions(chosen))
    write(run / 'paragraph_selection.json', stats)
    write_rows(run / 'paragraphs.jsonl', chosen)
    print(stats)


def fiction_occupied(passages, paragraphs):
    """Protect both the targets and the backgrounds shown with masked paragraphs."""
    return passages + [dict(p, text=p['context'], source_spans=p['context_source_spans']) for p in paragraphs]


def prepare_sentence_candidates(run, independent=False):
    chapters = {c['chapter_id']: c for c in rows(run / 'chapters.jsonl')}
    occupied, targets, blocked = [], [], set()
    fiction = not independent and fiction_settings(run)
    if not independent:
        passages, targets = rows(run / 'passages.jsonl'), rows(run / 'paragraphs.jsonl')
        occupied = passages + targets
        if fiction:
            blocked = {p['unit_id'] for p in passages}
            occupied = fiction_occupied(passages, targets)
    candidates = []
    contexts = set()
    for block in natural_blocks(run):
        if block['unit_id'] in blocked:
            continue
        key = normalized(block['text'])
        if key in contexts:
            continue
        if fiction and (any(conflicts(block, q) for q in occupied)
                        or any(normalized(q['text']) in key for q in targets)):
            continue
        options = []
        c = chapters[block['chapter_id']]
        for s in block['sentences'][1:-1]:
            if reject_sentence(c['text'][s['start']:s['end']]):
                continue
            r = source_row(c, s['start'], s['end'], 'sentence')
            if any(conflicts(r, q) for q in occupied):
                continue
            r.update(candidate_id=s['candidate_id'], paragraph_id=block['block_id'],
                     paragraph=block['text'], paragraph_source_spans=block['source_spans'])
            options.append(r)
        if options:
            # Prefer the target length, then the earliest sentence for ties.
            best = min(options, key=lambda r: (not 30 <= r['token_count'] <= 50, abs(r['token_count'] - 40), r['start']))
            candidates.append(best)
            contexts.add(key)
    if independent:
        return candidates
    write_rows(run / 'sentence_candidates.jsonl', candidates)



def paragraph_jobs(run):
    if fiction_settings(run):
        return select_paragraphs(run)  # Also support scripts that still call this stage explicitly.
    return incremental.paragraph_jobs(sys.modules[__name__], run)


def sentence_jobs(run):
    return incremental.sentence_jobs(sys.modules[__name__], run)


def choose_sentences(candidates, limit):
    """Use the preferred length first and sample uniformly within each tier."""
    def source_order(row):
        return row['document_id'], row['unit_id'], row['start'], row['candidate_id']

    preferred, remaining = [], []
    low, high = SENTENCE_PREFERRED
    for row in sorted(candidates, key=source_order):
        tier = preferred if low <= row['token_count'] <= high else remaining
        tier.append(row)
    chosen = uniform(preferred, limit)
    return sorted(chosen + uniform(remaining, limit - len(chosen)), key=source_order)


def verify_fiction(run, protocol, registry, passages, targets, sentences):
    units = {p['unit_id']: p for p in whole_passages(rows(run / 'chapters.jsonl'), registry)}
    for p in passages:
        whole = units[p['unit_id']]
        assert all(p[k] == whole[k] for k in ('text', 'source_spans', 'token_count', 'candidate_id'))
    # Replay the frozen draw to verify exact natural boundaries, both sides of
    # each mask, and exclusion of selected units without any reviewer verdicts.
    plan = protocol.get('sampling')
    limit = plan['targets']['paragraphs'] if plan else None
    parents, sampled = fiction_sampling.sample_paragraphs(sys.modules[__name__], run, passages, limit,
                                                          protocol['fiction_sampling']['seed'])
    assert targets == sampled and parents == rows(run / 'paragraph_contexts.jsonl'), 'Fiction draw changed'
    assert list(fiction_sampling.paragraph_questions(targets)) == rows(run / 'paragraph_questions.jsonl')
    assert not list((run / 'jobs' / 'paragraph').glob('*.json')), 'Unexpected fiction paragraph review'
    occupied = fiction_occupied(passages, targets)
    for sentence in sentences:
        background = dict(sentence, text=sentence['paragraph'], source_spans=sentence['paragraph_source_spans'])
        assert not any(conflicts(sentence, q) or conflicts(background, q) for q in occupied)
        assert not any(normalized(q['text']) in normalized(background['text']) for q in targets)


def finalize(run):
    state = incremental.sentence_progress(sys.modules[__name__], run)
    assert state['complete'], 'Sentence target not met and unused candidates remain; run sentence-jobs again.'
    ps, fs = rows(run / 'passages.jsonl'), rows(run / 'paragraphs.jsonl')
    chosen, deduplicated = state['chosen'], state['duplicates']
    approved_count = len(chosen)
    protocol = verify_protocol(run)
    fiction = 'fiction_sampling' in protocol
    chosen = choose_sentences(chosen, protocol['sentence_target'])
    sentence_stats = {'agent_approved_unique': approved_count, 'target': protocol['sentence_target'],
                      'selected': len(chosen), 'shortfall': max(0, protocol['sentence_target'] - len(chosen)),
                      'duplicates_removed': deduplicated, 'sampling': 'length_preferred_uniform_midpoint_batches',
                      'preferred_30_50': sum(SENTENCE_PREFERRED[0] <= r['token_count'] <= SENTENCE_PREFERRED[1] for r in chosen),
                      'reviewed_candidates': state['reviewed'], 'unreviewed_candidates': len(rows(run / 'sentence_candidates.jsonl')) - state['reviewed']}
    write_rows(run / 'sentences.jsonl', chosen)
    write(run / 'sentence_selection.json', sentence_stats)
    registry = load_units()
    allrows = ps + fs + chosen
    assert len({r['sample_id'] for r in allrows}) == len(allrows), 'Repeated sample IDs'
    for r in allrows:
        assert registry[r['unit_id']][0]['scholar_id'] == r['scholar_id']
        assert registry[r['unit_id']][0]['document_id'] == r['document_id']
        source = registry[r['unit_id']][1]['text']
        assert r['text'] == restore(source, r['source_spans'])
        if 'context' in r:
            assert r['context'] == restore(source, r['context_source_spans'])
        if 'paragraph' in r:
            assert r['paragraph'] == restore(source, r['paragraph_source_spans']) and r['text'] in r['paragraph']
    for i, r in enumerate(allrows):
        assert not any(conflicts(r, q) for q in allrows[i + 1:]), 'Final target conflict'
    if fiction:
        verify_fiction(run, protocol, registry, ps, fs, chosen)
    else:
        assert all(MIN_TOKENS <= count(p['text']) == p['token_count'] <= MAX_TOKENS for p in ps)
    assert all(100 <= count(p['text']) == p['token_count'] <= (200 if fiction else 300) for p in fs)
    assert len({normalized(r['paragraph']) for r in chosen}) == len(chosen), 'Repeated sentence context'
    assert all(len(r['text'].splitlines()) == 1 for r in fs)
    counts = {'passages': len(ps), 'paragraphs': len(fs), 'sentences': len(chosen)}
    passage_stats = read(run / 'passage_selection.json')
    paragraph_stats = read(run / 'paragraph_selection.json')
    assert counts['passages'] == passage_stats['K'] - passage_stats.get('duplicates', 0) - passage_stats.get('over_quota', 0)
    parent_file = 'paragraph_contexts.jsonl' if fiction else 'remaining_passages.jsonl'
    parents = {p['candidate_id']: p for p in rows(run / parent_file)}
    assert len({p['passage_id'] for p in fs}) == len(fs), 'More than one paragraph per parent.'
    for i, f in enumerate(fs):
        assert not any(paragraph_conflict(f, f['context'], q, q['context']) for q in fs[i + 1:]), 'Paragraph context exposes another target'
        assert f['passage_id'] in parents
        assert f['context'] == parents[f['passage_id']]['text']
    assert counts['sentences'] <= protocol['sentence_target']
    for stage in PROMPTS:
        write_rows(run / 'audit' / f'{stage}.jsonl', stage_results(run, stage).values())
    write(run / 'verification.json', {'counts': counts, 'passage_selection': passage_stats,
        'paragraph_selection': paragraph_stats, 'sentence_selection': sentence_stats,
        'targets_source_verified': len(allrows), 'target_conflicts': 0,
        'passage_coherence_reviewed': False, 'passage_self_containment_reviewed': False,
        'split_status': dict(Counter(s['status'] for s in rows(run / 'split_status.jsonl'))),
        'citation_policy': 'Allow normal references, statutes, and short poetry quotations in discussion; exclude standalone poetry targets and substantial borrowed articles.',
        'pipeline_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'source_units_represented': len({c['unit_id'] for c in rows(run / 'chapters.jsonl')}),
        'environment': 'Existing Python -B, offline E5; no dependency modifications.'})
    sampling.finish(sys.modules[__name__],run,'reviewed',{'passages':ps,'paragraphs':fs,'sentences':chosen},registry)
    names = ['# APT 三层语料', '', '| 类型 | 最终数量 |', '|---|---:|']
    names += [f'| {kind} | {n} |' for kind, n in counts.items()]
    names += ['', f"共有 {passage_stats['N']} 个篇幅候选，{passage_stats['K']} 个通过边界审核。去重并应用作者配额后，保留 {len(ps)} 个篇幅。"]
    if fiction:
        names += ['篇幅保留一整篇作品或一章，只审核起止边界。',
            '从未入选的作品或章节中切出约 800 E5 tokens 的片段（600–1000，含目标段），每个片段随机抽取至多一个 100–200 tokens 的完整自然段，前后各至少 100 tokens。',
            '段落题自动抽取，不做语义审核。paragraphs.jsonl 的 passage_id 对应 paragraph_contexts.jsonl 的 candidate_id。',
            '盲写时只给模型 paragraph_questions.jsonl 中的 masked_context。用 sample_id 匹配原文，[MASK] 标出缺失段落。',
            '句子题排除已选篇幅和段落题的完整片段。']
    else:
        names += [
            f"paragraph中{paragraph_stats['whole_natural_paragraphs']}条为完整自然段，{len(fs) - paragraph_stats['whole_natural_paragraphs']}条为段内连续句子截取；{paragraph_stats['preferred_100_200']}条处于优先的100–200 tokens范围。",
            'paragraph逐项审核，完整自然段优先，找到第一条合格且不冲突的选项即停止；每个父篇幅最多一条；100–300 E5 tokens，偏好100–200，完整自然段优先；context为所在完整passage。',
            'paragraph的passage_id对应remaining_passages.jsonl的candidate_id；它的父级文本作为背景保留，不在最终passages.jsonl目标表中。',
            '篇幅基准仅审核起止边界。段落和句子分别经过语义审核。']
    names += ['篇幅的段间空行压成单个原文换行，保留来源坐标。',
        '句子经过段中位置、正则初筛和实质语义审核。paragraph为包含目标句的完整自然段。',
        f"句子分批审核，优先30–50 E5 tokens，目标{sentence_stats['target']}条，缺口{sentence_stats['shortfall']}条。",
        '三类目标之间不重叠，不含规范化相同或包含文本。',
        'source_spans为原unit.text的0基、左闭右开字符区间，顺序拼接可精确恢复原文。context_source_spans和paragraph_source_spans分别恢复两种背景。',
        '包内附有未入选篇幅、原文章节、切分状态和各阶段的审核汇总。完整候选、审核输入与原始答卷保存在本地运行目录。']
    (run / 'README.md').write_text('\n'.join(names) + '\n', encoding='utf-8')
    author = protocol['author']
    source_units = [{'document_id': d['document_id'], 'scholar_id': d['scholar_id'],
                    'document_title': d['title'], **u} for d, u in registry.values() if d['scholar_id'] == author]
    write_rows(run / 'source_units.jsonl', source_units)
    from zipfile import ZipFile, ZIP_DEFLATED
    archive = run / 'cascade_dataset.zip'
    assert not archive.exists(), 'Existing pilot archive must not be silently overwritten'
    files = ['passages.jsonl', 'remaining_passages.jsonl', 'paragraphs.jsonl', 'sentences.jsonl',
             'README.md', 'protocol.json', 'verification.json', 'source_units.jsonl', 'split_status.jsonl',
             'passage_selection.json', 'paragraph_selection.json', 'sentence_selection.json']
    if (run/'sampling_report.json').exists():
        files += ['sampling_report.json','training_reserve.jsonl']
    if fiction:
        files.extend(['paragraph_contexts.jsonl', 'paragraph_questions.jsonl'])
    with ZipFile(archive, 'x', ZIP_DEFLATED) as z:
        for name in files:
            z.write(run / name, name)
        for path in sorted((run / 'audit').glob('*.jsonl')):
            z.write(path, 'audit/' + path.name)
    with ZipFile(archive) as z:
        assert z.testzip() is None
    print(json.dumps({'counts': counts, 'archive': str(archive)}, ensure_ascii=True))


def status(run):
    output = {}
    for stage in PROMPTS:
        jobs = list((run / 'jobs' / stage).glob('*.json'))
        output[stage] = {'jobs': len(jobs), 'completed': sum(Path(read(p)['output_path']).exists() for p in jobs),
                         'validated_groups': len(stage_results(run, stage, False))}
    print(json.dumps(output))


def main():
    global TOKENIZER, SENTENCE_TARGET
    if sys.argv[1:2] == ['tasks']:
        import task_stage
        return task_stage.main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__, epilog='To generate writing tasks from selected passages, see: pipeline.py tasks --help')
    parser.add_argument('stage', choices=('validate-input', 'import-bundle', 'prepare', 'boundary-jobs', 'select-passages',
        'paragraph-jobs', 'select-paragraphs', 'sentence-jobs', 'finalize', 'status', 'pending', 'next', 'pools'))
    parser.add_argument('--author', help='One author per run; required for a new run')
    parser.add_argument('--run', type=Path, default=ROOT / 'runs/default')
    parser.add_argument('--source', type=Path, help='Input source_units JSONL; bundle directory for import-bundle')
    parser.add_argument('--out', type=Path, help='New JSONL destination for import-bundle')
    parser.add_argument('--model-path', type=Path, help='Existing local multilingual-e5-small directory')
    parser.add_argument('--sentence-target', type=int, help='Optional upper bound on the proportional sentence quota; fixed at prepare')
    parser.add_argument('--genre', choices=('academic', 'fiction'), help='Review prompt profile (default academic)')
    parser.add_argument('--prompt-language', choices=LANGUAGES,
                        help='Review instruction language (default zh, fixed at prepare)')
    args = parser.parse_args()
    if args.stage == 'validate-input':
        if not args.source:
            parser.error('validate-input requires --source FILE.jsonl')
        try:
            counts = input_data.validate_input(args.source, args.author)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        print(json.dumps(counts, ensure_ascii=False, indent=2))
        return
    if not __debug__:
        parser.error('Disable -O; validation checks must remain enabled.')
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    if args.stage == 'import-bundle':
        if not args.source or not args.out:
            parser.error('import-bundle requires --source BUNDLE_DIR --out NEW.jsonl')
        print({'units': input_data.import_bundle(args.source, args.out, args.author), 'output': str(args.out)})
        return
    run = args.run.resolve()
    existing = read(run / 'protocol.json') if (run / 'protocol.json').exists() else None
    if existing:
        input_data.SOURCE_FILE = (args.source or Path(existing['source_path'])).resolve()
        TOKENIZER = (args.model_path or Path(existing['model_path'])).resolve() / 'tokenizer.json'
        SENTENCE_TARGET = existing['sentence_target']
        if args.author and args.author != existing['author']:
            parser.error('Author differs from the existing run')
        if args.sentence_target is not None and args.sentence_target != SENTENCE_TARGET:
            parser.error('Sentence target changed; use a new run')
        if args.genre and args.genre != existing.get('genre', 'academic'):
            parser.error('Genre differs from the existing run')
        if args.prompt_language and args.prompt_language != existing.get('prompt_language', 'zh'):
            parser.error('Prompt language differs from the existing run')
        args.genre = existing.get('genre', 'academic')
        args.author = existing['author']
        verify_protocol(run)
        if (run / 'cascade_dataset.zip').exists() and args.stage not in ('status', 'pending', 'next', 'pools'):
            parser.error('Run already finalized; keep its archive and use a new run for changes.')
    else:
        if args.stage != 'prepare' or not args.author or not args.source:
            parser.error('Start with prepare --author ID --source FILE.jsonl --run NEW_DIR')
        if run.exists():
            parser.error('New run directory already exists without a protocol; choose a new path')
        input_data.SOURCE_FILE = args.source.resolve()
        model_path = args.model_path or os.environ.get('APT_E5_MODEL_PATH')
        if not model_path:
            parser.error('Set --model-path or APT_E5_MODEL_PATH to a local E5 directory')
        TOKENIZER = Path(model_path).resolve() / 'tokenizer.json'
        SENTENCE_TARGET = 200 if args.sentence_target is None else args.sentence_target
    if SENTENCE_TARGET < 1:
        parser.error('--sentence-target must be positive')
    if not TOKENIZER.is_file():
        parser.error('Local E5 tokenizer missing; supply --model-path. No download will be attempted.')
    if args.stage == 'prepare':
        prepare(run, args.author, args.genre or 'academic', args.prompt_language, sentence_cap=args.sentence_target)
    else:
        stages = {'pools': export_pools, 'boundary-jobs': boundary_jobs, 'select-passages': select_passages,
                  'paragraph-jobs': paragraph_jobs, 'select-paragraphs': select_paragraphs,
                  'sentence-jobs': sentence_jobs, 'finalize': finalize,
                  'status': status, 'pending': pending, 'next': next_step}
        stages[args.stage](run)


def pending(run):
    """Return assignments needing actual semantic review; never synthesize approvals."""
    jobs = []
    for stage in PROMPTS:
        stage_results(run, stage, require_all=False)
        for path in sorted((run / 'jobs' / stage).glob('*.json')):
            if not Path(read(path)['output_path']).exists():
                jobs.append({'stage': stage, 'job_file': str(path.resolve()), 'job_id': read(path)['job_id']})
    print(json.dumps({'pending': jobs}, ensure_ascii=False, indent=2))


def next_step(run):
    print(json.dumps(incremental.next_step(sys.modules[__name__], run), ensure_ascii=False))


if __name__ == '__main__':
    main()
