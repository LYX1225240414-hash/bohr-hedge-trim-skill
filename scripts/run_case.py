#!/usr/bin/env python3
"""Single-command entry for the discussion hedge-trimming skill.

    python3 scripts/run_case.py --case /input/case.json \
        --work /app/work --out /app/output

One run reads the case, classifies every draft sentence, rewrites the draft
with the deterministic rules in ``rewrite.py``, diffs and audits the revision
against the materials, and writes all ten contract products in one pass:

    result.json  revision.md  changes.md  evidence.json  audit.json
    boundary.json  protected.md  candidates.json  run-log.json  summary.md

Exit codes: 0 whenever all ten products were written (status=ok, or
status=partial for audit findings / degraded input - read status, audit and
uncertainties for the detail); 3 only for an unusable case (missing / invalid
case.json or no draft; a contract-shaped partial bundle is still written so
the output directory is never empty).
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import case_io
import defense_scan
import reconcile
import rewrite

SCHEMA_VERSION = '1.1'
TOOL = 'hedge-trimmer/1.1 (python stdlib only)'
PRODUCTS = ('result.json', 'revision.md', 'changes.md', 'evidence.json',
            'audit.json', 'boundary.json', 'protected.md', 'candidates.json',
            'run-log.json', 'summary.md')



DELIVERABLE_FILES = (
    ('revised', 'revision.md'), ('changes', 'changes.md'),
    ('evidence', 'evidence.json'), ('audit', 'audit.json'),
    ('boundary', 'boundary.json'), ('protected', 'protected.md'),
    ('candidates', 'candidates.json'), ('summary', 'summary.md'),
    ('run_log', 'run-log.json'), ('result', 'result.json'),
)


def deliverables_map():
    """Product file names, relative to the --out directory (portable)."""
    return {key: fname for key, fname in DELIVERABLE_FILES}


def portable_case_path(path):
    """Contract path when the case sits at /input, else its file name."""
    if not path:
        return None
    clean = str(path).replace('\\', '/')
    if clean == '/input/case.json':
        return '/input/case.json'
    return os.path.basename(clean)


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def sha_bytes(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def write_text(path, text):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


# ------------------------------------------------------------------ shared
def boundary_table(rows, deleted_ids=None):
    """Human-readable boundary list (protected.md)."""
    deleted_ids = set(deleted_ids or [])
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
    deleted = [r for r in rows if r['id'] in deleted_ids]
    lines.append('## Deleted sentences, listed for manual review (%d)' % len(deleted))
    lines.append('')
    if not deleted:
        lines.append('（无）')
        lines.append('')
    for row in deleted:
        lines.append('- `%s` [%s] %s' % (row['id'], row['reason'], row['text']))
    if deleted:
        lines.append('')
    return '\n'.join(lines)


def changes_markdown(changes, audit_res):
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
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            change['id'], change['op'], ','.join(change['before_ids']) or '-',
            (change['before'].replace('|', '\\|')[:90] or '（空）'),
            (change['after'].replace('|', '\\|')[:90] or '（删除）'),
            source))
    lines.append('')
    lines.append('保留边界清单见 `protected.md`；逐条核验计数见 `audit.json`。')
    lines.append('')
    return '\n'.join(lines)


def summary_markdown(result):
    a = result['audit']
    r = result['result']
    counts = result.get('counts') or {}
    checks = a.get('checks') or {}
    kept = checks.get('boundary_kept') or [0, 0]
    nums = checks.get('numbers_preserved') or [0, 0]
    sour = checks.get('numbers_sourced') or [0, 0]
    neg = checks.get('negative_kept') or [0, 0]
    facts = checks.get('facts_kept') or [0, 0]
    lines = ['# 讨论稿修订小结', '',
             '- 案例：%s' % (result.get('case_id') or '(none)'),
             '- 状态：%s' % result.get('status'),
             '- 原稿 %d 字 -> 修订稿 %d 字（去空白计）' % (
                 a.get('draft_chars', 0), a.get('revised_chars', 0)),
             '- 句子分类：protected %d / redundant %d / neutral %d' % (
                 counts.get('protected', 0), counts.get('redundant', 0),
                 counts.get('neutral', 0)),
             '- 多余防御性表达句：%d -> %d' % (
                 a.get('redundant_before', 0), a.get('redundant_after', 0)),
             '- 边界逐字保留：%d/%d' % (kept[0], kept[1]),
             '- 声明缺口对象保留：%d/%d' % (facts[0], facts[1]),
             '- 数字保留：%d/%d；无来源新数字：%d' % (nums[0], nums[1], sour[1] - sour[0]),
             '- 阴性结果保留：%d/%d' % (neg[0], neg[1]),
             '- 改动记录 %d 条，材料证据 %d 条，未决说明 %d 条' % (
                 len(result.get('changes') or []), len(result.get('evidence') or []),
                 len(result.get('uncertainties') or [])),
             '']
    if result.get('uncertainties'):
        lines.append('## 未决 / 局限')
        lines.append('')
        for item in result['uncertainties']:
            lines.append('- %s' % item)
        lines.append('')
    lines.append('复算方式：`python3 scripts/verify_outputs.py --case <case.json> --out <产物目录>`。')
    lines.append('')
    return '\n'.join(lines)


def build_reproducibility(case, revised):
    return {
        'case_json_sha256': sha_bytes(case_io.read_text(case['case_json'])),
        'draft_sha256': case_io.sha256_text(case['draft']),
        'revised_sha256': case_io.sha256_text(revised),
        'materials': [{'name': m['name'], 'chars': case_io.char_count(m['text']),
                       'sha256': case_io.sha256_text(m['text'])}
                      for m in case['materials']],
        'pipeline': ['case_io.load_case', 'defense_scan.scan', 'rewrite.revise',
                     'reconcile.diff_changes', 'reconcile.audit'],
        'deterministic': 'pure standard library, no clock, no randomness, no network',
    }


def map_contract(name, result):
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


def contract_names(case):
    contract = case.get('output_contract') or {}
    if isinstance(contract, dict):
        return list(contract.keys())
    if contract:
        return [str(c) for c in contract]
    return []


# ----------------------------------------------------------- failure bundle
def write_failure(out, code, message, case, case_path):
    """Write all ten products in contract shape when the case is unusable."""
    audit_res = {'ok': False, 'issues': ['%s: %s' % (code, message)],
                 'checks': {}, 'draft_chars': 0, 'revised_chars': 0,
                 'redundant_before': 0, 'redundant_after': 0,
                 'paragraphs_before': 0, 'paragraphs_after': 0, 'changed': False}
    result = {
        'case_id': case.get('case_id'),
        'status': 'partial',
        'result': {'text': '', 'language': 'zh', 'char_count': 0,
                   'paragraphs': 0, 'change_count': 0},
        'evidence': [], 'changes': [], 'boundary': [],
        'audit': audit_res,
        'uncertainties': ['%s: %s' % (code, message)],
        'deliverables': deliverables_map(),
        'inputs': {'case_json': portable_case_path(case_path),
                   'materials': [], 'requirements': []},
        'reproducibility': {'deterministic': 'pure standard library, no clock, no randomness, no network',
                            'pipeline': ['case_io.load_case']},
        'outputs': {}, 'contract_fields': [],
        'counts': {'protected': 0, 'redundant': 0, 'neutral': 0, 'total': 0},
        'issue_code': code,
    }
    os.makedirs(out, exist_ok=True)
    write_text(os.path.join(out, 'revision.md'), '')
    write_text(os.path.join(out, 'changes.md'),
               '# 主要改动说明\n\n未生成修订稿：%s（%s）。\n' % (message, code))
    write_text(os.path.join(out, 'evidence.json'), '[]\n')
    write_text(os.path.join(out, 'audit.json'), dumps(audit_res))
    write_text(os.path.join(out, 'boundary.json'), '[]\n')
    write_text(os.path.join(out, 'protected.md'),
               '# Boundary list\n\n未生成：%s（%s）。\n' % (message, code))
    write_text(os.path.join(out, 'candidates.json'),
               dumps({'rows': [], 'counts': result['counts']}))
    write_text(os.path.join(out, 'summary.md'), summary_markdown(result))
    first = {
        'result.json': dumps(result),
        'run-log.json': dumps({
            'case_id': case.get('case_id'), 'schema_version': SCHEMA_VERSION,
            'tool': TOOL, 'status': 'partial', 'issue_code': code,
            'issues': ['%s: %s' % (code, message)], 'counts': result['counts'],
            'steps': ['load_case: failed'], 'inputs': [], 'artifacts': [],
            'network': False, 'clock': False,
        }),
    }
    # run-log hashes the nine non-log products; result.json is hashed too
    result_text = first['result.json']
    write_text(os.path.join(out, 'result.json'), result_text)
    log = json.loads(first['run-log.json'])
    artifacts = [{'name': 'result.json', 'sha256': sha_bytes(result_text),
                  'bytes': len(result_text.encode('utf-8'))}]
    for fname in ('revision.md', 'changes.md', 'evidence.json', 'audit.json',
                  'boundary.json', 'protected.md', 'candidates.json', 'summary.md'):
        text = case_io.read_text(os.path.join(out, fname))
        artifacts.append({'name': fname, 'sha256': sha_bytes(text),
                          'bytes': len(text.encode('utf-8'))})
    artifacts.sort(key=lambda a: a['name'])
    log['artifacts'] = artifacts
    write_text(os.path.join(out, 'run-log.json'), dumps(log))
    return result


# --------------------------------------------------------------------- main
def run_case(case_path, work, out):
    case = case_io.load_case(case_path)
    if case['case_json'] is None:
        write_failure(out, 'case_json_missing', 'no case.json found', case, case_path)
        return 3, 'NO_CASE: case.json not found'
    if any('not valid JSON' in i for i in case['issues']):
        write_failure(out, 'case_json_invalid', 'case.json is not valid JSON', case,
                      case['case_json'])
        return 3, 'BAD_CASE: case.json is not valid JSON'
    if not case['draft'].strip():
        write_failure(out, 'draft_not_found', 'case.json holds no draft text', case,
                      case['case_json'])
        return 3, 'NO_DRAFT: case.json holds no draft text'

    rows = defense_scan.scan(case['draft'])
    mgrams = defense_scan.material_grams(case['materials'])
    for row in rows:
        row['material'] = defense_scan.link_materials(row, mgrams)
    counts = defense_scan.summarize(rows)

    revised_raw, notes = rewrite.revise(case['draft'], rows)
    revised = reconcile.tidy(revised_raw)

    audit_res = reconcile.audit(case['draft'], revised, rows, case['materials'])
    changes = reconcile.diff_changes(case['draft'], revised, rows)
    evidence = reconcile.evidence_from(changes)
    boundary = reconcile.boundary_rows(rows)

    uncertainties = list(audit_res['issues'])
    if notes.get('restored'):
        uncertainties.append('length_guard: 为保持修订稿不低于原稿 0.55 倍，恢复 %d 条冗余句 (%s)'
                             % (len(notes['restored']), ','.join(notes['restored'])))
    degraded = []
    if case.get('draft_source') == 'fallback':
        degraded.append('draft_source=fallback: 草稿未命中键名白名单，按最长字符串兜底选取，可能抓错对象，请人工核对')
    if not case['materials']:
        degraded.append('no_material_files: 未找到材料文件，改动依据只能标为措辞调整')
    if not changes:
        uncertainties.append('原稿经核对已符合编辑要求，未作改动')
    if not evidence:
        uncertainties.append('本轮改动未引用材料原句（仅措辞调整）')
    uncertainties.extend(degraded)
    uncertainties.extend(case['issues'])

    status = 'ok' if (audit_res['ok'] and not degraded) else 'partial'
    names = contract_names(case)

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
        'deliverables': deliverables_map(),
        'inputs': {'case_json': portable_case_path(case['case_json']),
                   'materials': [m['name'] for m in case['materials']],
                   'requirements': [r['text'][:200] for r in case['requirements']]},
        'reproducibility': build_reproducibility(case, revised),
        'rewrite_notes': notes,
        'counts': {
            'protected': counts.get('protected', 0),
            'redundant': counts.get('redundant', 0),
            'neutral': counts.get('neutral', 0),
            'total': counts.get('total', 0),
            'verbatim_spans': counts.get('verbatim_spans', 0),
            'numbers': counts.get('numbers', 0),
            'changed_sentences': len(changes),
            'evidence': len(evidence),
        },
    }
    result['outputs'] = {name: map_contract(name, result) for name in names}
    result['contract_fields'] = names

    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    # working copies (not part of the delivered contract, kept for inspection)
    write_text(os.path.join(work, 'index.json'), dumps({
        'case_id': case['case_id'], 'case_json': case['case_json'],
        'draft_path': case['draft_path'],
        'draft_chars': case_io.char_count(case['draft']),
        'materials': [{'name': m['name'], 'chars': case_io.char_count(m['text'])}
                      for m in case['materials']],
        'requirements': [r['text'] for r in case['requirements']],
        'output_contract': case['output_contract'],
        'counts': counts, 'issues': case['issues'],
    }))
    write_text(os.path.join(work, 'candidates.json'),
               dumps({'rows': rows, 'counts': counts}))
    write_text(os.path.join(work, 'revised.md'), revised)

    write_text(os.path.join(out, 'revision.md'), revised)
    write_text(os.path.join(out, 'changes.md'), changes_markdown(changes, audit_res))
    write_text(os.path.join(out, 'evidence.json'), dumps(evidence))
    write_text(os.path.join(out, 'audit.json'), dumps(audit_res))
    write_text(os.path.join(out, 'boundary.json'), dumps(boundary))
    write_text(os.path.join(out, 'protected.md'),
               boundary_table(rows, notes.get('deleted') or []))
    write_text(os.path.join(out, 'candidates.json'),
               dumps({'case_id': case['case_id'], 'counts': counts, 'rows': rows}))
    write_text(os.path.join(out, 'summary.md'), summary_markdown(result))

    # result.json is hashed into run-log.json; run-log.json is the last file
    result_text = dumps(result)
    write_text(os.path.join(out, 'result.json'), result_text)
    artifacts = [{'name': 'result.json', 'sha256': sha_bytes(result_text),
                  'bytes': len(result_text.encode('utf-8'))}]
    for fname in ('revision.md', 'changes.md', 'evidence.json', 'audit.json',
                  'boundary.json', 'protected.md', 'candidates.json', 'summary.md'):
        text = case_io.read_text(os.path.join(out, fname))
        artifacts.append({'name': fname, 'sha256': sha_bytes(text),
                          'bytes': len(text.encode('utf-8'))})
    artifacts.sort(key=lambda a: a['name'])
    run_log = {
        'case_id': case['case_id'],
        'schema_version': SCHEMA_VERSION,
        'tool': TOOL,
        'status': status,
        'issue_code': None,
        'issues': uncertainties,
        'python': '%d.%d' % (sys.version_info[0], sys.version_info[1]),
        'network': False,
        'clock': False,
        'inputs': [{'path': os.path.basename(case['case_json']),
                    'sha256': sha_bytes(case_io.read_text(case['case_json']))}] +
                  [{'path': 'materials/' + m['name'],
                    'sha256': sha_bytes(m['text'])} for m in case['materials']],
        'steps': [
            'load_case: 定位 case.json / 草稿 / 材料 / output_contract',
            'scan: 逐句分类（protected / redundant / neutral）并抽取 must_keep',
            'rewrite: 删除冗余句、裁剪缺口句道歉从句、长度护栏',
            'diff: 句级改动记录 changes[] 与 evidence[]',
            'audit: 六项计数与长度护栏',
            'write: 10 件产物一次落盘',
        ],
        'rewrite_notes': notes,
        'counts': result['counts'],
        'artifacts': artifacts,
    }
    write_text(os.path.join(out, 'run-log.json'), dumps(run_log))

    print('case_id=%s status=%s' % (case['case_id'], status))
    print('sentences=%d protected=%d redundant=%d neutral=%d' % (
        counts['total'], counts['protected'], counts['redundant'], counts['neutral']))
    print('changes=%d evidence=%d boundary=%d' % (
        len(changes), len(evidence), len(boundary)))
    print('chars %d -> %d, redundant %d -> %d' % (
        audit_res['draft_chars'], audit_res['revised_chars'],
        audit_res['redundant_before'], audit_res['redundant_after']))
    print('wrote %s' % os.path.join(out, 'result.json'))
    for issue in uncertainties:
        print('NOTE %s' % issue)
    return 0, None


def main(argv=None):
    ap = argparse.ArgumentParser(description='trim redundant defences from a discussion draft')
    ap.add_argument('--case', default=None, help='path to case.json')
    ap.add_argument('--work', default='/app/work', help='working directory')
    ap.add_argument('--out', default='/app/output', help='output directory')
    args = ap.parse_args(argv)
    try:
        code, err = run_case(args.case, args.work, args.out)
    except Exception as exc:  # last-resort: never exit without a result.json
        try:
            write_failure(args.out, 'internal_error', '%s: %s' % (type(exc).__name__, exc),
                          {}, args.case)
        except OSError:
            pass
        print('FAILED: %s' % exc, file=sys.stderr)
        return 3
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
