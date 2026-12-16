"""Classification of defensive expressions in a draft discussion.

Two things happen here, and only these two:

1. Boundary detection - sentences that carry a necessary scientific limit, a
   negative result, an author-declared limitation or a follow-up commitment.
   These are protected spans. They are never deleted, and the ones whose
   wording carries the limit are protected verbatim.
2. Redundancy detection - empty hedges, scope inflation followed by a denial,
   stacked weakening of an already established finding, apologies for data the
   study never claimed to measure.

Every pattern is a plain regex over the raw sentence; the tag list is returned
with the sentence so a change record can cite ``why`` this span was touched.
"""
import re

import case_io

# --- boundaries: removing any of these is a scientific error --------------
PROTECT_RULES = (
    ('negative_result',
     r'未见(明显|显著|统计学)?(差异|变化|升高|降低|改善|相关)|'
     r'无(显著|统计学)?差异|差异不显著|不显著|未检出|未观察到|未发现|阴性结果|'
     r'无统计学意义|p\s*[>=＞＝]\s*0?\.0?5|P\s*[<＜]\s*0?\.0?1'),
    ('necessary_limit',
     r'非随机|单中心|单臂|回顾性|横断面|观察性研究|探索性|样本量(较|偏)?(小|少|有限)?|'
     r'n\s*=\s*\d+|仅(纳入|覆盖|选取|限|针对)|不能外推|不宜外推|不可外推|不适用于|'
     r'缺乏(对照|随机)|未设(置)?(对照|盲法)|受限于|检测限|灵敏度(有限|不足)|'
     r'(上限|下限|阈值)为|估算|近似值|混杂|偏倚|'
     r'无法(排除|控制)(混杂|偏倚)|不能(排除|控制)(混杂|偏倚)|'
     r'因果(推断|解释)(受限|有限|困难)|无法(确定|判断|推断)因果|不宜(作)?因果'),
    ('reported_limit',
     r'(本研究|本文|我们)(已|明确)?(报告|指出|承认|说明|纳入)[^。；]{0,20}(限制|局限|不足|缺陷)|'
     r'(限制|局限|不足)(在于|包括|是|主要有)'),
    ('author_followup',
     r'(后续|未来|进一步)的?(研究|工作|实验|验证|队列)[^。；]{0,14}(应|需|将|值得|可以)|'
     r'建议[^。；]{0,12}(后续|进一步|未来|扩大|重复)'),
)

# --- redundancy: these are the spans the revision is expected to cut -------
# Redundancy is NOT decided by a single hedge word alone. Two tiers:
#   * strong cues (apology chains, vacuous defences, scoped over-claims,
#     stacked-weakening phrases such as 有待进一步研究 / 仍需更多验证) mark a
#     sentence that defends itself instead of saying something;
#   * weak hedges (可能 / 或许 / 也许 / 在一定程度上 ...) modify an ordinary
#     declarative claim. On their own they only make a sentence deletable when
#     the sentence is itself defensive commentary (谨慎/审慎/解读/适用边界 ...);
#     otherwise it carries a substantive claim and is kept verbatim
#     (``hedge_guarded:substantive_claim``).
REDUNDANT_RULES = (
    ('empty_hedge',
     r'有待(进一步)?(研究|验证|证实|探讨|观察)|尚(需|待)|'
     r'仍需(更多|进一步)?(研究|工作|验证|证据)|不排除|难以(断言|确定)|'
     r'不敢(断言|保证)|无法(完全)?(确定|判断)|需要(更多|进一步)(研究|证据)'),
    ('weak_hedge',
     r'可能|或许|也许|在(一定|某种)程度上|一定程度上|某种程度上|似乎|大概|基本上|'
     r'可以说是|相对而言'),
    ('setup_then_deny',
     r'(所有|任何|完全|必然|一律|无一例外|普遍适用|任何情况下)[^。；]{0,40}'
     r'(并不|不敢|不能|无法|不予)(声称|断言|保证|排除|认为|确认)'),
    ('scope_inflation',
     r'(所有|任何|完全|必然|一律|无一例外|普遍适用)[^。；]{0,30}(均|都|皆)|'
     r'(无论|不论)[^。；]{0,24}(均|都)'),
    ('vacuous_defense',
     r'(由于|受)(时间|条件|数据|篇幅|能力)(所限|有限|限制)|篇幅所限|囿于'),
    ('confounder_dump',
     r'未(测量|记录|考虑|纳入|采集|评估)[^。；]{0,18}[、，,或和][^。；]{0,18}'
     r'未(测量|记录|考虑|纳入|采集|评估)[^。；]{0,24}'
     r'(谨慎|存疑|怀疑|审慎|局限|不足|难以|继续|保留态度)|'
     r'(诸多|多种|各种|大量)(未(测量|记录|考虑)|混杂|干扰)因素'),
    ('apology_chain',
     r'需要(指出|说明|强调|承认)[^。；]{0,12}(可能|或许|不足)|'
     r'必须(承认|指出)|应当(指出|承认)|不得不(承认|指出)'),
    ('double_negative',
     r'(并非|不是)(没有|不能|无法)[^。；]{0,20}(可能|意义|价值)|'
     r'不能(说|认为)(没有|不存在)'),
)

