"""Разбор сообщения из группы: кто пишет (пассажир / водитель), откуда, куда, когда."""
import hashlib
import re
from dataclasses import dataclass, field

from .places import find_places, normalize, region_of

PASSENGER = "passenger"   # ищет машину / попутку
DRIVER = "driver"         # едет и предлагает места
UNKNOWN = "unknown"

# Ключевые фразы (в нормализованном виде: без ё/й и диакритики)
_PASSENGER_KW = [
    "ищу машин", "ищу водител", "ищу попутк", "ищу транспорт", "ищу такси",
    "нужна машин", "нужно такси", "нужен водител", "нужна попутк", "нужен транспорт",
    "кто едет", "кто поедет", "кто будет ехать", "кто-то едет", "кто то едет",
    "кто нибудь едет", "кто-нибудь едет", "кто едет?", "есть кто едет",
    "едет кто", "едет ли кто", "поедет кто", "будет кто ехать", "кто едит", "кто поедит",
    "кто нибудь поедет", "кто-нибудь поедет", "есть кто в ", "есть кто из ", "есть машина",
    "cine merge", "merge cineva", "pleaca cineva",
    "подвезите", "подбросьте", "подвезет", "подкинете", "подкиньте",
    "может кто подвез", "может кто-то подвез", "может кто то подвез", "кто подвез", "кто может подвез",
    "может кто подвест", "может кто-то подвест", "может кто то подвест", "кто подвест", "кто может подвест",
    "кто сможет подвез", "кто сможет подвест", "кто возьмет", "кто возьмёт",
    "возьмите", "заберите", "нужно уехать", "надо уехать", "нужно доехать",
    "надо доехать", "нужно добраться", "надо добраться", "хочу уехать",
    "caut masin", "caut transport", "caut loc", "caut sofer", "caut o masin",
    "cine merge", "cine pleaca", "cine pleca", "am nevoie de transport",
    "am nevoie de masin", "ma poate lua", "ma ia cineva",
]
_DRIVER_KW = [
    "есть места", "есть место", "есть свободн", "свободные места", "свободное место",
    "доставка посылок", "беру посылки", "возьму посылки", "время можно корректировать",
    "свободных мест", "возьму", "возьмем", "возьмём", "ищу пассажир", "ищу попутчик",
    "выезжаю", "выезд в", "отправление", "еду из", "еду в ", "едем из", "поеду из",
    "могу взять", "могу отвезти", "могу подвезти", "могу забрать", "могу сейчас", "могу в ",
    "locuri libere", "loc liber", "iau pasager", "caut pasager", "plec din", "plec spre",
    "plecam", "plecăm", "am locuri", "dispun de",
]
_AD_KW = [
    "ежедневно", "круглосуточно", "24/7", "трансфер", "без выходных", "zilnic",
    "rezervari", "rezervări", "бронирование", "по всем направлениям",
]

_FROM_PREPS = {"из", "с", "со", "от", "din", "з", "зи", "вид"}   # + укр. «з / із / зі / від»
_TO_PREPS = {"в", "во", "на", "до", "к", "ко", "spre", "la", "in", "catre", "у"}

_WHEN_WORDS = {
    "сегодня": "сегодня", "завтра": "завтра", "послезавтра": "послезавтра",
    "сейчас": "сейчас", "срочно": "срочно", "ближайшее время": "сейчас", "как можно скорее": "сейчас",
    "в течении часа": "сейчас", "в течение часа": "сейчас", "ближайший час": "сейчас", "в течении получаса": "сейчас",
    "azi": "сегодня", "astazi": "сегодня", "maine": "завтра",
    "poimaine": "послезавтра", "acum": "сейчас", "urgent": "срочно",
}
# Ключевые слова приводим к тому же виду, что и текст (иначе «сейчас» ≠ «сеичас»)
_PASSENGER_KW = [normalize(k) for k in _PASSENGER_KW]
_DRIVER_KW = [normalize(k) for k in _DRIVER_KW]
_AD_KW = [normalize(k) for k in _AD_KW]
_WHEN_WORDS = {normalize(k): v for k, v in _WHEN_WORDS.items()}

