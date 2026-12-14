"""Step 3 of the revision skill: audit the edited copy and assemble the result.

Reads the working copy written by step 1 and edited by the agent, then emits

    <out>/result.json      case_id, result.text, evidence, status, uncertainties
    <out>/revision.md      the revised discussion, clean text
    <out>/changes.md       every main edit with the material line behind it
    <out>/audit.json       the five machine-checkable counts
    <out>/../outputs/result.json   same JSON, for readers that scan outputs/

Exit codes: 0 audit clean, 4 audit findings (artifacts still written, status
partial), 2 no case.json, 3 no draft, 5 revision file missing.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import case_io
import defense_scan
import reconcile


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def load_annotations(work):
    """Optional agent-supplied basis notes keyed by a snippet of the before text."""
    path = os.path.join(work, 'changes.json')
    if not os.path.isfile(path):
        return []
    try:
        data = json.loads(case_io.read_text(path))
    except ValueError:
        return []
    rows = data.get('changes') if isinstance(data, dict) else data
    return rows if isinstance(rows, list) else []


def attach_annotations(changes, notes):
    for note in notes:
        key = case_io.squash(str(note.get('before', '')))[:40]
        if not key:
            continue
        for change in changes:
            if key in case_io.squash(change['before']):
                change['author_note'] = str(note.get('basis', ''))[:400]
                break
    return changes


def mirror_outputs(out, result):
    """Also drop the same JSON into <parent>/outputs for readers that scan it."""
    clean = out.rstrip('/\\')
    if os.path.basename(clean) != 'output':
        return
    mirror = os.path.join(os.path.dirname(clean), 'outputs')
    try:
        os.makedirs(mirror, exist_ok=True)
        write_json(os.path.join(mirror, 'result.json'), result)
    except OSError:
        pass


def changes_markdown(changes, audit_res, counts):
    lines = ['# 主要改动说明', '',
             '- 原稿 %d 字，修订稿 %d 字；多余防御性表达句 %d -> %d。' % (
                 audit_res['draft_chars'], audit_res['revised_chars'],
                 audit_res['redundant_before'], audit_res['redundant_after']),
             '- 必要边界逐字保留 %d/%d；数字保留 %d/%d；阴性结果保留 %d/%d。' % (
                 audit_res['checks']['boundary_kept'][0], audit_res['checks']['boundary_kept'][1],
                 audit_res['checks']['numbers_preserved'][0], audit_res['checks']['numbers_preserved'][1],
                 audit_res['checks']['negative_kept'][0], audit_res['checks']['negative_kept'][1]),
             '']
    if not changes:
        lines.append('未改动：原稿已符合编辑要求，保持原样。')
        lines.append('')
        return '\n'.join(lines)

    lines.append('| 编号 | 动作 | 位置 | 改动前 | 改动后 | 依据 |')
    lines.append('|---|---|---|---|---|---|')
    for change in changes:
        basis = change['basis']
        if basis.get('material'):
            source = '`%s` 第 %s 行：%s' % (basis['material'], basis['line'],
                                          basis['quote'].replace('|', '\\|')[:80])
        else:
            source = '该句无数值或事实主张，仅措辞调整（材料中无对应断言）'
        if change.get('author_note'):
            source = '%s；%s' % (source, change['author_note'].replace('|', '\\|')[:80])
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            change['id'], change['op'], ','.join(change['before_ids']) or '-',
            (change['before'].replace('|', '\\|')[:90] or '（空）'),
            (change['after'].replace('|', '\\|')[:90] or '（删除）'),
            source))
    lines.append('')
    lines.append('保留边界清单见 `protected.md`；逐条核验计数见 `audit.json`。')
    lines.append('')
    return '\n'.join(lines)


def write_partial(out, reason, case_id=None, text=''):
    """Never leave the output directory empty; state the limitation instead."""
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


def main(argv=None):
    ap = argparse.ArgumentParser(description='audit the revision and write result.json')
    ap.add_argument('--case', default=None, help='path to case.json')
    ap.add_argument('--work', default='/app/work', help='working directory')
    ap.add_argument('--out', default='/app/output', help='output directory')
    ap.add_argument('--revised', default=None, help='revised text file')
    ap.add_argument('--lenient', action='store_true',
                    help='downgrade boundary/number findings to warnings')
    args = ap.parse_args(argv)

    revised_path = args.revised or os.path.join(args.work, 'revised.md')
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

    degraded = None
    if os.path.isfile(revised_path):
        revised = reconcile.tidy(case_io.read_text(revised_path))
    else:
        degraded = ('revised text missing at %s; delivered the draft unchanged'
                    % revised_path)
        print('NO_REVISION: %s missing, falling back to the draft' % revised_path,
              file=sys.stderr)
        revised = reconcile.tidy(case['draft'])
    rows = defense_scan.scan(case['draft'])
    mgrams = defense_scan.material_grams(case['materials'])
    for row in rows:
        row['material'] = defense_scan.link_materials(row, mgrams)

    audit_res = reconcile.audit(case['draft'], revised, rows, case['materials'])
    changes = reconcile.diff_changes(case['draft'], revised, rows)
    changes = attach_annotations(changes, load_annotations(args.work))
    evidence = reconcile.evidence_from(changes)
    boundary = reconcile.boundary_rows(rows)

    if args.lenient:
        audit_res['warnings'] = audit_res['issues']
        audit_res['issues'] = []

    status = 'partial' if (audit_res['ok'] is False or degraded) else 'ok'
    uncertainties = list(audit_res['issues'])
    if degraded:
        uncertainties.append(degraded)
    if not changes:
        uncertainties.append('原稿经核对已符合编辑要求，未作改动')
    if not evidence:
        uncertainties.append('本轮改动未引用材料原句（仅措辞调整）')
    if case['issues']:
        uncertainties.extend(case['issues'])

    result = {
        'case_id': case['case_id'],
        'status': status,
        'result': {
            'text': revised.strip(),
            'language': 'zh',
            'char_count': audit_res['revised_chars'],
            'paragraphs': audit_res['paragraphs_after'],
            'change_count': len(changes),
        },
        'evidence': evidence,
        'changes': changes,
        'boundary': boundary,
        'audit': audit_res,
        'uncertainties': uncertainties,
        'deliverables': {
            'revised': os.path.join(args.out, 'revision.md'),
            'changes': os.path.join(args.out, 'changes.md'),
            'audit': os.path.join(args.out, 'audit.json'),
            'boundary': os.path.join(args.out, 'protected.md'),
        },
        'inputs': {'case_json': case['case_json'],
                   'materials': [m['name'] for m in case['materials']],
                   'requirements': [r['text'][:200] for r in case['requirements']]},
        'reproducibility': {
            'case_json_sha256': case_io.sha256_text(case_io.read_text(case['case_json'])),
            'draft_sha256': case_io.sha256_text(case['draft']),
            'revised_sha256': case_io.sha256_text(revised),
            'materials': [{'name': m['name'], 'chars': case_io.char_count(m['text']),
                           'sha256': case_io.sha256_text(m['text'])}
                          for m in case['materials']],
            'pipeline': ['case_io.load_case', 'defense_scan.scan',
                         'reconcile.diff_changes', 'reconcile.audit'],
            'deterministic': 'pure standard library, no clock, no randomness, no network',
        },
    }

    contract = case['output_contract']
    names = []
    if isinstance(contract, dict):
        names = list(contract.keys())
    elif contract:
        names = [str(c) for c in contract]
    result['outputs'] = {name: _map_contract(name, result) for name in names}
    result['contract_fields'] = names

    out = args.out
    write_json(os.path.join(out, 'result.json'), result)
    write_text(os.path.join(out, 'revision.md'), revised)
    write_text(os.path.join(out, 'changes.md'), changes_markdown(changes, audit_res, rows))
    write_json(os.path.join(out, 'audit.json'), audit_res)
    mirror_outputs(out, result)

    print('status=%s changes=%d evidence=%d' % (status, len(changes), len(evidence)))
    print('boundary_kept %d/%d  facts %d/%d  numbers %d/%d  sourced %d/%d  negative %d/%d' % (
        audit_res['checks']['boundary_kept'][0], audit_res['checks']['boundary_kept'][1],
        audit_res['checks']['facts_kept'][0], audit_res['checks']['facts_kept'][1],
        audit_res['checks']['numbers_preserved'][0], audit_res['checks']['numbers_preserved'][1],
        audit_res['checks']['numbers_sourced'][0], audit_res['checks']['numbers_sourced'][1],
        audit_res['checks']['negative_kept'][0], audit_res['checks']['negative_kept'][1]))
    print('redundant %d -> %d, chars %d -> %d' % (
        audit_res['redundant_before'], audit_res['redundant_after'],
        audit_res['draft_chars'], audit_res['revised_chars']))
    for issue in audit_res['issues']:
        print('FINDING %s' % issue)
    print('wrote %s' % os.path.join(out, 'result.json'))
    if degraded:
        return 5
    return 0 if audit_res['ok'] else 4


def _map_contract(name, result):
    """Fill a declared output field by name, without inventing content."""
    key = case_io.norm_key(name)
    if 'caseid' in key:
        return result['case_id']
    if key in ('text', 'resulttext', 'revisedtext', 'discussion', 'body', 'content'):
        return result['result']['text']
    if 'evidence' in key:
        return result['evidence']
    if 'uncertain' in key or 'limitation' in key:
        return result['uncertainties']
    if key == 'status':
        return result['status']
    if 'change' in key or 'edit' in key:
        return result['changes']
    if 'audit' in key or 'check' in key:
        return result['audit']
    if 'boundary' in key or 'protect' in key:
        return result['boundary']
    return result['result']['text'] if key.endswith('text') else None


if __name__ == '__main__':
    sys.exit(main())
