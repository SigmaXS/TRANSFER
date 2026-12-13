"""Structured Viber timetables. Keep the source intact for expanded cards."""
import hashlib
import re
from dataclasses import replace
from datetime import date

from .parsing import DRIVER, parse_message
from .places import find_places
from .group_phone import group_phone

_DAY = re.compile(r"^(\d{2})[./]?(\d{2})(?:\s+(?:понедельник|вторник|среда|четверг|пятница|суббота|воскресенье|пн|вт|ср|чт|пт|сб|вс))?$", re.I)
_TIME = re.compile(r"выезд\s+(?:примерно\s+)?(?:в\s+)?([01]?\d|2[0-3])(?:[:.]([0-5]\d))?(?:\s*[-–—]\s*([01]?\d|2[0-3])(?:[:.]([0-5]\d))?)?(?!\d)", re.I)


def blocks(text):
    clean = re.sub(r"[\ufe0f\u20e3\u2066-\u2069]", "", text)
    lines = [l.strip() for l in clean.splitlines() if l.strip()]
    for i, line in enumerate(lines):
        clock = _TIME.search(line)
        if not clock:
            continue
        dates = []
        j = i
        while j and (day := _DAY.fullmatch(lines[j-1])):
            j -= 1
            d, m = day.groups()
            try:
                date(2000, int(m), int(d))
            except ValueError:
                continue
            dates.append(f"{d}.{m}")
        if not dates or not j:
            continue
        cities = [c for _, _, c in find_places(lines[j-1])]
        if len(cities) == 1 and j > 1:
            cities = [c for _, _, c in find_places(lines[j-2] + " " + lines[j-1])]
        if len(cities) != 2 or cities[0] == cities[1]:
            continue
        h, minute, end, last = clock.groups()
        start = f"{int(h):02}:{minute or '00'}"
        finish = f"{int(end):02}:{last or '00'}" if end else None
        yield cities, list(dict.fromkeys(reversed(dates))), start, finish


def schedule(text):
    if "выезд" not in text.lower():
        return []
    sections = list(blocks(text))
    if not sections or sum(len(s[1]) for s in sections) < 2:
        return []
    base = parse_message(text)
    contact = group_phone(text) or base.fingerprint
    trips = {}
    for cities, dates, start, finish in sections:
        for day in dates:
            key = '|'.join([contact, *cities, day, start, finish or ''])
            trips[key] = replace(base, text=text, kind=DRIVER, is_ad=False, places=cities,
                                 from_place=cities[0], to_place=cities[1], date=day,
                                 time=start, when=None, date_to=None, part=None, in_min=None,
                                 people=None, fingerprint=hashlib.sha1(key.encode()).hexdigest())
    return list(trips.values())[:62]

def scheduled_end(row):
    from datetime import datetime
    from .timeparse import TZ

    text = row.get("text") or ""
    if not row.get("trip_at") or "выезд" not in text.lower():
        return None
    trip = datetime.fromtimestamp(row["trip_at"], TZ)
    for cities, dates, start, finish in blocks(text):
        if (cities == [row["from_place"], row["to_place"]] and trip.strftime("%d.%m") in dates
                and start == trip.strftime("%H:%M")):
            return finish
    return None
