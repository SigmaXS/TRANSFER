"""Mini App «Попутчики» в Telegram: страница /app и её API /app/api/*.

Вход — по подписи Telegram (initData в заголовке X-Init-Data), без паролей.
Перевозчики (см. carrier.py) в Mini App не показываются.
"""
import hashlib
import hmac
import html
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

from .api import _item, _phone, _spec
from .carrier import is_carrier
from .db import DRIVER_ROLE, PASSENGER_ROLE, RidesDB, parse_windows
from .filters import ROUTE, Filter, matches, rank
from .search_feed import prepare_feed, sort_key, phone_key
from .parsing import DRIVER, PASSENGER, parse_message
from .group_quality import group_noise
from .places import COORDS, PLACES, POPULAR, REGION_PLACES, RO_NAMES, resolve_place
from .group_phone import imported_post
from .posts import format_post, post_from_bot, post_to_parsed, viber_links
from .timeparse import TZ, ago, trip_label, trip_window

log_ = logging.getLogger("rides.webapp")

PAGE = Path(__file__).with_name("webapp") / "index.html"
GO_PAGE = Path(__file__).with_name("webapp") / "go.html"     # звонок / Viber во внешнем браузере
TOKEN = os.environ.get("BOT_TOKEN", "").strip()
BOT_USERNAME = os.environ.get("BOT_USERNAME", "MI_transferBot").lstrip("@")
CHANNEL = os.environ.get("RIDES_CHANNEL", "").strip()          # свой канал/группа: бот выкладывает туда заявки
TRIAL_DAYS = int(os.environ.get("RIDES_TRIAL_DAYS", "7"))
PAYMENT_TEXT = os.environ.get("RIDES_PAYMENT_TEXT", "Для продления доступа напишите администратору.")
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_CHAT_ID", "1657186014").replace(" ", "").split(",") if x}
MAX_ACTIVE_POSTS = 5
MIN_RESULTS = 5

# Группы Telegram для кнопки «Вступить» (название → ссылка)
TG_GROUPS = [
    ("Попутчики Приднестровья", "https://t.me/poputchik_pmr"),
    ("Попутчики Приднестровье", "https://t.me/poputchiki_pmr"),
    ("Попутчики Молдова/ПМР/Украина", "https://t.me/poputchiki_md_pmr_ua"),
]
VIBER_NAMES = {"попутчики_md": "Попутчики_MD", "попутчики молдова/пмр/украина": "Попутчики Молдова/ПМР/Украина",
               "попутчики приднестровье": "Попутчики Приднестровье", "по пути на юг молдовы": "По пути на юг Молдовы"}


def check_init_data(init_data: str) -> dict | None:
    """Проверка подписи Telegram WebApp. Возвращает user или None."""
    if not init_data or not TOKEN:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    given = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not given or not hmac.compare_digest(calc, given):
        return None
    if time.time() - int(pairs.get("auth_date") or 0) > 7 * 86400:
        return None
    try:
        return json.loads(pairs.get("user") or "{}") or None
    except ValueError:
        return None



def _tg_links(p: dict) -> dict:
    """Ссылка на само сообщение в Telegram и на группу (вступить).
    Открытая группа: t.me/имя/123 — сообщение открывается у всех.
    Закрытая: t.me/c/…/123 — только у участников, поэтому даём и «Вступить» (если знаем приглашение)."""
    link = p.get("link") or ""
    if p.get("source") != "group" or not link.startswith("https://t.me/"):
        return {"msg_link": None, "private": False, "join": None}
    if link.startswith("https://t.me/c/"):
        chat = (p.get("chat") or "").lower().replace("ё", "е")
        join = next((u for n, u in TG_GROUPS if n.lower().replace("ё", "е") in chat or chat in n.lower()), None)
        return {"msg_link": link, "private": True, "join": join}
    return {"msg_link": link, "private": False, "join": link.rsplit("/", 1)[0]}


# «Часто ездит»: сколько поездок за 30 дней было с этого номера (кэш на час)
FREQ_STAR = 10
_freq: dict = {"at": 0.0, "map": {}, "all": {}}
OFTEN_TRIPS = 5    # «часто ездит» для блока прошедших: столько поездок за 30 дней с одного номера


def _phone_key(ph: str | None) -> str | None:
    d = re.sub(r"\D", "", ph or "")
    return d[-8:] if len(d) >= 7 else None


async def refresh_freq(db: RidesDB) -> None:
    if time.time() - _freq["at"] < 3600:
        return
    _freq["at"] = time.time()
    trips: dict[str, set] = {}
    try:
        for p in await db.posts_for_stats(30):
            key = _phone_key(_phone(p))
            if key:   # одна поездка = день + маршрут (одно объявление в трёх группах — одна поездка)
                trips.setdefault(key, set()).add(
                    (datetime.fromtimestamp(p["ts"], TZ).date(), p.get("from_place"), p.get("to_place")))
        _freq["map"] = {k: len(v) for k, v in trips.items() if len(v) >= FREQ_STAR}
        _freq["all"] = {k: len(v) for k, v in trips.items()}
    except Exception as e:  # noqa: BLE001 — значок не критичен
        log_.warning("Частота поездок: %s", e)


def _badge(p: dict) -> dict | None:
    n = _freq["map"].get(_phone_key(_phone(p)) or "")
    if not n:
        return None
    return {"icon": "⭐", "text": f"часто ездит · {n} поездок за месяц", "kind": "star"}


