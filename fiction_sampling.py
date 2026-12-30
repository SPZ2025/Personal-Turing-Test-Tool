"""Sample complete fiction paragraphs from fixed, disjoint narrative contexts."""

from collections import defaultdict
from random import Random
import re

from sentence_utils import exclusion, heading
from source_utils import PREFERRED_MIN, PREFERRED_MAX, TARGET_TOKENS


SETTINGS = {
    'version': 1,
    'seed': 20261208,
    'context_target': TARGET_TOKENS,
    'context_tokens': [PREFERRED_MIN, PREFERRED_MAX],
    'paragraph_tokens': [100, 200],
    'minimum_side_tokens': 100,
    'mask': '[MASK]',
}


_DIVIDER = re.compile(
    r'(?:[*＊·•—_#=-]\s*){3,}|[IVXLCDM]+\.?|'
    r'(?i:(?:chapter|part|book|section)\s+(?:[0-9]+|[ivxlcdm]+)\b.*)'
)


def _partition(blocks):
    """Cover as much of a scene as possible, then prefer cuts close to 800.

    Only paragraph lengths enter this calculation. Looking ahead avoids losing
    a usable short tail, e.g. a 1,400-token scene can yield two 700-token spans.
    """
    n = len(blocks)
    scores = [(0, 0)] * (n + 1)
    stops = [None] * n
    for i in range(n - 1, -1, -1):
        scores[i] = scores[i + 1]  # An oversized block or short tail may be unused.
        length = 0
        for j in range(i, n):
            length += blocks[j]['token_count']
            if length > PREFERRED_MAX:
                break
            if length < PREFERRED_MIN:
                continue
            covered, quality = scores[j + 1]
            score = covered + length, quality - (length - TARGET_TOKENS) ** 2
            if score >= scores[i]:
                scores[i] = score
                stops[i] = j + 1
    start = 0
    while start < n:
        stop = stops[start]
        if stop is None:
            start += 1
        else:
            yield blocks[start:stop]
            start = stop


def _windows(blocks):
    scene = []
    for block in blocks:
        text = block['text']
        if heading(text) or _DIVIDER.fullmatch(text) or exclusion(text):
            yield from _partition(scene)
            scene = []
        else:
            scene.append(block)
    yield from _partition(scene)


def _rounds(streams, rng):
    """Draw once per nonempty work (or unit) before revisiting any of them."""
    active = list(streams)
    while active:
        rng.shuffle(active)
        another_round = []
        for stream in active:
            item = next(stream, None)
            if item is not None:
                yield item
                another_round.append(stream)
        active = another_round


def _draw_unit(engine, sections, chapters, excluded, chosen, rng):
    windows = [window for blocks in sections.values() for window in _windows(blocks)]
    rng.shuffle(windows)
    low, high = SETTINGS['paragraph_tokens']
    for window in windows:
        chapter = chapters[window[0]['chapter_id']]
        start, end = window[0]['clean_start'], window[-1]['clean_end']
        parent = engine.source_row(chapter, start, end, 'fiction_context')
        # Check the actual joined text, including its original separators.
        if not PREFERRED_MIN <= parent['token_count'] <= PREFERRED_MAX:
            continue
        context = engine.normalized(parent['text'])
        if SETTINGS['mask'] in parent['text']:
            continue
        if any(engine.normalized(row['text']) in context for row in excluded):
            continue
        number = len(chosen) + 1
        parent['candidate_id'] = f'FP{number:05d}'
        candidates = []
        for block in window[1:-1]:
            if not low <= block['token_count'] <= high:
                continue
            a, b = block['clean_start'], block['clean_end']
            before = engine.count(chapter['text'][start:a].strip())
            after = engine.count(chapter['text'][b:end].strip())
            if min(before, after) < SETTINGS['minimum_side_tokens']:
                continue
            if context.count(engine.normalized(block['text'])) != 1:
                continue
            if any(engine.conflicts(block, row) for row in excluded):
                continue
            candidate = engine.source_row(chapter, a, b, 'whole_natural_paragraph')
            candidate.update(passage_id=parent['candidate_id'], block_id=block['block_id'],
                             before_tokens=before, after_tokens=after)
            if any(engine.paragraph_conflict(candidate, parent['text'], row, row['context'])
                   for row in chosen):
                continue
            candidates.append(candidate)
        if candidates:
            item = rng.choice(candidates)
            item.update(option_id=f'PQ{number:06d}', sample_id=f'CF{number:06d}',
                        complete_natural_paragraph=True, semantic_review='unreviewed',
                        context=parent['text'], context_source_spans=parent['source_spans'],
                        context_token_count=parent['token_count'])
            yield parent, item


def sample_paragraphs(engine, run, excluded, limit, seed):
    """Use only the run's extraction chapters. Return parents and aligned targets."""
    if limit == 0:
        return [], []
    rng = Random(seed)
    blocked = {row['unit_id'] for row in excluded}
    chapters = {c['chapter_id']: c for c in engine.rows(run / 'chapters.jsonl')
                if c['unit_id'] not in blocked}
    books = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for block in engine.natural_blocks(run):
        if block['chapter_id'] in chapters:
            books[block['document_id']][block['unit_id']][block['chapter_id']].append(block)

    parents, chosen = [], []
    streams = []
    for book in books.values():
        draws = [_draw_unit(engine, sections, chapters, excluded, chosen, rng)
                 for sections in book.values()]
        streams.append(_rounds(draws, rng))
    for parent, item in _rounds(streams, rng):
        parents.append(parent)
        chosen.append(item)
        if len(chosen) == limit:
            break
    return parents, chosen


def paragraph_questions(targets):
    """Export a separate blind prompt, without answers or source metadata."""
    for row in targets:
        context, answer = row['context'], row['text']
        if not answer or context.count(answer) != 1 or SETTINGS['mask'] in context:
            raise ValueError('Cannot mask a unique paragraph in its context')
        yield {'sample_id': row['sample_id'], 'masked_context': context.replace(answer, SETTINGS['mask'], 1)}
