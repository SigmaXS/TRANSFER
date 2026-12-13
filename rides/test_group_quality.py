import unittest

from .group_quality import group_noise
from .parsing import parse_message


class GroupQuality(unittest.TestCase):
    def test_fragments(self):
        for text in [
            'Ы ОДЕССА ТИРАСПОЛЬ',
            'аб (067) 00\n• е АБВ5ГД,Еж\nОДЕССА ТИРАСПОЛЬ',
            '+38 (067) 00000 тв\nОДЕССА ТИРАСПОЛЬ',
            '-1\nDemo\nОДЕССА ТИРАСПОЛЬ',
            '+38 (067)0000000\n10:00\nОДЕССА ТИРАСПОЛЬ',
            'ОДЕССА\nОДЕССА\nКИШИНЁВ\nТИРАСПОЛЫ\nТНИЙ тр СФЕР\nко',
        ]:
            with self.subTest(text=text):
                self.assertTrue(group_noise(text, viber=True))

    def test_service(self):
        text = 'Тихої ночі 💤\nБережіть себе та ваших близьких\nПосилання на нашу групу:\n@example_odessa_demo\nОнлайн черги Паланка\n@example_palanka_demo'
        self.assertTrue(group_noise(text))
        self.assertFalse(parse_message(text).has_route)

    def test_short_requests(self):
        for text in ['Одесса Тирасполь завтра в 7', 'Тирасполь Одесса 07:00',
                     'Шукаю 2 місця Одеса Кишинів', 'Кишинёв Одесса 2 чел',
                     'ОДЕССА → ТИРАСПОЛЬ', 'Потрібне місце Одеса Паланка @example_odessa_demo',
                     'Caut loc Chisinau Odesa', 'ОДЕССА ТИРАСПОЛЬ 0670000000']:
            self.assertFalse(group_noise(text, viber=True), text)
