"""Приём заявок с телефона: пересылка уведомлений Viber (MacroDroid и т.п.) на адрес бота.

POST https://<домен>/ingest?key=<INGEST_KEY>
Тело — JSON или форма с полями: title (заголовок уведомления), text (текст), app (необязательно).
Берём только уведомления, в заголовке или тексте которых есть одно из слов VIBER_GROUPS
(по умолчанию «попутчик») — личные переписки в бот не попадают.
"""
import collections
import hmac
import json
import logging
import time
import unicodedata
import os
import re
from datetime import datetime

from aiohttp import web

from .db import RidesDB
from .notifier import Notifier
from .parsing import DRIVER, PASSENGER, parse_message
from .places import find_places
from .group_quality import group_noise
from .group_phone import imported_post
from .timeparse import TZ

log = logging.getLogger("rides.ingest")

# Последние входящие уведомления — для команды /ingestlog (диагностика)
RECENT: collections.deque = collections.deque(maxlen=30)

# «Андрей: Сегодня могу…» / «Андрей @ Попутчики: …» — отделяем автора от текста
_SENDER_RE = re.compile(r"^\s*([^:\n]{1,40}?):\s+(.+)$", re.S)


# По умолчанию читаем только эти Viber-группы (сравнение по названию, без эмодзи и регистра)
DEFAULT_VIBER_GROUPS = "попутчики_md,попутчики приднестровье,по пути на юг молдовы,попутчики молдова/пмр/украина"


def _fancy_letters(s: str) -> str:
    """🅜🅓 / 🄼🄳 / 🅼🅳 (буквы в квадратах и тёмных кружках) → md. NFKC их не раскладывает."""
    out = []
    for ch in s:
        cp = ord(ch)
        for base in (0x1F130, 0x1F150, 0x1F170):
            if base <= cp < base + 26:
                ch = chr(ord("a") + cp - base)
                break
        out.append(ch)
    return "".join(out)


def _norm(s: str) -> str:
    """«🚘Попутчики_🅜🅓🚘» / «Попутчики_ⓂⒹ» → «попутчики_md»: буквы-значки → обычные, эмодзи прочь."""
    s = unicodedata.normalize("NFKC", _fancy_letters(s or "")).casefold()
    return re.sub(r"\s+", " ", "".join(ch for ch in s if ch.isalnum() or ch in " _-/")).strip()


def _groups() -> list[str]:
    raw = os.environ.get("VIBER_GROUPS", DEFAULT_VIBER_GROUPS)
    return [_norm(g) for g in raw.split(",") if _norm(g)]


# Склейка двух сообщений Viber: «…100р. Екатерина Булычева На вторник 24 ноября в 06:15…»
_GLUE_RE = re.compile(r"(?<=[.!?)\d])\s+([А-ЯЁ][а-яё]{2,}(?:\s+[А-ЯЁ][а-яё]{2,})?)\s+(?=[А-ЯЁ0-9])")


def split_glued(body: str) -> list[tuple[str | None, str]]:
    """Делит текст, если в нём два сообщения подряд: имя автора посреди текста, и обе части — заявки с городами."""
    for m in _GLUE_RE.finditer(body):
        name = m.group(1)
        if find_places(name) or name.lower().split()[0] in ("на", "в", "из", "есть", "нужно", "выезд", "еду"):
            continue
        first, rest = body[:m.start()].strip(), body[m.end():].strip()
        if len(first) >= 15 and len(rest) >= 15 and parse_message(first).places and parse_message(rest).places:
            return [(None, first)] + [(n or name, t) for n, t in split_glued(rest)]
    return [(None, body)]


def split_sender(title: str, text: str) -> tuple[str, str | None, str]:
    """(группа, автор, сообщение) из заголовка и текста уведомления."""
    group, sender = title.strip(), None
    m = _SENDER_RE.match(text or "")
    if m and len(m.group(1).split()) <= 4:
        sender, text = m.group(1).strip(), m.group(2)
    for sep in (" @ ", " в ", " in "):  # «Андрей в Попутчики Приднестровье»
        if sep in group and sender is None:
            sender, group = (x.strip() for x in group.split(sep, 1))
            break
    return group, sender, (text or "").strip()


_JUNK_NAMES = {"viber", "вайбер", "овые", "новые"}


