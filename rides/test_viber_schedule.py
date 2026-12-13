import unittest
from datetime import datetime
from unittest.mock import AsyncMock, patch

from .ingest import process
from .timeparse import TZ
from .viber_schedule import scheduled_end


def dates(days):
    return "\n".join("".join(d + "️⃣" for d in str(day)+"12") + " " +
                     "понедельник вторник среда четверг пятница суббота воскресенье".split()[
                         datetime(2026, 12, day).weekday()] for day in days)


POST = f"""🇺🇦 ОДЕССА ТИРАСПОЛЬ

{dates([15,18,19,20,22,25,27,29,31])}
выезд в 6-7 часов от ЖД вокзала в Одессе.
🇲🇩ТИРАСПОЛЬ➡️
ОДЕССА
{dates([18,20,22,25,27,29])}
выезд примерно в 14-15 часов .
из Тирасполя в Одессу через
Бендеры,Первомайск, Днестровск
Минивэн 🚗🚘 6 мест.
Тест расписания.
Трансфер Украина↔️Молдова.
+380670000000 Viber telegram"""


class ViberTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = AsyncMock()
        self.db.seen_recently.return_value = False
        self.rows = {}

        async def save(row):
            key = row["fingerprint"]
            if key not in self.rows:
                self.rows[key] = row
                return row

        self.db.save_post.side_effect = save

    async def ingest(self, text, group="Попутчики Приднестровье"):
        ts = datetime(2026,12,13,6,tzinfo=TZ).timestamp()
        with patch("rides.ingest.time.time", return_value=ts), patch("rides.ingest._groups",return_value=[]):
            return await process(self.db, None, group, "Viber: "+text, ts, True)

    async def test_round_trip(self):
        await self.ingest(POST)
        await self.ingest(POST, "Попутчики Молдова/ПМР/Украина")
        self.assertEqual(len(self.rows), 15)
        for i, row in enumerate(self.rows.values()):
            self.assertEqual(row["kind"], "driver")
            self.assertFalse(row["is_ad"])
            self.assertEqual(row["text"], POST)
            self.assertEqual(row["seats"], 6)
            self.assertTrue(row["phone"])
            self.assertEqual(row["places"], ["Одесса","Тирасполь"] if i<9 else ["Тирасполь","Одесса"])
            self.assertEqual(datetime.fromtimestamp(row["trip_at"],TZ).hour,6 if i<9 else 14)
            self.assertEqual(scheduled_end(row),"07:00" if i<9 else "15:00")

    async def test_south(self):
        for text in [
            "Нужно место с Чадыр Лунги до Кишинева в 9",
            "В 10:30 еду с Чадыр-Лунги в Кишинёв, есть места",
            "Еду завтра из Чадыр-Лунги в Кишинев в 10:30-11:00",
            "Завтра в 15-16.00 выезжаю с Кишинева в Чадыр лунгу через комрат есть места",
            "Завтра нужно место с Казаклии до Кишинева",
        ]:
            await self.ingest(text, "По пути на юг Молдовы")
        self.assertEqual([(r["kind"],r["from_place"],r["to_place"]) for r in self.rows.values()],
                         [("passenger","Чадыр-Лунга","Кишинёв"), ("driver","Чадыр-Лунга","Кишинёв"),
                          ("driver","Чадыр-Лунга","Кишинёв"), ("driver","Кишинёв","Чадыр-Лунга"),
                          ("passenger","Казаклия","Кишинёв")])
