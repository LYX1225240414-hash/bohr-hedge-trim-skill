"""Case loading and text utilities for the discussion-revision skill.

Standard library only. Deterministic: no clock, no randomness, no network,
no third-party import. Every function is safe to call on malformed input and
returns an ``issues`` list instead of raising where a case may be broken.
"""
import hashlib
import json
import os
import re

TEXT_EXT = {'.md', '.txt', '.json', '.csv', '.tsv', '.yaml', '.yml', '.tex',
            '.jsonl', '.html', '.rst', '.bib'}
READ_LIMIT = 400 * 1024

DRAFT_KEY_WORDS = ('draft', 'manuscript', 'originaltext', 'original', 'fulltext',
                   'discussion', 'body', 'text', 'source', 'paper',
                   '原稿', '原文', '正文', '稿件', '成稿', '讨论', '全文')
REQ_KEY_WORDS = ('requirement', 'requirements', 'instruction', 'instructions',
                 'policy', 'brief', 'guideline', 'editor', 'style',
                 '要求', '编辑要求', '指令', '规范', '风格')
CASE_ID_KEYS = ('case_id', 'caseid', 'id', 'case', 'task_id', 'taskid')


def read_text(path, limit=READ_LIMIT):
    """Decode a text file, trying utf-8 then gb18030. Never raises on bytes."""
    with open(path, 'rb') as fh:
        raw = fh.read(limit)
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def norm_key(key):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]', '', str(key).lower())


def walk_strings(obj, path='case'):
    """Yield (json_path, string) for every string leaf, sorted and stable."""
    out = []
    if isinstance(obj, dict):
        for key in sorted(obj, key=str):
            out.extend(walk_strings(obj[key], '%s.%s' % (path, key)))
    elif isinstance(obj, list):
        for idx, val in enumerate(obj):
            out.extend(walk_strings(val, '%s[%d]' % (path, idx)))
    elif isinstance(obj, str):
        out.append((path, obj))
    return out


def _score_key(path, words):
    """Rank a json path by how strongly its last key names the thing we want."""
    key = norm_key(path.rsplit('.', 1)[-1].split('[')[0])
    best = 0
    for word in words:
        if key == word:
            best = max(best, 6)
        elif key.startswith(word) or key.endswith(word):
            best = max(best, 4)
        elif word in key:
            best = max(best, 2)
    return best


def find_case_json(explicit=None):
    """Locate the case file. Order: --case flag, /input/case.json, then local."""
    cands = []
    if explicit:
        cands.append(explicit)
    env = os.environ.get('CASE_JSON')
    if env:
        cands.append(env)
    cands.extend([
        '/input/case.json',
        '/app/work/case.json',
        'case.json',
        os.path.join('input', 'case.json'),
    ])
    for path in cands:
        if path and os.path.isfile(path):
            return os.path.abspath(path)
    return None


def load_materials(mdir, skip=(), recursive=True):
    """Read the text files under mdir. Returns list of dicts, sorted by name.

    recursive=False is used for the last-resort fallback (the folder case.json
    sits in), so a run never mistakes its own work/output files for materials.
    """
    if not mdir or not os.path.isdir(mdir):
        return []
    skip = {os.path.abspath(p) for p in skip if p}
    found = []
    if recursive:
        walker = ((root, dirs, names) for root, dirs, names in os.walk(mdir))
    else:
        walker = iter([(mdir, [], sorted(os.listdir(mdir)))])

    for root, dirs, names in walker:
        dirs[:] = sorted(d for d in dirs if d not in
                         ('__pycache__', '.git', 'work', 'output', 'outputs', 'app'))
        for name in sorted(names):
            path = os.path.abspath(os.path.join(root, name))
            if path in skip or not os.path.isfile(path):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext and ext not in TEXT_EXT:
                continue
            try:
                text = read_text(path)
            except OSError:
                continue
            found.append({
                'path': path.replace('\\', '/'),
                'name': os.path.relpath(path, mdir).replace('\\', '/'),
                'text': text,
            })
    return sorted(found, key=lambda m: m['name'])


