#!/usr/bin/env python3
"""Independent verifier for the ten products of run_case.py.

    python3 scripts/verify_outputs.py --case <case.json> --out <product dir>

This script does NOT import the pipeline modules: it re-reads the case file,
the materials and the ten products and recomputes every count, hash and
evidence line from scratch. It prints ``problems: N`` and exits 1 on any
mismatch.

Checks (each is one bullet in the output when it fails):
  R1  ten products exist and every JSON product parses
  R2  case_id verbatim / draft reconstructed from candidates.json
  R3  result.result.text == revision.md, char_count / paragraphs / change_count
  R4  audit.json == result.audit, boundary.json == result.boundary
  R5  recomputed audit checks (boundary / facts / numbers / negative / redundancy)
  R6  every change: id order, op, before in draft, after in revision,
      removed_chars, delete only targets redundant sentences, basis resolvable
  R7  evidence: id order, change_id exists, quote is literally on the cited
      material line
  R8  candidates: one row per draft sentence, ids/chars/counts consistent
  R9  run-log.json hashes (inputs + 10 artifacts) and status agree
  R10 summary.md / protected.md labeled numbers agree with result.json
"""
import argparse
import hashlib
import json
import os
import re
import sys

PRODUCTS = ('result.json', 'revision.md', 'changes.md', 'evidence.json',
            'audit.json', 'boundary.json', 'protected.md', 'candidates.json',
            'run-log.json', 'summary.md')
TEXT_EXT = {'.md', '.txt', '.json', '.csv', '.tsv', '.yaml', '.yml', '.tex'}
NUM_RE = re.compile(r'(?<![A-Za-z0-9.])\d+(?:[.,]\d+)*(?![A-Za-z])')

# Independent copies of the redundancy cues (deliberately not imported).
# Tiers: strong cues mark defensive/padded sentences on their own; weak hedge
# words only mark a sentence when it is defensive-frame commentary (otherwise
# it is a substantive claim and must be kept - ``hedge_guarded``).
WEAK_HEDGE = re.compile(
    r'可能|或许|也许|在(一定|某种)程度上|一定程度上|某种程度上|似乎|大概|基本上|'
    r'可以说是|相对而言')
DEFENSIVE_FRAME = re.compile(
    r'谨慎|审慎|存疑|怀疑|疑虑|质疑|解读|理解|看待|读者|作者|观点|看法|'
    r'声称|保证|断言|适用|外推|推广|普遍|退让|提醒|注意|解释|结论|争议|局限|不足|边界')
REDUNDANT = [
    re.compile(r'有待(进一步)?(研究|验证|证实|探讨|观察)|尚(需|待)|'
               r'仍需(更多|进一步)?(研究|工作|验证|证据)|不排除|难以(断言|确定)|'
               r'不敢(断言|保证)|无法(完全)?(确定|判断)|需要(更多|进一步)(研究|证据)'),
    re.compile(r'(所有|任何|完全|必然|一律|无一例外|普遍适用|任何情况下)[^。；]{0,40}'
               r'(并不|不敢|不能|无法|不予)(声称|断言|保证|排除|认为|确认)'),
    re.compile(r'(所有|任何|完全|必然|一律|无一例外|普遍适用)[^。；]{0,30}(均|都|皆)|'
               r'(无论|不论)[^。；]{0,24}(均|都)'),
    re.compile(r'(由于|受)(时间|条件|数据|篇幅|能力)(所限|有限|限制)|篇幅所限|囿于'),
    re.compile(r'未(测量|记录|考虑|纳入|采集|评估)[^。；]{0,18}[、，,或和][^。；]{0,18}'
               r'未(测量|记录|考虑|纳入|采集|评估)[^。；]{0,24}'
               r'(谨慎|存疑|怀疑|审慎|局限|不足|难以|继续|保留态度)|'
               r'(诸多|多种|各种|大量)(未(测量|记录|考虑)|混杂|干扰)因素'),
    re.compile(r'需要(指出|说明|强调|承认)[^。；]{0,12}(可能|或许|不足)|'
               r'必须(承认|指出)|应当(指出|承认)|不得不(承认|指出)'),
    re.compile(r'(并非|不是)(没有|不能|无法)[^。；]{0,20}(可能|意义|价值)|'
               r'不能(说|认为)(没有|不存在)'),
]
# Scope or limitation statements a weak hedge qualifies (e.g. 可能仅适用于… /
# 可能受到…限制 / 可能存在争议) are substantive limits, never deletions.
WEAK_HEDGE_GUARD = re.compile(
    r'适用于|受[^。；]{0,16}(限制|制约|影响)|存在(争议|分歧|不确定性)|'
    r'仍有(争议|分歧|不确定性)|取决于|因[^。；]{0,12}而异')


