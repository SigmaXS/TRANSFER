"""Трансферы с местами (аналог BlaBlaCar внутри «Попутчиков»): профиль водителя с фото машины и удобствами,
поездки с ценой за место, бронь через бота (телефон — после «Принять»), отзывы и геопозиция до посадки.

Пока TRANSFERS_PUBLIC != "1", раздел видят и могут пользоваться только админы (ADMIN_CHAT_ID).
В тестовом режиме админ может бронировать свою же поездку — чтобы пройти весь путь одному.
"""
import asyncio
import html
import hashlib
import json
import logging
import math
import os
import re
import time
from datetime import datetime

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup, Message,
                           WebAppInfo)
from aiohttp import web

from .carrier import is_carrier
from .viber_schedule import scheduled_end
from .group_quality import group_noise
from .group_phone import contact_phone
from .posts import WEBAPP_URL, viber_group_link
from datetime import timedelta
from .places import GAGAUZIA, PLACES, REGION_PLACES, RO_NAMES, in_region
from .timeparse import TZ, trip_label

log = logging.getLogger("rides.transfers")

PUBLIC = os.environ.get("TRANSFERS_PUBLIC", "0") == "1"
SUPPORT: dict = {}
HOTLINE = os.environ.get("TR_HOTLINE", "").strip()   # «⚡ Уехать сейчас»: номер диспетчера (Railway → Variables)
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_CHAT_ID", "1657186014").replace(" ", "").split(",") if x}
MAX_PHOTOS = 5
AMENITIES = {"wifi": "Wi-Fi", "ac": "Кондиционер", "bag": "Большой багаж", "parcel": "Посылки", "usb": "Зарядка",
             "nosmoke": "Не курят", "smoke": "Можно курить", "pets": "Можно с животными", "child": "Детское кресло",
             "instant": "Мгновенная бронь", "women": "Только для женщин"}
BOT = None   # bot.py ставит: нужен веб-части для фото и уведомлений

SCHEMA = """
CREATE TABLE IF NOT EXISTS tr_drivers (
    user_id BIGINT PRIMARY KEY, username TEXT, name TEXT, phone TEXT, car TEXT, plate TEXT, seats INT DEFAULT 4,
    photos JSONB DEFAULT '[]', amenities JSONB DEFAULT '[]', routes TEXT, about TEXT, contacts JSONB DEFAULT '{}',
    verified BOOLEAN DEFAULT FALSE, created_at DOUBLE PRECISION, updated_at DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS tr_trips (
    id SERIAL PRIMARY KEY, driver_id BIGINT, frm TEXT, dst TEXT, at DOUBLE PRECISION, seats INT, price INT,
    pickup TEXT, note TEXT, active BOOLEAN DEFAULT TRUE, created_at DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS tr_bookings (
    id SERIAL PRIMARY KEY, trip_id INT, passenger_id BIGINT, pname TEXT, pphone TEXT, username TEXT, seats INT,
    msg TEXT, status TEXT DEFAULT 'pending', created_at DOUBLE PRECISION, decided_at DOUBLE PRECISION,
    review_asked BOOLEAN DEFAULT FALSE);
CREATE TABLE IF NOT EXISTS tr_reviews (
    id SERIAL PRIMARY KEY, booking_id INT, from_id BIGINT, to_id BIGINT, role TEXT, stars INT, tags JSONB DEFAULT '[]',
    text TEXT, at DOUBLE PRECISION, UNIQUE (booking_id, from_id));
CREATE TABLE IF NOT EXISTS tr_loc (
    user_id BIGINT PRIMARY KEY, lat DOUBLE PRECISION, lon DOUBLE PRECISION, at DOUBLE PRECISION, until DOUBLE PRECISION);
ALTER TABLE tr_trips ADD COLUMN IF NOT EXISTS dropoff TEXT;
ALTER TABLE tr_trips ADD COLUMN IF NOT EXISTS stops JSONB DEFAULT '[]';
ALTER TABLE tr_drivers ADD COLUMN IF NOT EXISTS phone_ok BOOLEAN DEFAULT FALSE;
ALTER TABLE tr_drivers ADD COLUMN IF NOT EXISTS vtype TEXT;   -- car — попутчик (легковая), bus — бус
ALTER TABLE tr_bookings ADD COLUMN IF NOT EXISTS reminded INT DEFAULT 0;
CREATE TABLE IF NOT EXISTS tr_requests (
    id SERIAL PRIMARY KEY, passenger_id BIGINT, pname TEXT, pphone TEXT, username TEXT, frm TEXT, dst TEXT, day TEXT,
    seats INT, note TEXT, active BOOLEAN DEFAULT TRUE, created_at DOUBLE PRECISION);
ALTER TABLE tr_requests ADD COLUMN IF NOT EXISTS pickup_point TEXT;
ALTER TABLE tr_bookings ADD COLUMN IF NOT EXISTS pickup_point TEXT;
ALTER TABLE tr_requests ADD COLUMN IF NOT EXISTS desired_time TEXT;
ALTER TABLE tr_requests ADD COLUMN IF NOT EXISTS transport TEXT NOT NULL DEFAULT 'any';
ALTER TABLE tr_trips ADD COLUMN IF NOT EXISTS has_time BOOLEAN NOT NULL DEFAULT TRUE;
CREATE TABLE IF NOT EXISTS tr_users (
    user_id BIGINT PRIMARY KEY, dirs JSONB DEFAULT '[]', lang TEXT, role TEXT, ref_by BIGINT, created_at DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS tr_subs (
    id SERIAL PRIMARY KEY, user_id BIGINT, frm TEXT, dst TEXT, created_at DOUBLE PRECISION, UNIQUE (user_id, frm, dst));
CREATE TABLE IF NOT EXISTS tr_offers (
    id SERIAL PRIMARY KEY, request_id INT, driver_id BIGINT, price INT, at TEXT, note TEXT, status TEXT DEFAULT 'pending',
    created_at DOUBLE PRECISION, decided_at DOUBLE PRECISION, UNIQUE (request_id, driver_id));
ALTER TABLE tr_trips ADD COLUMN IF NOT EXISTS completed_at DOUBLE PRECISION;
ALTER TABLE tr_trips ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'MDL';
ALTER TABLE tr_offers ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'MDL';
CREATE TABLE IF NOT EXISTS tr_model_requests (
    model_key TEXT NOT NULL, user_id BIGINT NOT NULL, label TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY(model_key,user_id));
CREATE TABLE IF NOT EXISTS tr_catalog (
    model_key TEXT PRIMARY KEY, make TEXT NOT NULL, model TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tr_layout (id INT PRIMARY KEY, blocks JSONB NOT NULL);
ALTER TABLE tr_reviews ADD COLUMN IF NOT EXISTS name TEXT;      -- имя автора (для отзывов, добавленных админом)
CREATE TABLE IF NOT EXISTS tr_searches (
    id SERIAL PRIMARY KEY, user_id BIGINT, frm TEXT, dst TEXT, day TEXT, kind TEXT, found INT, at DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS tr_urgent (
    id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, phone TEXT, username TEXT, frm TEXT, dst TEXT, seats INT, at TEXT,
    note TEXT, created_at DOUBLE PRECISION);
"""

# одинаковые города в разном написании: «Одеса», «Odessa», «Chișinău» …
CITY_ALIAS = {"миколаїв": "николаев", "nikolaev": "николаев", "mykolaiv": "николаев", "днепропетровск": "днепр", "дніпропетровськ": "днепр", "дніпро": "днепр",
              "dnepr": "днепр", "dnipro": "днепр", "dnepropetrovsk": "днепр", "dnipropetrovsk": "днепр",
              "dnestrovsc": "днестровск", "dnestrovsk": "днестровск", "одеса": "одесса", "odesa": "одесса", "odessa": "одесса", "chisinau": "кишинев", "chișinău": "кишинев",
              "кишинэу": "кишинев", "kishinev": "кишинев", "tiraspol": "тирасполь", "bender": "бендеры",
              "тигина": "бендеры", "izmail": "измаил", "ізмаїл": "измаил", "київ": "киев", "kyiv": "киев",
              "iasi": "яссы", "iași": "яссы", "palanca": "паланка", "миколаїв": "николаев"}


def city_key(name: str) -> str:
    s = (name or "").lower().replace("ё", "е").strip()
    s = CITY_ALIAS.get(s, s)
    s = re.sub(r"[^a-zа-яіїє]", "", s)
    return s[:5]


def same_city(a: str, b: str) -> bool:
    ka, kb = city_key(a), city_key(b)
    return bool(ka) and ka == kb


_REGIONS = {city_key(name): name for name in REGION_PLACES}
_REGION_CITIES = {city_key(ro): name for name, ro in RO_NAMES.items()}
_REGION_CITIES.update({city_key(name): name for name in PLACES})


def place_matches(query, city):
    region = _REGIONS.get(city_key(query))
    if not region:
        return same_city(query, city)
    return in_region(region, _REGION_CITIES.get(city_key(city), city))


def trip_serves(t: dict, frm: str, dst: str) -> bool:
    """Поездка подходит под запрос «откуда → куда»: города — начало, конец или остановки по пути, в этом порядке."""
    pts = [t["frm"], *_j(t.get("stops"), []), t["dst"]]
    i = next((k for k, c in enumerate(pts) if place_matches(frm, c)), None)
    j = next((k for k in reversed(range(len(pts))) if place_matches(dst, pts[k])), None)
    return i is not None and j is not None and i < j


def day_label(day: str) -> str:
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return day or ""
    today = datetime.now(TZ).date()
    if d == today:
        return "сегодня"
    if (d - today).days == 1:
        return "завтра"
    return ["пн", "вт", "ср", "чт", "пт", "сб", "вс"][d.weekday()] + d.strftime(" %d.%m")


def go_url(kind: str, phone: str) -> str:
    """Страница «связаться» во внешнем браузере: Telegram не открывает tel: и viber: из кнопок."""
    from urllib.parse import quote
    return f"{WEBAPP_URL}/go?t={kind}&n={quote(phone or '')}"


def reach_kb(phone: str, wa_text: str = "") -> list:
    """Кнопки «достучаться» до человека вне Telegram: звонок, Viber, WhatsApp с готовым текстом."""
    from urllib.parse import quote
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return []
    return [[B(text="📞 Позвонить", url=go_url("tel", "+" + digits)), B(text="💜 Viber", url=go_url("viber", "+" + digits)),
             B(text="🟢 WhatsApp", url=f"https://wa.me/{digits}" + (f"?text={quote(wa_text)}" if wa_text else ""))]]


def route_pairs(text: str | None) -> list:
    """«Тирасполь ⇄ Одесса, Тирасполь ⇄ Кишинёв» → [(Тирасполь, Одесса), …]; ⇄ / — / - / → — обе стороны."""
    out = []
    for part in re.split(r"[,;\n]", text or ""):
        ab = [x.strip() for x in re.split(r"\s*(?:⇄|↔|→|—|–|\s-\s|-)\s*", part.strip()) if x.strip()]
        if len(ab) >= 2:
            out.append((ab[0], ab[-1]))
    return out


def on_routes(pairs, frm, dst) -> bool:
    return any((place_matches(a, frm) and place_matches(b, dst)) or (place_matches(a, dst) and place_matches(b, frm)) for a, b in pairs)


