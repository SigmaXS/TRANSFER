import unittest
from datetime import datetime

from .group_quality import group_noise
from .parsing import parse_message
from .timeparse import TZ
from .webapp import _card


class ClockInput(unittest.TestCase):
    def test_clock(self):
        for clock in ("19. 00", "19 .00", "19 . 00", "19: 00", "19.00", "1️⃣9️⃣.0️⃣0️⃣", "1️⃣9️⃣0️⃣0️⃣"):
            text = f"Сегодня из Кишинёва на Тирасполь в {clock} есть 4️⃣ места"
            parsed = parse_message(text)
            self.assertEqual((parsed.time, parsed.date, parsed.seats), ("19:00", None, 4), clock)
            self.assertEqual(parsed.text, text)

    def test_date(self):
        r = parse_message("1️⃣7️⃣.1️⃣2️⃣ Кишинев Тирасполь выезд в 1️⃣9️⃣:3️⃣0️⃣")
        self.assertEqual((r.date, r.time), ("17.12", "19:30"))
        self.assertIsNone(parse_message("Кишинев Тирасполь 17.12 цена 250 лей").time)
        self.assertIsNone(parse_message("Кишинев Тирасполь цена 19. 00 лей").time)

    def test_old_post(self):
        ts = datetime(2026, 12, 17, 12, 0, tzinfo=TZ).timestamp()
        row = dict(ts=ts, source="group", kind="driver", trip_at=ts, has_time=False,
                   text="Сегодня еду Кишинёв Тирасполь в 19. 00 есть 4 места")
        self.assertEqual(_card(row)["time"], "19:00")
        self.assertIsNone(_card(dict(row,edited=True))["time"])

    def test_ocr(self):
        self.assertTrue(group_noise("МЕТРО\nесть\nТ место\n17.12\nцена 250\nВыезд в\nТирасполь. балка\nКонечна•\nтаи\nDOVA",viber=True))
        self.assertFalse(group_noise("Выезд в\n19:00\nТирасполь\nЕсть место", viber=True))
