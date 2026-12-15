"""Deterministic rule-based rewriting of a classified discussion draft.

The rewrite is fully derived from the classification produced by
``defense_scan.scan``: no model call, no randomness, no clock.

Rules
-----
1. ``kind == 'redundant'`` sentence  -> deleted.
2. ``kind == 'protected'`` with ``must_keep`` objects (a declared gap such as
   "we did not measure X") -> apology / caution clauses are trimmed clause by
   clause; every clause that names a must_keep object, carries a number or
   states a boundary is kept. If trimming would lose an object or a number,
   the sentence is left untouched.
3. Every other sentence (verbatim boundaries, data-bearing spans, neutral
   prose) -> kept word for word.

A length guard refuses to cut the draft below ``MIN_RATIO`` of its original
character count: dropped sentences are restored longest-first until the guard
passes.
"""
import re

import case_io
import defense_scan

MIN_RATIO = 0.55

DISCOURSE_PREFIXES = {
    '需要指出的是', '需要说明的是', '需要强调的是', '必须指出的是', '必须承认的是',
    '应当指出的是', '应当说明的是', '不得不承认的是', '不得不指出的是',
    '值得注意的是', '值得一提的是', '需要承认的是', '必须承认', '应当承认',
    '必须指出', '应当指出', '需要强调', '需要说明', '需要指出',
}

# Clause-level cues that mark an apology / caution tail inside a gap sentence.
CAUTION_CLAUSE = re.compile(
    r'谨慎|审慎|存疑|保持怀疑|有待(进一步)?(研究|验证|证实|探讨|观察)|'
    r'尚(需|待)|仍需|不排除|需要(更多|进一步)(研究|证据)|'
    r'难以(断言|确定)|不敢(断言|保证)|或许|也许|可能|似乎|大概|基本上')
VACUOUS_CLAUSE = re.compile(r'(由于|受)(时间|条件|数据|篇幅|能力)(所限|有限|限制)|篇幅所限|囿于')

CLAUSE_SPLIT = re.compile(r'[，,；;]')
END_PUNCT = re.compile(r'[。！？!?]+$')


def _clause_droppable(clause, must_keep):
    """True when a clause inside a gap sentence may be removed."""
    body = case_io.squash(clause)
    if not body:
        return True
    if body in DISCOURSE_PREFIXES:
        return True
    if any(case_io.squash(obj) in body for obj in must_keep):
        return False
    if case_io.has_value(clause):
        return False
    # never remove a clause that itself states a boundary
    if defense_scan.tags_of(clause, 'protect'):
        return False
    return bool(CAUTION_CLAUSE.search(clause) or VACUOUS_CLAUSE.search(clause))


def trim_gap_sentence(row):
    """Rewrite one declared-gap sentence, keeping every must_keep object.

    Returns the rewritten sentence, or the original text when the rewrite
    cannot be certified safe (object lost, number changed, nothing left).
    """
    text = row['text']
    must_keep = row.get('must_keep') or []
    if not must_keep:
        return text
    body = text.rstrip()
    match = END_PUNCT.search(body)
    end = match.group(0) if match else '。'
    if match:
        body = body[:match.start()]
    clauses = [c.strip() for c in CLAUSE_SPLIT.split(body) if c.strip()]
    kept = [c for c in clauses if not _clause_droppable(c, must_keep)]
    if not kept:
        return text
    new = '，'.join(kept) + end
    return new if certify(text, new, must_keep) else text


def certify(original, candidate, must_keep):
    """A rewrite is accepted only if it is strictly shorter and lossless."""
    if not candidate.strip():
        return False
    if case_io.squash(candidate) == case_io.squash(original):
        return False
    if case_io.char_count(candidate) >= case_io.char_count(original):
        return False
    if case_io.char_count(candidate) < 6:
        return False
    squashed = case_io.squash(candidate)
    for obj in must_keep:
        if case_io.squash(obj) not in squashed:
            return False
    if set(case_io.numbers(candidate)) != set(case_io.numbers(original)):
        return False
    return True


def _assemble(paras, rows, dropped_ids):
    by_para = {}
    for row in rows:
        by_para.setdefault(row['para'], []).append(row)
    out = []
    for pidx, _par in enumerate(paras, 1):
        sents = []
        for row in by_para.get(pidx, []):
            if row['id'] in dropped_ids:
                continue
            if row['kind'] == 'protected' and row.get('must_keep'):
                sents.append(trim_gap_sentence(row))
            else:
                sents.append(row['text'])
        text = ''.join(sents).strip()
        if text:
            out.append(text)
    return '\n\n'.join(out)


def revise(draft, rows):
    """Return ``(revised_text, notes)`` for a draft and its classified rows.

    ``notes`` records what happened per rule, so the caller can log it:
    ``{'deleted': [...ids], 'trimmed': [...ids], 'restored': [...ids],
    'guard': 'ok' | 'restored' | 'fallback_draft'}``.
    """
    paras = case_io.paragraphs(draft)
    dropped = [r['id'] for r in rows if r['kind'] == 'redundant']
    baseline = _assemble(paras, rows, set(dropped))
    revised = baseline
    restored = []

    draft_chars = case_io.char_count(draft)
    if draft_chars and case_io.char_count(revised) < MIN_RATIO * draft_chars:
        # Restore dropped sentences, longest first, until the guard passes.
        by_id = {r['id']: r for r in rows}
        order = sorted(dropped, key=lambda i: (-by_id[i]['chars'], i))
        keep = set(dropped)
        for cid in order:
            keep.discard(cid)
            restored.append(cid)
            revised = _assemble(paras, rows, keep)
            if case_io.char_count(revised) >= MIN_RATIO * draft_chars:
                break
        guard = 'restored'
    else:
        guard = 'ok'

    if not revised.strip():
        revised = draft
        guard = 'fallback_draft'
        restored = list(dropped)
        dropped = []

    trimmed = [r['id'] for r in rows
               if r['kind'] == 'protected' and r.get('must_keep')
               and case_io.squash(trim_gap_sentence(r)) != case_io.squash(r['text'])]
    notes = {'deleted': [i for i in dropped if i not in restored],
             'trimmed': trimmed, 'restored': restored, 'guard': guard}
    return revised, notes