def allowed(uid: int) -> bool:
    return PUBLIC or uid in ADMIN_IDS


def _j(v, d):
    if v is None:
        return d
    return json.loads(v) if isinstance(v, str) else v


def km(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class TrDB:
    def __init__(self, pool):
        self.pool = pool

    async def init(self):
        async with self.pool.acquire() as c:
            await c.execute(SCHEMA)

    async def rating(self, uid: int) -> dict:
        r = await self.pool.fetchrow("SELECT round(avg(stars)::numeric, 1) AS avg, count(*) AS n FROM tr_reviews "
                                     "WHERE to_id=$1 AND stars IS NOT NULL", uid)
        trips = await self.pool.fetchval(
            "SELECT count(*) FROM tr_bookings b JOIN tr_trips t ON t.id=b.trip_id WHERE t.driver_id=$1 "
            "AND b.status='accepted' AND t.at < $2", uid, time.time())
        regular = await self.pool.fetchval(
            "SELECT COALESCE(max(n),0) FROM (SELECT count(*) n FROM tr_trips WHERE driver_id=$1 AND created_at > $2 "
            "GROUP BY lower(frm), lower(dst)) x", uid, time.time() - 60 * 86400)
        return {"rating": float(r["avg"]) if r["avg"] is not None else None, "reviews": r["n"], "trips": trips,
                "regular": regular >= 3}

    async def driver(self, uid: int) -> dict | None:
        r = await self.pool.fetchrow("SELECT * FROM tr_drivers WHERE user_id=$1", uid)
        if not r:
            return None
        d = dict(r)
        d["photos"] = _j(d["photos"], [])
        d["amenities"] = _j(d["amenities"], [])
        d["contacts"] = _j(d["contacts"], {})
        d.update(await self.rating(uid))
        return d

    async def save_driver(self, uid: int, username: str | None, p: dict):
        now = time.time()
        await self.pool.execute(
            """INSERT INTO tr_drivers (user_id, username, name, phone, car, plate, seats, amenities, routes, about,
                   contacts, created_at, updated_at, vtype)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10,$11::jsonb,$12,$12,$13)
               ON CONFLICT (user_id) DO UPDATE SET username=$2, name=$3, phone=$4, car=$5, plate=$6, seats=$7,
                   amenities=$8::jsonb, routes=$9, about=$10, contacts=$11::jsonb, updated_at=$12, vtype=$13""",
            uid, username, p["name"], p["phone"], p["car"], p["plate"], p["seats"], json.dumps(p["amenities"]),
            p["routes"], p["about"], json.dumps(p["contacts"]), now, p["vtype"])

    async def set_photos(self, uid: int, photos: list):
        await self.pool.execute("UPDATE tr_drivers SET photos=$2::jsonb, updated_at=$3 WHERE user_id=$1",
                                uid, json.dumps(photos), time.time())

    async def free_seats(self, trip: dict) -> int:
        taken = await self.pool.fetchval("SELECT COALESCE(sum(seats),0) FROM tr_bookings WHERE trip_id=$1 "
                                         "AND status='accepted'", trip["id"])
        return max(0, trip["seats"] - taken)

    async def trip(self, tid: int) -> dict | None:
        r = await self.pool.fetchrow("SELECT * FROM tr_trips WHERE id=$1", tid)
        return dict(r) if r else None

    async def booking(self, bid: int) -> dict | None:
        r = await self.pool.fetchrow("SELECT b.*, t.driver_id, t.frm, t.dst, t.at, t.has_time, t.price, t.currency, t.completed_at, t.pickup FROM tr_bookings b "
                                     "JOIN tr_trips t ON t.id=b.trip_id WHERE b.id=$1", bid)
        return dict(r) if r else None


REQUEST_TYPES = {"any": "Любой транспорт", "car": "🚗 Попутка", "minibus": "🚐 Микроавтобус",
                 "bus": "🚌 Автобус", "transfer": "🚕 Трансфер"}


def offer_total(transport, price, seats):
    return price if transport == "transfer" else price * seats


def can_review(b):
    return b["status"] == "accepted" and b["completed_at"] is not None and b["passenger_id"] != b["driver_id"]


def currency_code(b):
    code = b.get("currency", "MDL")
    if code not in ("MDL", "EUR", "USD", "UAH"):
        raise web.HTTPBadRequest(text="Проверьте валюту")
    return code


def offer_amount(transport, price, seats, currency="MDL"):
    unit = "лей" if currency == "MDL" else currency
    if transport == "transfer":
        return f"{price} {unit} за весь трансфер"
    return f"{price} {unit} за место · всего {offer_total(transport, price, seats)} {unit}"


def pickup_point(body):
    """Store only a single, explicitly attached pickup position."""
    point = body.get("pickup_point")
    if not isinstance(point, list) or len(point) != 2:
        return None
    lat, lon = point
    if not all(type(n) in (int, float) for n in point) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return f"{lat:.6f},{lon:.6f}"


def pickup_link(point):
    return f"https://www.google.com/maps?q={point}" if point else None


def pickup_message(point):
    return f'\n📍 <a href="{pickup_link(point)}">Точка посадки</a>' if point else ""


def optional_time(value) -> str:
    clock = str(value or "").strip()
    if clock and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
        raise ValueError("Invalid time")
    return clock


def departure(day, clock):
    # A date-only ride remains available until the end of the local day.
    local = datetime.strptime(f"{day} {clock or '23:59:59'}",
                              "%Y-%m-%d %H:%M" if clock else "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
    if datetime.fromtimestamp(local.timestamp(), TZ) != local:
        raise ValueError("Nonexistent local time")
    return local.timestamp()


def request_when(day, clock):
    return day_label(day) + (f", {clock}" if clock else ", время по договорённости")


def trip_when(ts: float, has_time=True) -> str:
    d = datetime.fromtimestamp(ts, TZ)
    today = datetime.now(TZ).date()
    day = "сегодня" if d.date() == today else "завтра" if (d.date() - today).days == 1 else d.strftime("%d.%m")
    return f"{day}, {d:%H:%M}" if has_time else f"{day}, время по договорённости"


def booking_kb(bid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="✅ Принять", callback_data=f"tr:acc:{bid}"),
                                                  B(text="✖️ Отказать", callback_data=f"tr:dec:{bid}")]])


def app_kb(text="🚐 Открыть трансферы", view="tr") -> InlineKeyboardMarkup:   # view: «tr», «tr&t=5», «tr&tab=driver»
    return InlineKeyboardMarkup(inline_keyboard=[[B(text=text, web_app=WebAppInfo(url=f"{WEBAPP_URL}?v={view}"))]])


LIVE_HELP = ("📍 <b>Покажите, где вы</b> — до посадки вас будет видно на карте в приложении.\n"
             "📎 Скрепка → «Геопозиция» → «Транслировать геопозицию» (на 1 час). Выключить можно в любой момент.")


async def decide(tr: TrDB, bid: int, uid: int, accept: bool) -> tuple[bool, str]:
    b = await tr.booking(bid)
    if not b or b["driver_id"] != uid:
        return False, "Бронь не найдена"
    if b["status"] != "pending":
        return False, "Уже решено"
    async with tr.pool.acquire() as conn, conn.transaction():
        trip = await conn.fetchrow("SELECT id, seats FROM tr_trips WHERE id=$1 AND active FOR UPDATE", b["trip_id"])
        if not trip:
            return False, "Поездка закрыта"
        if accept and await TrDB(conn).free_seats(trip) < b["seats"]:
            return False, "Мест уже не хватает"
        if not await conn.fetchval("UPDATE tr_bookings SET status=$2, decided_at=$3 WHERE id=$1 AND status='pending' RETURNING id",
                                   bid, "accepted" if accept else "declined", time.time()):
            return False, "Уже решено"
    d = await tr.driver(b["driver_id"]) or {}
    route = html.escape(f"{b['frm']} → {b['dst']}, {trip_when(b['at'], b['has_time'])}")
    try:
        if accept:
            await BOT.send_message(
                b["passenger_id"],
                f"✅ <b>{html.escape(d.get('name') or 'Водитель')} подтвердил бронь</b>\n{route} · мест: {b['seats']}\n\n"
                f"🚘 {html.escape(d.get('car') or '')}\n📞 <b>{html.escape(d.get('phone') or '')}</b>\n"
                + (f"📍 Посадка: {html.escape(b['pickup'])}\n" if b.get("pickup") else "")
                + f"💰 {b['price'] * b['seats']} {b['currency']} водителю при посадке\n\n{LIVE_HELP}",
                parse_mode="HTML", reply_markup=app_kb("🗺 Где водитель", "tr"))
            await BOT.send_message(
                b["driver_id"],
                f"✅ Бронь принята: <b>{html.escape(b['pname'] or 'пассажир')}</b> · 📞 {html.escape(b['pphone'] or '')}"
                f"\n{route} · мест: {b['seats']}\n\n{LIVE_HELP}" + pickup_message(b["pickup_point"]), parse_mode="HTML", disable_web_page_preview=True,
                reply_markup=app_kb("🗺 Где пассажир", "tr"))
        else:
            await BOT.send_message(b["passenger_id"], f"😕 Водитель не может взять вас: {route}.\n"
                                   "Посмотрите другие машины 👇", reply_markup=app_kb())
    except Exception as e:  # noqa: BLE001
        log.info("decide notify: %s", e)
    return True, "ok"


async def offer_decide(tr: TrDB, oid: int, uid: int, accept: bool) -> tuple[bool, str]:
    o = await tr.pool.fetchrow("SELECT o.*, r.passenger_id, r.pname, r.pphone, r.pickup_point, r.frm, r.dst, r.day, r.active, r.transport, r.seats FROM tr_offers o "
                               "JOIN tr_requests r ON r.id=o.request_id WHERE o.id=$1", oid)
    if not o or o["passenger_id"] != uid:
        return False, "Предложение не найдено"
    if o["status"] != "pending" or not o["active"]:
        return False, "Уже решено"
    now = time.time()
    # Lock the request before accepting an offer so only the selected driver gets the point.
    async with tr.pool.acquire() as conn, conn.transaction():
        if not await conn.fetchval("SELECT active FROM tr_requests WHERE id=$1 FOR UPDATE", o["request_id"]):
            return False, "Заявка закрыта"
        if not await conn.fetchval("UPDATE tr_offers SET status=$2, decided_at=$3 WHERE id=$1 "
                                   "AND status='pending' RETURNING id", oid, "accepted" if accept else "declined", now):
            return False, "Уже решено"
        if accept:
            await conn.execute("UPDATE tr_requests SET active=FALSE WHERE id=$1", o["request_id"])
    route = REQUEST_TYPES[o['transport']] + ' · ' + html.escape(f"{o['frm']} → {o['dst']}, {day_label(o['day'])}" + (f" в {o['at']}" if o["at"] else ""))
    d = await tr.driver(o["driver_id"]) or {}
    try:
        if accept:
            others = await tr.pool.fetch("UPDATE tr_offers SET status='declined', decided_at=$2 WHERE request_id=$1 "
                                         "AND status='pending' RETURNING driver_id", o["request_id"], now)
            await BOT.send_message(
                o["passenger_id"],
                f"✅ <b>Договорились с {html.escape(d.get('name') or 'водителем')}</b>\n{route} · мест: {o['seats']}\n"
                f"🚘 {html.escape(d.get('car') or '')}\n📞 <b>{html.escape(d.get('phone') or '')}</b>\n"
                f"💰 {offer_total(o['transport'], o['price'], o['seats'])} {o['currency']} водителю при посадке",
                parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=reach_kb(d.get("phone") or "")))
            await BOT.send_message(
                o["driver_id"],
                f"✅ <b>Пассажир принял ваше предложение</b>\n{route} · мест: {o['seats']} · {offer_total(o['transport'], o['price'], o['seats'])} {o['currency']}\n"
                f"👤 {html.escape(o['pname'] or '')} · 📞 <b>{html.escape(o['pphone'] or '')}</b>\nПозвоните, чтобы договориться о посадке." + pickup_message(o["pickup_point"]), disable_web_page_preview=True,
                parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=reach_kb(o["pphone"] or "")))
            for r in others:
                try:
                    await BOT.send_message(r["driver_id"], f"😕 Пассажир уже нашёл машину: {route}.")
                except Exception:  # noqa: BLE001
                    pass
        else:
            await BOT.send_message(o["driver_id"], f"😕 Пассажир выбрал другой вариант: {route}.")
    except Exception as e:  # noqa: BLE001
        log.info("offer notify: %s", e)
    return True, "ok"


