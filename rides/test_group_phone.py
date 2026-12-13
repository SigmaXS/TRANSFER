import unittest

from .group_phone import contact_phone, group_phone


class GroupPhoneTest(unittest.TestCase):
    def test_formats(self):
        for expected, examples in {
            "+37368123456": ["068 123 456", "+373 (68) 123-456", "68-12-34-56"],
            "+37377712345": ["0777 12 345", "77712345", "00373 777 12 345"],
            "+380671234567": ["+38 (067) 123-45-67", "0671234567", "380 67 123 45 67"],
        }.items():
            for number in examples:
                with self.subTest(number=number):
                    self.assertEqual(group_phone("x" * 1600 + "\n" + number), expected)

    def test_date_and_time(self):
        self.assertIsNone(group_phone("13/12 вс. Выезд 14.00, 1 место, 600 лей"))
        self.assertIsNone(group_phone("123456789012345"))

    def test_old_number(self):
        post = dict(phone="077712345", phone_old=True, text="Звонить 0671234567")
        self.assertEqual(contact_phone(post), ("+380671234567", False))
        post["text"] = ""
        self.assertEqual(contact_phone(post), ("+37377712345", True))
        self.assertEqual(contact_phone({}), (None, False))
