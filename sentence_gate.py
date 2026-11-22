"""Blind sentence probes followed by source-aware eligibility review.

Model responses are supplied by the host. Entropy is diagnostic, never an approval.
"""
import math
import re
from functools import lru_cache
from pathlib import Path

CRITERIA = ('semantic_recoverability', 'discourse_function_clarity',
            'contextual_dependency', 'stylistic_freedom')
THRESHOLDS = (.05, .10, .15, .20, .25, .30, .35, .40)


def cluster_entropy(similarity, threshold):
    """Complete-link agglomeration; equality stays separate, matching sklearn."""
    import numpy as np
    matrix = np.asarray(similarity, dtype=float)
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError('Expected finite 4x4 similarity matrix')
    if not np.allclose(matrix, matrix.T) or not np.allclose(np.diag(matrix), 1):
        raise ValueError('Similarity matrix must be symmetric with unit diagonal')
    if np.any(np.abs(matrix) > 1 + 1e-6):
        raise ValueError('Similarity outside cosine range')
    clusters = [[i] for i in range(4)]
    while len(clusters) > 1:
        distance, left, right = min(
            (max(1 - matrix[a, b] for a in clusters[i] for b in clusters[j]), i, j)
            for i in range(len(clusters)) for j in range(i + 1, len(clusters)))
        if distance >= threshold:
            break
        clusters[left] += clusters.pop(right)
    sizes = sorted((len(c) for c in clusters), reverse=True)
    entropy = -sum((size / 4) * math.log(size / 4) for size in sizes) / math.log(4)
    return {'threshold': threshold, 'clusters': clusters, 'sizes': sizes, 'entropy': entropy}


def masked_input(e, row):
    """Coordinates disambiguate repeated sentence strings without guessing."""
    context = row['paragraph']
    source = row['source_spans']
    parent = row['paragraph_source_spans']
    cursor = 0
    located = []
    for a, b in parent:
        for x, y in source:
            lo, hi = max(a, x), min(b, y)
            if lo < hi:
                located.append((cursor + lo - a, cursor + hi - a))
        cursor += b - a
    if not located or any(a[1] != b[0] for a, b in zip(located, located[1:])):
        raise ValueError('Target is not a contiguous interval in its paragraph')
    start, end = located[0][0], located[-1][1]
    if context[start:end] != row['text'] or '[MASK]' in context:
        raise ValueError('Sentence/context alignment error')
    return context[:start], context[end:]


def pending_action(e, run):
    missing = [str(path.resolve()) for path in sorted((run / 'jobs/sentence_probe').glob('*.json'))
               if not Path(e.read(path)['output_path']).exists()]
    if missing:
        return {'action': 'agent_review', 'stage': 'sentence_probe', 'job_files': missing}
    # A completed blind batch still needs embedding and the source-aware jobs.
    for path in sorted((run / 'sentence_batches').glob('*.json')):
        if not (run / 'sentence_batches' / (path.stem + '.ready')).exists():
            return {'action': 'run_stage', 'stage': 'sentence-jobs'}
    return None


def read_probe(e, path):
    job = e.read(path)
    original = {k: v for k, v in job.items() if k != 'input_hash'}
    assert e.digest(original) == job['input_hash'], 'Blind job changed'
    response = e.read(job['output_path'])
    assert set(response) == {'candidate_id', 'input_hash', 'text', 'status', 'actor', 'model'}
    assert response['candidate_id'] == job['candidate_id'] and response['input_hash'] == job['input_hash']
    assert response['status'] in ('ok', 'generation_error')
    assert all(isinstance(response[k], str) and response[k].strip() for k in ('actor', 'model'))
    assert isinstance(response['text'], str)
    text = response['text'].strip()
    spans = e.sentence_ranges(text, bool(re.search(r'[。！？]', text)))
    balanced = all(text.count(left) == text.count(right) for left, right in [('“', '”'), ('(', ')'), ('（', '）'), ('[', ']')]) and text.count(chr(34)) % 2 == 0
    valid = (response['status'] == 'ok' and balanced and '\n' not in text and spans == [(0, len(text))])
    return {**response, 'valid': valid, 'job_id': job['job_id']}


@lru_cache(maxsize=2)
def embedding_model(path):
    from transformers import AutoTokenizer, AutoModel
    return (AutoTokenizer.from_pretrained(path, local_files_only=True),
            AutoModel.from_pretrained(path, local_files_only=True).eval())


@lru_cache(maxsize=2)
def multilingual_model(path):
    from segmentation_split_toll.backend import E5Backend
    return E5Backend(model_path=path, local_files_only=True)


def similarities(e, run, texts):
    import numpy as np
    protocol = e.verify_protocol(run)
    path = protocol.get('sentence_embedding_path')
    if path:
        import torch
        tokenizer, model = embedding_model(path)
        inputs = tokenizer(texts, padding=True, truncation=False, return_tensors='pt')
        if inputs['input_ids'].shape[1] > 512:
            raise ValueError('Probe exceeds BGE input limit; do not silently truncate')
        with torch.inference_mode():
            vectors = model(**inputs).last_hidden_state[:, 0].cpu().numpy()
    else:
        vectors = multilingual_model(str(e.TOKENIZER.parent)).encode(texts)
    vectors = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    matrix = np.clip(vectors @ vectors.T, -1, 1)
    np.fill_diagonal(matrix, 1.)
    return matrix.tolist()