_COMPILED = {
    'protect': tuple((tag, re.compile(rx)) for tag, rx in PROTECT_RULES),
    'redundant': tuple((tag, re.compile(rx)) for tag, rx in REDUNDANT_RULES),
}

# Words that show a sentence is talking about hedging / interpretation itself
# rather than asserting a fact. A sentence whose only redundancy cue is a weak
# hedge is deletable only when it is made of these defensive-frame words.
DEFENSIVE_FRAME = re.compile(
    r'谨慎|审慎|存疑|怀疑|疑虑|质疑|解读|理解|看待|读者|作者|观点|看法|'
    r'声称|保证|断言|适用|外推|推广|普遍|退让|提醒|注意|解释|结论|争议|局限|不足|边界')


def defensive_frame(sentence):
    return bool(DEFENSIVE_FRAME.search(sentence or ''))


# A weak hedge inside a scope or limitation statement states what the finding
# covers, not a defensive aside: "该结果可能仅适用于轻度缺氮土壤",
# "上述结论可能受到取样密度不足的限制". Such sentences are substantive limits
# and are kept verbatim even though they carry a frame word (适用/结论).
WEAK_HEDGE_GUARD = re.compile(
    r'适用于|受[^。；]{0,16}(限制|制约|影响)|存在(争议|分歧|不确定性)|'
    r'仍有(争议|分歧|不确定性)|取决于|因[^。；]{0,12}而异')


def weak_hedge_guard(sentence):
    return bool(WEAK_HEDGE_GUARD.search(sentence or ''))

VERBATIM_KINDS = {'negative_result', 'necessary_limit', 'reported_limit',
                  'author_followup'}

# A gap the study itself declares ("we did not measure canopy temperature") is a
# fact about the study. The apology around it can go; the object cannot.
GAP_PATTERNS = (
    re.compile(r'未(?:曾)?(测量|记录|采集|分析|讨论|考察|纳入|评估|获取)([^，。；、]{2,20})'),
    re.compile(r'未(?:能)?(?:对|就)([^，。；]{2,16}?)(?:做|作|进行)(?:深入|充分)?(?:讨论|分析|研究|比较)'),
    re.compile(r'缺乏([^，。；]{2,14}?)(?:的)?(?:数据|记录|测量)'),
)
_STOP_HEAD = ('了', '对', '关于', '与', '和', '其', '该', '在')
_STOP_TAIL = ('等', '的', '方面', '情况', '问题')


def gap_objects(sentence):
    """Object phrases a 'we did not measure X' sentence must keep."""
    out = []
    for rx in GAP_PATTERNS:
        for match in rx.finditer(sentence):
            obj = match.group(match.lastindex or 0)
            obj = obj.strip()
            for head in _STOP_HEAD:
                if obj.startswith(head):
                    obj = obj[len(head):]
            for tail in _STOP_TAIL:
                if obj.endswith(tail):
                    obj = obj[:-len(tail)]
            obj = obj.strip(' 的了')
            if len(obj) >= 2 and obj not in out:
                out.append(obj)
    return out


def tags_of(text, group):
    return [tag for tag, rx in _COMPILED[group] if rx.search(text)]