def _repair_clock(p: dict) -> dict:
    """Recover missed clock digits from already imported posts without rewriting the DB."""
    text = p.get("text") or ""
    if (p.get("source") != "group" or p.get("edited") or not p.get("ts")
            or not re.search(r"\u20e3|\d[ \t]+[:.,]|[:.,][ \t]+\d{2}", text)
            or text.count("выезд") > 1):
        return p
    from .viber_schedule import blocks
    if any(blocks(text)):
        return p
    parsed = parse_message(text)
    if not parsed.time:
        return p
    posted = datetime.fromtimestamp(p["ts"], TZ)
    trip, expires, timed = trip_window(parsed.when, parsed.date, parsed.time, posted,
                                       parsed.in_min, parsed.date_to, parsed.part)
    return {**p, "trip_at": trip, "expires_at": expires, "has_time": timed, "_clock_checked": True}


def _card(p: dict, stale: bool = False) -> dict:
    if not p.get("_clock_checked"):
        p = _repair_clock(p)
    it = _item(p)
    it["badge"] = _badge(p)
    if p.get("ts") and not p.get("has_time") and it["when"] == "сейчас" and not stale:
        posted = datetime.fromtimestamp(p["ts"], TZ)
        day = "сегодня" if posted.date() == datetime.now(TZ).date() else posted.strftime("%d.%m")
        label = "получено" if (p.get("chat") or "").startswith("Viber ·") else "написано"
        it["when"] = f"{label} {day} в {posted:%H:%M}"
    it.update(_tg_links(p))
    it.update({
        "id": p.get("id"),
        "ago": ago(p["ts"]) if p.get("ts") else "",
        "stale": stale,
        "has_time": bool(p.get("has_time")),
        "time": datetime.fromtimestamp(p["trip_at"], TZ).strftime("%H:%M") if p.get("has_time") else None,
        "source_label": p.get("chat") or ("Попутчики · бот" if p.get("source") == "bot" else "сайт"),
        "own": False,
        "edited": bool(p.get("edited")),
        "day": datetime.fromtimestamp(p["trip_at"], TZ).date().isoformat() if p.get("trip_at") else None,
    })
    return it


def _groups() -> dict:
    seen, viber = set(), []
    for name, url in viber_links():
        if name in seen:
            continue
        seen.add(name)
        viber.append({"name": VIBER_NAMES.get(name, name[:1].upper() + name[1:]), "url": url})
    return {"viber": viber, "telegram": [{"name": n, "url": u} for n, u in TG_GROUPS]}


ONLINE: dict[int, float] = {}          # кто сейчас в Mini App: user_id → когда последний раз был запрос
CLIENT_EVENTS = {"call", "viber", "write", "message", "group", "share_viber", "share_tg", "copy", "detail", "join",
                 "whatsapp", "tgphone"}


async def publish_post(db: RidesDB, notifier, user: dict, b: dict) -> tuple[dict, int]:
    """Разместить заявку от имени человека (Mini App и авторазмещение). ValueError — понятная ошибка."""
    kind = DRIVER if b.get("kind") == DRIVER else PASSENGER
    frm = resolve_place(b.get("from") or "") or (b.get("from") or "").strip()
    to = resolve_place(b.get("to") or "") or (b.get("to") or "").strip()
    if not frm or not to:
        raise ValueError("Укажите откуда и куда")
    if len(await db.my_posts(user["id"])) >= MAX_ACTIVE_POSTS:
        raise ValueError(f"Не больше {MAX_ACTIVE_POSTS} активных объявлений")
    day = b.get("day") or "today"
    when, date_str = {"today": ("сегодня", None), "tomorrow": ("завтра", None)}.get(day, (None, None))
    if when is None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        date_str = f"{int(day[8:10])}.{int(day[5:7])}"
    t = (b.get("time") or "").strip()
    time_str = t if re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t) else None
    try:
        count = max(1, min(8, int(b.get("count") or 1)))
    except ValueError:
        count = 1
    phone = re.sub(r"[^\d+ ]", "", b.get("phone") or "").strip()[:20] or None
    comment = (b.get("comment") or "").strip()[:300] or None
    name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)
    post = await db.save_post(post_from_bot(
        kind=kind, from_place=frm, to_place=to, when=when, date=date_str, time_str=time_str, count=count,
        comment=comment, user_id=user["id"], username=user.get("username"), name=name, phone=phone))
    pretty = (b.get("text") or "").strip()[:1500]
    if pretty:
        await db.pool.execute("UPDATE ride_posts SET text=$2 WHERE id=$1", post["id"], pretty)
        post["text"] = pretty
    sent = await notifier.dispatch(post)
    try:
        await db.log_event(user["id"], "publish", {"kind": kind, "from": frm, "to": to, "sent": sent,
                                                   "auto": bool(b.get("auto"))})
    except Exception:  # noqa: BLE001
        pass
    if CHANNEL:
        try:
            await notifier.bot.send_message(CHANNEL, format_post(post), parse_mode="HTML",
                                            disable_web_page_preview=True)
        except Exception as e:  # noqa: BLE001
            log_.warning("Канал %s: %s", CHANNEL, e)
    # Автор сам получит встречные объявления по этому маршруту
    want = DRIVER if kind == PASSENGER else PASSENGER
    if not any(r["want"] == want and r["from_place"] == frm and r["to_place"] == to
               for r in await db.filter_rows(user["id"])):
        await db.add_filter(user["id"], Filter(ROUTE, frm, to, both_ways=False), want)
    return post, sent


_DATE_IN_TEXT = re.compile(r"^((?:🚗 ЕДУ|🙋 ИЩУ МАШИНУ) )(?:СЕГОДНЯ|ЗАВТРА|В [А-Я]{2}) \d{1,2}\.\d{2}", re.M)


CHAT_LABEL = "Чат Попутчиков"
_ONLY_PHONE_RE = re.compile(r"^[\s+()\d-]{7,20}$")


