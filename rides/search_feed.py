"""Chronological sections for the main mini app only."""
import re
from datetime import datetime, timedelta

from .timeparse import TZ, split_label


def phone_key(value):
    d = re.sub(r'\D', '', value or '')
    if len(d) == 9 and d.startswith('0'):
        d = d[1:]
    if len(d) == 8:
        return '373' + d
    if len(d) == 10 and d.startswith('0'):
        return '38' + d
    return d if len(d) >= 7 else ''


def prepare_feed(rows, now, phone):
    today = now.date()
    stamp = now.timestamp()
    groups = {}
    for p in rows:
        trip = datetime.fromtimestamp(p['trip_at'], TZ)
        day = trip.date()
        if day < today or p['expires_at'] <= p['trip_at']:
            continue
        expired = p['expires_at'] <= stamp
        if day > today and expired:
            continue
        label, part = split_label(p.get('when_label'))
        urgent = label in ('сейчас', 'срочно')
        if day > today:
            section = 'future'
        elif p.get('has_time'):
            section = 'past' if expired or trip.replace(second=0, microsecond=0) < now.replace(second=0, microsecond=0) else 'upcoming'
        elif urgent and not expired and stamp - p['ts'] < 1800:
            section = 'upcoming'
        else:
            section = 'uncertain'
        p['_section'] = section
        p['_day'] = 'today' if day == today else 'tomorrow' if day == today + timedelta(days=1) else day.isoformat()
        number = phone_key(phone(p))
        text = ' '.join(re.findall(r'\w+', (p.get('text') or '').casefold()))
        user = p.get('author_id') or (p.get('author_username') or '').casefold()
        identity = ('phone', number) if number and not p.get('phone_old') else ('author', user) if user else (
            'text', text, (p.get('author_name') or '').casefold(), number)
        slot = trip.strftime('%H:%M') if p.get('has_time') else ('unknown', urgent, part)
        key = (day, p['kind'], p.get('from_place'), p.get('to_place'), bool(p.get('parcel')), slot, identity)
        if (identity[0] == 'text' and len(text.split()) < 5) or p.get('source') == 'bot':
            key += (id(p),)
        groups.setdefault(key, []).append(p)

    result = []
    for copies in groups.values():
        copies.sort(key=lambda x: x['ts'], reverse=True)
        while copies:
            latest = copies[0]
            # Repeated untimed posts hours apart may be different journeys.
            window = 1800 if not latest.get('has_time') else float('inf')
            n = next((i for i,x in enumerate(copies) if latest['ts'] - x['ts'] > window), len(copies))
            batch, copies = copies[:n], copies[n:]
            best = max(batch, key=lambda x: (bool(phone(x) and not x.get('phone_old')), x['ts'], bool(x.get('link'))))
            best['also'] = list(dict.fromkeys(x['chat'] for x in batch if x.get('chat') and x['chat'] != best.get('chat')))
            result.append(best)
    return result


def sort_key(p):
    section = p['_section']
    order = {'upcoming': 0, 'uncertain': 1, 'past': 2, 'future': 3}
    timed = p.get('has_time')
    t = -p['trip_at'] if section == 'past' else p['trip_at'] if timed else -p['ts']
    return (order[section], datetime.fromtimestamp(p['trip_at'], TZ).date(),
            not timed if section == 'future' else False, t, bool(p.get('guess')), -p['ts'])
