"""Рассылка нового объявления тем, у кого подходит фильтр."""
import asyncio
import html
import logging
import time
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from .carrier import is_carrier
from .db import RidesDB
from .filters import matches
from .posts import WEBAPP_URL, format_post, post_to_parsed
from .timeparse import TZ

log = logging.getLogger("rides.notifier")


def notify_keyboard(post: dict, filter_id: int | None) -> InlineKeyboardMarkup:
    """📋 Номер (копирует) · 🔎 Открыть (Mini App на этой поездке) · 🔕 Не присылать этот маршрут."""
    from .api import _phone  # здесь, чтобы не было циклического импорта
    row = []
    phone = _phone(post)
    if phone:
        row.append(InlineKeyboardButton(text="📋 Номер", copy_text=CopyTextButton(text=phone)))
    elif post.get("author_username"):
        row.append(InlineKeyboardButton(text="✉️ Написать", url=f"https://t.me/{post['author_username']}"))
    if post.get("id"):
        row.append(InlineKeyboardButton(text="🔎 Открыть", web_app=WebAppInfo(url=f"{WEBAPP_URL}?p={post['id']}")))
    rows = [row] if row else []
    link = post.get("link") or ""
    if post.get("source") == "group" and link.startswith("https://t.me/"):
        rows.append([InlineKeyboardButton(text="💬 Открыть сообщение в группе", url=link)])
    else:
        from .posts import viber_group_link
        if viber := viber_group_link(post.get("chat")):
            rows.append([InlineKeyboardButton(text="💜 Группа в Viber", url=viber)])
    if filter_id:
        rows.append([InlineKeyboardButton(text="🔕 Не присылать этот маршрут", callback_data=f"r:fmute:{filter_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _in_window(post: dict, f) -> bool:
    """Подходит ли время поездки под окно маршрута (например, 17:00–20:00). Без окна — всегда.
    Поездка без точного времени в окно не попадает только если день точно другой — такие тоже присылаем."""
    if not (f.time_from and f.time_to) or not post.get("has_time"):
        return True
    def mins(s):
        h, m = (int(x) for x in s.split(":"))
        return h * 60 + m
    t = datetime.fromtimestamp(post["trip_at"], TZ)
    n, a, b = t.hour * 60 + t.minute, mins(f.time_from), mins(f.time_to)
    return a <= n <= b if a <= b else (n >= a or n <= b)


def _mins(s):
    try:
        h, m = (int(x) for x in s.split(":"))
        return h * 60 + m
    except (ValueError, AttributeError):
        return None


def _in_quiet(window: tuple[str, str], at: datetime | None = None) -> bool:
    """Время внутри окна? Окно может переходить через полночь: 23:00–07:00."""
    a, b = _mins(window[0]), _mins(window[1])
    if a is None or b is None or a == b:
        return False
    at = at or datetime.now(TZ)
    n = at.hour * 60 + at.minute
    return a <= n < b if a < b else (n >= a or n < b)


def _window_start(window: tuple[str, str], now: datetime) -> float:
    """Когда началось текущее окно (now внутри него): сегодня в «с» или вчера, если окно через полночь."""
    a = _mins(window[0]) or 0
    start = now.replace(hour=a // 60, minute=a % 60, second=0, microsecond=0)
    if start > now:
        start -= timedelta(days=1)
    return start.timestamp()


class Notifier:
    def __init__(self, bot: Bot, db: RidesDB):
        self.bot = bot
        self.db = db

    async def dispatch(self, post: dict) -> int:
        """Заявку пассажира получают водители, свободную машину — пассажиры. Перевозчиков не рассылаем."""
        if is_carrier(post):
            return 0
        parsed = post_to_parsed(post)
        text = format_post(post)
        quiet = {uid for uid, w in (await self.db.quiet_users()).items() if _in_quiet(w)}
        # «Только в своё время»: вне окон не шлём — придёт сводкой в начале следующего окна
        waiting = {uid for uid, (ws, _) in (await self.db.window_users()).items()
                   if not any(_in_quiet(w) for w in ws)}
        sent = 0
        for user, filters in await self.db.recipients(want=post["kind"]):
            if user.user_id == post.get("author_id") or user.user_id in waiting:
                continue
            hit = next((f for f in filters if matches(f, parsed) and _in_window(post, f)), None)
            if hit is None:
                continue
            kb = notify_keyboard(post, hit.id)
            for _attempt in range(2):
                try:
                    await self.bot.send_message(user.user_id, text, reply_markup=kb, parse_mode="HTML",
                                                disable_web_page_preview=True,
                                                disable_notification=user.user_id in quiet)
                    sent += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)
                except TelegramForbiddenError:
                    await self.db.set_active(user.user_id, False)  # заблокировал бота
                    break
                except Exception as e:  # noqa: BLE001
                    log.warning("Не отправилось %s: %s", user.user_id, e)
                    break
            await asyncio.sleep(0.04)  # лимит Telegram ~30 сообщений/сек
        if sent:
            try:
                await self.db.log_event(None, "notify", {"n": sent, "kind": post["kind"]})
            except Exception:  # noqa: BLE001
                pass
        return sent

    async def window_digests(self) -> None:
        """Раз в минуту: у кого началось окно «присылать в своё время» — одна сводка того,
        что пришло вне окон и ещё актуально (уехавших не показываем)."""
        while True:
            await asyncio.sleep(60)
            try:
                await self._window_round()
            except Exception as e:  # noqa: BLE001
                log.warning("Сводка по окнам: %s", e)

    async def _window_round(self):
        users = await self.db.window_users()
        now = datetime.now(TZ)
        due = {}
        for uid, (ws, last) in users.items():
            cur = next((w for w in ws if _in_quiet(w, now)), None)
            if cur and last < _window_start(cur, now):
                due[uid] = (ws, last)
        if not due:
            return
        quiet = {uid for uid, w in (await self.db.quiet_users()).items() if _in_quiet(w)}
        live = {k: await self.db.live_posts(k, 1000) for k in ("passenger", "driver")}
        targets = {k: {u.user_id: fs for u, fs in await self.db.recipients(want=k) if u.user_id in due} for k in live}
        for uid, (ws, last) in due.items():
            since = max(last, time.time() - 86400)
            hits = []
            for k, posts in live.items():
                filters = targets[k].get(uid)
                if not filters:
                    continue
                for p in posts:
                    if (p.get("ts") or 0) <= since or p.get("author_id") == uid or is_carrier(p):
                        continue
                    if any(_in_quiet(w, datetime.fromtimestamp(p["ts"], TZ)) for w in ws):
                        continue   # пришло в окне — уже отправлено сразу
                    parsed = post_to_parsed(p)
                    if any(matches(f, parsed) and _in_window(p, f) for f in filters):
                        hits.append(p)
            await self.db.set_windows_sent(uid, time.time())
            if hits:
                await self._send_digest(uid, hits, uid in quiet)

    async def _send_digest(self, uid: int, posts: list[dict], silent: bool):
        from .api import _phone
        from .filters import merge_duplicates
        from .posts import trip_label
        posts = merge_duplicates(sorted(posts, key=lambda p: p["trip_at"]), _phone)
        lines = [f"🕐 <b>Пока вас не было — {len(posts)} {_plural(len(posts))} по вашим маршрутам</b>", ""]
        for p in posts[:15]:
            route = " → ".join(x for x in (p.get("from_place"), p.get("to_place")) if x) or "маршрут не указан"
            who = "🚗" if p["kind"] == "driver" else "🙋"
            when = trip_label(p["trip_at"], p["has_time"], p.get("when_label"))
            phone = _phone(p)
            lines.append(f"{who} {html.escape(when)} · <b>{html.escape(route)}</b>"
                         + (f" · <code>{html.escape(phone)}</code>" if phone else ""))
        if len(posts) > 15:
            lines.append(f"…и ещё {len(posts) - 15}")
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔎 Открыть все",
                                                                         web_app=WebAppInfo(url=WEBAPP_URL))]])
        try:
            await self.bot.send_message(uid, "\n".join(lines), reply_markup=kb, parse_mode="HTML",
                                        disable_web_page_preview=True, disable_notification=silent)
        except TelegramForbiddenError:
            await self.db.set_active(uid, False)
        except Exception as e:  # noqa: BLE001
            log.warning("Сводка %s: %s", uid, e)


def _plural(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "поездка"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "поездки"
    return "поездок"
