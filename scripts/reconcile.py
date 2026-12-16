"""Diff the revision against the draft and audit it against the case materials.

The audit answers five questions with counts, not adjectives:

    boundary_kept       every verbatim boundary span still present
    numbers_preserved   every number in the draft still in the revision
    numbers_sourced     no number in the revision that is absent from draft+materials
    negative_kept       every negative result still present
    redundancy_delta    redundant sentences before vs after

Each answer is a pair of integers plus a list of offending spans, so a reviewer
can recompute it from the artifacts without trusting the prose.
"""
import difflib
import re

import case_io
import defense_scan

MAX_EVIDENCE = 60


def _change(idx, op, before, after, src):
    reasons = sorted({r['reason'] for r in src})
    mat = next((r['material'] for r in src if r.get('material')), None)
    change = {
        'id': 'ch%02d' % idx,
        'op': op,
        'before': before[:400],
        'after': after[:400],
        'before_ids': [r['id'] for r in src],
        'kinds': sorted({r['kind'] for r in src}),
        'reasons': reasons,
        'removed_chars': case_io.char_count(before) - case_io.char_count(after),
    }
    if mat:
        change['basis'] = {'material': mat['material'], 'line': mat['line'],
                           'quote': mat['quote'], 'shared_grams': mat['shared_grams']}
    else:
        change['basis'] = {'material': None, 'line': None, 'quote': None,
                           'shared_grams': 0,
                           'note': 'no material claim in this span; wording only'}
    return change


def diff_changes(draft, revised, rows):
    """Sentence-level diff, one change record per touched draft sentence.

    A run of removed sentences is expanded into one record each, so a reviewer
    can check every main edit against its own material line instead of reading
    one merged block.
    """
    by_text = {case_io.squash(r['text']): r for r in rows}
    left = [r['text'] for r in rows]
    right = []
    for par in case_io.paragraphs(revised):
        right.extend(case_io.sentences(par))

    matcher = difflib.SequenceMatcher(
        a=[case_io.squash(t) for t in left],
        b=[case_io.squash(t) for t in right],
        autojunk=False)
    changes = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            continue
        before_rows = [by_text.get(case_io.squash(t)) for t in left[i1:i2]]
        before_rows = [r for r in before_rows if r]
        after_block = ' '.join(right[j1:j2]).strip()

        if tag == 'insert':
            changes.append(_change(len(changes) + 1, 'insert', '', after_block,
                                   before_rows))
            continue
        if tag == 'replace' and len(before_rows) == (j2 - j1):
            for offset, row in enumerate(before_rows):
                changes.append(_change(len(changes) + 1, 'rewrite', row['text'],
                                       right[j1 + offset].strip(), [row]))
            continue
        if tag == 'replace' and (j2 - j1) == 1 and before_rows:
            # One new sentence replaced a run: pair it with the row whose
            # declared gap objects it still names, and delete the rest.
            body = case_io.squash(after_block)
            hosts = [r for r in before_rows
                     if r.get('must_keep')
                     and all(case_io.squash(o) in body for o in r['must_keep'])]
            if len(hosts) == 1:
                host = hosts[0]
                for row in before_rows:
                    if row is host:
                        changes.append(_change(len(changes) + 1, 'rewrite',
                                               row['text'], after_block, [row]))
                    else:
                        changes.append(_change(len(changes) + 1, 'delete',
                                               row['text'], '', [row]))
                continue
        for row in before_rows:
            changes.append(_change(len(changes) + 1, 'delete', row['text'], '',
                                   [row]))
        if after_block:
            changes.append(_change(len(changes) + 1, 'insert', '', after_block,
                                   before_rows))
    return changes


def _norm(text):
    return case_io.squash(text)


