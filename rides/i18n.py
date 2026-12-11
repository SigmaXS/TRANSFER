"""Перевод сообщений бота на украинский и румынский.

Словарь общий с приложением: rides/webapp/i18n.tsv (русский → українська → română).
Язык человека — tr_users.lang (выбирает в приложении кнопкой RU/UA/RO или приходит по ссылке ?start=ua / md).
Перехватываем каждый запрос к Telegram и переводим текст и кнопки. Строка с незнакомыми русскими словами
(имена, текст объявления) остаётся как есть — новые фразы достаточно дописать в i18n.tsv.
"""
import re
import time
from pathlib import Path

from aiogram.client.session.middlewares.base import BaseRequestMiddleware

TSV = Path(__file__).parent / "webapp" / "i18n.tsv"
CYR = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
LET = re.compile(r"[A-Za-zА-Яа-яЁёІіЇїЄєҐґ]")
COL = {"uk": 1, "ro": 2}

_maps: dict = {}
LANG: dict = {}        # user_id → (lang, когда узнали)
POOL = None


def _load(lang):
    if lang not in _maps:
        m = {}
        for line in TSV.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            c = line.split("\t")
            if len(c) == 3 and c[0] and c[COL[lang]]:
                m[c[0]] = c[COL[lang]]
        keys = sorted(m, key=len, reverse=True)
        _maps[lang] = (m, re.compile("|".join(map(re.escape, keys))))
    return _maps[lang]


def _part(s, m, rx):
    if not CYR.search(s):
        return s
    out, pos, i = [], 0, 0
    while True:
        k = rx.search(s, i)
        if not k:
            break
        a, b = k.span()
        w = k.group()
        if (a > 0 and LET.match(s[a - 1]) and LET.match(w[0])) or (b < len(s) and LET.match(s[b]) and LET.match(w[-1])):
            i = a + 1
            continue
        gap = s[pos:a]
        if CYR.search(gap):
            return s
        out.append(gap + m[w])
        pos = i = b
    tail = s[pos:]
    return s if CYR.search(tail) else "".join(out) + tail


# режем по строкам, « · », тегам HTML и цитатам «…» — переводится всё, что целиком знакомо
_SPLIT = re.compile(r"(\n|<[^>]+>| · |«[^»\n]*»|: )")


def tr(text, lang):
    if not text or lang not in COL or not CYR.search(text):
        return text
    m, rx = _load(lang)
    whole = _part(text, m, rx)
    if whole != text:
        return whole
    return "".join(p if (i % 2 or not p) else _part(p, m, rx) for i, p in enumerate(_SPLIT.split(text)))


async def lang_of(uid):
    if not isinstance(uid, int) or uid < 0 or POOL is None:
        return None
    v = LANG.get(uid)
    if v and time.time() - v[1] < 600:
        return v[0]
    try:
        lang = await POOL.fetchval("SELECT lang FROM tr_users WHERE user_id=$1", uid)
    except Exception:  # noqa: BLE001 — перевод не должен ломать отправку
        lang = None
    LANG[uid] = (lang, time.time())
    return lang


def _markup(rm, lang):
    rows = getattr(rm, "inline_keyboard", None) or getattr(rm, "keyboard", None)
    if not rows:
        return
    for row in rows:
        for b in row:
            if getattr(b, "text", None):
                b.text = tr(b.text, lang)


class Translate(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        try:
            lang = await lang_of(getattr(method, "chat_id", None))
            if lang in COL:
                for f in ("text", "caption", "question"):
                    v = getattr(method, f, None)
                    if isinstance(v, str):
                        setattr(method, f, tr(v, lang))
                if getattr(method, "reply_markup", None) is not None:
                    _markup(method.reply_markup, lang)
        except Exception:  # noqa: BLE001
            pass
        return await make_request(bot, method)
