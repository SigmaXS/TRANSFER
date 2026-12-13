"""Phone numbers in imported ride announcements."""
import re

# Never join digits across lines or through time/date separators.
_SEP = r"[ \t\u00a0\u202f()\-–‑]{0,4}"
_MD = rf"[2567](?:{_SEP}[0-9]){{7}}"
_UA = rf"[3-9](?:{_SEP}[0-9]){{8}}"
_NUMBER = re.compile(
    rf"(?<![0-9+])(?:"
    rf"(?P<ua>(?:(?:\+|00)?38{_SEP})?0{_SEP}{_UA})"
    rf"|(?P<md>(?:(?:\+|00)?373{_SEP}(?:0{_SEP})?|0{_SEP}){_MD})"
    rf"|(?P<local>[67](?:{_SEP}[0-9]){{7}})"
    rf")(?![0-9])"
)


def group_phone(text: str | None) -> str | None:
    """Return the first MD (including 77x) or UA number in international format."""
    for match in _NUMBER.finditer(text or ""):
        digits = re.sub(r"[^0-9]", "", match.group())
        if match["ua"]:
            return "+380" + digits[-9:]
        return "+373" + digits[-8:]
    return None


def contact_phone(post: dict) -> tuple[str | None, bool]:
    saved = (post.get("phone") or "").strip()
    old = bool(post.get("phone_old"))
    if saved and not old:
        return group_phone(saved) or saved, False
    current = group_phone(post.get("text"))
    if current:
        return current, False
    return group_phone(saved) or saved or None, bool(saved and old)


def imported_post(parsed, **kwargs):
    """Keep the original group text for expandable transfer cards."""
    from .posts import post_from_group

    phone = group_phone(parsed.text)
    return {**post_from_group(parsed, **kwargs), "phone": phone, "text": parsed.text}
