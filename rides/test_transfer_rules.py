import unittest

from aiohttp import web

from .places import GAGAUZIA
from .transfers import can_review, currency_code, offer_amount, trip_serves


class TransferRules(unittest.TestCase):
    def test_ordered_stops(self):
        trip = dict(frm="Днепр", dst="Кишинёв", stops=["Николаев", "Одесса"])
        self.assertTrue(trip_serves(trip, "Миколаїв", "Кишинев"))
        self.assertTrue(trip_serves(trip, "Днепропетровск", "Одесса"))
        self.assertFalse(trip_serves(trip, "Одесса", "Николаев"))
        self.assertFalse(trip_serves(trip, "Днестровск", "Кишинёв"))

    def test_region_search(self):
        for city in GAGAUZIA:
            trip = dict(frm=city, dst="Кишинёв")
            self.assertTrue(trip_serves(trip, "Гагаузия", "Кишинёв"), city)
            self.assertFalse(trip_serves(trip, "Кишинёв", "Гагаузия"), city)
        trip = dict(frm="Кишинёв", stops=["Comrat", "Конгаз"], dst="Вулканешты")
        self.assertTrue(trip_serves(trip, "Кишинёв", "Гагаузия"))
        self.assertTrue(trip_serves(trip, "Гагаузия", "Вулканешты"))
        self.assertFalse(trip_serves(dict(frm="Одесса", dst="Кишинёв"), "Гагаузия", "Кишинёв"))

    def test_reviews(self):
        for status in ("pending", "accepted", "cancelled", "declined"):
            for done in (None, 12):
                for passenger in (1, 2):
                    booking = dict(status=status, completed_at=done, passenger_id=passenger, driver_id=2)
                    self.assertEqual(can_review(booking), status == "accepted" and done is not None and passenger != 2)

    def test_currency(self):
        self.assertEqual(currency_code({}), "MDL")
        with self.assertRaises(web.HTTPBadRequest):
            currency_code({"currency": "XYZ"})
        for code in ("USD", "UAH", "EUR"):
            self.assertIn("40 " + code, offer_amount("car", 20, 2, code))
            self.assertIn("20 " + code, offer_amount("transfer", 20, 2, code))