def offer_kb(oid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="✅ Принять", callback_data=f"tr:oa:{oid}"),
                                                  B(text="✖️ Отказать", callback_data=f"tr:od:{oid}")],
                                                 [B(text="🚐 Посмотреть водителя", web_app=WebAppInfo(url=f"{WEBAPP_URL}?v=tr&tab=mine"))]])


# ---------------- бот: кнопки «Принять/Отказать», геопозиция, оценки ----------------
router = Router(name="transfers")


@router.callback_query(F.data.startswith("tr:acc:") | F.data.startswith("tr:dec:"))
async def cb_decide(cb: CallbackQuery, rides_db):
    tr = TrDB(rides_db.pool)
    ok, msg = await decide(tr, int(cb.data.split(":")[2]), cb.from_user.id, cb.data.startswith("tr:acc:"))
    await cb.answer("Готово" if ok else msg)
    if ok:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass


@router.callback_query(F.data.startswith("tr:oa:") | F.data.startswith("tr:od:"))
async def cb_offer(cb: CallbackQuery, rides_db):
    ok, msg = await offer_decide(TrDB(rides_db.pool), int(cb.data.split(":")[2]), cb.from_user.id, cb.data.startswith("tr:oa:"))
    await cb.answer("Готово" if ok else msg)
    if ok:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass


@router.message(F.contact)
async def got_contact(msg: Message, rides_db):
    """«Подтвердить телефон» из приложения: Telegram присылает номер владельца аккаунта — значок «📞 подтверждён»."""
    c = msg.contact
    if not msg.from_user or c.user_id != msg.from_user.id:
        return await msg.answer("Нужен ваш собственный номер: в приложении «Профиль» → «📞 Подтвердить телефон».")
    phone = "+" + re.sub(r"\D", "", c.phone_number or "")
    done = await rides_db.pool.execute("UPDATE tr_drivers SET phone_ok=TRUE, phone=$2 WHERE user_id=$1", msg.from_user.id, phone)
    if done.endswith(" 0"):
        return await msg.answer(f"📞 Номер {phone} получен. Значок «телефон подтверждён» появится в профиле водителя.")
    await msg.answer(f"✅ Телефон {phone} подтверждён — в профиле водителя появился значок «📞 телефон подтверждён».",
                     reply_markup=app_kb("🚐 Открыть профиль", "tr&tab=driver"))


START_RE = re.compile(r"^(ua|pmr|gag|md)?_?(?:ref(\d+))?$")
DIR_LANG = {"ua": "uk", "pmr": "ru", "gag": "ru", "md": "ro"}


@router.message(CommandStart(deep_link=True, magic=F.args.regexp(START_RE)))
async def start_link(msg: Message, command: CommandObject, rides_db):
    """Ссылки из рекламы и приглашения: направление (ua/pmr/gag/md) и кто пригласил (ref<id>).
    Пригласившему засчитываем только нового человека."""
    from .handlers import welcome
    m = START_RE.match(command.args or "")
    d, ref = m.group(1), int(m.group(2)) if m.group(2) else None
    uid = msg.from_user.id
    is_new = not await rides_db.pool.fetchval("SELECT 1 FROM ride_users WHERE user_id=$1", uid)
    if ref == uid or not is_new:
        ref = None
    await rides_db.pool.execute(
        "INSERT INTO tr_users (user_id, dirs, lang, ref_by, created_at) VALUES ($1,$2::jsonb,$3,$4,$5) "
        "ON CONFLICT (user_id) DO UPDATE SET dirs=CASE WHEN $2::jsonb <> '[]'::jsonb THEN $2::jsonb ELSE tr_users.dirs END, "
        "lang=COALESCE($3, tr_users.lang), ref_by=COALESCE(tr_users.ref_by, $4)",
        uid, json.dumps([d] if d else []), DIR_LANG.get(d), ref, time.time())
    if ref:
        try:
            n = await rides_db.pool.fetchval("SELECT count(*) FROM tr_users WHERE ref_by=$1", ref)
            await BOT.send_message(ref, f"🎉 По вашему приглашению пришёл {html.escape(msg.from_user.first_name or 'новый человек')}. "
                                   f"Всего приглашено: <b>{n}</b>. За приглашения будут бонусы и приоритет.", parse_mode="HTML")
        except Exception:  # noqa: BLE001
            pass
    if not allowed(uid):
        return await welcome(msg, rides_db, msg.from_user)
    await rides_db.ensure_user(uid, msg.from_user.username, 0)
    await msg.answer("🚐 <b>Трансферы с местами</b>\nВыберите, кто вы, и бронируйте места в машинах — или найдите пассажиров.",
                     parse_mode="HTML", reply_markup=app_kb("🚐 Открыть", "tr" + (f"&dir={d}" if d else "")))


@router.callback_query(F.data.startswith("tr:rv:"))
async def cb_review(cb: CallbackQuery, rides_db):
    _, _, bid, stars = cb.data.split(":")
    tr = TrDB(rides_db.pool)
    b = await tr.booking(int(bid))
    uid = cb.from_user.id
    if not b or uid not in (b["driver_id"], b["passenger_id"]):
        return await cb.answer("Бронь не найдена")
    if not can_review(b) or stars not in ("1","2","3","4","5"):
        return await cb.answer("Отзыв доступен после завершения поездки")
    to_id = b["passenger_id"] if uid == b["driver_id"] else b["driver_id"]
    role = "driver" if to_id == b["driver_id"] else "passenger"
    await tr.pool.execute(
        "INSERT INTO tr_reviews (booking_id, from_id, to_id, role, stars, at) VALUES ($1,$2,$3,$4,$5,$6) "
        "ON CONFLICT (booking_id, from_id) DO UPDATE SET stars=$5, at=$6", b["id"], uid, to_id, role, int(stars), time.time())
    await cb.answer("Спасибо!")
    try:
        await cb.message.edit_text(cb.message.html_text + f"\n\n{'⭐' * int(stars)} — спасибо! Пару слов можно дописать "
                                   "в приложении.", parse_mode="HTML", reply_markup=app_kb("✍️ Дописать отзыв", "tr"))
    except Exception:  # noqa: BLE001
        pass


async def _save_loc(msg: Message, rides_db):
    if not msg.location or not msg.from_user:
        return
    loc = msg.location
    until = (msg.date.timestamp() + loc.live_period) if loc.live_period else time.time() + 600
    first = await rides_db.pool.fetchval("SELECT user_id FROM tr_loc WHERE user_id=$1 AND until > $2",
                                         msg.from_user.id, time.time()) is None
    await rides_db.pool.execute(
        "INSERT INTO tr_loc (user_id, lat, lon, at, until) VALUES ($1,$2,$3,$4,$5) ON CONFLICT (user_id) DO UPDATE "
        "SET lat=$2, lon=$3, at=$4, until=GREATEST(tr_loc.until, $5)", msg.from_user.id, loc.latitude, loc.longitude,
        time.time(), until)
    return first


@router.message(F.location)
async def got_location(msg: Message, rides_db):
    if await _save_loc(msg, rides_db) and allowed(msg.from_user.id):
        live = bool(msg.location.live_period)
        await msg.answer("📍 Геопозиция получена — по вашей брони её видно на карте."
                         + ("" if live else "\nЧтобы точка двигалась, включите «Транслировать геопозицию»."),
                         reply_markup=app_kb("🗺 Открыть карту", "tr"))


@router.edited_message(F.location)
async def moved_location(msg: Message, rides_db):
    await _save_loc(msg, rides_db)


DEL_RE = r"(?i)^\s*(/delete_me|удалить мои данные|видалити мої дані|șterge datele mele)\s*$"


@router.message(F.text.regexp(DEL_RE))
async def delete_ask(msg: Message):
    await msg.answer("🗑 Удалить все ваши данные из «Попутчиков»?\n\nУдалим профиль, объявления, поездки, брони, заявки, "
                     "подписки и отзывы, которые вы оставили. Это нельзя отменить.",
                     reply_markup=InlineKeyboardMarkup(inline_keyboard=[[B(text="🗑 Да, удалить всё", callback_data="tr:delme"),
                                                                         B(text="Отмена", callback_data="tr:delno")]]))


@router.callback_query(F.data.in_({"tr:delme", "tr:delno"}))
async def delete_do(cb: CallbackQuery, rides_db):
    if cb.data == "tr:delno":
        await cb.message.edit_text("Хорошо, ничего не удаляем.")
        return await cb.answer()
    uid = cb.from_user.id
    pool = rides_db.pool
    async with pool.acquire() as c:
        async with c.transaction():
            for q in ("DELETE FROM tr_reviews WHERE from_id=$1", "DELETE FROM tr_offers WHERE driver_id=$1",
                      "UPDATE tr_requests SET active=FALSE, pickup_point=NULL, pname='', pphone='', username=NULL, note='' WHERE passenger_id=$1",
                      "UPDATE tr_bookings SET pickup_point=NULL, pname='', pphone='', username=NULL, msg='', status=CASE WHEN status IN "
                      "('pending','accepted') THEN 'cancelled' ELSE status END WHERE passenger_id=$1",
                      "UPDATE tr_trips SET active=FALSE WHERE driver_id=$1", "DELETE FROM tr_drivers WHERE user_id=$1",
                      "DELETE FROM tr_subs WHERE user_id=$1", "DELETE FROM tr_loc WHERE user_id=$1",
                      "DELETE FROM tr_urgent WHERE user_id=$1", "DELETE FROM tr_searches WHERE user_id=$1",
                      "DELETE FROM tr_users WHERE user_id=$1", "DELETE FROM ride_autopost WHERE user_id=$1",
                      "DELETE FROM ride_events WHERE user_id=$1", "DELETE FROM ride_posts WHERE author_id=$1",
                      "DELETE FROM ride_users WHERE user_id=$1"):
                try:
                    async with c.transaction():
                        await c.execute(q, uid)
                except Exception as e:  # noqa: BLE001 — таблицы может не быть
                    log.warning("delete_me %s: %s", q[:40], e)
    await cb.message.edit_text("✅ Ваши данные удалены. Если захотите вернуться — просто нажмите /start.")
    for a in ADMIN_IDS:
        try:
            await BOT.send_message(a, f"🗑 Пользователь {uid} удалил свои данные (команда «удалить мои данные»).")
        except Exception:  # noqa: BLE001
            pass
    await cb.answer()


