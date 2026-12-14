"""Step 1 of the revision skill: read the case, classify the draft, save state.

Writes
    <work>/index.json         case_id, draft location, material inventory
    <work>/candidates.json    every sentence with its class and suggested action
    <work>/revised.md         the editable working copy, seeded with the draft
    <work>/protected.md       the boundary list a revision must not break
    <out>/result.json         provisional result, status=partial, text=draft
    <out>/protected.md        same boundary list, for the reviewer

The provisional result is written before anything else is derived, so a run
that is cut short still leaves a well-formed, honestly partial artifact.

Exit codes: 0 ok, 2 no case.json, 3 case.json unreadable or empty draft.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import case_io
import defense_scan

DEFAULTS = {'work': '/app/work', 'out': '/app/output'}


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2,
                                sort_keys=False) + '\n')


def write_partial(out, reason, case_id=None, text=''):
    """Leave a well-formed, honestly partial result even when the case is broken.

    A missing artifact is scored as zero; a partial artifact with a stated
    limitation is not. So every failure path writes this before exiting.
    """
    result = {
        'case_id': case_id,
        'status': 'partial',
        'result': {'text': text, 'language': 'zh',
                   'char_count': case_io.char_count(text),
                   'paragraphs': 0, 'change_count': 0},
        'evidence': [], 'changes': [], 'boundary': [],
        'audit': {'ok': False, 'issues': [reason], 'checks': {}},
        'uncertainties': [reason],
        'deliverables': {}, 'inputs': {},
    }
    try:
        write_json(os.path.join(out, 'result.json'), result)
    except OSError as exc:
        print('CANNOT_WRITE %s: %s' % (out, exc), file=sys.stderr)


def protected_table(rows):
    lines = ['# Boundary list (must survive the revision)', '']
    verbatim = [r for r in rows if r['verbatim']]
    gaps = [r for r in rows if r['kind'] == 'protected' and r.get('must_keep')]
    numeric = [r for r in rows if r['kind'] == 'protected'
               and not r['verbatim'] and not r.get('must_keep')]
    lines.append('## Verbatim spans (%d)' % len(verbatim))
    lines.append('')
    for row in verbatim:
        lines.append('- `%s` [%s] %s' % (row['id'], row['reason'], row['text']))
    lines.append('')
    lines.append('## Declared gaps: keep the object, drop the apology (%d)' % len(gaps))
    lines.append('')
    for row in gaps:
        lines.append('- `%s` 必须保留：%s ｜ 原句：%s' % (
            row['id'], '、'.join(row['must_keep']), row['text']))
    lines.append('')
    lines.append('## Data-bearing spans, numbers must stay (%d)' % len(numeric))
    lines.append('')
    for row in numeric:
        lines.append('- `%s` [%s] %s' % (row['id'], row['reason'], row['text']))
    lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='prepare a discussion revision case')
    ap.add_argument('--case', default=None, help='path to case.json')
    ap.add_argument('--work', default=DEFAULTS['work'], help='working directory')
    ap.add_argument('--out', default=DEFAULTS['out'], help='output directory')
    args = ap.parse_args(argv)

    case = case_io.load_case(args.case)
    if case['case_json'] is None:
        print('NO_CASE: /input/case.json not found', file=sys.stderr)
        write_partial(args.out, 'no case.json found at /input/case.json or cwd')
        return 2
    if not case['draft'].strip():
        print('EMPTY_DRAFT: case.json holds no draft text', file=sys.stderr)
        write_partial(args.out, 'case.json holds no draft text',
                      case_id=case['case_id'])
        return 3

    rows = defense_scan.scan(case['draft'])
    mgrams = defense_scan.material_grams(case['materials'])
    for row in rows:
        row['material'] = defense_scan.link_materials(row, mgrams)
    counts = defense_scan.summarize(rows)

    index = {
        'case_id': case['case_id'],
        'case_json': case['case_json'],
        'draft_path': case['draft_path'],
        'draft_chars': case_io.char_count(case['draft']),
        'draft_paragraphs': len(case_io.paragraphs(case['draft'])),
        'requirements': [r['text'] for r in case['requirements']],
        'materials': [{'name': m['name'], 'path': m['path'],
                       'chars': case_io.char_count(m['text'])} for m in case['materials']],
        'output_contract': case['output_contract'],
        'counts': counts,
        'issues': case['issues'],
    }

    work, out = args.work, args.out
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    write_json(os.path.join(work, 'index.json'), index)
    write_json(os.path.join(work, 'candidates.json'), {'rows': rows, 'counts': counts})
    write_text(os.path.join(work, 'revised.md'), case['draft'].strip() + '\n')
    table = protected_table(rows)
    write_text(os.path.join(work, 'protected.md'), table)
    write_text(os.path.join(out, 'protected.md'), table)

    provisional = {
        'case_id': case['case_id'],
        'status': 'partial',
        'result': {'text': case['draft'].strip(), 'language': 'zh',
                   'char_count': case_io.char_count(case['draft'])},
        'evidence': [],
        'changes': [],
        'protected': [],
        'audit': {'stage': 'prepared', 'ok': False,
                  'note': 'revision not written yet; result.text is the draft'},
        'uncertainties': ['provisional: no revision applied yet'],
        'deliverables': {},
        'inputs': {'case_json': case['case_json'],
                   'materials': [m['name'] for m in case['materials']]},
    }
    write_json(os.path.join(out, 'result.json'), provisional)

    red = [r for r in rows if r['kind'] == 'redundant']
    print('case_id=%s draft_chars=%d paragraphs=%d sentences=%d' % (
        case['case_id'], index['draft_chars'], index['draft_paragraphs'], counts['total']))
    print('classes: redundant=%d protected=%d neutral=%d verbatim=%d numbers=%d' % (
        counts['redundant'], counts['protected'], counts['neutral'],
        counts['verbatim_spans'], counts['numbers']))
    print('materials=%d requirements=%d contract_fields=%d' % (
        len(case['materials']), len(case['requirements']), len(case['output_contract'])))
    for issue in case['issues']:
        print('ISSUE %s' % issue)
    print('redundant candidates (delete or rewrite, keep any number inside):')
    for row in red[:14]:
        mark = '*' if row['material'] else ' '
        print(' %s %s [%s] %s' % (mark, row['id'], ','.join(row['redundant_tags']),
                                 row['text'][:64]))
    print('verbatim boundaries that must stay word for word:')
    for row in [r for r in rows if r['verbatim']][:10]:
        print('  %s [%s] %s' % (row['id'], row['reason'], row['text'][:64]))
    print('working copy: %s  boundaries: %s  provisional: %s' % (
        os.path.join(work, 'revised.md'), os.path.join(work, 'protected.md'),
        os.path.join(out, 'result.json')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
