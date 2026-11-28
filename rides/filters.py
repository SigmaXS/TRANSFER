"""Фильтры: откуда (город + всё рядом) → куда (любое / регион / город), либо целый регион."""
import os
from dataclasses import dataclass

from .parsing import Parsed
from .places import EU, MD, PMR, REGION_PLACES, RU, UA, direction_label, distance_km, in_region, region_of

ALL, MOLDOVA, PMR_ONLY, UKRAINE, EUROPE, ROUTE = "all", "md", "pmr", "ua", "eu", "route"

NEARBY_KM = float(os.environ.get("RIDES_NEARBY_KM", "25"))

# В маршруте вместо города можно указать целый регион: "@pmr", "@md", "@ua", "@eu", "@ru"
REGION_SPECS = {"@pmr": PMR, "@md": MD, "@ua": UA, "@eu": EU, "@ru": RU}
REGION_TO_LABEL = {"@pmr": "в ПМР", "@md": "по Молдове", "@ua": "в Украину", "@eu": "в Европу", "@ru": "в Россию"}
REGION_FROM_LABEL = {"@pmr": "из ПМР", "@md": "из Молдовы", "@ua": "из Украины", "@eu": "из Европы",
                     "@ru": "из России"}


@dataclass
class Filter:
    kind: str                       # all | md | pmr | ua | eu | route
    from_place: str | None = None   # для route: город, "@регион" или None (любой)
    to_place: str | None = None
    both_ways: bool = True
    id: int | None = None
    time_from: str | None = None    # окно времени поездки для уведомлений, «17:00»; None — любое время
    time_to: str | None = None

    def title(self) -> str:
        if self.kind == ALL:
            return "🌍 Все"
        if self.kind == MOLDOVA:
            return "🇲🇩 По Молдове (без ПМР)"
        if self.kind == PMR_ONLY:
            return "🔴 Все заявки ПМР"
        if self.kind == UKRAINE:
            return "🇺🇦 Украина"
        if self.kind == EUROPE:
            return "🇪🇺 Европа"
        frm = self._label(self.from_place, REGION_FROM_LABEL, "откуда угодно")
        to = self._label(self.to_place, REGION_TO_LABEL, "куда угодно")
        arrow = "⇄" if self.both_ways and self.from_place and self.to_place else "→"
        title = f"🛣 {frm} {arrow} {to}"
        direction = self.direction()
        return f"{title} ({direction})" if direction else title

    def direction(self) -> str | None:
        """«по Молдове», «Молдова → ПМР» — бот определяет сам по выбранным городам."""
        if self.kind != ROUTE:
            return None
        frm = None if (self.from_place or "").startswith("@") else self.from_place
        to = None if (self.to_place or "").startswith("@") else self.to_place
        if not frm and not to:
            return None
        return direction_label(frm, to)

    @staticmethod
    def _label(spec, region_labels, empty):
        if spec is None:
            return empty
        if spec in region_labels:
            return region_labels[spec]
        return spec


def spec_matches(spec: str | None, place: str | None) -> bool | None:
    """True — подходит, False — нет, None — в заявке этот конец не указан."""
    if spec is None:
        return True
    if place is None:
        return None
    if spec in REGION_SPECS:
        return region_of(place) == REGION_SPECS[spec]
    if place == spec:
        return True
    if spec in REGION_PLACES:          # ищут «в Гагаузию» — подходит любой город Гагаузии
        return in_region(spec, place)
    if place in REGION_PLACES:         # написали «в ПМР» — видят все, кто едет в Тирасполь, Бендеры…
        return in_region(place, spec)
    d = distance_km(spec, place)
    return d is not None and d <= NEARBY_KM


def _route_ok(frm_f, to_f, p: Parsed) -> bool:
    """Строгое совпадение: каждый конец, заданный в фильтре, должен быть указан в заявке
    и совпасть (сам город или место рядом). Заявка «Кишинёв → ?» или «Кишинёв → Рыбница»
    под фильтр «Кишинёв → Тирасполь» не попадает."""
    if not p.has_route:
        return False
    fr, to = spec_matches(frm_f, p.from_place), spec_matches(to_f, p.to_place)
    return fr is True and to is True


def _carrier_ok(f: Filter, p: Parsed) -> bool:
    """Перевозчики и такси ездят в обе стороны и по всем городам из объявления:
    подходит, если в объявлении есть и «откуда», и «куда» фильтра."""
    def any_hit(spec):
        return spec is None or any(spec_matches(spec, place) for place in p.places)
    return bool((f.from_place or f.to_place) and any_hit(f.from_place) and any_hit(f.to_place))