async def fill_old_phone(db: RidesDB, post: dict) -> None:
    """Телефона в заявке нет — берём номер из прошлой заявки этого же автора в этой же группе."""
    from .api import _phone
    name = (post.get("author_name") or "").strip()
    if _phone(post) or not name or name.lower() in _JUNK_NAMES or len(name) < 3:
        return
    try:
        for old in await db.author_posts(name, post["chat"]):
            ph = _phone(old)
            if ph:
                post["phone"], post["phone_old"] = ph, True
                return
    except Exception:  # noqa: BLE001
        log.exception("номер из прошлой заявки")


_FAR_RE = re.compile(r"москв|петербург|питер|европ|германи|польш|чехи|итали|перевоз", re.I)
_ODD_CHARS_RE = re.compile(r"[{}\[\]|\\«»•@#~^]")


def ocr_ad_junk(text: str, p) -> bool:
    """Картинка перевозчика («ПАССАЖИРСКИЕ ПЕРЕВОЗКИ ПМР • МОСКВА • САНКТ-ПЕТЕРБУРГ»), прочитанная OCR в мусор.
    Только если нет ни телефона, ни времени, ни даты — у настоящей заявки хоть что-то из этого есть."""
    from .parsing import _PHONE_RE
    if p.time or p.date or p.when or p.in_min is not None or _PHONE_RE.search(text):
        return False
    if re.search(r"\b(?:нужн|ищу|ищем|кто\b|подвез|возьм)", text, re.I):
        return False   # «Нужн• 1 м • … С Кишинева» — просьба человека, пусть и распознанная криво
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 15:
        return False
    upper = sum(c.isupper() for c in letters) / len(letters)
    # слова со «сломанным» регистром внутри: «ьигКтзо», «ГВОЗкИ», «Огнтkь»
    broken = sum(1 for w in re.findall(r"[^\W\d_]{3,}", text)
                 if not (w.islower() or w.isupper() or (w[0].isupper() and w[1:].islower())))
    odd = len(_ODD_CHARS_RE.findall(text))
    junk = upper > 0.5 or broken >= 2 or odd >= 3
    return junk and (bool(_FAR_RE.search(text)) or broken + odd >= 4)


async def process(db: RidesDB, notifier: Notifier, title: str, text: str,
                  posted_ts: float | None = None, history: bool = False) -> dict:
    """posted_ts — время сообщения (для истории из приложения); history — не рассылать, только в ленту."""
    groups = _groups()
    haystack = _norm(title)  # только название группы, не текст сообщения
    if groups and not any(g in haystack for g in groups):
        return {"ok": True, "skipped": "not a rides group"}
    group, sender, body = split_sender(title, text)
    # «» Переслана ; РОРИТКАМО ;» — шапка пересланного сообщения Viber (с ошибками распознавания) — не текст заявки.
    # Без неё одинаковые пересылки из разных групп ещё и склеиваются как дубли.
    body = re.sub(r"^\W*пересл\w*[^\n]*?(?:;[^;\n]*;|\n)\s*", "", body, flags=re.I).strip()
    sender, body = _fix_sender(sender, body)
    from .viber_schedule import schedule
    body = re.sub(r"[\u2066-\u2069]", "", body)
    trips = schedule(body)
    parts = [(sender, body)] if trips else split_glued(body)
    if len(parts) > 1:   # два сообщения в одном — каждое отдельно
        res = [await process(db, notifier, title, f"{n or sender}: {t}" if (n or sender) else t, posted_ts, history)
               for n, t in parts]
        return {"ok": all(r.get("ok") for r in res), "split": len(res), "items": res}
    if len(body) < 6:
        return {"ok": True, "skipped": "empty"}
    from .parsing import illegal_crossing
    if illegal_crossing(body):
        log.info("Незаконный выезд — пропускаю: %s", body[:120].replace("\n", " "))
        return {"ok": True, "skipped": "not a ride"}
    if trips:
        results = [await _store(db, notifier, group, sender, trip, posted_ts, True, scheduled=True) for trip in trips]
        return {"ok": True, "split": len(results), "items": results}
    return await _store(db, notifier, group, sender, parse_message(body), posted_ts, history)