# «20:30», «20.30», «20,30», «в 23:00.» (точка в конце предложения не мешает)
_TIME_RE = re.compile(r"(?<![\d.,])([01]?\d|2[0-3])[:.,]([0-5]\d)(?!\d)(?![.,]\d)")
_PRICE_AFTER_RE = re.compile(r"\s*(?:ле[ий]|lei|руб|р\b|грн|€|\$|евро|euro)")
# «7 утра», «9 вечера» без предлога
_BARE_HOUR_RE = re.compile(r"(?<![\d:.,])(\d{1,2})\s*(утра|вечера|дня|ночи)\b")
# «чтобы к 9 быть на Ботанике» — время прибытия: выезд примерно на час раньше
_ARRIVE_RE = re.compile(r"\bк\s+(\d{1,2})(?:[:.](\d{2}))?\s*(?:утра|часам|ч\b)?[\s,]*(?:быть|успеть|приехать|доехать|"
                        r"на\s+работ|на\s+смен|на\s+рейс)")
# «утром», «вечером» без часа
_PART_RE = re.compile(r"\b(утром|с\s+утра|утро|днем|после\s+обеда|вечером|вечер|dimineata|seara)\b")
_PART_NAMES = {"утром": "утром", "с утра": "утром", "утро": "утром", "dimineata": "утром", "днем": "днём",
               "после обеда": "днём", "вечером": "вечером", "вечер": "вечером", "seara": "вечером"}
_DATE_RE = re.compile(r"(?<![\d:])([0-3]?\d)[./]([01]?\d)(?:[./](\d{2,4}))?(?![\d:])")
# «в 19 ч», «на 19 часов», «к 7 утра», «в 7 вечера», «la ora 8», «на 19»
_TIME_WORD_RE = re.compile(
    r"(?:\bв|\bво|\bна|\bк|\bоколо|\bпримерно|\bпосле|\bдо|\bla|\bora|\bpe la)\s+(?:ora\s+)?(\d{1,2})(?:\s*[-–—]\s*\d{1,2})?(?![\d:.])\s*"
    r"(ч\b|час\w*|утра|вечера|веч\b|дня|ночи|ore\b|ora\b|dimineata|seara)?")
_PHONE_RE = re.compile(r"(?:\+?373|\b0)[\s-]?\d{2}[\s-]?\d{2,3}[\s-]?\d{2,3}[\s-]?\d{0,3}|\b77\d(?:[\s-]?\d){5}\b"
                       r"|\+?380[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}")
_PEOPLE_RE = re.compile(r"(\d)\s*(?:чел|человек|пассаж|pers|persoan|oameni)")
_SEATS_RE = re.compile(r"(\d)\s*(?:мест|места|место|locur|loc\b)")
# «есть два места», «есть одно место» — свободные места словами
_SEATS_WORD_RE = re.compile(r"\bесть\s+(одн\w*|дв[ае]|три|четыре)\s+мест")
# «Нужно 1 место», «нужно место», «ищу 2 места», «caut 1 loc» — это пассажир, а не свободные места
# Между «нужно» и «места» бывают слова: «Нужно сегодня из Кишинева в Тирасполь 2 места», «нужно одно место»
# (но не «нужны попутчики, есть 3 места» — это водитель).
_NEED_SEATS_RE = re.compile(
    r"(?:нужн\w*|надо|ищу|требуется|caut|am nevoie de)\s+"
    r"(?:(?!есть\b|попутчик|пассажир|pasager)[^\s.!?]+\s+){0,6}?"
    r"(?:(\d|одн\w*|дв[ае]\b|три\b|четыре\b|un\b|una\b|doua\b)\s*)?(?:мест|locur|loc\b)")
_WORD_NUM = {"одн": 1, "дв": 2, "три": 3, "четыре": 4, "un": 1, "una": 1, "doua": 2}


def _num(token: str | None) -> int:
    if not token:
        return 1
    if token.isdigit():
        return int(token)
    return next((v for k, v in _WORD_NUM.items() if token.startswith(k)), 1)