def audit(draft, revised, rows, materials):
    body = _norm(revised)
    draft_nums = case_io.numbers(draft)
    rev_nums = case_io.numbers(revised)
    material_text = '\n'.join(m['text'] for m in materials)
    pool = set(draft_nums) | set(case_io.numbers(material_text))

    verbatim = [r for r in rows if r['verbatim']]
    missing_verbatim = [r['id'] for r in verbatim if _norm(r['text']) not in body]

    negative = [r for r in rows if 'negative_result' in r['protect_tags']]
    missing_negative = [r['id'] for r in negative if _norm(r['text']) not in body]

    facts = [(r['id'], obj) for r in rows for obj in (r.get('must_keep') or [])]
    missing_facts = ['%s:%s' % (rid, obj) for rid, obj in facts if _norm(obj) not in body]

    missing_numbers = [n for n in draft_nums if n not in rev_nums]
    invented = [n for n in rev_nums if n not in pool]

    before_rows = defense_scan.scan(draft)
    after_rows = defense_scan.scan(revised)
    before_red = sum(1 for r in before_rows if r['kind'] == 'redundant')
    after_red = sum(1 for r in after_rows if r['kind'] == 'redundant')

    checks = {
        'boundary_kept': [len(verbatim) - len(missing_verbatim), len(verbatim)],
        'facts_kept': [len(facts) - len(missing_facts), len(facts)],
        'numbers_preserved': [len(draft_nums) - len(missing_numbers), len(draft_nums)],
        'numbers_sourced': [len(rev_nums) - len(invented), len(rev_nums)],
        'negative_kept': [len(negative) - len(missing_negative), len(negative)],
        'redundancy_delta': [after_red, before_red],
    }
    issues = []
    if missing_verbatim:
        issues.append('boundary dropped: %s' % ','.join(missing_verbatim[:8]))
    if missing_negative:
        issues.append('negative result dropped: %s' % ','.join(missing_negative[:8]))
    if missing_facts:
        issues.append('declared gap object dropped: %s' % ','.join(missing_facts[:8]))
    if missing_numbers:
        issues.append('number missing from revision: %s' % ','.join(missing_numbers[:8]))
    if invented:
        issues.append('number absent from draft and materials: %s' % ','.join(invented[:8]))
    if after_red > before_red:
        issues.append('redundant sentences increased %d -> %d' % (before_red, after_red))

    draft_chars = case_io.char_count(draft)
    revised_chars = case_io.char_count(revised)
    if draft_chars and revised_chars and not (0.55 <= revised_chars / draft_chars <= 1.15):
        issues.append('length changed %d -> %d chars, outside 0.55-1.15x'
                      % (draft_chars, revised_chars))

    return {
        'ok': not issues,
        'issues': issues,
        'checks': checks,
        'draft_chars': draft_chars,
        'revised_chars': revised_chars,
        'redundant_before': before_red,
        'redundant_after': after_red,
        'paragraphs_before': len(case_io.paragraphs(draft)),
        'paragraphs_after': len(case_io.paragraphs(revised)),
        'changed': _norm(draft) != _norm(revised),
    }


def evidence_from(changes):
    """Turn change records that cite a material line into evidence entries."""
    out = []
    for change in changes:
        basis = change.get('basis') or {}
        if not basis.get('material'):
            continue
        out.append({
            'id': 'E%02d' % (len(out) + 1),
            'change_id': change['id'],
            'claim': change['before'][:200],
            'material': basis['material'],
            'line': basis['line'],
            'quote': basis['quote'],
        })
        if len(out) >= MAX_EVIDENCE:
            break
    return out


def boundary_rows(rows):
    """The boundary table that ships inside result.json."""
    out = []
    for row in rows:
        if row['kind'] != 'protected':
            continue
        out.append({
            'id': 'B%02d' % (len(out) + 1),
            'span_id': row['id'],
            'kind': row['protect_tags'][0] if row['protect_tags'] else 'data_claim',
            'verbatim': bool(row['verbatim']),
            'must_keep': row.get('must_keep') or [],
            'text': row['text'][:240],
            'kept': True,
        })
    return out


def revision_ratio(audit_res):
    before = audit_res.get('redundant_before') or 0
    after = audit_res.get('redundant_after') or 0
    if not before:
        return 0.0
    return round((before - after) / float(before), 4)


_TRAILING_WS = re.compile(r'[ \t]+\n')


def tidy(text):
    """Strip trailing whitespace per line and collapse 3+ blank lines."""
    text = _TRAILING_WS.sub('\n', text.replace('\r\n', '\n').replace('\r', '\n'))
    return re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'