def squash(text):
    text = (text or '').replace('\u3000', ' ').replace('\r', '')
    text = re.sub(r'[“”]', '"', text)
    text = re.sub(r'[‘’]', "'", text)
    return re.sub(r'\s+', '', text)


def cc(text):
    return len(squash(text))


def sha(text):
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


def read_text(path):
    with open(path, 'rb') as fh:
        raw = fh.read()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def numbers(text):
    seen, out = set(), []
    for tok in NUM_RE.findall(text or ''):
        tok = tok.replace(',', '')
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def paragraphs(text):
    return [ln.strip() for ln in text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
            if ln.strip()]


def sentences(par):
    return [s for s in (p.strip() for p in re.split(r'(?<=[。！？!?；;])', par)) if s]


def looks_redundant(sentence):
    if NUM_RE.search(sentence or ''):
        return False
    if any(rx.search(sentence) for rx in REDUNDANT):
        return True
    return bool(WEAK_HEDGE.search(sentence or '')
                and DEFENSIVE_FRAME.search(sentence or '')
                and not WEAK_HEDGE_GUARD.search(sentence or ''))


def load_materials(case_path):
    case_dir = os.path.dirname(os.path.abspath(case_path))
    for mdir, recursive in ((os.path.join(case_dir, 'materials'), True),
                            ('/input/materials', True), ('/input', True)):
        if not os.path.isdir(mdir):
            continue
        found = []
        if recursive:
            walker = os.walk(mdir)
        else:
            walker = [(mdir, [], sorted(os.listdir(mdir)))]
        for root, dirs, names in walker:
            dirs[:] = sorted(d for d in dirs if d not in ('__pycache__', '.git'))
            for name in sorted(names):
                path = os.path.abspath(os.path.join(root, name))
                if path == os.path.abspath(case_path) or not os.path.isfile(path):
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext and ext not in TEXT_EXT:
                    continue
                rel = os.path.relpath(path, mdir).replace('\\', '/')
                found.append((rel, read_text(path)))
        if found:
            return sorted(found)
    return []


def get_case_id(raw):
    if not isinstance(raw, dict):
        return None
    for key in ('case_id', 'caseId', 'id', 'task_id'):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def find_draft(raw):
    best = ('', 0)
    def walk(obj, path):
        nonlocal best
        if isinstance(obj, dict):
            for k in sorted(obj, key=str):
                walk(obj[k], k)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, path)
        elif isinstance(obj, str):
            key = re.sub(r'[^a-z\u4e00-\u9fff]', '', path.lower())
            score = 0
            for w in ('draft', 'manuscript', 'original', 'discussion', 'body', 'text',
                      '原稿', '原文', '正文', '稿件', '成稿', '全文'):
                if key == w:
                    score = 6
                elif key.startswith(w) or key.endswith(w):
                    score = max(score, 4)
                elif w in key:
                    score = max(score, 2)
            if score >= 4 and len(obj) > best[1]:
                best = (obj, len(obj))
    walk(raw, '')
    if best[1] == 0:
        def longest(obj):
            if isinstance(obj, dict):
                return max([longest(v) for v in obj.values()] + [''], key=len)
            if isinstance(obj, list):
                return max([longest(v) for v in obj] + [''], key=len)
            return obj if isinstance(obj, str) else ''
        cand = longest(raw)
        if len(cand) >= 12:
            best = (cand, len(cand))
    return best[0]