async def _store(db, notifier, group, sender, p, posted_ts, history, *, scheduled=False):
    body = p.text
    if group_noise(body, viber=True) or ocr_ad_junk(f"{sender or ''}\n{body}", p):
        log.info("Картинка-реклама (мусор OCR): %s", body[:120].replace("\n", " "))
        return {"ok": True, "skipped": "not a ride"}
    if not p.places or p.kind not in (PASSENGER, DRIVER):
        if p.kind in (PASSENGER, DRIVER):
            log.info("Похоже на заявку, но город не распознан: %s", body[:200].replace("\n", " "))
        return {"ok": True, "skipped": "not a ride"}
    now = time.time()
    if not posted_ts or posted_ts > now + 600 or posted_ts < now - 3 * 86400:
        posted_ts = now
    post = imported_post(p, chat=f"Viber · {group}"[:80], link=None,
                           posted=datetime.fromtimestamp(posted_ts, TZ),
                           author_id=None, username=None, name=sender)
    if history and post["expires_at"] < now:
        return {"ok": True, "skipped": "expired"}
    if scheduled:
        # A timetable may be reposted every day. Deduplicate on the actual departure,
        # using save_post's unique index so failed writes can be safely retried.
        departure = datetime.fromtimestamp(post["trip_at"], TZ)
        if departure.strftime("%d.%m") != p.date:
            return {"ok": True, "skipped": "invalid date"}
        post["fingerprint"] = f"v:{p.fingerprint}:{departure.year}"
    elif await db.seen_recently(p.fingerprint, ts=posted_ts):
        return {"ok": True, "skipped": "duplicate"}
    await fill_old_phone(db, post)
    saved = await db.save_post(post)
    if not saved:
        return {"ok": True, "skipped": "duplicate"}
    if history:
        log.info("Viber история %s | %s → %s", p.kind, p.from_place, p.to_place)
        return {"ok": True, "kind": p.kind, "from": p.from_place, "to": p.to_place, "sent": 0, "history": True}
    await db.log_request(f"Viber · {group}", p, False)
    sent = await notifier.dispatch(saved)
    log.info("Viber %s | %s → %s | отправлено %d", p.kind, p.from_place, p.to_place, sent)
    return {"ok": True, "kind": p.kind, "from": p.from_place, "to": p.to_place, "sent": sent}


# Обрывок плашки Viber «Новые сообщения» вместо имени автора: «овые», «Новые», «новые сообщения»
_JUNK_SENDER_RE = re.compile(r"^\W*(?:н?овы[еяй]\w*|сообщени\w*|непрочитан\w*|new\s*messages?)\b.*$", re.I)
_NAME_LINE_RE = re.compile(r"^[A-ZА-ЯЁ][\w'’.-]*(?:\s+[A-ZА-ЯЁ][\w'’.-]*){0,2}$")


def _fix_sender(sender: str | None, body: str) -> tuple[str | None, str]:
    """Имя автора «овые», а настоящее имя — первой строкой текста: переставляем на место."""
    s = (sender or "").strip()
    if not s or not _JUNK_SENDER_RE.match(s):
        return sender, body
    first, sep, rest = body.partition("\n")
    first = first.strip()
    if sep and rest.strip() and len(first) <= 40 and _NAME_LINE_RE.match(first) \
            and not re.search(r"\d", first) and not find_places(first):
        return first, rest.strip()
    return None, body


_PLACEHOLDER_RE = re.compile(r"^%\w+(\(\))?$")  # переменная Tasker, которую не подставили


def _clean(v) -> str:
    s = str(v if v is not None else "").strip()
    return "" if _PLACEHOLDER_RE.match(s) else s


def conversation_messages(raw: str) -> tuple[str | None, list[str]]:
    """%anconversation из AutoNotification (JSON переписки Viber) → (название чата, ["Автор: текст", …])."""
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return None, []
    title: str | None = None
    out: list[str] = []

    def name_of(x):
        if isinstance(x, dict):
            x = x.get("name") or x.get("title")
        return x.strip() if isinstance(x, str) and x.strip() else None

    def walk(o):
        nonlocal title
        if isinstance(o, dict):
            for k in ("conversationTitle", "conversation_title", "title"):
                if title is None and isinstance(o.get(k), str) and o[k].strip():
                    title = o[k].strip()
            txt = o.get("text") or o.get("message")
            if isinstance(txt, str) and txt.strip():
                sender = name_of(o.get("sender")) or name_of(o.get("person")) or name_of(o.get("senderName"))
                line = f"{sender}: {txt.strip()}" if sender else txt.strip()
                if line not in out:
                    out.append(line)
            for v in o.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return title, out