def rank(f: Filter, p: Parsed) -> int:
    """Насколько заявка совпадает с поиском (меньше — выше в ленте):
    0 — тот же маршрут теми же городами, 1 — туда же, но соседние города,
    2 — обратно теми же городами, 3 — обратно соседними, 4 — перевозчики и прочее."""
    def exact(spec, place):
        return spec is None or spec == place or (spec in REGION_SPECS and region_of(place) == REGION_SPECS[spec])
    if f.kind != ROUTE or p.is_ad:
        return 4
    if _route_ok(f.from_place, f.to_place, p):
        return 0 if exact(f.from_place, p.from_place) and exact(f.to_place, p.to_place) else 1
    if f.both_ways and _route_ok(f.to_place, f.from_place, p):
        return 2 if exact(f.to_place, p.from_place) and exact(f.from_place, p.to_place) else 3
    return 4


def feed_key(post: dict, r: int, now: float):
    """Порядок ленты:
    1) туда, куда ищут (точно или соседние города) → обратно → перевозчики;
    2) по дню поездки: сегодня, завтра, …;
    3) внутри дня — сначала со временем («сейчас», «через час», «в 18:00») по порядку,
       потом уже прошедшие по времени, потом без времени (свежие выше)."""
    from datetime import datetime
    from .timeparse import TZ
    group = 0 if r in (0, 1) else 1 if r in (2, 3) else 2
    today = datetime.fromtimestamp(now, TZ).date()
    day = max(datetime.fromtimestamp(post["trip_at"], TZ).date(), today)
    timed = post.get("has_time") or (post.get("when_label") or "") in ("сейчас", "срочно")
    if timed:
        bucket, t = (0, post["trip_at"]) if post["trip_at"] >= now - 1800 else (1, -post["trip_at"])
    else:
        bucket, t = 2, -(post.get("ts") or 0)
    return group, bool(post.get("guess")), bool(post.get("_nocontact")), day, bucket, t, r   # угаданный маршрут («ПМР? →») — ниже точных


def _words(text: str | None) -> set[str]:
    import re
    from .places import normalize
    return {w for w in re.findall(r"\w{3,}", normalize(text or ""))}


def _same_request(a: dict, b: dict) -> bool:
    """Один и тот же человек написал почти то же самое (обычно в разные группы)."""
    if (a["kind"], a.get("from_place"), a.get("to_place")) != (b["kind"], b.get("from_place"), b.get("to_place")):
        return False
    pa, pb = a.get("_phone"), b.get("_phone")
    if pa and pb and pa == pb and abs(a["trip_at"] - b["trip_at"]) <= 3600:
        return True     # тот же номер, маршрут и время выезда — одна поездка, даже если писал вчера и сегодня
    if abs((a.get("ts") or 0) - (b.get("ts") or 0)) > 12 * 3600 or abs(a["trip_at"] - b["trip_at"]) > 3 * 3600:
        return False
    if pa and pb:
        return pa == pb                     # один номер и тот же маршрут — один человек
    wa, wb = _words(a.get("text")), _words(b.get("text"))
    if not wa or not wb:
        return False
    small = min(len(wa), len(wb))
    return len(wa & wb) >= max(3, 0.8 * small)   # текст почти совпадает («Сергей» в начале не мешает)


def merge_duplicates(posts: list[dict], phone_of) -> list[dict]:
    """Склеивает дубли: остаётся одна заявка (с телефоном, если есть), в ней "also" — другие группы."""
    import re
    for p in posts:   # номер без форматирования: 068106532, +37368106532 и 68106532 — один
        d = re.sub(r"\D", "", phone_of(p) or "")
        p["_phone"] = d[-8:] if len(d) >= 7 else None
    out: list[dict] = []
    for p in posts:
        twin = next((q for q in out if _same_request(q, p)), None)
        if twin is None:
            out.append(p)
            continue
        def score(x):   # с телефоном лучше; имя «овые» (обрывок плашки Viber) — хуже
            name = x.get("author_name") or ""
            return bool(x["_phone"]), bool(name[:1].isupper())
        keep, drop = (p, twin) if score(p) > score(twin) else (twin, p)
        keep["also"] = list(dict.fromkeys((keep.get("also") or []) + (drop.get("also") or [])
                                          + [drop.get("chat") or "бот"]))
        keep["also"] = [c for c in keep["also"] if c != keep.get("chat")]
        if keep is p:
            out[out.index(twin)] = p
    return out


def matches(f: Filter, p: Parsed) -> bool:
    if not p.places:
        return False
    if f.kind == ALL:
        return True
    if f.kind == MOLDOVA:
        # Только поездки внутри Молдовы: Кишинёв → Рыбница — это уже «Молдова → ПМР»
        return p.regions == {MD}
    if f.kind == PMR_ONLY:
        return PMR in p.regions
    if f.kind == UKRAINE:
        return UA in p.regions
    if f.kind == EUROPE:
        return EU in p.regions
    if f.kind == ROUTE:
        if _route_ok(f.from_place, f.to_place, p):
            return True
        if p.is_ad and _carrier_ok(f, p):
            return True
        return bool(f.both_ways and f.from_place and f.to_place
                    and _route_ok(f.to_place, f.from_place, p))
    return False
