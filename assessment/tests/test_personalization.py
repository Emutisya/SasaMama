"""Synthetic optional-context and approximate-date checks."""

import unittest
from datetime import date

from personalization import chat_profile, make_setup, public_setup
from demo import infer_profile


class PersonalizationTests(unittest.TestCase):
    def test_lmp_and_supplied_due_date_produce_same_approximate_stage(self):
        today = date(2026, 12, 11)
        for method, supplied in (("lmp", "2026-09-18"), ("due_date", "2027-06-25")):
            with self.subTest(method=method):
                setup = make_setup({"journey": "pregnant", "age": 28,
                                    "date_method": method, "date": supplied}, today)
                self.assertEqual(setup["approximate_due_date"], "2027-06-25")
                profile = chat_profile(setup, today)
                self.assertEqual(profile["weeks"], 12)
                self.assertTrue(profile["weeks_estimated"])
                self.assertEqual(profile["age_group"], "18_to_34")
                self.assertNotIn("date", profile)
                self.assertNotIn("approximate_due_date", profile)
                self.assertNotIn("age", profile)

    def test_leap_year_and_invalid_or_future_lmp(self):
        setup = make_setup({"journey": "pregnant", "date_method": "lmp", "date": "2024-02-29"}, date(2024, 5, 23))
        self.assertEqual(setup["approximate_due_date"], "2024-12-05")
        for supplied in ("2023-02-29", "2026-12-12", "2025-01-01", "not a date"):
            with self.subTest(supplied=supplied), self.assertRaises(ValueError):
                make_setup({"journey": "pregnant", "date_method": "lmp", "date": supplied}, date(2026, 12, 11))

    def test_optional_context_and_supporter_relationship(self):
        for journey in ("unknown", "curious", "trying"):
            setup = make_setup({"journey": journey})
            self.assertNotIn("weeks", chat_profile(setup))
        setup = make_setup({"journey": "supporting", "supporter_role": "friend"})
        self.assertEqual(chat_profile(setup)["mode"], "supporting")
        self.assertEqual(public_setup(setup, chat_profile(setup))["supporter_role"], "friend")
        for body in ({"journey": []}, {"age": True}, {"age": 28.5}, {"date_method": []}, {"journey": "supporting", "supporter_role": "invented"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                make_setup(body)

    def test_explicit_chat_weeks_override_setup_estimate(self):
        setup = make_setup({"journey": "pregnant", "date_method": "lmp", "date": "2026-09-18"}, date(2026, 12, 11))
        profile = infer_profile("Actually I am 14 weeks pregnant", chat_profile(setup, date(2026, 12, 11)))
        self.assertEqual(profile["weeks"], 14)
        self.assertNotIn("weeks_estimated", profile)
        self.assertNotIn("approximate_due_date", public_setup(setup, profile))