async def chat_to_post(db: RidesDB, notifier, msg: dict, username: str | None = None, notify: bool = True) -> dict | None:
    """Сообщение из общего чата — в ленту, если это заявка («Еду завтра из Комрата в Кишинёв, 3 места»).
    Отдельное сообщение с одним номером — дописываем его к последней заявке этого человека из чата."""
    text = (msg.get("text") or "").strip()
    uid = msg["user_id"]
    if _ONLY_PHONE_RE.match(text) and len(re.sub(r"\D", "", text)) >= 8:
        ph = re.sub(r"[^\d+]", "", text)[:20]
        await db.pool.execute(
            "UPDATE ride_posts SET phone=$1 WHERE author_id=$2 AND fingerprint LIKE 'c:%' AND phone IS NULL"
            " AND ts > $3 AND ts <= $4", ph, uid, msg["ts"] - 1800, msg["ts"])
        return None
    p = parse_message(text)
    if not p.places or p.kind not in (PASSENGER, DRIVER):
        return None
    post = imported_post(p, chat=CHAT_LABEL, link=None, posted=datetime.fromtimestamp(msg["ts"], TZ),
                           author_id=uid, username=username, name=msg.get("name"))
    post["fingerprint"] = f"c:{msg['id']}"
    if post["expires_at"] < time.time():
        return None
    if not _phone(post):   # номера в тексте нет — берём из профиля, если человек его указал
        row = await db.user_row(uid) or {}
        prof = row.get("profile")
        prof = (json.loads(prof) if isinstance(prof, str) else prof) or {}
        post["phone"] = (prof.get("phone") or "").strip() or None
        post["author_username"] = post["author_username"] or row.get("username")
    if await db.seen_recently(p.fingerprint, ts=msg["ts"]):
        return None   # то же самое уже пришло из группы
    saved = await db.save_post(post)
    if not saved:
        return None
    await db.log_request(CHAT_LABEL, p, False)
    if notify:
        try:
            await notifier.dispatch(saved)
        except Exception:  # noqa: BLE001
            log_.exception("чат → лента: рассылка")
    log_.info("Чат → лента %s | %s → %s", p.kind, p.from_place, p.to_place)
    return saved


async def chat_backfill(db: RidesDB, notifier) -> None:
    """При запуске: заявки, написанные в чат за 3 дня, — в ленту (повторно не добавятся: fingerprint c:<id>)."""
    try:
        for m in await db.chat_messages(days=3):
            await chat_to_post(db, notifier, m)
    except Exception:  # noqa: BLE001
        log_.exception("чат → лента: разбор старых сообщений")


def _redate(text: str | None, now: datetime) -> str:
    """«🚗 ЕДУ ЗАВТРА 23.11» → «🚗 ЕДУ СЕГОДНЯ 24.11» для авторазмещения."""
    return _DATE_IN_TEXT.sub(lambda m: f"{m.group(1)}СЕГОДНЯ {now:%d.%m}", text or "")


async def autopost_loop(db: RidesDB, notifier) -> None:
    """Раз в минуту: чьё авторазмещение наступило (время и день недели) — разместить заявку на сегодня
    и написать человеку с кнопкой «Сегодня не еду»."""
    import asyncio
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
    from .posts import WEBAPP_URL
    while True:
        await asyncio.sleep(60)
        try:
            now = datetime.now(TZ)
            today, hm = now.date().isoformat(), now.strftime("%H:%M")
            for a in await db.all_autoposts():
                if a["last_date"] == today or str(now.isoweekday()) not in (a["days"] or "") or hm < (a["at"] or "99"):
                    continue
                start = datetime.combine(now.date(), datetime.strptime(a["at"], "%H:%M").time(), TZ)
                if now - start > timedelta(hours=2):   # сервер лежал — поздно размещать на сегодня
                    await db.autopost_done(a["id"], today, None)
                    continue
                d = a["data"] or {}
                user = {"id": a["user_id"], "first_name": d.get("name") or "", "username": d.get("username")}
                try:
                    post, sent = await publish_post(db, notifier, user, {**d, "day": "today", "auto": True,
                                                                         "text": _redate(d.get("text"), now)})
                except ValueError as e:
                    await db.autopost_done(a["id"], today, None)
                    log_.info("Авторазмещение %s: %s", a["id"], e)
                    continue
                await db.autopost_done(a["id"], today, post["id"])
                route = f"{post['from_place']} → {post['to_place']}"
                when = f"сегодня в {d['time']}" if d.get("time") else "сегодня"
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🙅 Сегодня не еду", callback_data=f"auto:skip:{post['id']}")],
                    [InlineKeyboardButton(text="🚕 Открыть", web_app=WebAppInfo(url=WEBAPP_URL))]])
                try:
                    await notifier.bot.send_message(
                        a["user_id"], f"🔁 <b>Заявка размещена автоматически</b>\n{html.escape(route)} · {when}"
                        + (f"\nУже отправлено: {sent}" if sent else "")
                        + "\n\nНе едете сегодня — нажмите «Сегодня не еду», заявка снимется.",
                        parse_mode="HTML", reply_markup=kb)
                except Exception as e:  # noqa: BLE001
                    log_.warning("Авторазмещение %s: %s", a["user_id"], e)
        except Exception as e:  # noqa: BLE001
            log_.warning("Авторазмещение: %s", e)


async def feedback_loop(db: RidesDB, notifier) -> None:
    """Раз в 10 минут: у кого поездка прошла 3+ часа назад — спросить «нашли?» (днём, 9:00–21:00)."""
    import asyncio
    from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup
    while True:
        await asyncio.sleep(600)
        try:
            if not 9 <= datetime.now(TZ).hour < 21:
                continue
            for p in await db.feedback_due(time.time()):
                await db.feedback_asked(p)    # спрашиваем один раз, даже если не дошло
                route = html.escape(f"{p.get('from_place') or '?'} → {p.get('to_place') or '?'}")
                drv = p["kind"] == DRIVER
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [B(text="✅ Да, через Попутчиков", callback_data=f"fb:{p['id']}:here")],
                    [B(text="🔁 Да, но в другом месте", callback_data=f"fb:{p['id']}:else")],
                    [B(text="😕 Не нашёл", callback_data=f"fb:{p['id']}:none"),
                     B(text="🚫 Не поехал", callback_data=f"fb:{p['id']}:skip")]])
                try:
                    await notifier.bot.send_message(
                        p["author_id"], f"👋 Как прошла поездка <b>{route}</b>?\n\n"
                        + ("Нашли пассажиров?" if drv else "Нашли машину?"), parse_mode="HTML", reply_markup=kb)
                except Exception as e:  # noqa: BLE001 — заблокировал бота
                    log_.info("Отзыв %s: %s", p["author_id"], e)
                await asyncio.sleep(0.1)
        except Exception as e:  # noqa: BLE001
            log_.warning("Отзывы: %s", e)