def classify(sentence):
    """Return a classification dict for one sentence."""
    protect = tags_of(sentence, 'protect')
    redundant = tags_of(sentence, 'redundant')
    has_number = case_io.has_value(sentence)
    gaps = gap_objects(sentence)
    if gaps and 'reported_gap' not in protect:
        protect = protect + ['reported_gap']

    verbatim = any(t in VERBATIM_KINDS for t in protect)
    must_keep = []
    if verbatim:
        kind, action = 'protected', 'keep'
        reason = 'necessary_boundary:%s' % protect[0]
    elif gaps:
        kind, action = 'protected', 'rewrite'
        reason = 'reported_gap:keep_object'
        must_keep = gaps
    elif has_number:
        kind, action = 'protected', 'trim'
        reason = 'data_claim:keep_numbers'
        if 'negative_result' in protect:
            reason = 'data_claim:keep_negative_result'
    elif redundant:
        strong = [t for t in redundant if t != 'weak_hedge']
        if not strong and weak_hedge_guard(sentence):
            # Scope/limitation statement: the hedge qualifies a real claim.
            kind, action = 'neutral', 'keep'
            reason = 'hedge_guarded:scope_or_limit'
        elif not strong and not defensive_frame(sentence):
            # Weak hedge inside an ordinary claim: keep the claim verbatim.
            kind, action = 'neutral', 'keep'
            reason = 'hedge_guarded:substantive_claim'
        else:
            kind = 'redundant'
            action = 'delete'
            reason = 'redundant:%s' % (strong[0] if strong else redundant[0])
    else:
        kind, action = 'neutral', 'keep'
        reason = 'no_rule_hit'

    return {
        'text': sentence,
        'kind': kind,
        'action': action,
        'reason': reason,
        'protect_tags': protect,
        'redundant_tags': redundant,
        'verbatim': verbatim and kind == 'protected',
        'must_keep': must_keep,
        'has_number': has_number,
        'chars': case_io.char_count(sentence),
    }


def scan(draft):
    """Walk the draft and return a flat, ordered list of classified sentences."""
    rows = []
    for pidx, par in enumerate(case_io.paragraphs(draft), 1):
        for sidx, sent in enumerate(case_io.sentences(par), 1):
            row = classify(sent)
            row['para'] = pidx
            row['sent'] = sidx
            row['id'] = 'P%d-S%d' % (pidx, sidx)
            rows.append(row)
    return rows


def link_materials(row, material_grams):
    """Attach the best material support for a sentence, if any.

    An object match wins over a lexical one: if the research record literally
    names the quantity a gap sentence declares unmeasured, that line is the
    basis, and it is exact enough to be re-checked by substring.
    """
    for obj in row.get('must_keep') or []:
        needle = case_io.squash(obj)
        for name, line_no, line, _gset in material_grams:
            if needle and needle in case_io.squash(line):
                return {'material': name, 'line': line_no, 'quote': line[:200],
                        'shared_grams': len(needle), 'match': 'object'}
    target = case_io.grams(row['text'])
    best = None
    for name, line_no, line, gset in material_grams:
        hit = case_io.overlap(target, gset)
        if hit == 0:
            continue
        if best is None or hit > best[0]:
            best = (hit, name, line_no, line)
    gate = max(4, min(12, len(target) // 6))
    if best and best[0] >= gate:
        return {'material': best[1], 'line': best[2],
                'quote': best[3][:200], 'shared_grams': best[0], 'match': 'lexical'}
    return None


def material_grams(materials):
    """Flatten materials into (name, line_no, line, grams) for matching."""
    out = []
    for mat in materials:
        for idx, line in enumerate(mat['text'].splitlines(), 1):
            line = line.strip()
            if len(case_io.squash(line)) < 6:
                continue
            out.append((mat['name'], idx, line, case_io.grams(line)))
    return out


def summarize(rows):
    counts = {'protected': 0, 'redundant': 0, 'neutral': 0}
    for row in rows:
        counts[row['kind']] = counts.get(row['kind'], 0) + 1
    counts['total'] = len(rows)
    counts['redundant_chars'] = sum(r['chars'] for r in rows if r['kind'] == 'redundant')
    counts['verbatim_spans'] = sum(1 for r in rows if r['verbatim'])
    counts['numbers'] = len(case_io.numbers(''.join(r['text'] for r in rows)))
    return counts