@dataclass
class Parsed:
    text: str
    kind: str = UNKNOWN
    from_place: str | None = None
    to_place: str | None = None
    places: list[str] = field(default_factory=list)
    when: str | None = None
    time: str | None = None
    date: str | None = None
    people: int | None = None
    seats: int | None = None
    is_ad: bool = False
    fingerprint: str = ""
    in_min: int | None = None    # «выезжаю через час» — через сколько минут после сообщения
    part: str | None = None      # «утром» / «днём» / «вечером» без часа, или «к 09:00» — время прибытия
    parcel: bool = False         # ищет, кто перевезёт посылку
    date_to: str | None = None   # «с 21.11 на 22.11» — вторая дата диапазона

    @property
    def regions(self) -> set[str]:
        ends = [p for p in (self.from_place, self.to_place) if p] or self.places
        return {region_of(p) for p in ends if region_of(p)}

    @property
    def has_route(self) -> bool:
        return bool(self.from_place or self.to_place)


def _last_words(norm: str, pos: int, n: int = 2) -> list[str]:
    return re.findall(r"\w+", norm[:pos])[-n:]


def _dash_pair(norm: str, mentions) -> tuple[str, str] | None:
    """«в аэропорт-Тирасполь»: два места через дефис сразу после «в» — это «откуда-куда», а не «куда»."""
    for (s1, e1, a), (s2, _e2, b) in zip(mentions, mentions[1:]):
        if a != b and re.fullmatch(r"\s*[-–—]\s*", norm[e1:s2]) and (_last_words(norm, s1, 1) or [""])[0] in ("в", "во"):
            return a, b
    return None


def _route(norm: str):
    mentions = find_places(norm, already_normalized=True)
    places, roles = [], []
    mentions_end = 0
    for start, _end, name in mentions:
        if places and places[-1] == name:
            continue  # «Кишинёв ... Кишинёв» подряд — одно упоминание
        words = _last_words(norm, start)
        prev = words[-1] if words else ""
        if words[-2:] == ["de", "la"] or prev in _FROM_PREPS:
            role = "from"
        elif prev in _TO_PREPS or prev == "сторону" or (roles and roles[-1] == "toward"
                                                         and re.fullmatch(r"[\s,]*", norm[mentions_end:start])):
            role = "toward" if prev == "сторону" or (roles and roles[-1] == "toward") else "to"
        elif prev in _TO_PREPS:
            role = "to"
        else:
            role = None
        places.append(name)
        roles.append(role)
        mentions_end = _end
    pair = _dash_pair(norm, mentions)
    if pair:
        return pair[0], pair[1], list(dict.fromkeys(places))
    if "toward" in roles:   # «в сторону Паланки, Тудоры, Штефан-Водэ» — откуда не сказано
        to = places[roles.index("toward")]
        frm = next((p for p, r in zip(places, roles) if r == "from"), None)
        return frm, to, list(dict.fromkeys(places))

    frm = next((p for p, r in zip(places, roles) if r == "from"), None)
    to = next((p for p, r in zip(places, roles) if r == "to" and p != frm), None)
    free = [p for p, r in zip(places, roles) if r is None]
    if frm is None and to is None:
        if len(places) >= 2:
            frm = places[0]
            to = next((p for p in places[1:] if p != frm), None)
    elif frm is None:
        frm = next((p for p in free if p != to), None)
    elif to is None:
        to = next((p for p in free if p != frm), None)
    uniq = list(dict.fromkeys(places))
    return frm, to, uniq


_REL_NUM = {"пару": 2, "пара": 2, "два": 2, "две": 2, "двух": 2, "три": 3, "трех": 3, "один": 1, "одну": 1,
            "полтора": 1.5, "полутора": 1.5}
_REL_RE = re.compile(r"\bчерез\s+мин\w*\s+(?P<n2>\d{1,3})"
                     r"|\b(?:через|в\s+течени[еяи]|в\s+ближаиш\w+)\s+"
                     r"(?:(?P<n>\d{1,3}|пару|пара|двух|два|две|трех|три|один|одну|полутора|полтора)\s*-?\s*)?"
                     r"(?P<u>полчаса|получаса|час\w*|мин\w*)")


