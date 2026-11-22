"""Подсказки админу: «Ищут, но нет» — маршруты, которые часто ищут в Mini App, а находят ничего.

Раз в день (RIDES_DIGEST_HOUR, по умолчанию 9:00 по Кишинёву) бот присылает админам список за сутки.
Команда /empty [дней] — то же самое по запросу.
"""
import asyncio
import html
import logging
import os
import time
from datetime import datetime, timedelta

from aiogram import Bot

from .db import RidesDB
from .parsing import DRIVER
from .timeparse import TZ

log = logging.getLogger("rides.digest")
DIGEST_HOUR = int(os.environ.get("RIDES_DIGEST_HOUR", "9"))


def _admins() -> set[int]:
    return {int(x) for x in os.environ.get("ADMIN_CHAT_ID", "1657186014").replace(" ", "").split(",") if x}


def _who(mode: str | None) -> str:
    # В поиске mode — какой список открыт: driver — свободные машины (ищет пассажир)
    return "ищут машину" if mode == DRIVER else "ищут пассажиров"


async def empty_text(db: RidesDB, days: int = 1) -> str:
    rows = await db.empty_searches(time.time() - days * 86400, _admins())
    period = "сутки" if days == 1 else f"{days} дн."
    if not rows:
        return f"📭 Ищут, но нет — за {period} таких маршрутов нет. Лента закрывает спрос 👍"
    lines = [f"📭 <b>Ищут, но нет</b> — за {period}:", ""]
    for r in rows:
        lines.append(f"• <b>{html.escape(r['frm'])} → {html.escape(r['dst'])}</b> — {_who(r['mode'])}: "
                     f"{r['n']} поисков, {r['people']} чел., находили в среднем {r['found']}")
    lines += ["", "Где взять: /findgroups " + html.escape(rows[0]["dst"].lower())
              + " — поискать группы этого направления, или позвать водителей в свою группу."]
    return "\n".join(lines)


async def daily_digest(bot: Bot, db: RidesDB) -> None:
    """Каждый день в DIGEST_HOUR присылает админам «Ищут, но нет» за сутки."""
    while True:
        now = datetime.now(TZ)
        nxt = now.replace(hour=DIGEST_HOUR, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        await asyncio.sleep((nxt - now).total_seconds())
        try:
            text = await empty_text(db, 1)
            for admin in _admins():
                await bot.send_message(admin, text, parse_mode="HTML", disable_web_page_preview=True)
        except Exception as e:  # noqa: BLE001
            log.warning("Ищут, но нет: %s", e)