async def send_poll(db: RidesDB, notifier, poll_id: int, question: str, options: list[str], targets: list[int]):
    """Рассылка опроса в чат бота: не быстрее ~20 сообщений в секунду (лимит Telegram)."""
    import asyncio
    sent = failed = 0
    for i, uid in enumerate(targets):
        try:
            m = await notifier.bot.send_poll(uid, question=question, options=options, is_anonymous=False)
            await db.poll_msg(m.poll.id, poll_id, uid)
            sent += 1
        except Exception:  # noqa: BLE001 — заблокировал бота / не писал ему
            failed += 1
        if i % 20 == 19:
            await db.poll_progress(poll_id, sent, failed)
        await asyncio.sleep(0.05)
    await db.poll_progress(poll_id, sent, failed, True)


WATCHER = None   # читатель Telegram-групп (bot.py ставит) — для экрана «Источники»


def make_webapp(app: web.Application, db: RidesDB, notifier) -> None:
    async def log(user_id, type_, data=None):
        try:
            await db.log_event(user_id, type_, data)
        except Exception as e:  # noqa: BLE001 — учёт не должен ломать приложение
            log_.warning("event %s: %s", type_, e)

    async def page(_request):
        return web.FileResponse(PAGE, headers={"Cache-Control": "no-cache"})

    async def auth(request) -> dict:
        user = check_init_data(request.headers.get("X-Init-Data", ""))
        if not user or not user.get("id"):
            raise web.HTTPUnauthorized(text='{"error":"auth"}', content_type="application/json")
        await db.ensure_user(user["id"], user.get("username"), TRIAL_DAYS)
        ONLINE[user["id"]] = time.time()
        return user

    async def body(request) -> dict:
        try:
            return await request.json()
        except ValueError:
            return {}

    async def me(request):
        user = await auth(request)
        await log(user["id"], "open")
        row = await db.user_row(user["id"])
        u = await db.get_user(user["id"])
        filters = [{"id": r["id"], "kind": r["kind"], "from": r["from_place"], "to": r["to_place"],
                    "both": r["both_ways"], "want": r["want"], "enabled": r.get("enabled") is not False,
                    "time_from": r.get("time_from"), "time_to": r.get("time_to"),
                    "title": Filter(r["kind"], r["from_place"], r["to_place"], r["both_ways"]).title()}
                   for r in await db.filter_rows(user["id"])]
        return web.json_response({
            "id": user["id"], "name": user.get("first_name") or "", "role": u.role,
            "has_access": u.has_access(), "access_until": u.access_until(), "active": u.active,
            "quiet": bool(row.get("quiet")), "parcels": not row.get("no_parcels"), "quiet_from": row.get("quiet_from") or "23:00",
            "quiet_to": row.get("quiet_to") or "07:00",
            "windows": [list(w) for w in parse_windows(row.get("windows"))],
            "profile": (json.loads(row["profile"]) if isinstance(row.get("profile"), str) else row.get("profile")) or {},
            "payment_text": PAYMENT_TEXT, "filters": filters,
            "groups": _groups(), "bot": BOT_USERNAME, "channel": CHANNEL or None,
            "is_admin": user["id"] in ADMIN_IDS,
            "can_write": await db.can_write(user["id"]),
        })

    async def places(_request):
        return web.json_response({"popular": POPULAR, "all": sorted(PLACES), "coords": COORDS,
                                  "ro": {k: v for k, v in RO_NAMES.items() if k in PLACES}, "regions": list(REGION_PLACES)})

    async def set_role(request):
        user = await auth(request)
        role = (await body(request)).get("role")
        if role in (DRIVER_ROLE, PASSENGER_ROLE):
            await db.set_role(user["id"], role)
        return web.json_response({"ok": True})

    async def rides(request):
        user = await auth(request)
        q = request.query
        kind = PASSENGER if q.get("kind") == "passenger" else DRIVER
        frm, to = _spec(q.get("from")), _spec(q.get("to"))
        f = Filter(ROUTE, frm, to, both_ways=True) if (frm or to) else None
        day = q.get("day", "all")
        await refresh_freq(db)
        clock = datetime.now(TZ)
        midnight = clock.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        base = [p for p in await db.search_posts(kind, midnight)
                if not is_carrier(p) and (f is None or matches(f, post_to_parsed(p)))]
        if f is not None and f.from_place and f.to_place:
            # Обратное направление в списке не показываем — и в счётчиках чипов не считаем,
            # иначе «Все дни 11», а в списке 2
            base = [p for p in base if rank(f, post_to_parsed(p)) not in (2, 3)]
        base = [_repair_clock(p) for p in base
                if not ((p.get("chat") or "").startswith("Viber ·") and group_noise(p.get("text"), viber=True))]
        base = prepare_feed(base, clock, _phone)
        counts = {"all": 0}
        posts = []
        for p in base:
            key = p["_day"]
            if p["_section"] in ("upcoming", "future"):
                counts[key] = counts.get(key, 0) + 1
                counts["all"] += 1
            if day in ("all", key, datetime.fromtimestamp(p["trip_at"], TZ).date().isoformat()):
                posts.append(p)
        posts.sort(key=sort_key)
        items = [_card(p) for p in posts]
        for it, p in zip(items, posts):
            it.update(section=p["_section"], day_key=p["_day"])
            it["own"] = p.get("author_id") == user["id"]
        # Прошедшие объявления тех, кто ездит здесь часто (5+ поездок за месяц с одного номера) —
        # отдельным свёрнутым блоком «Сейчас не едут, но часто ездят»
        if f is not None and f.from_place and f.to_place and day in ("all", "today"):
            seen = {phone_key(it.get("phone")) for it in items if it.get("phone")}
            added = 0
            for p in await db.recent_posts(kind):
                if p["trip_at"] >= midnight or is_carrier(p) or rank(f, post_to_parsed(p)) > 1:
                    continue
                ph = _phone(p)
                if not ph or phone_key(ph) in seen or _freq["all"].get(_phone_key(ph) or "", 0) < OFTEN_TRIPS:
                    continue
                seen.add(phone_key(ph))
                it = _card(p, stale=True)
                it["last"] = trip_label(p["trip_at"], p["has_time"], p.get("when_label"))
                it["trips"] = _freq["all"].get(_phone_key(ph) or "", 0)
                items.append(it)
                added += 1
                if added >= 8:
                    break
        found = sum(it.get("section") in ("upcoming", "future") for it in items)
        if not q.get("refresh"):
            await log(user["id"], "search", {"mode": kind, "from": frm or "", "to": to or "", "day": day,
                                              "found": found})
        change = min(clock.timestamp() + 300,
                     (clock.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp())
        for p in posts:
            if p["_section"] == "upcoming":
                end = (p["trip_at"] // 60 + 1) * 60 if p["has_time"] else p["ts"] + 1800
                change = min(change, end, p["expires_at"])
        return web.json_response({"total": found, "items": items, "from": frm, "to": to, "counts": counts,
                                  "refresh_in": max(1, change - clock.timestamp())})

    async def one(request):
        await auth(request)
        try:
            p = await db.get_post(int(request.query.get("id", "0")))
        except ValueError:
            p = None
        if not p:
            raise web.HTTPNotFound(text='{"error":"not found"}', content_type="application/json")
        return web.json_response({"item": _card(p, stale=p["expires_at"] < time.time())})

    async def add_filter(request):
        user = await auth(request)
        b = await body(request)
        frm, to = _spec(b.get("from")), _spec(b.get("to"))
        want = PASSENGER if b.get("want") == PASSENGER else DRIVER
        if not frm or not to or frm.casefold() == to.casefold():
            return web.json_response({"ok": False, "error": "Укажите два разных города"}, status=400)
        for r in await db.filter_rows(user["id"]):
            if r["want"] == want and ((r["from_place"], r["to_place"]) == (frm, to)
                    or (r["both_ways"] and (r["from_place"], r["to_place"]) == (to, frm))):
                await db.set_filter_enabled(user["id"], r["id"], True)
                return web.json_response({"ok": True, "id": r["id"]})
        await db.add_filter(user["id"], Filter(ROUTE, frm, to, both_ways=bool(b.get("both", True))), want)
        await log(user["id"], "route_add", {"from": frm or "", "to": to or "", "want": want})
        return web.json_response({"ok": True})

    async def edit_filter(request):
        user = await auth(request)
        fid = int(request.match_info["id"])
        if request.method == "DELETE":
            await db.delete_filter(user["id"], fid)
        else:
            b = await body(request)
            if "enabled" in b:
                await db.set_filter_enabled(user["id"], fid, bool(b.get("enabled")))
            if "time_from" in b:   # окно времени поездки; пусто — любое время
                hm = re.compile(r"([01]?\d|2[0-3]):[0-5]\d")
                tf, tt = str(b.get("time_from") or ""), str(b.get("time_to") or "")
                ok = hm.fullmatch(tf) and hm.fullmatch(tt)
                await db.set_filter_time(user["id"], fid, tf if ok else None, tt if ok else None)
        return web.json_response({"ok": True})

    async def settings(request):
        user = await auth(request)
        b = await body(request)
        if "active" in b:
            await db.set_active(user["id"], bool(b["active"]))
        if b.get("write_ok"):   # разрешил боту писать (кнопка «Разрешить» в Mini App)
            await db.set_write_ok(user["id"])
        if "quiet" in b:
            await db.set_quiet(user["id"], bool(b["quiet"]))
        if "parcels" in b:
            await db.set_parcels(user["id"], bool(b["parcels"]))
        hm = re.compile(r"([01]?\d|2[0-3]):[0-5]\d")
        if hm.fullmatch(str(b.get("quiet_from", ""))) and hm.fullmatch(str(b.get("quiet_to", ""))):
            await db.set_quiet_hours(user["id"], b["quiet_from"], b["quiet_to"])
        if isinstance(b.get("windows"), list):   # до двух окон «когда присылать»; [] — сразу
            ws = [(str(w[0]), str(w[1])) for w in b["windows"][:2]
                  if isinstance(w, list) and len(w) == 2 and hm.fullmatch(str(w[0])) and hm.fullmatch(str(w[1]))
                  and str(w[0]) != str(w[1])]
            await db.set_windows(user["id"], ws)
        return web.json_response({"ok": True})

    async def publish(request):
        user = await auth(request)
        try:
            post, sent = await publish_post(db, notifier, user, await body(request))
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        return web.json_response({"ok": True, "sent": sent, "item": _card(post)})

    async def event(request):
        """События из страницы: позвонил, написал, открыл сообщение, отправил в группы…"""
        user = await auth(request)
        b = await body(request)
        if b.get("type") in CLIENT_EVENTS:
            data = {k: str(v)[:80] for k, v in (b.get("data") or {}).items()}
            await log(user["id"], b["type"], data)
        return web.json_response({"ok": True})

    async def admin(request):
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden(text='{"error":"admin only"}', content_type="application/json")
        now = time.time()
        day_start = datetime.combine(datetime.now(TZ).date(), datetime.min.time(), TZ).timestamp()
        period = request.query.get("period", "day")
        span = {"day": 1, "week": 7, "month": 30}.get(period, 1)
        since = day_start - (span - 1) * 86400   # сегодня; 7 дней — с полуночи 6 дней назад; 30 — так же
        stats = await db.admin_stats(day_start, since, max(14, span))
        stats["period"] = period
        stats["online"] = sum(1 for t in ONLINE.values() if now - t < 180)
        stats["registered"] = [{"id": r["user_id"], "username": r["username"], "role": r["role"],
                                "at": r["profile_at"] or r["created_at"], "posts": r["posts"], **(r["profile"] or {})}
                               for r in await db.registered()]
        return web.json_response(stats)

    async def reset(request):
        """«Сбросить всё»: удалить все маршруты уведомлений, включить уведомления, присылать сразу."""
        user = await auth(request)
        for r in await db.filter_rows(user["id"]):
            await db.delete_filter(user["id"], r["id"])
        await db.set_active(user["id"], True)
        await db.set_quiet(user["id"], False)
        await db.set_windows(user["id"], [])
        return web.json_response({"ok": True})

    async def profile(request):
        """Данные для готовых заявок: подставляются в «Разместить»."""
        user = await auth(request)
        b = await body(request)
        txt = lambda k, n=60: str(b.get(k) or "").strip()[:n]  # noqa: E731
        prof = {"name": txt("name", 40), "phone": re.sub(r"[^\d+ ]", "", txt("phone", 20)).strip(),
                "viber": bool(b.get("viber")), "whatsapp": bool(b.get("whatsapp")), "telegram": bool(b.get("telegram")),
                "car": txt("car"), "pickup": txt("pickup"), "parcels": bool(b.get("parcels"))}
        await db.set_profile(user["id"], prof)
        await log(user["id"], "profile", {"phone": bool(prof["phone"])})
        return web.json_response({"ok": True, "profile": prof})

    async def my(request):
        user = await auth(request)
        autos = await db.autoposts(user["id"])
        key = lambda d: (d.get("kind"), d.get("from"), d.get("to"))  # noqa: E731
        items = []
        for p in await db.my_posts(user["id"]):
            it = _card(p)
            a = next((a for a in autos if p["id"] in (a["post_id"], a["last_post"])
                      or key(a["data"] or {}) == (p["kind"], p["from_place"], p["to_place"])), None)
            it["auto"] = a["id"] if a else None
            items.append(it)
        return web.json_response({"items": items, "autos": [
            {"id": a["id"], "post_id": a["post_id"], "at": a["at"], "days": a["days"], "enabled": a["enabled"],
             "kind": (a["data"] or {}).get("kind"), "from": (a["data"] or {}).get("from"),
             "to": (a["data"] or {}).get("to"), "time": (a["data"] or {}).get("time")} for a in autos]})

    async def auto(request):
        """Авторазмещение заявки: каждый выбранный день в выбранное время."""
        user = await auth(request)
        if request.method == "DELETE":
            await db.del_autopost(user["id"], int(request.match_info["id"]))
            return web.json_response({"ok": True})
        b = await body(request)
        at = str(b.get("at") or "")
        days = "".join(sorted(set(re.sub(r"[^1-7]", "", str(b.get("days") or "")))))
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at) or not days:
            return web.json_response({"ok": False, "error": "Укажите время и дни"}, status=400)
        try:
            p = await db.get_post(int(b.get("post_id") or 0))
        except (TypeError, ValueError):
            p = None
        if not p or p.get("author_id") != user["id"] or p.get("source") != "bot":
            return web.json_response({"ok": False, "error": "Заявка не найдена"}, status=404)
        trip = datetime.fromtimestamp(p["trip_at"], TZ)
        data = {"kind": p["kind"], "from": p["from_place"], "to": p["to_place"],
                "time": trip.strftime("%H:%M") if p.get("has_time") else "",
                "count": p.get("seats") or p.get("people") or 1, "phone": p.get("phone") or "",
                "comment": p.get("comment") or "", "text": p.get("text") or "",
                "name": p.get("author_name") or user.get("first_name") or "", "username": user.get("username")}
        await db.set_autopost(user["id"], p["id"], data, at, days, b.get("enabled", True) is not False)
        await log(user["id"], "auto", {"at": at, "days": days})
        return web.json_response({"ok": True})

    async def admin_polls(request):
        """Админ: опросы с результатами и отзывы после поездок."""
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden(text='{"error":"admin only"}', content_type="application/json")
        return web.json_response({"polls": await db.polls(), "feedback": await db.feedback_stats(),
                                  "audience": {a: len(await db.poll_targets(a)) for a in ("all", "driver", "passenger")}})

    async def admin_poll_new(request):
        """Админ: создать опрос и разослать в чат бота (audience: all / driver / passenger / me — проверить на себе)."""
        import asyncio
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden(text='{"error":"admin only"}', content_type="application/json")
        b = await body(request)
        q = str(b.get("question") or "").strip()[:300]
        opts = [str(o).strip()[:100] for o in (b.get("options") or []) if str(o).strip()][:10]
        aud = b.get("audience") if b.get("audience") in ("all", "driver", "passenger", "me") else "all"
        if not q or len(opts) < 2:
            return web.json_response({"ok": False, "error": "Нужен вопрос и минимум 2 варианта"}, status=400)
        targets = [user["id"]] if aud == "me" else await db.poll_targets(aud)
        pid = await db.poll_create(q, opts, aud)
        asyncio.create_task(send_poll(db, notifier, pid, q, opts, targets))
        await log(user["id"], "poll", {"audience": aud, "n": len(targets)})
        return web.json_response({"ok": True, "id": pid, "targets": len(targets)})

    async def sources(request):
        """Админ: какие группы приносят заявки, сколько дублей и рекламы, какие молчат."""
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden(text='{"error":"admin only"}', content_type="application/json")
        days = 7
        rows = await db.source_stats(days)
        seen = {r["chat"] for r in rows}
        silent = []
        if WATCHER is not None:
            for cid, e in WATCHER.chats.items():
                title = getattr(e, "title", "") or str(cid)
                if title not in seen:
                    silent.append(title)
        return web.json_response({"days": days, "reading": len(WATCHER.chats) if WATCHER is not None else None,
                                  "sources": rows, "silent": silent})

    async def close(request):
        user = await auth(request)
        await db.close_post(user["id"], int(request.match_info["id"]))
        return web.json_response({"ok": True})

    async def report(request):
        user = await auth(request)
        b = await body(request)
        reason = str(b.get("reason") or "жалоба")[:60]
        try:
            pid = int(b.get("id") or 0)
        except (TypeError, ValueError):
            pid = 0
        if user["id"] not in ADMIN_IDS and await db.reports_today(user["id"]) >= 20:
            raise web.HTTPTooManyRequests(text='{"error":"Слишком много жалоб за сутки"}',
                                          content_type="application/json")
        res = await db.report_post(user["id"], pid, reason)
        if res is None:
            return web.json_response({"ok": True})
        n, hidden = res
        p = await db.get_post(pid)
        await log(user["id"], "report", {"id": pid, "reason": reason, "n": n})
        head = (f"🙈 Скрыто после {n} жалоб" if hidden else f"⚠️ Жалоба {n}/{db.REPORTS_TO_HIDE}") \
            + f" (от {user['id']}): {html.escape(reason)}"
        for admin in ADMIN_IDS:
            try:
                await notifier.bot.send_message(admin, head + "\n\n" + format_post(p), parse_mode="HTML",
                                                disable_web_page_preview=True)
            except Exception:  # noqa: BLE001
                pass
        return web.json_response({"ok": True, "n": n, "hidden": hidden})

    # ---------- админ: удалить / исправить объявление ----------
    async def admin_post(request):
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden(text='{"error":"admin only"}', content_type="application/json")
        pid = int(request.match_info["id"])
        b = await body(request)
        reason = (b.get("reason") or "").strip()[:200] or None
        if request.method == "DELETE":
            ok = await db.admin_delete_post(user["id"], pid, reason or request.query.get("reason"))
            return web.json_response({"ok": ok})
        old = await db.get_post(pid)
        if not old:
            raise web.HTTPNotFound(text='{"error":"not found"}', content_type="application/json")
        ch: dict = {}
        if b.get("kind") in (DRIVER, PASSENGER):
            ch["kind"] = b["kind"]
        frm = resolve_place(b.get("from") or "") or (b.get("from") or "").strip() or None
        to = resolve_place(b.get("to") or "") or (b.get("to") or "").strip() or None
        ch["from_place"], ch["to_place"] = frm, to
        mid = [x for x in (old.get("places") or []) if x not in (old.get("from_place"), old.get("to_place"), frm, to)]
        ch["places"] = [x for x in [frm, *mid, to] if x]
        try:
            n = int(b.get("count") or 0) or None
        except ValueError:
            n = None
        kind = ch.get("kind", old["kind"])
        ch["people"], ch["seats"] = (n, None) if kind == PASSENGER else (None, n)
        if "phone" in b:
            ch["phone"] = re.sub(r"[^\d+]", "", str(b.get("phone") or ""))[:20] or None
        day = str(b.get("day") or "")
        if day:
            when, date_str = {"today": ("сегодня", None), "tomorrow": ("завтра", None)}.get(day, (None, None))
            if when is None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                date_str = f"{int(day[8:10])}.{int(day[5:7])}"
            t = str(b.get("time") or "").strip()
            t = t if re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t) else None
            trip_at, expires_at, has_time = trip_window(when, date_str, t, datetime.now(TZ))
            ch.update(trip_at=trip_at, expires_at=expires_at, has_time=has_time, when_label=when)
        post = await db.admin_edit_post(user["id"], pid, ch, reason)
        return web.json_response({"ok": True, "item": _card(post, stale=post["expires_at"] < time.time())})

    # ---------- общий чат ----------
    async def chat(request):
        user = await auth(request)
        admin_ids = ADMIN_IDS
        msgs = await db.chat_messages()
        by_id = {m["id"]: m for m in msgs}
        contacts = await db.users_contacts(list({m["user_id"] for m in msgs}))
        items = []
        for m in msgs:
            r = by_id.get(m.get("reply_to"))
            items.append({"id": m["id"], "ts": m["ts"], "name": m["name"], "text": m["text"],
                          "own": m["user_id"] == user["id"], "admin": m["user_id"] in admin_ids,
                          "phone": (contacts.get(m["user_id"]) or {}).get("phone"),
                          "tg": (contacts.get(m["user_id"]) or {}).get("username"),
                          "reply": {"id": r["id"], "name": r["name"], "text": r["text"][:80],
                                    "me": r["user_id"] == user["id"]} if r else None})
        return web.json_response({"items": items, "can_delete": user["id"] in ADMIN_IDS})

    async def chat_post(request):
        user = await auth(request)
        b = await body(request)
        text = re.sub(r"\s+\n", "\n", str(b.get("text") or "")).strip()[:500]
        if not text:
            return web.json_response({"ok": False, "error": "Пустое сообщение"}, status=400)
        wait = 60 - (time.time() - await db.chat_last_ts(user["id"]))
        if wait > 0 and user["id"] not in ADMIN_IDS:   # от спама: одно сообщение в минуту
            return web.json_response({"ok": False, "error": f"Следующее сообщение через {int(wait) + 1} с"}, status=429)
        # Писать в чат — только с именем и телефоном в профиле: чтобы с автором можно было связаться
        row = await db.user_row(user["id"]) or {}
        prof = row.get("profile")
        prof = (json.loads(prof) if isinstance(prof, str) else prof) or {}
        pname, pphone = (prof.get("name") or "").strip(), re.sub(r"\D", "", prof.get("phone") or "")
        if user["id"] not in ADMIN_IDS and (not pname or len(pphone) < 8):
            return web.json_response({"ok": False, "need_profile": True,
                                      "error": "Чтобы писать в чат, укажите имя и телефон"}, status=403)
        name = pname or (user.get("first_name") or "").strip() or (user.get("username") or "Гость")
        if not pname and user.get("last_name"):
            name += f" {user['last_name'][:1]}."
        try:
            target = await db.chat_get(int(b.get("reply_to") or 0)) if b.get("reply_to") else None
        except (TypeError, ValueError):
            target = None
        m = await db.chat_add(user["id"], name[:40], text, target["id"] if target else None)
        added = None
        try:
            added = await chat_to_post(db, notifier, m, user.get("username"))
        except Exception:  # noqa: BLE001
            log_.exception("чат → лента")
        await log(user["id"], "chat", {"len": len(text), "reply": bool(target)})
        from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
        from .posts import WEBAPP_URL
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text="↩️ Ответить", web_app=WebAppInfo(url=f"{WEBAPP_URL}?v=chat&r={m['id']}"))]])
        # Кому сказать: тому, кому ответили, и админу (если пишет не админ) — каждому один раз
        to: dict[int, str] = {}
        if user["id"] not in ADMIN_IDS:
            for a in ADMIN_IDS:
                to[a] = f"💬 <b>Чат Попутчиков</b> · {html.escape(name)}:\n{html.escape(text)}"
        if target and target["user_id"] != user["id"]:
            to[target["user_id"]] = (f"💬 <b>{html.escape(name)} ответил(а) вам в чате Попутчиков</b>\n"
                                     f"<i>на «{html.escape(target['text'][:60])}»</i>\n\n{html.escape(text)}")
        for uid, msg_text in to.items():
            try:
                await notifier.bot.send_message(uid, msg_text, parse_mode="HTML", reply_markup=kb)
            except Exception:  # noqa: BLE001
                pass
        r = {"id": target["id"], "name": target["name"], "text": target["text"][:80], "me": False} if target else None
        return web.json_response({"ok": True, "post": bool(added), "item": {**m, "own": True, "admin": user["id"] in ADMIN_IDS,
                                                       "reply": r}})

    async def chat_del(request):
        user = await auth(request)
        mid = int(request.match_info["id"])
        await db.chat_delete(mid, None if user["id"] in ADMIN_IDS else user["id"])
        return web.json_response({"ok": True})

    async def go(_request):
        return web.FileResponse(GO_PAGE, headers={"Cache-Control": "no-cache"})

    app.router.add_get("/app/go", go)
    async def privacy(_request):                      # Privacy Policy для BotFather
        return web.FileResponse(GO_PAGE.parent / "privacy.html")

    app.router.add_get("/app/privacy", privacy)

    async def i18n(_request):                         # словарь переводов интерфейса (ru → uk, ro)
        return web.FileResponse(GO_PAGE.parent / "i18n.tsv", headers={"Content-Type": "text/plain; charset=utf-8",
                                                                      "Cache-Control": "no-cache"})

    async def fleet_asset(request):
        asset = request.match_info["asset"]
        headers = {"Cache-Control": "no-cache"}
        if asset.endswith(".webp"):
            headers["Content-Type"] = "image/webp"
        return web.FileResponse(PAGE.parent / asset, headers=headers)

    app.router.add_get(r"/app/{asset:road\.webp|cars\.js|fleet\.png|fleet(?:-popular|-extra|-premium|-talisman|-carnival|-mkz|-aval|-es|-kia)\.webp}", fleet_asset)
    app.router.add_get("/app/i18n.tsv", i18n)
    app.router.add_get("/app", page)
    app.router.add_get("/app/", page)
    app.router.add_get("/app/api/me", me)
    app.router.add_get("/app/api/places", places)
    app.router.add_post("/app/api/role", set_role)
    app.router.add_get("/app/api/rides", rides)
    app.router.add_get("/app/api/post", one)
    app.router.add_post("/app/api/filters", add_filter)
    app.router.add_route("POST", "/app/api/filters/{id:\\d+}", edit_filter)
    app.router.add_route("DELETE", "/app/api/filters/{id:\\d+}", edit_filter)
    app.router.add_post("/app/api/settings", settings)
    app.router.add_post("/app/api/publish", publish)
    app.router.add_get("/app/api/my", my)
    app.router.add_post("/app/api/profile", profile)
    app.router.add_post("/app/api/reset", reset)
    app.router.add_post("/app/api/ev", event)
    app.router.add_get("/app/api/admin", admin)
    app.router.add_route("DELETE", "/app/api/my/{id:\\d+}", close)
    app.router.add_post("/app/api/report", report)
    app.router.add_route("POST", "/app/api/admin/post/{id:\\d+}", admin_post)
    app.router.add_route("DELETE", "/app/api/admin/post/{id:\\d+}", admin_post)
    app.router.add_get("/app/api/chat", chat)
    app.router.add_post("/app/api/chat", chat_post)
    app.router.add_route("DELETE", "/app/api/chat/{id:\\d+}", chat_del)
    app.router.add_post("/app/api/auto", auto)
    app.router.add_route("DELETE", "/app/api/auto/{id:\\d+}", auto)
    app.router.add_get("/app/api/admin/sources", sources)
    app.router.add_get("/app/api/admin/polls", admin_polls)
    app.router.add_post("/app/api/admin/poll", admin_poll_new)
    from .transfers import make_transfers
    make_transfers(app, db, auth, body)        # трансферы с местами (пока только для админов)