def _relative(norm: str) -> int | None:
    """«через час» → 60, «через 2 часа» → 120, «через полчаса» → 30, «через 40 минут» / «через минут 40» → 40."""
    m = _REL_RE.search(norm)
    if not m:
        return None
    if m.group("n2"):
        return int(m.group("n2"))
    raw, unit = m.group("n"), m.group("u")
    if unit in ("полчаса", "получаса"):
        return 30
    n = float(raw) if raw and raw.isdigit() else _REL_NUM.get(raw or "", 1)
    mins = int(n * 60) if unit.startswith("час") else int(n)
    return mins if 0 < mins <= 12 * 60 else None


def _is_date_pair(norm: str, m) -> bool:
    """«21.11-23.11»: обе половины с одинаковым «месяцем», и это текущий или следующий месяц.
    Тогда это даты. «17.00-18.00» и «17.10-18.10» в ноябре — время."""
    mm = int(m.group(2))
    if not 1 <= mm <= 12:
        return False
    from datetime import datetime
    from .timeparse import TZ
    cur = datetime.now(TZ).month
    if mm not in (cur, cur % 12 + 1):
        return False
    after = re.match(r"\s*[-–—]\s*\d{1,2}\.(\d{2})(?![\d:])", norm[m.end():])
    before = re.search(r"(?<![\d.])\d{1,2}\.(\d{2})\s*[-–—]\s*$", norm[:m.start()])
    return bool((after and int(after.group(1)) == mm) or (before and int(before.group(1)) == mm))


def _when(norm: str, p: Parsed):
    for word, label in _WHEN_WORDS.items():
        if re.search(r"(?<!\w)" + word + r"(?!\w)", norm):
            p.when = label
            break
    p.in_min = _relative(norm)
    for m in _TIME_RE.finditer(norm):
        sep = norm[m.start(2) - 1]
        before = _last_words(norm, m.start(), 1)
        if sep == "." and re.match(r"\s*(?:на|по|до)\s+\d{1,2}\.\d{1,2}(?![\d:])", norm[m.end():]):
            continue  # «с 21.11 на 22.11» — это даты, а не время
        if sep == "." and _is_date_pair(norm, m):
            continue  # «21.11-23.11» — даты, а «17.00-18.00» — время
        if sep in ".," and _PRICE_AFTER_RE.match(norm[m.end():]):
            continue  # «20,50 лей» — цена
        if sep in ".," and int(m.group(2)) > 12 and not _is_date_pair(norm, m):
            p.time = f"{int(m.group(1))}:{m.group(2)}"   # «20.30», «20,30»: месяца 30 нет — это время
            break
        if sep == ",":
            continue
        rng = re.match(r"\s*[-–—]\s*\d{1,2}[:.]\d{2}", norm[m.end():]) or re.search(r"\d[:.]\d{2}\s*[-–—]\s*$", norm[:m.start()])
        if sep == ":" or (sep == "." and m.group(2) == "00") or rng or (before and before[0] in {"в", "la", "к", "ora", "примерно", "около", "после", "с", "до",
                                                          "от", "о", "выезд", "выезжаю", "отправление"}):
            p.time = f"{int(m.group(1))}:{m.group(2)}"
            break
    if not p.time:
        # «с 8-9», «с 17 до 18», «между 7-8» — берём начало
        m = re.search(r"(?:\bс|\bот|\bмежду|\bc)\s+(\d{1,2})\s*(?:-|–|—|до)\s*(\d{1,2})(?![\d:.])"
                      r"(?!\s*(?:чел|человек|мест|пассаж|ле[ий]|lei|€|евро))", norm)
        if m and 5 <= int(m.group(1)) <= 23 and 0 < int(m.group(2)) - int(m.group(1)) <= 3:
            p.time = f"{int(m.group(1))}:00"
    if not p.time:
        for m in _TIME_WORD_RE.finditer(norm):
            hour, suffix = int(m.group(1)), m.group(2) or ""
            after = norm[m.end():m.end() + 12] if not suffix else ""
            if not suffix and re.match(r"\s*(?:чел|человек|мест|пассаж|pers|loc|ле[ий]|lei|€|\$|евро)", after):
                continue  # «на 2 человека», «в 3 места» — это не время
            if hour > 23:
                continue
            if suffix.startswith(("веч", "seara")) and hour < 12:
                hour += 12
            elif suffix == "дня" and hour < 7:
                hour += 12
            elif suffix == "ночи" and hour == 12:
                hour = 0
            if not suffix and hour < 5 and not re.search(r"\bв\b|\bla\b", norm[max(0, m.start() - 1):m.start() + 3]):
                continue  # «на 2» без уточнения — скорее количество
            p.time = f"{hour}:00"
            break
    if not p.time:
        m = _BARE_HOUR_RE.search(norm)
        if m and int(m.group(1)) <= 12:
            hour = int(m.group(1))
            suffix = m.group(2)
            if (suffix.startswith("веч") or (suffix == "дня" and hour < 7)) and hour < 12:
                hour += 12
            p.time = f"{hour}:00"
    m = _ARRIVE_RE.search(norm)
    if m and 4 <= int(m.group(1)) <= 23:
        h, mm = int(m.group(1)), m.group(2) or "00"
        if not p.time or p.time == f"{h}:{mm}":
            p.time = f"{h - 1}:{mm}"
            p.part = f"к {h:02d}:{mm}"
    if not p.time and not p.part:
        m = _PART_RE.search(norm)
        if m:
            p.part = _PART_NAMES.get(re.sub(r"\s+", " ", m.group(1)))
    for m in _DATE_RE.finditer(norm):
        day, month = int(m.group(1)), int(m.group(2))
        if m.group(0) == "24/7":
            continue
        if p.time and m.group(0).replace(".", ":") == p.time.zfill(5):
            continue
        if re.search(r"\d[:.]\d{2}\s*[-–—]\s*$", norm[:m.start()]) and not _is_date_pair(norm, m):
            continue  # вторая половина «17.10-18.10» — конец промежутка времени, не дата
        before = _last_words(norm, m.start(), 1)
        if 1 <= day <= 31 and 1 <= month <= 12 and not (before and before[0] in {"в", "la", "к"}):
            p.date = f"{day:02d}.{month:02d}"
            # «с 21.11 на 22.11», «21.11-22.11», «с 21.11 по 23.11» — поездка до второй даты
            m2 = re.match(r"\s*(?:на|по|до|-|–|—)\s*([0-3]?\d)[./]([01]?\d)(?![\d:])", norm[m.end():])
            if m2 and 1 <= int(m2.group(1)) <= 31 and 1 <= int(m2.group(2)) <= 12:
                p.date_to = f"{int(m2.group(1)):02d}.{int(m2.group(2)):02d}"
            break


