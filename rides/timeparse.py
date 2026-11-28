"""Когда поездка и до какого момента заявка актуальна (время Молдовы)."""
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Chisinau")

NOW_HOURS = 2       # «сейчас», «срочно», «на ближайшее время»
DEFAULT_HOURS = 4   # время не указано
AFTER_TRIP = 1      # сколько ещё держать заявку после указанного времени отъезда
RELATIVE_AFTER = 2  # «через час» — время примерное, держим подольше
DAY_ONLY_UNTIL = dtime(14, 0)  # «еду завтра» / «22.11» без времени — до 14:00 того дня
DAY_ONLY_HOURS = 3             # «сегодня» без времени, написанное в тот же день, — 3 часа


# «утром» / «днём» / «вечером» без часа: с какого и до какого часа держим заявку
PARTS = {"утром": (6, 11), "днём": (11, 16), "вечером": (16, 22)}


def make_label(when: str | None, part: str | None) -> str | None:
    """when_label в базе: «завтра», «завтра~утром», «~к 09:00» (часть дня или время прибытия после ~)."""
    return f"{when or ''}~{part}" if part else when


def split_label(label: str | None) -> tuple[str | None, str | None]:
    if label and "~" in label:
        w, part = label.split("~", 1)
        return (w or None), (part or None)
    return label, None


def _end_of_day(d: date) -> datetime:
    return datetime.combine(d, dtime(23, 59), TZ)


def _gone(d: date) -> tuple[float, float, bool]:
    """Поездка в прошлом: заявка уже не актуальна (в ленту не попадёт, удалится при чистке)."""
    t = datetime.combine(d, dtime(0, 0), TZ).timestamp()
    return t, t, False


def trip_window(when: str | None, date_str: str | None, time_str: str | None,
                posted: datetime, in_min: int | None = None,
                date_to: str | None = None, part: str | None = None) -> tuple[float, float, bool]:
    """Как _trip_window, плюс диапазон дат «с 21.11 на 22.11»: показываем до 14:00 второй даты
    (не дольше 3 дней после первой), плюс «утром» / «вечером» без часа."""
    when, lpart = split_label(when)
    part = part or lpart
    trip, expires, has_time = _trip_window(when, date_str, time_str, posted, in_min)
    if part in PARTS and not time_str and expires > trip:
        h0, h1 = PARTS[part]
        p = posted.astimezone(TZ)
        day = datetime.fromtimestamp(trip, TZ).date()
        if not date_str and when not in ("завтра", "послезавтра") and p.hour >= h1 + 1:
            day = p.date() + timedelta(days=1)    # «утром», написанное в 20:00, — это завтра утром
        start = max(p, datetime.combine(day, dtime(h0, 0), TZ))
        end = max(datetime.combine(day, dtime(h1, 0), TZ), p + timedelta(hours=1))
        return start.timestamp(), end.timestamp(), False
    if date_to and expires > trip:   # у «ушедших» заявок (_gone) expires == trip — их не продлеваем
        try:
            d, m = (int(x) for x in date_to.split("."))
            start = datetime.fromtimestamp(trip, TZ).date()
            end = date(start.year, m, d)
            if end < start:
                end = date(start.year + 1, m, d)
            if timedelta(0) < end - start <= timedelta(days=3):
                expires = max(expires, datetime.combine(end, DAY_ONLY_UNTIL, TZ).timestamp())
        except ValueError:
            pass
    return trip, expires, has_time


