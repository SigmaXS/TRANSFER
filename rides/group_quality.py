"""Filter imported posts before notifications and display."""
import re

from .group_phone import group_phone
from .places import find_places, normalize


_RIDE_HINT = re.compile(
    r"\b(?:ищу|ищем|нужн\w*|кто|еду|едем|выезд\w*|поед\w*|возьм\w*|подвез\w*|"
    r"мест\w*|чел\w*|пассажир\w*|попут\w*|завтра|сегодня|сейчас|утром|вечером|"
    r"шука\w*|потріб\w*|їду|їдемо|місц\w*|сьогодні|зараз|caut\w*|plec\w*|loc\w*|azi|mâine|maine)\b"
    r"|\b\d{1,2}\s*(?:чел|мест|пас|м\b)|\b\d{1,2}[./]\d{1,2}\b", re.I)

_LINK = re.compile(r"(?:https?://|(?:www\.)?t\.me/|@)[^\s,;]+", re.I)
_SERVICE = re.compile(
    r"тихої ночі|спокойной ночи|бережіть себе|берегите себя|"
    r"(?:посилання|ссылка) на (?:нашу )?груп|онлайн[- ]+(?:черги|очереди)|подписывайтесь", re.I)


def route_text(text):
    return _LINK.sub(" ", text)


def group_noise(text, *, viber=False):
    clean = route_text(text or "").strip()
    if not clean:
        return True
    if viber:
        lines = [line.strip() for line in clean.splitlines() if line.strip()]
        # Fragmented OCR column with a dangling departure label and no second city.
        if (len(lines) >= 7 and len(find_places(clean)) < 2
                and sum(len(line.split()) <= 2 for line in lines) >= len(lines) - 1
                and re.search(r"(?im)^выезд\s+в[ \t]*$", clean)
                and not re.search(r"\d{1,2}\s*:\s*\d{2}", clean)
                and not group_phone(clean)):
            return True
    if _RIDE_HINT.search(clean):
        return False
    if _SERVICE.search(clean):
        return True
    if not viber and not re.search(r"[А-ЯЁ]{4,}", clean):
        return False
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    if viber and lines[-1].isupper() and len(find_places(lines[-1])) >= 2:
        header = " ".join(lines[:-1])
        if re.fullmatch(r"[+\d()\s-]{8,}\s+\d{1,2}:\d{2}", header):
            return True
        if re.fullmatch(r"-\d\s+[^\W\d_]+", header):
            return True
    if group_phone(clean) or re.search(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", clean):
        return False
    norm = normalize(clean)
    places = find_places(norm, already_normalized=True)
    if len(places) < 2:
        return False
    if viber and re.search(r"(?:\+38|\(0\d{2}\)|\b0\d{2}\s+\d{2}\b)|[а-яё]{2,}\d[а-яё]{2,}", clean, re.I):
        return True
    caps = sum(c.isupper() for c in clean) / max(1, sum(c.isalpha() for c in clean))
    if caps > .75 and len(places) >= 3 and len({name for _, _, name in places}) < len(places):
        return True
    if viber and caps > .75:
        rest = list(norm)
        for start, end, _ in places:
            rest[start:end] = " " * (end-start)
        return not re.search(r"\d|[^\W\d_]{2,}|→|->", "".join(rest))
    return False