async def remind_pending(rides_db) -> None:
    """Заявка без ответа: через 10 мин — второе сообщение водителю, через 30 мин — админу кнопки «позвонить / Viber /
    WhatsApp» водителю, пассажиру — что мы его ищем. Круглые сутки: перевозки едут и ночью."""
    tr, now = TrDB(rides_db.pool), time.time()
    for r in await rides_db.pool.fetch("SELECT id, reminded, created_at FROM tr_bookings WHERE status='pending' "
                                       "AND reminded < 2 AND created_at < $1", now - 600):
        b = await tr.booking(r["id"])
        d = await tr.driver(b["driver_id"]) or {}
        mins = int((now - r["created_at"]) / 60)
        route = f"{b['frm']} → {b['dst']}, {trip_when(b['at'], b['has_time'])}"
        try:
            if r["reminded"] == 0:
                await BOT.send_message(b["driver_id"], f"⏰ <b>Пассажир ждёт ответа {mins} мин</b>\n{html.escape(route)} · "
                                       f"мест: {b['seats']} · {html.escape(b['pname'] or '')}\nПримите или откажите — "
                                       "иначе он уйдёт к другому водителю.", parse_mode="HTML", reply_markup=booking_kb(b["id"]))
                await rides_db.pool.execute("UPDATE tr_bookings SET reminded=1 WHERE id=$1", b["id"])
            elif now - r["created_at"] > 1800:
                text = (f"Здравствуйте, {d.get('name') or ''}! В «Попутчиках» вас ждёт пассажир: {route}, мест: {b['seats']}. "
                        "Откройте бота @MI_transferBot и нажмите «Принять».")
                for a in ADMIN_IDS:
                    await BOT.send_message(a, f"🚨 <b>Водитель не отвечает {mins} мин</b>\n{html.escape(route)}\n"
                                           f"🚐 {html.escape(d.get('name') or '')} · {html.escape(d.get('car') or '')} · "
                                           f"📞 {html.escape(d.get('phone') or '')}\n👤 пассажир {html.escape(b['pname'] or '')} "
                                           f"· {html.escape(b['pphone'] or '')}\n\nНапишите водителю — текст для WhatsApp уже готов:",
                                           parse_mode="HTML", reply_markup=InlineKeyboardMarkup(
                                               inline_keyboard=reach_kb(d.get("phone") or "", text)))
                await BOT.send_message(b["passenger_id"], f"⏳ Водитель пока не ответил ({html.escape(route)}). "
                                       "Мы ему звоним. Можно параллельно выбрать другую машину 👇",
                                       reply_markup=app_kb("🔎 Другие машины", "tr"))
                await rides_db.pool.execute("UPDATE tr_bookings SET reminded=2 WHERE id=$1", b["id"])
        except Exception as e:  # noqa: BLE001
            log.info("remind %s: %s", r["id"], e)


async def review_loop(rides_db) -> None:
    """Раз в 2 минуты — напоминания о заявках без ответа; раз в 10 минут — через 3 часа после поездки спросить обоих
    звёзды водителю и пассажиру."""
    tick = 0
    while True:
        await asyncio.sleep(120)
        tick += 1
        try:
            await remind_pending(rides_db)
        except Exception as e:  # noqa: BLE001
            log.warning("remind_pending: %s", e)
        try:
            if tick % 5 or not 9 <= datetime.now(TZ).hour < 22:
                continue
            rows = await rides_db.pool.fetch(
                "SELECT b.id FROM tr_bookings b JOIN tr_trips t ON t.id=b.trip_id WHERE b.status='accepted' "
                "AND NOT b.review_asked AND t.completed_at IS NOT NULL AND b.passenger_id<>t.driver_id")
            tr = TrDB(rides_db.pool)
            for r in rows:
                await rides_db.pool.execute("UPDATE tr_bookings SET review_asked=TRUE WHERE id=$1", r["id"])
                b = await tr.booking(r["id"])
                d = await tr.driver(b["driver_id"]) or {}
                route = html.escape(f"{b['frm']} → {b['dst']}")
                stars = lambda: InlineKeyboardMarkup(inline_keyboard=[[  # noqa: E731
                    B(text=f"{n}⭐", callback_data=f"tr:rv:{b['id']}:{n}") for n in range(1, 6)]])
                for uid, text in ((b["passenger_id"], f"👋 Как доехали с <b>{html.escape(d.get('name') or 'водителем')}</b>"
                                   f" ({html.escape(d.get('car') or '')}), {route}?\nОцените водителя:"),
                                  (b["driver_id"], f"👋 Как прошла поездка {route} с пассажиром "
                                   f"<b>{html.escape(b['pname'] or '')}</b>?\nОцените пассажира:")):
                    try:
                        await BOT.send_message(uid, text, parse_mode="HTML", reply_markup=stars())
                    except Exception as e:  # noqa: BLE001
                        log.info("review ask %s: %s", uid, e)
                await asyncio.sleep(0.2)
        except Exception as e:  # noqa: BLE001
            log.warning("review_loop: %s", e)