def jobs(e, run):
    if not (run / 'sentence_candidates.jsonl').exists():
        e.prepare_sentence_candidates(run)
    plans = sorted((run / 'sentence_batches').glob('*.json'))
    pending = [p for p in plans if not p.with_suffix('.ready').exists()]
    if pending:
        plan_path = pending[0]
        plan = e.read(plan_path)
    else:
        state = e.incremental.sentence_progress(e, run)
        if state['complete']:
            if not (run / 'jobs/sentence').exists():
                e.make_jobs(run, 'sentence', [])
            return
        size = e.incremental.sentence_batch_size(len(state['chosen']), state['reviewed'], state['target'])
        selected = e.choose_sentences(state['remaining'], size)
        round_id = len(plans) + 1
        plan = {'round': round_id, 'candidates': selected}
        plan_path = run / 'sentence_batches' / f'{round_id:04d}.json'
        e.write(plan_path, plan)
    round_id = plan['round']
    prompt = (e.ROOT / 'prompts/sentence_probe.md').read_text(encoding='utf-8')
    created = False
    for row in plan['candidates']:
        before, after = masked_input(e, row)
        if not (before + after).strip():
            continue
        for slot in range(4):
            jid = f"{round_id:04d}_{row['candidate_id']}_{slot}"
            job = {'job_id': jid, 'stage': 'sentence_probe', 'candidate_id': jid,
                   'prompt': prompt, 'masked_paragraph': before + '[MASK]' + after,
                   'slot': slot, 'language': 'Chinese' if row['scholar_id'] in ('scholar_031', 'scholar_032') else 'English',
                   'output_path': str((run / 'results/sentence_probe' / (jid + '.json')).resolve())}
            job['input_hash'] = e.digest(job)
            path = run / 'jobs/sentence_probe' / (jid + '.json')
            if path.exists():
                assert e.read(path) == job, 'Existing blind job changed'
            else:
                e.write(path, job)
                created = True
    if created:
        return
    round_id = plan['round']
    evidence = {}
    for row in plan['candidates']:
        sid = row['candidate_id']
        before, after = masked_input(e, row)
        if not (before + after).strip():
            result = {'candidate_id': sid, 'paragraph_id': row['paragraph_id'], 'valid': False,
                      'source_hash': e.digest(row['text']), 'context_hash': e.digest(row['paragraph']),
                      'status': 'no_context', 'probes': [], 'similarity': None, 'threshold_results': []}
            evidence[sid] = result
            e.write(run / 'probe_cache' / f'{round_id:04d}_{sid}.json', result)
            continue
        paths = [run / 'jobs/sentence_probe' / f'{round_id:04d}_{sid}_{slot}.json' for slot in range(4)]
        if any(not Path(e.read(p)['output_path']).exists() for p in paths):
            return
        probes = [read_probe(e, p) for p in paths]
        assert len({p['actor'] for p in probes}) == 4, 'Four probes require independent actors'
        before, after = masked_input(e, row)
        cache = run / 'probe_cache' / f'{round_id:04d}_{sid}.json'
        binding = e.digest({'probes': probes, 'embedding': e.verify_protocol(run).get('sentence_embedding_path')})
        if cache.exists():
            result = e.read(cache)
            assert result['input_hash'] == binding, 'Probe evidence changed'
        else:
            valid = all(p['valid'] for p in probes) and bool((before + after).strip())
            matrix = similarities(e, run, [p['text'] for p in probes]) if valid else None
            result = {'input_hash': binding, 'candidate_id': sid, 'paragraph_id': row['paragraph_id'], 'source_hash': e.digest(row['text']), 'context_hash': e.digest(row['paragraph']), 'valid': valid, 'probes': probes, 'similarity': matrix,
                      'threshold_results': [cluster_entropy(matrix, t) for t in THRESHOLDS] if matrix else [],
                      'status': 'ok' if valid else 'generation_error_or_no_context'}
            e.write(cache, result)
        evidence[sid] = result
    selected_ids = set(evidence)
    groups = []
    chapters = {c['chapter_id']: c for c in e.rows(run / 'chapters.jsonl')}
    for block in e.natural_blocks(run):
        segments = e.annotated_segments(chapters[block['chapter_id']]['text'], block, block['clean_start'], block['clean_end'])
        choices = {s['sentence_id'] for s in segments} & selected_ids
        if choices:
            groups.append({'candidate_id': f"{block['block_id']}@r{round_id:04d}", 'paragraph_id': block['block_id'],
                           'segments': [{'candidate_id': s['sentence_id'] if s['sentence_id'] in choices else None,
                                         'text': s['text']} for s in segments],
                           'probe_evidence': {sid: evidence[sid] for sid in sorted(choices)}})
    e.make_jobs(run, 'sentence', groups, char_budget=45000, round_id=round_id)
    plan_path.with_suffix('.ready').write_text('ready\n', encoding='utf-8')


def validate_review(review, group):
    assert set(review) == {'candidate_id', 'input_hash', 'selected_ids', 'reason', 'assessments'}
    choices = set(group['probe_evidence'])
    assert set(review['assessments']) == choices
    for sid, assessment in review['assessments'].items():
        assert set(assessment) == {'checks', 'core_meaning', 'function', 'reason'}
        assert set(assessment['checks']) == set(CRITERIA)
        assert all(type(v) is bool for v in assessment['checks'].values())
        assert all(isinstance(assessment[k], str) and assessment[k].strip() for k in ('core_meaning', 'function', 'reason'))
        if sid in review['selected_ids']:
            assert all(assessment['checks'].values()) and group['probe_evidence'][sid]['valid'], 'Ineligible sentence selected'


def export_audit(e, run):
    records = [e.read(path) for path in sorted((run / 'probe_cache').glob('*.json'))]
    if records:
        e.write_rows(run / 'audit/sentence_probes.jsonl', records)
