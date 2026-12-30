"""Density-based author quotas, compact extraction windows and whole-chapter training reserve."""
from collections import defaultdict
from itertools import groupby
import unicodedata

DENSITY = 'density-500k-v1'
RATES = {'passages': 40, 'paragraphs': 60, 'sentences': 80}
BASE_TOKENS = 500_000
RESERVE_POLICY = 'whole-chapter-v2'
BACKGROUND_MIN_ALNUM = 15


def targets_for_tokens(total):
    """Round half up independently, with a one-item trial for nonempty small authors."""
    if type(total) is not int or total < 0:
        raise ValueError('Expected a nonnegative token count')
    return {kind: max(int(total > 0), (total * rate + BASE_TOKENS // 2) // BASE_TOKENS)
            for kind, rate in RATES.items()}


def _scope(weights, needs, budget, preferred=()):
    # Find the least expensive viable contiguous window; retain the best attainable
    # minimum category coverage if the budget cannot fund all three estimates.
    size = len(weights)
    priority_need = min(needs[0], sum(w[3] for w in weights if w[1] in preferred))
    best = None
    for one_book in (True, False):
        left = 0
        sums = [0] * 5
        def take(index, sign):
            for k, x in enumerate(weights[index][2:]):
                sums[k] += sign * x
            if weights[index][1] in preferred:
                sums[4] += sign * weights[index][3]
        def rank():
            cover = [min(1, value / target) for value, target in zip(sums[1:4], needs)]
            fiction = min(1, sums[4] / priority_need) if priority_need else 1
            return (min(cover), sum(cover), fiction, one_book, -sums[0], -left)
        for right in range(size):
            if one_book and right and weights[right][0] != weights[right-1][0]:
                left, sums = right, [0] * 5
            take(right, 1)
            while left <= right and sums[0] > budget:
                take(left, -1)
                left += 1
            while left <= right:
                score = rank()
                if best is None or score > best[0]:
                    best = score, left, right
                if score[0] < 1 or (score[2] < 1 and weights[left][1] in preferred and sums[0] < budget):
                    break
                take(left, -1)
                left += 1
        if best and best[0][0] == best[0][2] == 1:
            break
    if best is None:
        return []
    return [weights[i][1] for i in range(best[1], best[2]+1)]


def plan(engine, chapters, mode, sentence_cap=None, *, preferred=(), whole_units=False):
    weights = []
    for uid, group in groupby(chapters, key=lambda c: c['unit_id']):
        sections = list(group)
        tokens = sum(c['token_count'] for c in sections)
        passage_slots = parent_slots = sentence_slots = 0
        for c in sections:
            n = c['token_count']
            p = max(1, round(n / 800)) if n >= 500 else 0
            passage_slots += p
            # One candidate parent can provide at most one paragraph; count
            # natural blocks with substantial text as an upper-bound estimate.
            blocks = [c['text'][a:b] for a, b in engine.paragraphs(c['text'])]
            if whole_units:
                # The 800-token estimate applies only to paragraph backgrounds.
                parent_slots += min(n // 600, p, sum(100 <= engine.count(b) <= 200 for b in blocks[1:-1]))
            else:
                parent_slots += min(max(1, p), sum(engine.count(b) >= 100 for b in blocks))
            sentence_slots += sum(len(engine.sentence_ranges(b)) >= 3 for b in blocks)
        if whole_units:
            passage_slots = 1  # All sections of one story/chapter leave the pool together.
        weights.append((sections[0]['document_id'], uid, tokens, passage_slots, parent_slots, sentence_slots))
    total = sum(w[2] for w in weights)
    targets = targets_for_tokens(total)
    if sentence_cap is not None:
        targets['sentences'] = min(targets['sentences'], sentence_cap)
    # Extra supply leaves room for rejected reviews, deduplication and cascading occupancy.
    p, f, s = (targets[k] for k in RATES)
    needs = (max(1,2*p), max(1,2*f + (p if mode == 'reviewed' else 0)), max(1,2*s))
    single = len(weights) == 1
    budget = total if single else total // 2
    active = _scope(weights, needs, budget, preferred)
    active_set = set(active)
    result = dict(policy=DENSITY, mode=mode, phase='planned',
                scope_method='compact_window_capacity_within_half_budget', single_chapter_exception=single,
                tokens_per_unit={w[1]:w[2] for w in weights}, extraction_unit_ids=active, total_tokens=total,
                extraction_tokens=sum(w[2] for w in weights if w[1] in active_set), extraction_budget_tokens=budget,
                total_chapters=len(weights), extraction_chapters=len(active), targets=targets, sentence_cap=sentence_cap)
    if preferred:
        result['preferred_passage_units'] = [uid for uid in active if uid in preferred]
    return result


def literary_priority(registry, genre):
    """Opt in per unit. Unmarked units still count and remain eligible at every stage."""
    if genre != 'fiction':
        return set()
    preferred = set()
    for uid, (_, unit) in registry.items():
        form = unit.get('literary_form')
        if form is not None and form not in ('fiction', 'prose'):
            raise ValueError(f'Invalid literary_form for {uid}: expected fiction or prose')
        if form == 'fiction':
            preferred.add(uid)
    return preferred if len(preferred) < len(registry) else set()


def passage_order(candidates, scheme):
    """Prefer fiction within an eligible mixed pool. Preserve source order within each tier."""
    preferred = set((scheme or {}).get('preferred_passage_units', []))
    if not preferred:
        return candidates
    return sorted(candidates, key=lambda row: row['unit_id'] not in preferred)


def _key(text):
    return ''.join(unicodedata.normalize('NFKC', text).casefold().split())


class ExposureIndex:
    """Index normalized excerpts by short prefix for exact substring checks in held-out chapters."""
    def __init__(self, fragments):
        self.by_width = defaultdict(dict)
        for text in fragments:
            self.add(text)

    def add(self, text, *, min_alnum=0):
        key = _key(text)
        if not key or (min_alnum and sum(c.isalnum() for c in key) < min_alnum):
            return
        width = min(16, len(key))
        self.by_width[width].setdefault(key[:width], set()).add(key)

    def hits(self, text):
        for width, prefixes in self.by_width.items():
            for i in range(len(text)-width+1):
                hits = prefixes.get(text[i:i+width])
                if hits:
                    yield from (needle for needle in hits if text.startswith(needle, i))


def _background(engine, run, mode):
    for chapter in engine.rows(run/'chapters.jsonl'):
        text = chapter['text']
        for a, b in engine.paragraphs(text):
            yield text[a:b]
    if mode == 'reviewed':
        for path in (run/'jobs').glob('*/*.json'):
            for group in engine.read(path)['groups']:
                for field in ('head', 'tail', 'before', 'after', 'text'):
                    if group.get(field):
                        yield group[field]
                for segment in group.get('segments', []):
                    if segment.get('candidate_id'):
                        yield segment['text']


def partition_reserve(engine, run, mode, outputs, registry, frozen, *, prior_runs=()):
    """Classify whole chapters without changing the frozen window or any selected samples."""
    active = set(frozen['extraction_unit_ids'])
    # Actual targets and their full exported contexts are protected at every length.
    index = ExposureIndex(row[field] for kind in RATES for row in outputs[kind]
                          for field in ('text', 'context', 'paragraph') if row.get(field))
    # A stray quote or a common short line in the wider review material is not
    # sufficient evidence that the entire held-out chapter leaked.
    for folder in (run, *prior_runs):
        for fragment in _background(engine, folder, mode):
            index.add(fragment, min_alnum=BACKGROUND_MIN_ALNUM)
    kept, excluded = [], {}
    weights = frozen['tokens_per_unit']
    # Also reject a shorter outside unit copied in its entirety inside an active unit.
    reserved = ExposureIndex(row['text'] for uid,(_,row) in registry.items() if uid in weights and uid not in active)
    embedded = set()
    for uid in active:
        embedded.update(reserved.hits(_key(registry[uid][1]['text'])))
    seen = set()
    for uid,(_,row) in registry.items():
        if uid in active or uid not in weights:
            continue
        text = _key(row['text'])
        if text in seen:
            excluded[uid] = 'duplicate_reserve_unit'
        elif text in embedded:
            excluded[uid] = 'unit_in_extraction'
        elif next(index.hits(text), None) is not None:
            excluded[uid] = 'exposed_text'
        else:
            seen.add(text)
            kept.append(row)
    return kept, excluded


def finish(engine, run, mode, outputs, registry):
    protocol = engine.read(run/'protocol.json') if (run/'protocol.json').exists() else {}
    frozen = protocol.get('sampling')
    if not frozen:
        return
    kept, excluded = partition_reserve(engine, run, mode, outputs, registry, frozen)
    weights = frozen['tokens_per_unit']
    reserve_tokens = sum(weights[row['unit_id']] for row in kept)
    selected = {k:len(outputs[k]) for k in RATES}
    if any(selected[k] > frozen['targets'][k] for k in RATES):
        raise ValueError('Output exceeds the frozen corpus quota')
    excluded_tokens = sum(weights[uid] for uid in excluded)
    if reserve_tokens + excluded_tokens + frozen['extraction_tokens'] != frozen['total_tokens']:
        raise ValueError('Chapter budgets do not reconcile')
    report = {**frozen, 'mode':mode, 'phase':'complete', 'selected':selected,
              'shortfall':{k:frozen['targets'][k]-selected[k] for k in RATES},
              'reserve_tokens':reserve_tokens, 'reserve_chapters':len(kept),
              'reserve_share_actual':reserve_tokens / max(1,frozen['total_tokens']),
              'excluded_duplicate_tokens':excluded_tokens,'excluded_duplicate_chapters':len(excluded),
              'excluded_unit_ids':list(excluded), 'excluded_reasons':excluded,
              'reserve_policy':RESERVE_POLICY, 'background_min_alnum':BACKGROUND_MIN_ALNUM,
              'isolation':'Whole chapters outside the window, deduplicated within each author. '
                          'All targets, full output contexts and whole units are checked regardless of length. '
                          'Only incidental background fragments have a minimum alphanumeric length.'}
    # CLI users can also inspect independent pools after completing a reviewed run.
    dest = run/'pools' if mode=='pools' and frozen['mode']=='reviewed' else run
    engine.write_rows(dest/'training_reserve.jsonl', kept)
    engine.write(dest/'sampling_report.json',report)