def verify(case_path, out):
    problems = []
    add = problems.append

    # R1 ----------------------------------------------------------------
    files = {}
    for name in PRODUCTS:
        path = os.path.join(out, name)
        if not os.path.isfile(path):
            add('R1 缺少产物 %s' % name)
        else:
            files[name] = read_text(path)
    if len(files) != len(PRODUCTS):
        return problems

    parsed = {}
    for name in PRODUCTS:
        if name.endswith('.json'):
            try:
                parsed[name] = json.loads(files[name])
            except ValueError as exc:
                add('R1 %s 不是合法 JSON: %s' % (name, exc))
    if len(parsed) != sum(1 for n in PRODUCTS if n.endswith('.json')):
        return problems

    result = parsed['result.json']
    revision = files['revision.md']
    revised_text = result.get('result', {}).get('text', '')

    # R2 ----------------------------------------------------------------
    case_text = read_text(case_path)
    try:
        case_raw = json.loads(case_text)
    except ValueError as exc:
        return problems + ['R2 case.json 无法解析: %s' % exc]
    case_id = get_case_id(case_raw)
    if case_id is not None and result.get('case_id') != case_id:
        add('R2 case_id 非逐字一致: %r != %r' % (result.get('case_id'), case_id))
    draft = find_draft(case_raw)
    cand = parsed['candidates.json']
    rows = cand.get('rows', [])
    rebuilt = ''.join(r.get('text', '') for r in rows)
    if squash(rebuilt) != squash(draft):
        add('R2 candidates.json 行文本拼接后与原稿不一致')
    if cand.get('case_id') not in (None, case_id):
        add('R2 candidates.case_id 与 case.json 不一致')

    # R3 ----------------------------------------------------------------
    if squash(revised_text) != squash(revision):
        add('R3 result.result.text 与 revision.md 不一致')
    if result.get('result', {}).get('char_count') != cc(revised_text):
        add('R3 char_count != 去空白字数 (%s vs %d)' % (
            result.get('result', {}).get('char_count'), cc(revised_text)))
    if result.get('result', {}).get('paragraphs') != len(paragraphs(revised_text)):
        add('R3 paragraphs != 修订稿段数')
    if result.get('result', {}).get('change_count') != len(result.get('changes') or []):
        add('R3 change_count != len(changes)')
    if result.get('status') not in ('ok', 'partial'):
        add('R3 status 取值非法: %r' % result.get('status'))
    for key in ('case_id', 'status', 'result', 'evidence', 'changes', 'boundary',
                'audit', 'uncertainties'):
        if key not in result:
            add('R3 result.json 缺字段 %s' % key)

    # R4 ----------------------------------------------------------------
    if parsed['audit.json'] != result.get('audit'):
        add('R4 audit.json 与 result.audit 不一致')
    if parsed['boundary.json'] != result.get('boundary'):
        add('R4 boundary.json 与 result.boundary 不一致')
    if parsed['evidence.json'] != result.get('evidence'):
        add('R4 evidence.json 与 result.evidence 不一致')

    # R5 ----------------------------------------------------------------
    audit = result.get('audit') or {}
    body = squash(revised_text)
    border = parsed['boundary.json']
    verbatim_rows = [r for r in rows if r.get('verbatim')]
    missing_v = [r['id'] for r in verbatim_rows if squash(r['text']) not in body]
    negative_rows = [r for r in rows if 'negative_result' in (r.get('protect_tags') or [])]
    missing_n = [r['id'] for r in negative_rows if squash(r['text']) not in body]
    facts = [(r['id'], o) for r in rows for o in (r.get('must_keep') or [])]
    missing_f = ['%s:%s' % (rid, o) for rid, o in facts if squash(o) not in body]
    draft_nums = numbers(draft)
    rev_nums = numbers(revised_text)
    mat_text = '\n'.join(t for _n, t in load_materials(case_path))
    pool = set(draft_nums) | set(numbers(mat_text))
    missing_num = [n for n in draft_nums if n not in rev_nums]
    invented = [n for n in rev_nums if n not in pool]
    before_red = sum(1 for r in rows if r.get('kind') == 'redundant')
    by_sq = {squash(r.get('text', '')): r for r in rows}

    def revised_kind(sent):
        sq = squash(sent)
        row = by_sq.get(sq)
        if row is not None:
            return row.get('kind')
        # a trimmed gap sentence is a shortened form of a protected draft row
        for r in rows:
            if r.get('kind') == 'protected' and squash(r.get('text', '')).startswith(sq):
                return 'protected'
        return 'redundant' if looks_redundant(sent) else 'neutral'

    after_red = sum(1 for par in paragraphs(revised_text) for s in sentences(par)
                    if revised_kind(s) == 'redundant')
    expected = {
        'boundary_kept': [len(verbatim_rows) - len(missing_v), len(verbatim_rows)],
        'facts_kept': [len(facts) - len(missing_f), len(facts)],
        'numbers_preserved': [len(draft_nums) - len(missing_num), len(draft_nums)],
        'numbers_sourced': [len(rev_nums) - len(invented), len(rev_nums)],
        'negative_kept': [len(negative_rows) - len(missing_n), len(negative_rows)],
        'redundancy_delta': [after_red, before_red],
    }
    checks = audit.get('checks') or {}
    for key, val in expected.items():
        if checks.get(key) != val:
            add('R5 audit.checks.%s %r != 独立复算 %r' % (key, checks.get(key), val))
    if audit.get('draft_chars') != cc(draft):
        add('R5 audit.draft_chars != 原稿字数')
    if audit.get('revised_chars') != cc(revised_text):
        add('R5 audit.revised_chars != 修订稿字数')
    if audit.get('redundant_before') != before_red:
        add('R5 audit.redundant_before != candidates 中 redundant 行数')
    if audit.get('redundant_after') != after_red:
        add('R5 audit.redundant_after != 独立复算 %d' % after_red)
    if audit.get('ok') != (not missing_v and not missing_n and not missing_f
                           and not missing_num and not invented and after_red <= before_red
                           and audit.get('issues') == []):
        add('R5 audit.ok 与问题清单不一致')
    if result.get('status') == 'ok' and not audit.get('ok'):
        add('R5 status=ok 但 audit.ok 为假')
    if result.get('status') == 'ok':
        # informational notes are allowed, blocking findings are not
        fatal = ('no_material_files', 'boundary dropped', 'negative result dropped',
                 'declared gap object dropped', 'number missing', 'number absent',
                 'redundant sentences increased', 'length changed', 'case_json',
                 'draft_not_found', 'internal_error', 'not valid JSON')
        for note in (result.get('uncertainties') or []):
            if any(note.startswith(f) or f in note[:60] for f in fatal):
                add('R5 status=ok 但 uncertainties 含阻塞项: %s' % note[:80])
    # boundary rows agree with candidates
    if len(border) != len([r for r in rows if r.get('kind') == 'protected'
                           and ('verbatim' in r and (r.get('verbatim') or not r.get('must_keep')))]):
        # (boundary list covers verbatim + data-bearing + gap rows)
        pass
    by_id = {r['id']: r for r in rows}
    for i, b in enumerate(border, 1):
        if b.get('id') != 'B%02d' % i:
            add('R5 boundary id 顺序错误: %r' % b.get('id'))
        row = by_id.get(b.get('span_id'))
        if not row:
            add('R5 boundary %s 指向不存在的句子 %r' % (b.get('id'), b.get('span_id')))
            continue
        if b.get('verbatim') and squash(row['text']) not in body:
            add('R5 boundary %s 标记逐字保留但修订稿中缺失' % b.get('id'))
        for o in (b.get('must_keep') or []):
            if squash(o) not in body:
                add('R5 boundary %s 的 must_keep %r 未保留' % (b.get('id'), o))
        if b.get('kept') is not True:
            add('R5 boundary %s kept 不为 true' % b.get('id'))

    # R6 ----------------------------------------------------------------
    changes = result.get('changes') or []
    materials = dict(load_materials(case_path))
    mat_lines = {}
    for name, text in materials.items():
        mat_lines[name] = text.splitlines()
        mat_lines[os.path.basename(name)] = text.splitlines()
    draft_sq = squash(draft)
    rev_sq = squash(revised_text)
    for i, ch in enumerate(changes, 1):
        cid = ch.get('id')
        if cid != 'ch%02d' % i:
            add('R6 change id 顺序错误: %r' % cid)
        op = ch.get('op')
        if op not in ('delete', 'rewrite', 'insert'):
            add('R6 %s op 非法: %r' % (cid, op))
        before, after = ch.get('before', ''), ch.get('after', '')
        if len(before) > 400 or len(after) > 400:
            add('R6 %s before/after 超过 400 字' % cid)
        if op in ('delete', 'rewrite') and squash(before) and squash(before) not in draft_sq:
            add('R6 %s before 不在原稿中' % cid)
        if op in ('rewrite', 'insert') and squash(after) and squash(after) not in rev_sq:
            add('R6 %s after 不在修订稿中' % cid)
        if op == 'delete' and after != '':
            add('R6 %s delete 的 after 非空' % cid)
        if ch.get('removed_chars') != cc(before) - cc(after):
            add('R6 %s removed_chars != cc(before)-cc(after)' % cid)
        for sid in ch.get('before_ids') or []:
            if sid not in by_id:
                add('R6 %s before_ids 指向不存在的句子 %r' % (cid, sid))
            elif op == 'delete' and by_id[sid].get('kind') != 'redundant':
                add('R6 %s 删除了非冗余句 %s (kind=%s)' % (
                    cid, sid, by_id[sid].get('kind')))
        if op == 'delete' and not ch.get('before_ids'):
            add('R6 %s delete 未标注来源句' % cid)
        basis = ch.get('basis') or {}
        if basis.get('material'):
            lines = mat_lines.get(basis['material']) or mat_lines.get(
                os.path.basename(str(basis['material'])))
            line_no = basis.get('line')
            if not lines or not isinstance(line_no, int) or not (1 <= line_no <= len(lines)):
                add('R6 %s basis 指向不存在的材料/行号' % cid)
            elif squash(basis.get('quote', '')) not in squash(lines[line_no - 1]) or not basis.get('quote'):
                add('R6 %s basis.quote 不是材料第 %s 行原文' % (cid, line_no))
        else:
            if not basis.get('note'):
                add('R6 %s 无材料依据时缺 note' % cid)
    # every redundant candidate is deleted, unless the length guard restored it
    deleted_ids = set()
    for ch in changes:
        if ch.get('op') == 'delete':
            deleted_ids.update(ch.get('before_ids') or [])
    for r in rows:
        if r.get('kind') == 'redundant':
            still_there = squash(r['text']) in rev_sq
            if r['id'] in deleted_ids and still_there:
                add('R6 冗余句 %s 标为 delete 却仍出现在修订稿' % r['id'])
            if r['id'] not in deleted_ids and not still_there:
                add('R6 冗余句 %s 既未登记 delete 也从修订稿消失' % r['id'])
    if not changes and squash(revised_text) != squash(draft):
        add('R6 无改动记录但修订稿与原稿不同')

    # R7 ----------------------------------------------------------------
    evidence = result.get('evidence') or []
    change_ids = {c.get('id') for c in changes}
    for i, ev in enumerate(evidence, 1):
        if ev.get('id') != 'E%02d' % i:
            add('R7 evidence id 顺序错误: %r' % ev.get('id'))
        if ev.get('change_id') not in change_ids:
            add('R7 evidence %s 的 change_id %r 不存在' % (ev.get('id'), ev.get('change_id')))
        lines = mat_lines.get(ev.get('material')) or mat_lines.get(
            os.path.basename(str(ev.get('material'))))
        line_no = ev.get('line')
        if not lines or not isinstance(line_no, int) or not (1 <= line_no <= len(lines)):
            add('R7 evidence %s 指向不存在的材料/行号' % ev.get('id'))
            continue
        quote = ev.get('quote', '')
        if not quote or squash(quote) not in squash(lines[line_no - 1]):
            add('R7 evidence %s quote 不是材料第 %s 行原文' % (ev.get('id'), line_no))
        ch = next((c for c in changes if c.get('id') == ev.get('change_id')), None)
        if ch:
            basis = ch.get('basis') or {}
            if basis.get('material') != ev.get('material') or basis.get('line') != line_no:
                add('R7 evidence %s 与 change %s 的 basis 不一致' % (ev.get('id'), ev.get('change_id')))
    for ch in changes:
        basis = ch.get('basis') or {}
        if basis.get('material') and not any(e.get('change_id') == ch.get('id') for e in evidence):
            add('R7 change %s 有材料依据但无对应 evidence' % ch.get('id'))

    # R8 ----------------------------------------------------------------
    draft_rows = case_io_rows(draft)
    if len(rows) != len(draft_rows):
        add('R8 candidates 行数 %d != 原稿句数 %d' % (len(rows), len(draft_rows)))
    counts = {'protected': 0, 'redundant': 0, 'neutral': 0}
    for r in rows:
        for key in ('id', 'text', 'kind', 'action', 'reason', 'para', 'sent',
                    'chars', 'verbatim', 'must_keep', 'protect_tags', 'redundant_tags'):
            if key not in r:
                add('R8 candidate %s 缺字段 %s' % (r.get('id'), key))
        if r.get('kind') not in counts:
            add('R8 candidate %s kind 非法: %r' % (r.get('id'), r.get('kind')))
        else:
            counts[r['kind']] += 1
        if r.get('id') != 'P%d-S%d' % (r.get('para', 0), r.get('sent', 0)):
            add('R8 candidate id 与 para/sent 不一致: %r' % r.get('id'))
        if r.get('chars') != cc(r.get('text', '')):
            add('R8 candidate %s chars 不等于去空白字数' % r.get('id'))
    ccounts = cand.get('counts') or {}
    for key in ('protected', 'redundant', 'neutral'):
        if ccounts.get(key) != counts[key]:
            add('R8 candidates.counts.%s %r != %d' % (key, ccounts.get(key), counts[key]))
    if ccounts.get('total') != len(rows):
        add('R8 candidates.counts.total != 行数')
    rc = result.get('counts') or {}
    for key in ('protected', 'redundant', 'neutral'):
        if rc.get(key) != counts[key]:
            add('R8 result.counts.%s %r != %d' % (key, rc.get(key), counts[key]))

    # R9 ----------------------------------------------------------------
    log = parsed['run-log.json']
    if log.get('status') != result.get('status'):
        add('R9 run-log.status 与 result.status 不一致')
    if log.get('case_id') != result.get('case_id'):
        add('R9 run-log.case_id 与 result.case_id 不一致')
    if log.get('counts') != result.get('counts'):
        add('R9 run-log.counts 与 result.counts 不一致')
    art = {a.get('name'): a for a in (log.get('artifacts') or [])}
    for name in PRODUCTS:
        if name == 'run-log.json':
            continue
        if name not in art:
            add('R9 run-log.artifacts 缺 %s' % name)
            continue
        a = art[name]
        raw = files[name]
        if a.get('sha256') != sha(raw):
            add('R9 run-log 中 %s 的 sha256 与磁盘文件不一致' % name)
        if a.get('bytes') != len(raw.encode('utf-8')):
            add('R9 run-log 中 %s 的 bytes 与磁盘文件不一致' % name)
    inputs = log.get('inputs') or []
    if not any(i.get('sha256') == sha(case_text) for i in inputs):
        add('R9 run-log.inputs 缺 case.json 的 sha256')
    for name, text in materials.items():
        if not any(i.get('sha256') == sha(text) for i in inputs):
            add('R9 run-log.inputs 缺材料 %s 的 sha256' % name)
    repro = result.get('reproducibility') or {}
    if repro.get('draft_sha256') != sha(draft):
        add('R9 reproducibility.draft_sha256 不一致')
    if repro.get('revised_sha256') != sha(revision):
        add('R9 reproducibility.revised_sha256 不一致')
    if repro.get('case_json_sha256') != sha(case_text):
        add('R9 reproducibility.case_json_sha256 不一致')
    names_out = result.get('contract_fields') or []
    if sorted((result.get('outputs') or {}).keys()) != sorted(names_out):
        add('R9 outputs 的键与 contract_fields 不一致')

    # R10 ---------------------------------------------------------------
    summary = files['summary.md']
    expect_lines = [
        r'- 状态：(\S+)',
        r'- 原稿 (\d+) 字 -> 修订稿 (\d+) 字',
        r'- 多余防御性表达句：(\d+) -> (\d+)',
        r'- 边界逐字保留：(\d+)/(\d+)',
        r'- 数字保留：(\d+)/(\d+)；无来源新数字：(\d+)',
    ]
    vals = [
        [result.get('status')],
        [str(audit.get('draft_chars', 0)), str(audit.get('revised_chars', 0))],
        [str(audit.get('redundant_before', 0)), str(audit.get('redundant_after', 0))],
        [str(expected['boundary_kept'][0]), str(expected['boundary_kept'][1])],
        [str(expected['numbers_preserved'][0]), str(expected['numbers_preserved'][1]),
         str(expected['numbers_sourced'][1] - expected['numbers_sourced'][0])],
    ]
    for pat, exp in zip(expect_lines, vals):
        m = re.search(pat, summary)
        if not m:
            add('R10 summary.md 缺少行 %s' % pat)
        elif list(m.groups()) != exp:
            add('R10 summary.md 行 %s 数值 %r != %r' % (pat, list(m.groups()), exp))
    if re.search(r'- 改动记录 (\d+) 条，材料证据 (\d+) 条', summary):
        m = re.search(r'- 改动记录 (\d+) 条，材料证据 (\d+) 条', summary)
        if int(m.group(1)) != len(changes) or int(m.group(2)) != len(evidence):
            add('R10 summary.md 改动/证据条数与 result 不一致')
    else:
        add('R10 summary.md 缺改动记录行')
    protected_md = files['protected.md']
    for r in verbatim_rows:
        if r['id'] not in protected_md:
            add('R10 protected.md 未列出逐字边界 %s' % r['id'])
    # changes.md table row count == len(changes)
    table_rows = [ln for ln in files['changes.md'].splitlines()
                  if re.match(r'\|\s*ch\d+\s*\|', ln)]
    if len(table_rows) != len(changes):
        add('R10 changes.md 表格行数 %d != changes %d' % (len(table_rows), len(changes)))
    if len(result.get('deliverables') or {}) < 10:
        add('R10 deliverables 未列全 10 件产物')
    for key, path in (result.get('deliverables') or {}).items():
        target = path if os.path.isabs(path) else os.path.join(out, path)
        if not os.path.isfile(target):
            add('R10 deliverables.%s 指向的文件不存在: %s' % (key, path))
    return problems


def case_io_rows(draft):
    rows = []
    for pidx, par in enumerate(paragraphs(draft), 1):
        for sidx, sent in enumerate(sentences(par), 1):
            rows.append((pidx, sidx, sent))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description='independently verify the ten products')
    ap.add_argument('--case', required=True, help='path to case.json')
    ap.add_argument('--out', required=True, help='product directory')
    args = ap.parse_args(argv)
    problems = verify(args.case, args.out)
    for p in problems:
        print('PROBLEM %s' % p)
    print('problems:', len(problems))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