def _trip_window(when: str | None, date_str: str | None, time_str: str | None,
                 posted: datetime, in_min: int | None = None) -> tuple[float, float, bool]:
    """(время поездки, до какого момента показывать, известно ли точное время) — в unix-секундах.

    «на 19 часов», написанное в 15:00, будет видно до 20:00. Написанное вчера «завтра в 7:00» —
    сегодня до 8:00. Без времени и даты заявка живёт 4 часа, «сейчас» — 2 часа.
    «Выезжаю через час» без точного времени — выезд через час после сообщения, видно ещё 2 часа после.
    """
    posted = posted.astimezone(TZ)
    if in_min and not time_str and when not in ("завтра", "послезавтра"):
        trip = posted + timedelta(minutes=in_min)
        return trip.timestamp(), (trip + timedelta(hours=RELATIVE_AFTER)).timestamp(), True
    day, explicit_day = None, False
    if date_str:
        try:
            d, m = (int(x) for x in date_str.split("."))
            cand = date(posted.year, m, d)
            if cand < posted.date() - timedelta(days=7):
                nxt = date(posted.year + 1, m, d)
                # «05.01», написанное в декабре, — это январь. А «02.03» в октябре — не март следующего года,
                # а старое сообщение из истории группы: оно уже прошло.
                if nxt - posted.date() <= timedelta(days=60):
                    cand = nxt
                else:
                    return _gone(cand)
            # «Еду сегодня 02.03», а сегодня 24.10 — сообщение старое (из истории), поездка была тогда.
            offset = {"сегодня": 0, "завтра": 1, "послезавтра": 2}.get(when or "")
            if offset is not None and abs((cand - (posted.date() + timedelta(days=offset))).days) > 1:
                # «на завтра 28.11», написанное 27.10, — ошибка в месяце или старое сообщение.
                # Дата в тексте может быть и в будущем, поэтому «ушло» считаем от дня сообщения.
                return _gone(min(cand, posted.date() + timedelta(days=offset)))
            day, explicit_day = cand, True
        except ValueError:
            pass
    if day is None:
        offset = {"завтра": 1, "послезавтра": 2}.get(when or "", 0)
        day = posted.date() + timedelta(days=offset)
        explicit_day = offset > 0 or when == "сегодня"

    if time_str:
        h, mi = (int(x) for x in time_str.split(":"))
        trip = datetime.combine(day, dtime(h, mi), TZ)
        if not explicit_day and trip < posted - timedelta(hours=2):
            trip += timedelta(days=1)  # в 23:00 пишут «в 6:00» — это про утро
        return trip.timestamp(), (trip + timedelta(hours=AFTER_TRIP)).timestamp(), True

    if explicit_day:
        # «Сегодня» без времени, написанное в тот же день, — DAY_ONLY_HOURS после сообщения.
        # «Еду завтра 22.11» без времени: обычно выезжают с утра — держим до 14:00 того дня.
        start = max(posted, datetime.combine(day, dtime(0, 0), TZ))
        if day == posted.date():
            end = posted + timedelta(hours=DAY_ONLY_HOURS)
        else:
            end = datetime.combine(day, DAY_ONLY_UNTIL, TZ)
        return start.timestamp(), min(end, _end_of_day(day)).timestamp(), False

    hours = NOW_HOURS if when in ("сейчас", "срочно") else DEFAULT_HOURS
    return posted.timestamp(), (posted + timedelta(hours=hours)).timestamp(), False


def trip_label(trip_at: float, has_time: bool, when: str | None, now: datetime | None = None) -> str:
    """«сегодня 19:00», «завтра 7:30», «05.10», «сейчас», «время не указано»."""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    when, part = split_label(when)
    trip = datetime.fromtimestamp(trip_at, TZ)
    delta = (trip.date() - now.date()).days
    # Не только «завтра»: ещё и день недели с датой — через день слово «завтра» уже обманывает.
    wd = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"][trip.weekday()]
    day = {0: "сегодня", 1: f"завтра, {wd} {trip:%d.%m}"}.get(delta, f"{wd} {trip:%d.%m}")
    if has_time:
        return f"{day} · {trip:%H:%M}" + (f" ({part})" if part else "")
    if when in ("сейчас", "срочно"):
        return "сейчас"
    if part:
        return f"{day} {part}"
    if delta != 0 or when == "сегодня":
        return day
    return "время не указано"


def ago(ts: float, now: datetime | None = None) -> str:
    now = now or datetime.now(TZ)
    minutes = int((now.timestamp() - ts) // 60)
    if minutes < 1:
        return "только что"
    if minutes < 60:
        return f"{minutes} мин назад"
    hours = minutes // 60
    return f"{hours} ч назад" if hours < 24 else f"{hours // 24} дн назад"