_MONTHS = {"январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6, "июл": 7, "август": 8,
           "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
           "ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7,
           "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12}
_MONTH_DATE_RE = re.compile(r"(?<!\d)([0-3]?\d)\s+(январ\w*|феврал\w*|март\w*|апрел\w*|ма[яий]|июн\w*|июл\w*|"
                            r"август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*|ianuarie|februarie|martie|"
                            r"aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie)\b")


def _month_date(norm: str) -> str | None:
    m = _MONTH_DATE_RE.search(norm)
    if not m:
        return None
    word = m.group(2)
    month = next((v for k, v in _MONTHS.items() if word.startswith(k) and (k != "ма" or len(word) <= 3)), None)
    day = int(m.group(1))
    return f"{day:02d}.{month:02d}" if month and 1 <= day <= 31 else None


# Объявления о незаконном выезде мужчин из Украины (в обход КПП, «военнообязанные») — не публикуем
_ILLEGAL_CROSSING_RE = re.compile(
    r"военнообяз|військовозобов|ухилянт|\bвлк\b|белый\s+билет|непризывн|зел[её]нк|"
    r"(?:вывоз|вывез|выезд|переправ|эвакуац|перевоз|вивез|виїзд|переправ)\w*\s+(?:\w+\s+)?(?:мужчин|чоловік)|"
    r"мужчин\w*\s+(?:от\s+)?(?:18|призывн)|чоловік\w*\s+(?:від\s+)?18|"
    r"(?:в\s+)?обход\w*\s+(?:кпп|границ|пункт)|без\s+(?:пересечения\s+|прохождения\s+)?(?:кпп|пункт\w*\s+пропуск)|"
    r"через\s+(?:лес|реку|поле|поля|днестр|прут)\b|кордон\s+допомог",
    re.I)


def illegal_crossing(text: str) -> bool:
    return bool(_ILLEGAL_CROSSING_RE.search(text or ""))


# Украинские объявления: ключевые слова переводим в русские, дальше обычный разбор (после normalize і→и, ї→и, є→е)
_UA_WORDS = [
    (r"шукаю", "ищу"), (r"шукаем", "ищем"), (r"шукають", "ищут"), (r"потрибн\w*", "нужна"), (r"треба", "нужно"),
    (r"иду\b", "еду"), (r"идемо", "едем"), (r"идем", "едем"), (r"виижджа\w*", "выезжаю"),
    (r"виизд\w*", "выезд"), (r"сьогодни", "сегодня"), (r"пислязавтра", "послезавтра"), (r"зранку", "утром"),
    (r"вранци", "утром"), (r"вдень", "днем"), (r"ввечери", "вечером"), (r"вечери", "вечером"), (r"зараз", "сейчас"),
    (r"терминово", "срочно"), (r"вильн\w*\s*", ""), (r"мисц[ея]\b", "места"), (r"мисць", "мест"),
    (r"мисце", "место"), (r"мисця", "места"), (r"пасажир", "пассажир"), (r"водия", "водителя"), (r"водий", "водитель"),
    (r"визьму", "возьму"), (r"заберу", "заберу"), (r"посилк\w*", "посылку"), (r"передати", "передать"),
    (r"людин\w*", "человека"), (r"людей", "человек"), (r"двоє|двое", "двое"), (r"тильки", "только"),
    (r"(?<=\s)о(?=\s*\d{1,2}[:.]\d{2})", "в"), (r"(?<=\s)об(?=\s*\d{1,2}[:.]\d{2})", "в"),
    (r"(?<![\w])зи(?=\s)", "из"), (r"(?<![\w])вид(?=\s)", "от"),
    (r"е(?=\s+(?:\d\s*)?мест)", "есть"),   # «є 3 місця» → «есть 3 места» (после замены «місця»)
]
_UA_RE = [(re.compile(r"(?<![\w])" + a if not a.startswith("(?") else a), b) for a, b in _UA_WORDS]
_UA_HINT = re.compile(r"[іїєґ]|\b(?:шукаю|їду|сьогодні|вільн|місц)", re.I)


def _ua_to_ru(norm: str) -> str:
    for rx, b in _UA_RE:
        norm = rx.sub(b, norm)
    return norm


_KEYCAP_RUN = re.compile(r"(?:[0-9]\ufe0f?\u20e3[ \t]*){2,}")
_SPLIT_CLOCK = re.compile(r"(?<![\d.,])([01]?\d|2[0-3])[ \t]*([:.,])[ \t]*([0-5]\d)(?![\d.,]\d|\d)")


def numeric_text(text: str) -> str:
    """Unpack decorative digits without changing the stored original or joining lines."""
    def keycaps(m):
        digits = "".join(c for c in m[0] if c.isdigit())
        tail = m[0][len(m[0].rstrip()):]
        if len(digits) == 4:
            head, rest = digits[:2], digits[2:]
            context = text[:m.start()].rstrip().lower()
            clock = re.search(r"(?:\b(?:в|к|около|после|выезд|la|ora)|[⏰🕐])$", context)
            if int(head) < 24 and int(rest) < 60 and (clock or int(rest) not in range(1, 13)):
                return head + ":" + rest + tail
            if 1 <= int(head) <= 31 and 1 <= int(rest) <= 12:
                return head + "." + rest + tail
        return digits + tail

    text = text.replace("🔟", "10").replace("：", ":")
    text = _KEYCAP_RUN.sub(keycaps, text)
    text = re.sub(r"(?<=\d)\ufe0f?\u20e3", "", text)
    return _SPLIT_CLOCK.sub(r"\1\2\3", text)


def parse_message(text: str) -> Parsed:
    from .group_quality import route_text
    norm = normalize(numeric_text(route_text(text)))
    if _UA_HINT.search(text):
        norm = _ua_to_ru(norm)
    p = Parsed(text=text)
    p.fingerprint = hashlib.sha1(re.sub(r"\s+", " ", norm).strip().encode()).hexdigest()
    # Скопированное из Viber: первая строка «21:34» — время сообщения, а не поездки
    # (убираем, только если ниже есть своё время, иначе «21:00⏎Кишинёв Комрат» осталось бы без времени)
    head = re.match(r"\s*(?:[01]?\d|2[0-3]):[0-5]\d\s*\n", norm)
    if head and _TIME_RE.search(norm, head.end()):
        norm = norm[head.end():]
    p.from_place, p.to_place, p.places = _route(norm)
    _when(norm, p)
    if not p.date:
        p.date = _month_date(norm)

    m = _PEOPLE_RE.search(norm)
    if m:
        p.people = int(m.group(1))
    need = _NEED_SEATS_RE.search(norm)
    if need:
        p.people = p.people or _num(need.group(1))
    else:
        m = _SEATS_RE.search(norm)
        if m:
            p.seats = int(m.group(1))
        else:
            m = _SEATS_WORD_RE.search(norm)
            if m:
                p.seats = _num(m.group(1))

    # «Может кто-то завтра подвезти…», «кто сможет подбросить» — просьба пассажира, даже со словами между
    ask = re.search(r"\bкто[\s-]*(?:то|нибудь)?\b[^.!?\n]{0,40}?\b(?:подвез|подвест|подброс|подкин|возьм[её]т|забер[её]т)", norm)
    pass_score = sum(kw in norm for kw in _PASSENGER_KW) + (1 if p.people else 0) + (2 if need else 0) + (2 if ask else 0)
    if ask and p.seats and not p.people:
        p.people, p.seats = p.seats, None   # «1 место» здесь — сколько нужно, а не свободные места
    drv_score = sum(kw in norm for kw in _DRIVER_KW) + (1 if p.seats else 0)
    if re.search(r"\b(?:заберу|забираю|выезд\s+с\s+\d|едим\s)", norm):
        drv_score += 1   # «Выезд с 9-10 из Тирасполя, заберу с адреса» — водитель
    if not pass_score and re.search(r"(?<!кто )\bеду\b", norm):
        drv_score += 1   # «Еду 02.12 в Москву», «Еду сегодня Чадыр — Бендеры» — водитель
    ad_score = sum(kw in norm for kw in _AD_KW) + len(_PHONE_RE.findall(norm))
    p.is_ad = ad_score >= 2 or (ad_score >= 1 and len(text) > 300)
    # Список маршрутов «ТИРАСПОЛЬ-КИШИНЕВ / ТИРАСПОЛЬ-ЯССЫ / ОДЕССА-…» — перевозчик
    route_lines = sum(1 for ln in norm.splitlines() if len(find_places(ln, already_normalized=True)) >= 2)
    if route_lines >= 3:
        p.is_ad = True
        drv_score += 2
    # Посылки: «нужно забрать / передать посылку, кто сможет?» — ищет машину; «беру посылки» — водитель
    if re.search(r"посылк|передачк", norm) and not re.search(
            r"(?:беру|возьму|везу|принимаю|доставка|доставляю|забираю)\s+(?:\w+\s+)?(?:посылк|передач)", norm):
        if re.search(r"\b(?:нужн\w*|надо|кто|может|ищу)\b[^.!?\n]{0,50}?(?:забрать|передать|отдать|отвезти|доставить|"
                     r"привезти|взять|сможет|возьм[её]т|заберет|захват)", norm) or re.search(r"\bкто\b", norm):
            p.parcel = True
            pass_score += 3

    if pass_score > drv_score:
        p.kind = PASSENGER
    elif drv_score > 0 or p.is_ad:
        p.kind = DRIVER
    elif p.has_route and (p.time or p.date or p.when) and _PHONE_RE.search(norm):
        # «Завтра 01.10 из Комрата до Кишинёва в 14:00, 060304870» — так пишут водители:
        # маршрут + время + телефон, без «ищу/нужна машина»
        p.kind = DRIVER
    elif p.has_route and len(text) <= 160 and not _PHONE_RE.search(norm):
        # Короткое «Тирасполь - Кишинёв завтра 7:00» без телефона и без «есть места»:
        # в группах попутчиков так чаще всего пишут пассажиры.
        p.kind = PASSENGER
    return p
