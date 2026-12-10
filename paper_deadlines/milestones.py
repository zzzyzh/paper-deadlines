"""Milestone records: classification, keys and Chinese labels."""
import re

NAMES = {'abstract': '摘要截止', 'paper': '论文截止', 'supplementary': '补充材料截止', 'rebuttal': 'Rebuttal',
         'review': '审稿意见', 'notification': '录用通知', 'camera': '终稿截止', 'conference': '会议',
         'special': '特刊截止', 'other': '其他'}
DEADLINES = ('abstract', 'paper', 'supplementary', 'rebuttal', 'camera', 'special')
RULES = (('camera', r'camera|final version|publication.ready'),
         ('supplementary', r'supplement'),
         ('review', r'reviews? (are )?(released|available)|release of reviews'),
         # Reviewer and AC duties are not author milestones.
         ('other', r'^(ac.?)?reviewer|deadline for (emergency )?reviews|meta.?review|bidding|acknowledge'),
         ('rebuttal', r'rebuttal|author.{0,30}(response|feedback|discussion)'),
         ('notification', r'notif|decision'),
         ('other', r'\bopens?\b|workshop|tutorial|demo'),
         ('abstract', r'abstract|registration'),
         ('paper', r'submission deadline|paper deadline|full paper|paper submission|manuscript|^deadline'))


def kind(label):
    for name, pattern in RULES:
        if re.search(pattern, label, re.I): return name
    return 'other'


def make(label, at=None, day=None, original='', source='official', track='main', kind_=None, end=None):
    """`at` is a Beijing ISO time; date-only milestones carry `day` and are all-day."""
    return {'label': label, 'kind': kind_ or kind(label), 'at': at, 'date': at[:10] if at else day,
            'end': end, 'all_day': at is None, 'original': original, 'source': source, 'track': track}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:60] or 'item'


def finalize(items):
    """Drop undated rows, assign stable keys and sort chronologically."""
    out, seen = [], set()
    for m in sorted((m for m in items if m.get('date')), key=lambda m: (m['at'] or m['date'] + 'T23:59', m['label'])):
        key, n = slug(m['label']), 2
        while key in seen: key, n = f'{slug(m["label"])}-{n}', n + 1
        seen.add(key)
        out.append({**m, 'key': key})
    return out


def title(milestone, siblings):
    k = milestone['kind']
    if k in ('other', 'special') or sum(s['kind'] == k and s['track'] == 'main' for s in siblings) > 1:
        return milestone['label']
    return NAMES[k]


def merge(official, baseline):
    """Prefer official rows; add baseline rows for main-track kinds the official pages did not give."""
    out = list(official)
    for b in baseline:
        same = [m for m in out if m['kind'] == b['kind'] and m['track'] == 'main']
        if not same:
            out.append(b)
        elif b['at'] and same[0]['at'] and same[0]['source'] != b['source'] and same[0]['at'][:16] != b['at'][:16]:
            same[0]['check'] = f'{b["source"]} 记录为 {b["at"][:16].replace("T", " ")}'
    return out