def _is_summary(text: str) -> bool:
    low = text.strip().lower()
    return (low.startswith(("новые сообщения", "new messages", "mesaje noi"))
            or bool(re.fullmatch(r"\d+\s+(новых|новое|новые)?\s*сообщ\w*.*", low)))


def _split_messages(raw: str) -> list[str]:
    """Строки сводки Viber: каждое «Автор: текст» — отдельное сообщение; строки без автора
    приклеиваются к предыдущему (многострочные заявки)."""
    out: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or _is_summary(line):
            continue
        if _SENDER_RE.match(line) or not out:
            out.append(line)
        else:
            out[-1] += "\n" + line
    return out


def make_app(db: RidesDB, notifier: Notifier) -> web.Application:
    key = os.environ.get("INGEST_KEY", "").strip()

    async def ingest(request: web.Request):
        if not key:
            return web.json_response({"ok": False, "error": "INGEST_KEY not set"}, status=503)
        given = request.query.get("key") or request.headers.get("X-Key", "")
        if not hmac.compare_digest(given, key):
            return web.json_response({"ok": False, "error": "bad key"}, status=403)
        data: dict = dict(request.query)
        if request.can_read_body:
            body = await request.text()
            if "form" in (request.content_type or ""):
                data.update(dict(await request.post()))
            elif body.strip():
                try:
                    obj = json.loads(body)
                except ValueError:
                    obj = None
                if isinstance(obj, dict) and any(k in obj for k in ("title", "text", "lines", "big")):
                    data.update(obj)
                else:
                    data.setdefault("conv", body)  # тело = %anconversation
        data = {k: _clean(v) for k, v in data.items()}  # JSON-числа и bool тоже станут строками
        title = data.get("title") or data.get("notification_title") or ""
        text = data.get("text") or data.get("notification") or data.get("message") or ""
        # Viber сворачивает сообщения группы в сводку «Новые сообщения в …». Сами сообщения —
        # в переписке (conv = %anconversation) или в строках текста (lines/big). Берём каждое.
        conv_title, conv_msgs = conversation_messages(data["conv"]) if data.get("conv") else (None, [])
        if conv_title and (not title or _is_summary(title)):
            title = conv_title
        extra = "\n".join(data.get(k) or "" for k in ("lines", "big", "bigtext", "text_lines", "ticker"))
        raw = {k: v[:700 if k == "conv" else 120] for k, v in data.items() if k != "key" and v}
        messages = conv_msgs or [m for m in _split_messages(extra) if m] or [text]
        results = []
        for body in messages:
            if _is_summary(body):
                result = {"ok": True, "skipped": "summary"}
            else:
                try:
                    try:
                        posted_ts = float(data.get("ts") or 0) or None
                    except ValueError:
                        posted_ts = None
                    result = await process(db, notifier, title, body, posted_ts=posted_ts,
                                           history=data.get("history") in ("1", "true", "True"))
                except Exception as e:  # noqa: BLE001
                    log.exception("ingest")
                    result = {"ok": False, "error": str(e)}
            RECENT.append((time.time(), title[:80], body[:160], result, raw))
            log.info("ingest | %s | %s | %s", title[:60], body[:80].replace("\n", " "), result)
            results.append(result)
        ok = all(r.get("ok") for r in results)
        return web.json_response(results[0] if len(results) == 1 else {"ok": ok, "items": results},
                                 status=200 if ok else 500)

    async def health(_request):
        return web.Response(text="ok")

    app = web.Application(client_max_size=15 * 1024 * 1024)   # фото машины с телефона бывают 3–8 МБ
    from .api import make_api
    make_api(app, db)                       # лента для приложения Taxi Radar
    from .webapp import make_webapp
    make_webapp(app, db, notifier)          # Mini App «Попутчики» в Telegram: /app
    app.router.add_post("/ingest", ingest)
    app.router.add_get("/ingest", ingest)   # некоторые приложения умеют только GET
    app.router.add_get("/", health)
    return app


async def run_server(db: RidesDB, notifier: Notifier):
    port = int(os.environ.get("PORT", "8080"))
    runner = web.AppRunner(make_app(db, notifier))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    log.info("Приём заявок с телефона: порт %d, /ingest %s", port,
             "включён" if os.environ.get("INGEST_KEY") else "ВЫКЛЮЧЕН (нет INGEST_KEY)")
