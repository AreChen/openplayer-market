"""Compute recommendations from public release counters, never player events."""
import datetime as dt
import hashlib
import math
from collections import defaultdict


def signals(entry):
    modules = [entry.get('module'), *entry.get('serviceModules', {}).values()]
    return [v['name'] for v in modules if v] or ([entry['skill']['name']] if entry.get('skill') else [])


def observe(records, counters, repo, assets, day):
    """Idempotent per asset/day. Baseline a replacement, never count its previous downloads."""
    for asset in assets:
        if asset['name'] not in counters:
            continue
        key = f"{repo}/{asset['id']}"
        if key not in records:
            records[key] = dict(plugin=counters[asset['name']], samples={})
        row = records[key]
        if row['plugin'] != counters[asset['name']]:
            raise ValueError('Asset identity changed')
        row['samples'][str(day)] = max(0,int(asset['download_count']))


def metrics(records, today):
    changes = defaultdict(lambda: defaultdict(int))
    totals = defaultdict(int)
    for row in records.values():
        last = None
        for date, count in sorted(row['samples'].items()):
            age = (today - dt.date.fromisoformat(date)).days
            if last is not None and 0 <= age < 30:
                changes[row['plugin']][age] += max(0, count - last)
            last = count
        totals[row['plugin']] += last or 0
    result = {}
    for plugin, days in changes.items():
        # Clip a single anomalous day relative to the other days in the window.
        limit = max(20, sum(sorted(days.values())[:-1]) * 2)
        values = [min(limit, days[i]) for i in range(30)]
        week = sum(values[:7])
        result[plugin] = [week, sum(values), max(0, week - sum(values[7:14])), totals[plugin]]
    return result


def rank(rows, records, today):
    stats = metrics(records, today)
    groups = defaultdict(list)
    for row in rows:
        groups[row['kind']].append(row)
    scored = []
    for group in groups.values():
        ceiling = [max(1, *(stats.get(row['id'], [0]*4)[i] for row in group)) for i in range(4)]
        for row in group:
            age = max(0, (today - dt.date.fromisoformat(row['listed'])).days)
            values = stats.get(row['id'], [0]*4)
            score = sum(w * math.log1p(n) / math.log1p(cap)
                        for w, n, cap in zip([40,20,20,10], values, ceiling))
            tie = hashlib.sha256(f"{today}/{row['id']}".encode()).digest()
            scored.append((-(score + 10 * max(0, 1-age/14)), tie, row))
    pending = [row for _, _, row in sorted(scored) if row.get('state')!='deprecated']
    retired = [row for row in rows if row.get('state')=='deprecated']
    # Diversify the first screen. The remainder keeps its precomputed order.
    picks = []
    while pending and len(picks) < 12:
        authors = {r['source'].split('/')[0].lower() for r in picks[-2:]}
        kinds = {r['kind'] for r in picks[-2:]}
        best = min(range(min(len(pending),64)), key=lambda i: (
            pending[i]['source'].split('/')[0].lower() in authors,
            pending[i]['kind'] in kinds, i))
        picks.append(pending.pop(best))
    return picks + pending + retired