def load_case(case_path=None):
    """Return a normalized case dict plus an issues list.

    Keys: case_id, draft, draft_path, requirements[], materials[], case_json,
    output_contract, raw.
    """
    issues = []
    path = find_case_json(case_path)
    if not path:
        return {'case_id': None, 'draft': '', 'draft_path': None,
                'draft_source': None,
                'requirements': [], 'materials': [], 'case_json': None,
                'output_contract': {}, 'raw': None,
                'issues': ['no case.json found at /input/case.json or cwd']}
    try:
        raw = json.loads(read_text(path))
    except (ValueError, OSError) as exc:
        return {'case_id': None, 'draft': '', 'draft_path': None,
                'draft_source': None,
                'requirements': [], 'materials': [], 'case_json': path,
                'output_contract': {}, 'raw': None,
                'issues': ['case.json is not valid JSON: %s' % exc]}

    strings = walk_strings(raw)
    if not strings:
        issues.append('case.json holds no string content')

    # --- draft: highest key score wins, ties broken by length ---
    scored = []
    for jpath, val in strings:
        if len(val.strip()) < 20:
            continue
        scored.append((_score_key(jpath, DRAFT_KEY_WORDS), len(val), jpath, val))
    draft_path, draft = None, ''
    draft_source = 'key'
    strong = [s for s in scored if s[0] >= 4]
    if strong:
        strong.sort(key=lambda s: (-s[0], -s[1], s[2]))
        _, _, draft_path, draft = strong[0]
    else:
        draft_source = 'fallback'
        long_enough = [s for s in scored if s[1] >= 300]
        pool = long_enough or scored
        if pool:
            pool.sort(key=lambda s: (-s[1], s[2]))
            _, _, draft_path, draft = pool[0]
    if not draft.strip():
        issues.append('draft text not located inside case.json')

    # --- requirements: every requirement-ish string, longer first ---
    reqs = []
    for jpath, val in strings:
        if val.strip() and _score_key(jpath, REQ_KEY_WORDS) >= 4 and len(val) < 20000:
            if val.strip() != draft.strip():
                reqs.append({'path': jpath, 'text': val})
    reqs.sort(key=lambda r: (-len(r['text']), r['path']))

    # --- case_id: literal key first, take the verbatim string ---
    case_id = None
    for key in CASE_ID_KEYS:
        for jpath, val in strings:
            leaf = norm_key(jpath.rsplit('.', 1)[-1].split('[')[0])
            if leaf == norm_key(key) and val.strip() and len(val) <= 120:
                case_id = val.strip()
                break
        if case_id:
            break

    contract = {}
    for key in ('output_contract', 'outputContract', 'outputs_contract'):
        if isinstance(raw, dict) and key in raw:
            contract = raw[key]
            break
    if not isinstance(contract, dict):
        contract = {}

    materials = []
    case_dir = os.path.dirname(path)
    for mdir, recursive in (('/input/materials', True), ('/input', True),
                            (os.path.join(case_dir, 'materials'), True),
                            ('materials', True), (case_dir, False)):
        if not os.path.isdir(mdir):
            continue
        materials = load_materials(mdir, skip=[path], recursive=recursive)
        if materials:
            break
    if not materials:
        issues.append('no material files found under /input/materials')

    return {'case_id': case_id, 'draft': draft, 'draft_path': draft_path,
            'draft_source': draft_source,
            'requirements': reqs, 'materials': materials, 'case_json': path,
            'output_contract': contract, 'raw': raw, 'issues': issues}


# ---------------------------------------------------------------- text utils
SENT_SPLIT = re.compile(r'(?<=[。！？!?；;])')
# A value is a number that stands on its own: not the digit of a formula
# (CO2, H2O, PSII) and not the tail of an identifier (S01, version 2.1.0).
NUM_RE = re.compile(r'(?<![A-Za-z0-9.])\d+(?:[.,]\d+)*(?![A-Za-z])')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')


def paragraphs(text):
    """Split on newlines, dropping blank lines but keeping their order index."""
    out = []
    for raw in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if raw.strip():
            out.append(raw.strip())
    return out


def sentences(par):
    """Split one paragraph into sentences, keeping the closing punctuation."""
    return [s for s in (p.strip() for p in SENT_SPLIT.split(par)) if s]


def squash(text):
    """Collapse whitespace and unify quotes so spans compare across reflow."""
    text = text.replace('\u3000', ' ').replace('\r', '')
    text = re.sub(r'[“”]', '"', text)
    text = re.sub(r'[‘’]', "'", text)
    text = re.sub(r'\s+', '', text)
    return text


def numbers(text):
    """Standalone numeric values, thousand separators removed, first-seen order."""
    seen, out = set(), []
    for tok in NUM_RE.findall(text or ''):
        tok = tok.replace(',', '')
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def has_value(text):
    """True when the text states a datum rather than an identifier or formula."""
    return bool(NUM_RE.search(text or ''))


def grams(text, size=3):
    """Character n-grams over CJK/ASCII content, used for lexical matching."""
    body = squash(text)
    if len(body) <= size:
        return {body} if body else set()
    return {body[i:i + size] for i in range(len(body) - size + 1)}


def overlap(left, right):
    """Size of the shared n-gram set; 0 means no lexical link at all."""
    return len(left & right)


def char_count(text):
    return len(squash(text or ''))


def sha256_text(text):
    """Stable content hash, used for the reproduction record."""
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()