# ---------------- API Mini App: /app/api/tr/* ----------------
def make_transfers(app: web.Application, db, auth, body) -> None:
    tr = TrDB(db.pool)

    async def user_ok(request) -> dict:
        user = await auth(request)
        if not allowed(user["id"]):
            raise web.HTTPForbidden(text='{"error":"Раздел пока в тесте"}', content_type="application/json")
        return user

    async def support_tg():
        """@имя админа в Telegram — «⚡ Уехать сейчас» пишет ему, пока нет отдельного номера."""
        if "tg" not in SUPPORT:
            SUPPORT["tg"] = None
            for a in sorted(ADMIN_IDS):
                try:
                    ch = await BOT.get_chat(a)
                    if ch.username:
                        SUPPORT["tg"] = ch.username
                        break
                except Exception:  # noqa: BLE001
                    pass
        return SUPPORT["tg"]

    def photo_versions(photos):
        return [hashlib.sha256(fid.encode()).hexdigest()[:24] for fid in photos or []]

    def card(d: dict) -> dict:
        return {"id": d["user_id"], "name": d.get("name"), "car": d.get("car"), "verified": d.get("verified"),
                "photo_versions": photo_versions(d.get("photos")),
                "photos": len(d.get("photos") or []), "amenities": d.get("amenities") or [],
                "rating": d.get("rating"), "reviews": d.get("reviews"), "trips": d.get("trips"),
                "phone_ok": bool(d.get("phone_ok")), "regular": bool(d.get("regular")),
                "vtype": d.get("vtype") or ("bus" if (d.get("seats") or 4) >= 6 else "car")}

    async def trip_out(t: dict, drivers: dict) -> dict:
        d = drivers.get(t["driver_id"])
        if d is None:
            d = drivers[t["driver_id"]] = await tr.driver(t["driver_id"]) or {"user_id": t["driver_id"]}
        return {"id": t["id"], "from": t["frm"], "to": t["dst"], "at": t["at"], "has_time": t["has_time"], "when": trip_when(t["at"], t["has_time"]),
                "seats": t["seats"], "free": await tr.free_seats(t), "price": t["price"], "currency": t["currency"], "pickup": t["pickup"],
                "dropoff": t.get("dropoff"), "stops": _j(t.get("stops"), []), "note": t["note"], "driver": card(d)}

    async def booking_out(b: dict, uid: int) -> dict:
        d = await tr.driver(b["driver_id"]) or {}
        mine_review = await tr.pool.fetchval("SELECT stars FROM tr_reviews WHERE booking_id=$1 AND from_id=$2", b["id"], uid)
        out = {"id": b["id"], "trip_id": b["trip_id"], "from": b["frm"], "to": b["dst"], "when": trip_when(b["at"], b["has_time"]),
               "at": b["at"], "seats": b["seats"], "price": b["price"], "currency": b["currency"], "status": b["status"], "msg": b["msg"],
               "driver": card(d) if d else None, "passenger": b["pname"], "my_stars": mine_review, "can_review": can_review(b), "completed": b["completed_at"] is not None,
               "i_am_driver": b["driver_id"] == uid, "i_am_passenger": b["passenger_id"] == uid}
        if b["status"] == "accepted":
            out["driver_phone"] = d.get("phone")
            out["passenger_phone"] = b["pphone"]
            out["driver_tg"] = d.get("username")
            out["passenger_tg"] = b["username"]
            out["pickup"] = b["pickup"]
            if b["driver_id"] == uid:
                out["pickup_link"] = pickup_link(b["pickup_point"])
        return out

    async def state(request):
        user = await user_ok(request)
        uid, now = user["id"], time.time()
        drivers: dict = {}
        trips = [dict(r) for r in await tr.pool.fetch(
            "SELECT * FROM tr_trips WHERE active AND at > $1 ORDER BY at LIMIT 100", now - 3600)]
        feed = [await trip_out(t, drivers) for t in trips]
        me = await tr.driver(uid)
        my_trips = []
        for t in [dict(r) for r in await tr.pool.fetch(
                "SELECT * FROM tr_trips WHERE driver_id=$1 AND active AND (at > $2 OR EXISTS (SELECT 1 FROM tr_bookings WHERE trip_id=tr_trips.id AND status='accepted')) ORDER BY at DESC", uid, now - 6 * 3600)]:
            o = await trip_out(t, drivers)
            o["bookings"] = [await booking_out(dict(b), uid) for b in await tr.pool.fetch(
                "SELECT b.*, t.driver_id, t.frm, t.dst, t.at, t.has_time, t.price, t.currency, t.completed_at, t.pickup FROM tr_bookings b JOIN tr_trips t "
                "ON t.id=b.trip_id WHERE b.trip_id=$1 AND b.status IN ('pending','accepted') ORDER BY b.id", t["id"])]
            o["can_finish"] = (t["at"] <= now if t["has_time"] else datetime.fromtimestamp(t["at"], TZ).date() <= datetime.now(TZ).date()) and any(b["status"] == "accepted" for b in o["bookings"])
            my_trips.append(o)
        mine = [await booking_out(dict(b), uid) for b in await tr.pool.fetch(
            "SELECT b.*, t.driver_id, t.frm, t.dst, t.at, t.has_time, t.price, t.currency, t.completed_at, t.pickup FROM tr_bookings b JOIN tr_trips t "
            "ON t.id=b.trip_id WHERE b.passenger_id=$1 AND COALESCE(t.completed_at,t.at) > $2 ORDER BY COALESCE(t.completed_at,t.at) DESC LIMIT 30", uid, now - 7 * 86400)]
        out = {"layout": _j(await tr.pool.fetchval("SELECT blocks FROM tr_layout WHERE id=1"), []),
               "countries": {c: "gag" if c in GAGAUZIA else region for c, (region, _) in PLACES.items()},
               "public": PUBLIC, "admin": uid in ADMIN_IDS, "hotline": HOTLINE, "support_tg": await support_tg(), "amenities": AMENITIES, "feed": feed, "my_trips": my_trips,
               "my_bookings": mine, "driver": None}
        if me:
            out["driver"] = {k: me.get(k) for k in ("name", "phone", "car", "plate", "seats", "amenities", "routes",
                                                    "about", "verified", "rating", "reviews", "trips", "phone_ok", "regular", "vtype")}
            out["driver"]["photos"] = len(me["photos"])
            out["driver"]["photo_versions"] = photo_versions(me["photos"])
        today = datetime.now(TZ).strftime("%Y-%m-%d")
        # запросы пассажиров «ищу машину» — видят водители (и админ)
        my_routes = route_pairs(me.get("routes")) if me else []
        if me or uid in ADMIN_IDS:
            offered = {r["request_id"]: dict(r) for r in await tr.pool.fetch(
                "SELECT request_id, price, currency, status FROM tr_offers WHERE driver_id=$1", uid)}
            out["requests"] = [{"id": r["id"], "from": r["frm"], "to": r["dst"], "day": r["day"], "transport": r["transport"], "time": r["desired_time"], "when": request_when(r["day"], r["desired_time"]),
                                "seats": r["seats"], "note": r["note"], "name": (r["pname"] or "").split(" ")[0],
                                "mine": r["passenger_id"] == uid, "offer": offered.get(r["id"]),
                                "match": bool(me) and (any(trip_serves({"frm": t["from"], "dst": t["to"], "stops": t["stops"]}, r["frm"], r["dst"])
                                                           for t in my_trips) or on_routes(my_routes, r["frm"], r["dst"]))}
                               for r in await tr.pool.fetch(
                "SELECT * FROM tr_requests WHERE active AND day >= $1 ORDER BY day, id LIMIT 60", today)]
        my_req = []
        for r in await tr.pool.fetch("SELECT * FROM tr_requests WHERE passenger_id=$1 AND day >= $2 ORDER BY day DESC, id DESC "
                                     "LIMIT 10", uid, today):
            offers = []
            for o in await tr.pool.fetch("SELECT * FROM tr_offers WHERE request_id=$1 ORDER BY currency, price, id", r["id"]):
                d = await tr.driver(o["driver_id"]) or {"user_id": o["driver_id"]}
                offers.append({"id": o["id"], "price": o["price"], "currency": o["currency"], "at": o["at"], "note": o["note"], "status": o["status"],
                               "driver": card(d), "phone": d.get("phone") if o["status"] == "accepted" else None,
                               "tg": d.get("username") if o["status"] == "accepted" else None})
            my_req.append({"id": r["id"], "from": r["frm"], "to": r["dst"], "transport": r["transport"], "time": r["desired_time"], "when": request_when(r["day"], r["desired_time"]), "seats": r["seats"],
                           "note": r["note"], "active": r["active"], "offers": offers})
        out["my_requests"] = my_req
        pref = await tr.pool.fetchrow("SELECT * FROM tr_users WHERE user_id=$1", uid)
        out["prefs"] = {"dirs": _j(pref["dirs"], []) if pref else [], "lang": pref["lang"] if pref else None,
                        "role": pref["role"] if pref else None}
        inv = await tr.pool.fetchrow(
            "SELECT count(*) n, count(d.user_id) drivers, "
            "(SELECT count(*) FROM tr_bookings b WHERE b.status='accepted' AND b.passenger_id IN "
            " (SELECT user_id FROM tr_users WHERE ref_by=$1)) rides "
            "FROM tr_users u LEFT JOIN tr_drivers d ON d.user_id=u.user_id WHERE u.ref_by=$1", uid)
        bot_name = (await BOT.me()).username if BOT else "MI_transferBot"
        out["invite"] = {"link": f"https://t.me/{bot_name}?start=ref{uid}", "bot": bot_name,
                         "invited": inv["n"], "drivers": inv["drivers"], "rides": inv["rides"]}
        # объявления из групп Telegram / Viber (тот же разбор, что в «Попутчиках»): реклама отброшена,
        # перевозчики помечены — в трансферах они идут в «🚐 Бус / перевозчики»
        groups = []
        for r in await tr.pool.fetch(
                "SELECT * FROM ride_posts WHERE active AND source<>'bot' AND NOT COALESCE(is_ad, FALSE) "
                "AND from_place IS NOT NULL AND to_place IS NOT NULL AND COALESCE(expires_at, ts + 86400) > $1 "
                "ORDER BY ts DESC LIMIT 400", now):
            r = dict(r)
            viber = (r["chat"] or "").startswith("Viber ·")
            if group_noise(r["text"], viber=viber):
                continue
            if viber and (r["author_name"] or "").strip().casefold() == "viber":
                r["author_name"] = None
            phone, phone_old = contact_phone(r)
            end = scheduled_end(r) if viber else None
            groups.append({"end": end, "id": r["id"], "kind": r["kind"], "from": r["from_place"], "to": r["to_place"],
                           "at": r["trip_at"], "has_time": r["has_time"],
                           "when": trip_label(r["trip_at"], r["has_time"], r["when_label"]) if r["trip_at"] else r["when_label"] or "", "seats": r["seats"], "people": r["people"],
                           "text": r["text"] or "", "phone": phone, "phone_old": phone_old, "tg": r["author_username"],
                           "name": r["author_name"], "link": r["link"] or viber_group_link(r["chat"]), "chat": r["chat"], "ts": r["ts"],
                           "carrier": bool(end) or is_carrier(r)})
        out["catalog"] = [dict(row) for row in await tr.pool.fetch("SELECT make, model FROM tr_catalog ORDER BY make, model")]
        out["groups"] = groups
        out["subs"] = [{"id": r["id"], "from": r["frm"], "to": r["dst"]} for r in await tr.pool.fetch(
            "SELECT * FROM tr_subs WHERE user_id=$1 ORDER BY id", uid)]
        if uid in ADMIN_IDS:
            out["model_requests"] = [dict(row) for row in await tr.pool.fetch(
                "SELECT model_key, min(label) AS label, count(*) AS votes FROM tr_model_requests "
                "GROUP BY model_key ORDER BY votes DESC, min(created_at) LIMIT 100")]
            out["waiting"] = []
            for b in await tr.pool.fetch(
                    "SELECT b.id, b.created_at, b.seats, b.pname, t.frm, t.dst, t.at, t.has_time, t.driver_id FROM tr_bookings b "
                    "JOIN tr_trips t ON t.id=b.trip_id WHERE b.status='pending' AND b.created_at < $1 ORDER BY b.created_at",
                    now - 600):
                d = await tr.driver(b["driver_id"]) or {}
                out["waiting"].append({"id": b["id"], "mins": int((now - b["created_at"]) / 60), "route": f"{b['frm']} → {b['dst']}",
                                       "when": trip_when(b["at"], b["has_time"]), "seats": b["seats"], "passenger": b["pname"],
                                       "driver": d.get("name"), "car": d.get("car"), "phone": d.get("phone"),
                                       "tg": d.get("username")})
            out["stats"] = dict(await tr.pool.fetchrow(
                "SELECT (SELECT count(*) FROM tr_drivers) drivers, (SELECT count(*) FROM tr_drivers WHERE NOT verified) "
                "unverified, (SELECT count(*) FROM tr_bookings WHERE created_at > $1) bookings, "
                "(SELECT COALESCE(sum(b.seats*t.price),0) FROM tr_bookings b JOIN tr_trips t ON t.id=b.trip_id "
                "WHERE b.status='accepted' AND t.currency='MDL' AND b.created_at > $2) turnover", now - 7 * 86400, now - 30 * 86400))
            t30 = now - 30 * 86400
            out["report"] = {
                "users": dict(await tr.pool.fetchrow(
                    "SELECT count(*) total, count(*) FILTER (WHERE role='driver') drivers, "
                    "count(*) FILTER (WHERE role='passenger') passengers, count(*) FILTER (WHERE created_at > $1) new7, "
                    "count(*) FILTER (WHERE ref_by IS NOT NULL) invited FROM tr_users", now - 7 * 86400)),
                "dirs": [dict(r) for r in await tr.pool.fetch(
                    "SELECT d AS dir, count(*) n FROM tr_users, jsonb_array_elements_text(COALESCE(dirs,'[]'::jsonb)) d "
                    "GROUP BY d ORDER BY n DESC")],
                "langs": [dict(r) for r in await tr.pool.fetch(
                    "SELECT COALESCE(lang,'ru') lang, count(*) n FROM tr_users GROUP BY 1 ORDER BY n DESC")],
                "searched": [dict(r) for r in await tr.pool.fetch(
                    "SELECT frm, dst, count(*) n, count(DISTINCT user_id) people, count(*) FILTER (WHERE found=0) empty "
                    "FROM tr_searches WHERE at > $1 GROUP BY frm, dst ORDER BY n DESC LIMIT 15", t30)],
                "missing": [dict(r) for r in await tr.pool.fetch(
                    "SELECT frm, dst, count(*) n, count(DISTINCT user_id) people FROM tr_searches "
                    "WHERE at > $1 AND found=0 AND frm<>'' AND dst<>'' GROUP BY frm, dst ORDER BY n DESC LIMIT 10", t30)],
                "kinds": [dict(r) for r in await tr.pool.fetch(
                    "SELECT COALESCE(NULLIF(kind,''),'all') kind, count(*) n FROM tr_searches WHERE at > $1 GROUP BY 1", t30)],
                "funnel": dict(await tr.pool.fetchrow(
                    "SELECT (SELECT count(DISTINCT user_id) FROM tr_searches WHERE at > $1) searchers, "
                    "(SELECT count(*) FROM tr_requests WHERE created_at > $1) requests, "
                    "(SELECT count(*) FROM tr_offers WHERE created_at > $1) offers, "
                    "(SELECT count(*) FROM tr_offers WHERE created_at > $1 AND status='accepted') deals, "
                    "(SELECT count(*) FROM tr_bookings WHERE created_at > $1) bookings, "
                    "(SELECT count(*) FROM tr_bookings WHERE created_at > $1 AND status='accepted') confirmed, "
                    "(SELECT count(*) FROM tr_urgent WHERE created_at > $1) urgent, "
                    "(SELECT count(*) FROM tr_trips WHERE created_at > $1) trips", t30)),
                "urgent": [{"route": f"{r['frm']} → {r['dst']}", "name": r["name"], "phone": r["phone"],
                            "tg": r["username"], "at": r["at"], "seats": r["seats"], "ago": int((now - r["created_at"]) // 60)}
                           for r in await tr.pool.fetch("SELECT * FROM tr_urgent ORDER BY created_at DESC LIMIT 10")],
            }
            out["unverified"] = [{"id": r["user_id"], "name": r["name"], "car": r["car"], "phone": r["phone"],
                                  "photo_versions": photo_versions(_j(r["photos"], [])),
                                  "photos": len(_j(r["photos"], []))} for r in await tr.pool.fetch(
                "SELECT * FROM tr_drivers WHERE NOT verified ORDER BY created_at DESC LIMIT 20")]
        return web.json_response(out)

    async def driver_save(request):
        user = await user_ok(request)
        b = await body(request)
        txt = lambda k, n=80: str(b.get(k) or "").strip()[:n]  # noqa: E731
        p = {"name": txt("name", 40), "phone": re.sub(r"[^\d+ ]", "", txt("phone", 20)).strip(), "car": txt("car"),
             "plate": txt("plate", 12), "routes": txt("routes", 200), "about": txt("about", 300),
             "seats": max(1, min(20, int(b.get("seats") or 4))),
             "amenities": [a for a in (b.get("amenities") or []) if a in AMENITIES],
             "contacts": {c: bool((b.get("contacts") or {}).get(c)) for c in ("viber", "whatsapp", "telegram")}}
        p["vtype"] = b.get("vtype") if b.get("vtype") in ("car", "bus", "minibus") else ("bus" if p["seats"] >= 6 else "car")
        if not p["name"] or not p["phone"] or not p["car"]:
            return web.json_response({"error": "Укажите имя, телефон и машину"}, status=400)
        await tr.save_driver(user["id"], user.get("username"), p)
        return web.json_response({"ok": True})

    async def photo_add(request):
        user = await user_ok(request)
        d = await tr.driver(user["id"])
        if not d:
            return web.json_response({"error": "Сначала сохраните профиль водителя"}, status=400)
        if len(d["photos"]) >= MAX_PHOTOS:
            return web.json_response({"error": f"Не больше {MAX_PHOTOS} фото"}, status=400)
        reader = await request.multipart()
        part = await reader.next()
        data = await part.read(decode=False) if part else b""
        if not data or len(data) > 10 * 1024 * 1024:
            return web.json_response({"error": "Фото не загрузилось (до 10 МБ)"}, status=400)
        # фото храним в Telegram: отправляем водителю в чат бота и запоминаем file_id
        m = await BOT.send_photo(user["id"], BufferedInputFile(data, "car.jpg"),
                                 caption="📸 Фото добавлено в ваш профиль водителя")
        d["photos"].append(m.photo[-1].file_id)
        await tr.set_photos(user["id"], d["photos"])
        return web.json_response({"ok": True, "photos": len(d["photos"])})

    async def photo_del(request):
        user = await user_ok(request)
        d = await tr.driver(user["id"])
        i = int(request.match_info["i"])
        if d and 0 <= i < len(d["photos"]):
            d["photos"].pop(i)
            await tr.set_photos(user["id"], d["photos"])
        return web.json_response({"ok": True})

    PHOTO_CACHE: dict = {}

    async def photo(request):
        uid, i = int(request.match_info["uid"]), int(request.match_info["i"])
        key = (uid, i)
        d = await tr.driver(uid)
        if not d or not 0 <= i < len(d["photos"]):
            raise web.HTTPNotFound()
        fid = d["photos"][i]
        version = request.query.get("rev")
        if version and version != photo_versions([fid])[0]:
            raise web.HTTPNotFound(headers={"Cache-Control": "no-store"})
        if PHOTO_CACHE.get(key, (None,))[0] != fid:
            f = await BOT.get_file(fid)
            buf = await BOT.download_file(f.file_path)
            PHOTO_CACHE[key] = (fid, buf.read())
            if len(PHOTO_CACHE) > 300:
                PHOTO_CACHE.pop(next(iter(PHOTO_CACHE)))
        return web.Response(body=PHOTO_CACHE[key][1], content_type="image/jpeg",
                            headers={"Cache-Control": "private, no-cache" if version else "no-store"})

    async def driver_view(request):
        await user_ok(request)
        uid = int(request.match_info["uid"])
        d = await tr.driver(uid)
        if not d:
            raise web.HTTPNotFound()
        admin = (await user_ok(request))["id"] in ADMIN_IDS
        reviews = []
        for r in await tr.pool.fetch(
                "SELECT r.*, b.pname, b.username FROM tr_reviews r LEFT JOIN tr_bookings b ON b.id=r.booking_id "
                "WHERE r.to_id=$1 AND r.role='driver' ORDER BY r.at DESC LIMIT 50", uid):
            x = {"stars": r["stars"], "text": r["text"], "tags": _j(r["tags"], []), "name": r["name"] or r["pname"],
                 "at": r["at"]}
            if admin:
                x.update(id=r["id"], from_id=r["from_id"], username=r["username"], added=r["booking_id"] is None)
            reviews.append(x)
        return web.json_response({**card(d), "routes": d.get("routes"), "about": d.get("about"),
                                  "seats": d.get("seats"), "reviews_list": reviews})

    async def admin_only(request) -> dict:
        user = await user_ok(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden()
        return user

    def model_key(value):
        return re.sub(r"[\s-]+", "", value.casefold())

    def model_text(value, limit):
        label = " ".join(value.split()) if isinstance(value, str) else ""
        if len(label) > limit or not re.fullmatch(r"[\w .+&'/-]+", label) or not any(c.isalnum() for c in label):
            return ""
        return label

    async def request_model(request):
        uid = (await user_ok(request))["id"]
        label = model_text((await body(request)).get("label"), 60)
        key = model_key(label)
        if len(key) < 2 or not any(c.isalpha() for c in label):
            return web.json_response({"error": "Укажите марку и модель"}, status=400)
        async with tr.pool.acquire() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock($1::bigint)", uid)
            if await conn.fetchval("SELECT 1 FROM tr_catalog WHERE model_key=$1", key):
                return web.json_response({"error": "Модель уже добавлена. Обновите каталог"}, status=409)
            if await conn.fetchval("SELECT count(*) FROM tr_model_requests WHERE user_id=$1", uid) >= 10:
                return web.json_response({"error": "У вас уже 10 открытых запросов"}, status=429)
            saved = await conn.fetchval(
                "INSERT INTO tr_model_requests(model_key,user_id,label,created_at) VALUES($1,$2,$3,$4) "
                "ON CONFLICT DO NOTHING RETURNING true", key, uid, label, time.time())
        return web.json_response({"ok": True, "duplicate": not saved})

    async def resolve_model(request):
        await admin_only(request)
        data = await body(request)
        key = data.get("model_key")
        action = data.get("action")
        if not isinstance(key, str) or action not in ("add", "close"):
            raise web.HTTPBadRequest()
        async with tr.pool.acquire() as conn, conn.transaction():
            if not await conn.fetchval("SELECT 1 FROM tr_model_requests WHERE model_key=$1 FOR UPDATE", key):
                return web.json_response({"error": "Запрос уже обработан"}, status=409)
            if action == "add":
                make, model = model_text(data.get("make"), 24), model_text(data.get("model"), 32)
                if not make or not model or not any(c.isalpha() for c in make):
                    return web.json_response({"error": "Проверьте марку и модель"}, status=400)
                await conn.execute("INSERT INTO tr_catalog(model_key,make,model) VALUES($1,$2,$3) "
                                   "ON CONFLICT DO NOTHING", model_key(make + model), make, model)
            await conn.execute("DELETE FROM tr_model_requests WHERE model_key=$1", key)
        return web.json_response({"ok": True})

    async def save_layout(request):
        await admin_only(request)
        blocks = (await body(request)).get("blocks")
        keys = ("results", "subscribe", "ask", "urgent")
        if (not isinstance(blocks, list) or len(blocks) > 9
                or any(not isinstance(x, str) or (x not in keys and not (x.startswith("text:") and 5 < len(x) <= 205 and x[5:].strip())) for x in blocks)
                or any(blocks.count(k) != 1 for k in keys)):
            return web.json_response({"error":"Проверьте блоки ленты"}, status=400)
        await tr.pool.execute("INSERT INTO tr_layout VALUES(1,$1::jsonb) ON CONFLICT(id) DO UPDATE SET blocks=EXCLUDED.blocks", json.dumps(blocks))
        return web.json_response({"ok": True})

    async def review_admin_del(request):
        await admin_only(request)
        await tr.pool.execute("DELETE FROM tr_reviews WHERE id=$1", int(request.match_info["id"]))
        return web.json_response({"ok": True})

    async def routes_save(request):
        """Водитель: «Мои маршруты» — по ним заявки пассажиров наверху и уведомления."""
        user = await user_ok(request)
        if not await tr.driver(user["id"]):
            return web.json_response({"error": "Сначала заполните профиль водителя"}, status=400)
        b = await body(request)
        pairs = [(str(a).strip()[:40], str(c).strip()[:40]) for a, c in (b.get("routes") or [])[:12] if str(a).strip() and str(c).strip()]
        await tr.pool.execute("UPDATE tr_drivers SET routes=$2, updated_at=$3 WHERE user_id=$1", user["id"],
                              ", ".join(f"{a} ⇄ {c}" for a, c in pairs), time.time())
        return web.json_response({"ok": True})

    async def search_log(request):
        """Что ищут: маршрут, день и сколько нашлось — для отчёта в админке."""
        user = await user_ok(request)
        b = await body(request)
        frm, dst = str(b.get("from") or "").strip()[:40], str(b.get("to") or "").strip()[:40]
        if frm or dst:
            await tr.pool.execute("INSERT INTO tr_searches (user_id, frm, dst, day, kind, found, at) VALUES ($1,$2,$3,$4,$5,$6,$7)",
                                  user["id"], frm, dst, str(b.get("day") or "")[:10], str(b.get("kind") or "")[:8],
                                  int(b.get("found") or 0), time.time())
        return web.json_response({"ok": True})

    async def trip_add(request):
        user = await user_ok(request)
        d = await tr.driver(user["id"])
        if not d:
            return web.json_response({"error": "Сначала заполните профиль водителя"}, status=400)
        b = await body(request)
        frm, dst = str(b.get("from") or "").strip()[:40], str(b.get("to") or "").strip()[:40]
        try:
            clock = optional_time(b.get("time"))
            at = departure(b.get("date"), clock)
            price, seats = int(b.get("price") or 0), int(b.get("seats") or 0)
        except (TypeError, ValueError):
            return web.json_response({"error": "Проверьте дату, цену и места"}, status=400)
        if not frm or not dst or price <= 0 or not 1 <= seats <= 20 or at < time.time() - 3600:
            return web.json_response({"error": "Заполните откуда, куда, дату, цену и места"}, status=400)
        stops = b.get("stops") or []
        currency = currency_code(b)
        if isinstance(stops, str):
            stops = [x.strip() for x in stops.split(",") if x.strip()]
        if not isinstance(stops, list) or len(stops) > 6 or any(not isinstance(c, str) for c in stops):
            raise web.HTTPBadRequest(text="Проверьте остановки")
        cities = {city_key(c): c for c in PLACES}
        stops = [cities.get(city_key(c)) for c in stops]
        if None in stops or len({city_key(c) for c in [frm, *stops, dst]}) != len(stops) + 2:
            return web.json_response({"error": "Выберите разные города из списка"}, status=400)
        tid = await tr.pool.fetchval(
            "INSERT INTO tr_trips (driver_id, frm, dst, at, seats, price, pickup, note, created_at, dropoff, stops, has_time, currency) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11::jsonb,$12,$13) RETURNING id", user["id"], frm, dst, at, seats, price,
            str(b.get("pickup") or "").strip()[:80], str(b.get("note") or "").strip()[:200], time.time(),
            str(b.get("dropoff") or "").strip()[:80], json.dumps(stops, ensure_ascii=False), bool(clock), currency)
        # пассажиры, которые на этот день ищут машину по этому маршруту, узнают сразу
        t = await tr.trip(tid)
        day = datetime.fromtimestamp(at, TZ).strftime("%Y-%m-%d")
        sent, told = 0, set()
        for r in await tr.pool.fetch("SELECT * FROM tr_requests WHERE active AND day=$1", day):
            # Published trips sell seats. Private transfers require a direct quote.
            if r["transport"] != "any" and r["transport"] != card(d)["vtype"]:
                continue
            if r["passenger_id"] == user["id"] and PUBLIC or not trip_serves(t, r["frm"], r["dst"]):
                continue
            try:
                await BOT.send_message(
                    r["passenger_id"], f"🚐 <b>Появилась машина по вашему запросу</b>\n{html.escape(frm)} → {html.escape(dst)}, "
                    f"{trip_when(at, bool(clock))} · {price} {currency}/место\n🚘 {html.escape(d.get('car') or '')} · {html.escape(d.get('name') or '')}",
                    parse_mode="HTML", reply_markup=app_kb("🚐 Посмотреть и забронировать", f"tr&t={tid}"))
                sent += 1
                told.add(r["passenger_id"])
            except Exception as e:  # noqa: BLE001
                log.info("trip→request notify: %s", e)
        for r in await tr.pool.fetch("SELECT * FROM tr_subs"):
            if r["user_id"] in told or (r["user_id"] == user["id"] and PUBLIC) or not trip_serves(t, r["frm"], r["dst"]):
                continue
            told.add(r["user_id"])
            try:
                await BOT.send_message(
                    r["user_id"], f"🔔 <b>Новая машина по вашей подписке</b>\n{html.escape(frm)} → {html.escape(dst)}, "
                    f"{trip_when(at, bool(clock))} · {price} {currency}/место\n🚘 {html.escape(d.get('car') or '')} · {html.escape(d.get('name') or '')}",
                    parse_mode="HTML", reply_markup=app_kb("🚐 Посмотреть и забронировать", f"tr&t={tid}"))
                sent += 1
            except Exception as e:  # noqa: BLE001
                log.info("trip→sub notify: %s", e)
        return web.json_response({"ok": True, "id": tid, "notified": sent})

    async def finish_trip(request):
        user = await user_ok(request)
        tid = int(request.match_info["id"])
        now = datetime.now(TZ)
        tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        async with tr.pool.acquire() as conn, conn.transaction():
            await conn.fetchval("SELECT id FROM tr_trips WHERE id=$1 AND driver_id=$2 FOR UPDATE", tid, user["id"])
            done = await conn.fetchval(
                "UPDATE tr_trips SET active=false, completed_at=$3 WHERE id=$1 AND driver_id=$2 AND active "
                "AND (at <= $3 OR (NOT has_time AND at < $4)) "
                "AND EXISTS(SELECT 1 FROM tr_bookings WHERE trip_id=$1 AND status='accepted') RETURNING id",
                tid, user["id"], now.timestamp(), tomorrow.timestamp())
            if not done:
                return web.json_response({"error":"Завершить поездку пока нельзя"}, status=400)
            await conn.execute("UPDATE tr_bookings SET status='declined' WHERE trip_id=$1 AND status='pending'", tid)
        return web.json_response({"ok": True})

    async def trip_del(request):
        user = await user_ok(request)
        await tr.pool.execute("UPDATE tr_trips SET active=FALSE WHERE id=$1 AND driver_id=$2",
                              int(request.match_info["id"]), user["id"])
        return web.json_response({"ok": True})

    async def book(request):
        user = await user_ok(request)
        b = await body(request)
        t = await tr.trip(int(b.get("trip_id") or 0))
        if not t or not t["active"]:
            return web.json_response({"error": "Поездка не найдена"}, status=404)
        if t["driver_id"] == user["id"] and PUBLIC:
            return web.json_response({"error": "Это ваша поездка"}, status=400)
        seats = max(1, min(8, int(b.get("seats") or 1)))
        if await tr.free_seats(t) < seats:
            return web.json_response({"error": "Столько свободных мест нет"}, status=400)
        name = str(b.get("name") or user.get("first_name") or "").strip()[:40]
        phone = re.sub(r"[^\d+ ]", "", str(b.get("phone") or "")).strip()[:20]
        if not phone:
            return web.json_response({"error": "Укажите телефон — водитель получит его после «Принять»"}, status=400)
        msg = str(b.get("msg") or "").strip()[:300]
        async with tr.pool.acquire() as conn, conn.transaction():
            if not await conn.fetchval("SELECT id FROM tr_trips WHERE id=$1 AND active FOR UPDATE", t["id"]):
                return web.json_response({"error": "Поездка закрыта"}, status=409)
            bid = await conn.fetchval(
                "INSERT INTO tr_bookings (trip_id, passenger_id, pname, pphone, username, seats, msg, created_at, pickup_point) "
                "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id", t["id"], user["id"], name, phone, user.get("username"),
                seats, msg, time.time(), pickup_point(b))
        try:
            await BOT.send_message(
                t["driver_id"],
                f"🙋 <b>Новая заявка на {seats} мест(а)</b>\n{html.escape(t['frm'])} → {html.escape(t['dst'])}, "
                f"{trip_when(t['at'], t['has_time'])}\n👤 {html.escape(name or 'пассажир')}"
                + (f"\n💬 «{html.escape(msg)}»" if msg else "")
                + f"\n💰 {t['price'] * seats} {t['currency']}\n\nТелефон пассажира придёт после «Принять».",
                parse_mode="HTML", reply_markup=booking_kb(bid))
        except Exception as e:  # noqa: BLE001
            log.info("book notify: %s", e)
        d = await tr.driver(t["driver_id"]) or {}
        if "instant" in (d.get("amenities") or []):      # мгновенная бронь: без ожидания «Принять»
            ok, msg = await decide(tr, bid, t["driver_id"], True)
            if not ok:
                await tr.pool.execute("UPDATE tr_bookings SET status='declined' WHERE id=$1 AND status='pending'", bid)
                return web.json_response({"error": msg}, status=409)
        return web.json_response({"ok": True, "id": bid, "instant": "instant" in (d.get("amenities") or [])})

    async def booking_act(request):
        user = await user_ok(request)
        bid = int(request.match_info["id"])
        a = (await body(request)).get("action")
        if a in ("accept", "decline"):
            ok, msg = await decide(tr, bid, user["id"], a == "accept")
            return web.json_response({"ok": ok, "error": None if ok else msg}, status=200 if ok else 400)
        if a == "cancel":
            b = await tr.booking(bid)
            if b and b["passenger_id"] == user["id"] and b["completed_at"] is None and b["status"] in ("pending", "accepted"):
                async with tr.pool.acquire() as conn, conn.transaction():
                    await conn.fetchval("SELECT id FROM tr_trips WHERE id=$1 FOR UPDATE", b["trip_id"])
                    if not await conn.fetchval(
                            "UPDATE tr_bookings SET status='cancelled', decided_at=$2 WHERE id=$1 "
                            "AND status IN ('accepted','pending') AND EXISTS(SELECT 1 FROM tr_trips "
                            "WHERE id=$3 AND completed_at IS NULL) RETURNING id", bid, time.time(), b["trip_id"]):
                        return web.json_response({"error": "Бронь уже закрыта"}, status=409)
                try:
                    await BOT.send_message(b["driver_id"], f"↩️ Пассажир {html.escape(b['pname'] or '')} отменил бронь: "
                                           f"{html.escape(b['frm'])} → {html.escape(b['dst'])}, {trip_when(b['at'], b['has_time'])}")
                except Exception:  # noqa: BLE001
                    pass
            return web.json_response({"ok": True})
        return web.json_response({"error": "?"}, status=400)

    async def review(request):
        user = await user_ok(request)
        b = await body(request)
        bk = await tr.booking(int(b.get("booking_id") or 0))
        uid = user["id"]
        if not bk or uid not in (bk["driver_id"], bk["passenger_id"]) or bk["status"] != "accepted":
            return web.json_response({"error": "Бронь не найдена"}, status=404)
        if not can_review(bk):
            return web.json_response({"error": "Отзыв доступен после завершения поездки"}, status=403)
        to_id = bk["passenger_id"] if uid == bk["driver_id"] else bk["driver_id"]
        role = "driver" if to_id == bk["driver_id"] else "passenger"
        stars = max(1, min(5, int(b.get("stars") or 5)))
        tags = [str(t)[:30] for t in (b.get("tags") or [])][:6]
        await tr.pool.execute(
            "INSERT INTO tr_reviews (booking_id, from_id, to_id, role, stars, tags, text, at) VALUES "
            "($1,$2,$3,$4,$5,$6::jsonb,$7,$8) ON CONFLICT (booking_id, from_id) DO UPDATE SET stars=$5, tags=$6::jsonb, "
            "text=$7, at=$8", bk["id"], uid, to_id, role, stars, json.dumps(tags, ensure_ascii=False),
            str(b.get("text") or "").strip()[:500], time.time())
        return web.json_response({"ok": True})

    async def loc(request):
        user = await user_ok(request)
        bk = await tr.booking(int(request.match_info["id"]))
        uid = user["id"]
        if not bk or uid not in (bk["driver_id"], bk["passenger_id"]) or bk["status"] != "accepted":
            return web.json_response({"error": "Бронь не найдена"}, status=404)
        now = time.time()

        async def point(u):
            r = await tr.pool.fetchrow("SELECT * FROM tr_loc WHERE user_id=$1 AND until > $2", u, now)
            return {"lat": r["lat"], "lon": r["lon"], "ago": int(now - r["at"])} if r else None
        drv, pas = await point(bk["driver_id"]), await point(bk["passenger_id"])
        eta = None
        if drv and pas:
            dist = km(drv["lat"], drv["lon"], pas["lat"], pas["lon"]) * 1.3   # по дорогам примерно на треть длиннее
            eta = {"km": round(dist, 1), "min": max(1, round(dist / 40 * 60))}
        return web.json_response({"driver": drv, "passenger": pas, "eta": eta, "i_am_driver": uid == bk["driver_id"]})

    async def urgent(request):
        """⚡ Уехать сейчас: человек просит перезвонить — диспетчеру сразу 🚨 с кнопками звонка."""
        user = await user_ok(request)
        b = await body(request)
        frm, dst = str(b.get("from") or "").strip()[:40], str(b.get("to") or "").strip()[:40]
        name = str(b.get("name") or user.get("first_name") or "").strip()[:40]
        phone = re.sub(r"[^\d+ ]", "", str(b.get("phone") or "")).strip()[:20]
        seats = max(1, min(8, int(b.get("seats") or 1)))
        at = str(b.get("when") or "сейчас").strip()[:20]
        note = str(b.get("note") or "").strip()[:200]
        if not frm or not dst:
            return web.json_response({"error": "Укажите откуда и куда"}, status=400)
        if len(re.sub(r"\D", "", phone)) < 6:
            return web.json_response({"error": "Укажите телефон — мы перезвоним"}, status=400)
        await tr.pool.execute(
            "INSERT INTO tr_urgent (user_id, name, phone, username, frm, dst, seats, at, note, created_at) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)", user["id"], name, phone, user.get("username"), frm, dst, seats, at,
            note, time.time())
        route = f"{frm} → {dst}"
        tgu = f" · @{user['username']}" if user.get("username") else ""
        text = f"Здравствуйте, {name}! По трансферу {route}, {seats} чел., {at}."
        for a in ADMIN_IDS:
            try:
                await BOT.send_message(a, f"⚡ <b>Срочный трансфер</b>\n{html.escape(route)} · {seats} чел. · {html.escape(at)}\n"
                                       f"👤 {html.escape(name)} · 📞 {html.escape(phone)}{html.escape(tgu)}"
                                       + (f"\n«{html.escape(note)}»" if note else "") + pickup_message(pickup_point(b)) + "\n\nПерезвоните в течение 5 минут:",
                                       parse_mode="HTML", disable_web_page_preview=True, reply_markup=InlineKeyboardMarkup(inline_keyboard=reach_kb(phone, text)))
            except Exception:  # noqa: BLE001
                pass
        return web.json_response({"ok": True})

    async def req_add(request):
        user = await user_ok(request)
        b = await body(request)
        frm, dst = str(b.get("from") or "").strip()[:40], str(b.get("to") or "").strip()[:40]
        day = str(b.get("date") or "")
        try:
            clock = optional_time(b.get("time"))
            departure(day, clock)
            ok_day = datetime.strptime(day, "%Y-%m-%d").date() >= datetime.now(TZ).date()
        except ValueError:
            return web.json_response({"error": "Проверьте дату и время"}, status=400)
        name = str(b.get("name") or user.get("first_name") or "").strip()[:40]
        phone = re.sub(r"[^\d+ ]", "", str(b.get("phone") or "")).strip()[:20]
        seats = max(1, min(8, int(b.get("seats") or 1)))
        if not frm or not dst or not ok_day:
            return web.json_response({"error": "Укажите откуда, куда и дату"}, status=400)
        if not phone:
            return web.json_response({"error": "Укажите телефон — водитель получит его, когда вы примете его предложение"}, status=400)
        note = str(b.get("note") or "").strip()[:200]
        transport = str(b.get("transport") or "any")
        if transport not in REQUEST_TYPES:
            return web.json_response({"error": "Выберите транспорт"}, status=400)
        rid = await tr.pool.fetchval(
            "INSERT INTO tr_requests (passenger_id, pname, pphone, username, frm, dst, day, seats, note, created_at, desired_time, pickup_point, transport) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13) RETURNING id", user["id"], name, phone, user.get("username"),
            frm, dst, day, seats, note, time.time(), clock or None, pickup_point(b), transport)
        # кому сказать: у кого есть поездка по пути на этот день (±1), кто часто ездит этим маршрутом или указал его в профиле
        drivers = set()
        d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=TZ).timestamp()
        for t in await tr.pool.fetch("SELECT * FROM tr_trips WHERE active AND at BETWEEN $1 AND $2", d0 - 86400, d0 + 2 * 86400):
            if trip_serves(dict(t), frm, dst):
                drivers.add(t["driver_id"])
        for t in await tr.pool.fetch("SELECT DISTINCT driver_id, frm, dst, stops FROM tr_trips WHERE created_at > $1", time.time() - 90 * 86400):
            if trip_serves(dict(t), frm, dst):
                drivers.add(t["driver_id"])
        for d in await tr.pool.fetch("SELECT user_id, routes FROM tr_drivers WHERE routes <> ''"):
            words = re.findall(r"[\wё'-]+", (d["routes"] or "").lower())
            if any(same_city(w, frm) for w in words) and any(same_city(w, dst) for w in words):
                drivers.add(d["user_id"])
        if PUBLIC:
            drivers.discard(user["id"])
        sent = 0
        for uid in drivers:
            try:
                await BOT.send_message(
                    uid, f"🙋 <b>Пассажир ищет машину</b>\n{html.escape(frm)} → {html.escape(dst)}, {request_when(day, clock)} · "
                    f"мест: {seats}\n{REQUEST_TYPES[transport]}" + (f"\n💬 «{html.escape(note)}»" if note else "")
                    + "\n\nПредложите цену — если пассажир согласится, вы получите его телефон.",
                    parse_mode="HTML", reply_markup=app_kb("💬 Предложить цену", f"tr&tab=driver&r={rid}"))
                sent += 1
            except Exception as e:  # noqa: BLE001
                log.info("request notify %s: %s", uid, e)
            await asyncio.sleep(0.05)
        return web.json_response({"ok": True, "id": rid, "notified": sent})

    async def req_del(request):
        user = await user_ok(request)
        await tr.pool.execute("UPDATE tr_requests SET active=FALSE, pickup_point=NULL WHERE id=$1 AND passenger_id=$2",
                              int(request.match_info["id"]), user["id"])
        return web.json_response({"ok": True})

    async def offer_add(request):
        user = await user_ok(request)
        d = await tr.driver(user["id"])
        if not d:
            return web.json_response({"error": "Сначала заполните профиль водителя"}, status=400)
        b = await body(request)
        r = await tr.pool.fetchrow("SELECT * FROM tr_requests WHERE id=$1 AND active", int(b.get("request_id") or 0))
        if not r:
            return web.json_response({"error": "Пассажир уже нашёл машину"}, status=404)
        if r["passenger_id"] == user["id"] and PUBLIC:
            return web.json_response({"error": "Это ваш запрос"}, status=400)
        try:
            price = int(b.get("price") or 0)
        except (TypeError, ValueError):
            price = 0
        if r["transport"] == "transfer" and b.get("price_unit") != "trip":
            return web.json_response({"error": "Обновите приложение и укажите цену за весь трансфер"}, status=400)
        if not 0 < price <= 2147483647:
            return web.json_response({"error": "Укажите цену"}, status=400)
        try:
            at = optional_time(b.get("time"))
        except ValueError:
            return web.json_response({"error": "Проверьте время"}, status=400)
        note = str(b.get("note") or "").strip()[:200]
        currency = currency_code(b)
        oid = await tr.pool.fetchval(
            "INSERT INTO tr_offers (request_id, driver_id, price, at, note, created_at, currency) VALUES ($1,$2,$3,$4,$5,$6,$7) "
            "ON CONFLICT (request_id, driver_id) DO UPDATE SET currency=$7, price=$3, at=$4, note=$5, status='pending', created_at=$6 "
            "RETURNING id", r["id"], user["id"], price, at, note, time.time(), currency)
        badges = " · ".join(x for x in ("✓ проверен" if d.get("verified") else "", "📞 телефон подтверждён" if d.get("phone_ok") else "",
                                         f"★ {d['rating']}" if d.get("rating") else "★ новый") if x)
        try:
            await BOT.send_message(
                r["passenger_id"],
                f"🚐 <b>Водитель предлагает место</b>\n{html.escape(r['frm'])} → {html.escape(r['dst'])}, {day_label(r['day'])}"
                + (f" в {html.escape(at)}" if at else "") + f"\n{REQUEST_TYPES[r['transport']]}\n💰 <b>{offer_amount(r['transport'], price, r['seats'], currency)}</b>\n"
                f"👤 {html.escape(d.get('name') or '')} · 🚘 {html.escape(d.get('car') or '')}\n{badges} · {d.get('trips') or 0} поездок"
                + (f"\n💬 «{html.escape(note)}»" if note else "") + "\n\nПримете — получите телефон водителя.",
                parse_mode="HTML", reply_markup=offer_kb(oid))
        except Exception as e:  # noqa: BLE001
            log.info("offer notify: %s", e)
        return web.json_response({"ok": True, "id": oid})

    async def offer_act(request):
        user = await user_ok(request)
        a = (await body(request)).get("action")
        ok, msg = await offer_decide(tr, int(request.match_info["id"]), user["id"], a == "accept")
        return web.json_response({"ok": ok, "error": None if ok else msg}, status=200 if ok else 400)

    async def prefs(request):
        user = await user_ok(request)
        b = await body(request)
        dirs = [x for x in (b.get("dirs") or []) if x in ("ua", "pmr", "gag", "md", "all")][:5]
        lang = b.get("lang") if b.get("lang") in ("ru", "uk", "ro") else None
        role = b.get("role") if b.get("role") in ("driver", "passenger") else None
        await tr.pool.execute(
            "INSERT INTO tr_users (user_id, dirs, lang, role, created_at) VALUES ($1,$2::jsonb,$3,$4,$5) "
            "ON CONFLICT (user_id) DO UPDATE SET dirs=CASE WHEN $6 THEN $2::jsonb ELSE tr_users.dirs END, "
            "lang=COALESCE($3, tr_users.lang), role=COALESCE($4, tr_users.role)",
            user["id"], json.dumps(dirs), lang, role, time.time(), "dirs" in b)
        if lang:
            from rides import i18n
            i18n.LANG[user["id"]] = (lang, time.time())
        return web.json_response({"ok": True})

    async def sub_add(request):
        user = await user_ok(request)
        b = await body(request)
        frm, dst = str(b.get("from") or "").strip()[:40], str(b.get("to") or "").strip()[:40]
        if not frm or not dst:
            return web.json_response({"error": "Укажите откуда и куда"}, status=400)
        await tr.pool.execute("INSERT INTO tr_subs (user_id, frm, dst, created_at) VALUES ($1,$2,$3,$4) "
                              "ON CONFLICT DO NOTHING", user["id"], frm, dst, time.time())
        return web.json_response({"ok": True})

    async def sub_del(request):
        user = await user_ok(request)
        await tr.pool.execute("DELETE FROM tr_subs WHERE id=$1 AND user_id=$2", int(request.match_info["id"]), user["id"])
        return web.json_response({"ok": True})

    async def verify(request):
        user = await auth(request)
        if user["id"] not in ADMIN_IDS:
            raise web.HTTPForbidden()
        uid = int(request.match_info["uid"])
        await tr.pool.execute("UPDATE tr_drivers SET verified=$2 WHERE user_id=$1", uid,
                              (await body(request)).get("verified", True) is not False)
        return web.json_response({"ok": True})

    r = app.router
    r.add_get("/app/api/tr/state", state)
    r.add_post("/app/api/tr/driver", driver_save)
    r.add_post("/app/api/tr/photo", photo_add)
    r.add_route("DELETE", "/app/api/tr/photo/{i:\\d+}", photo_del)
    r.add_get("/app/tr/photo/{uid:\\d+}/{i:\\d+}", photo)
    r.add_get("/app/api/tr/driver/{uid:\\d+}", driver_view)
    r.add_post("/app/api/tr/trip", trip_add)
    r.add_route("DELETE", "/app/api/tr/trip/{id:\\d+}", trip_del)
    r.add_post("/app/api/tr/book", book)
    r.add_post("/app/api/tr/booking/{id:\\d+}", booking_act)
    r.add_post("/app/api/tr/review", review)
    r.add_get("/app/api/tr/loc/{id:\\d+}", loc)
    r.add_post("/app/api/tr/verify/{uid:\\d+}", verify)
    r.add_post("/app/api/tr/request", req_add)
    r.add_post("/app/api/tr/urgent", urgent)
    r.add_post("/app/api/tr/search", search_log)
    r.add_post("/app/api/tr/routes", routes_save)
    r.add_post("/app/api/tr/model-request", request_model)
    r.add_post("/app/api/tr/admin/model", resolve_model)
    r.add_post("/app/api/tr/admin/layout", save_layout)
    r.add_post(r"/app/api/tr/trip/{id:\d+}/finish", finish_trip)
    r.add_route("DELETE", "/app/api/tr/admin/review/{id:\\d+}", review_admin_del)
    r.add_post("/app/api/tr/prefs", prefs)
    r.add_post("/app/api/tr/sub", sub_add)
    r.add_route("DELETE", "/app/api/tr/sub/{id:\\d+}", sub_del)
    r.add_route("DELETE", "/app/api/tr/request/{id:\\d+}", req_del)
    r.add_post("/app/api/tr/offer", offer_add)
    r.add_post("/app/api/tr/offer/{id:\\d+}", offer_act)
