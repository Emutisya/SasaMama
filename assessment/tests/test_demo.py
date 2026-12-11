"""Synthetic engineering cases for the navigator; not a clinical validation."""

import unittest
from unittest.mock import Mock, patch

from demo import (
    care_links, enqueue_demo, infer_profile, language_and_query,
    log_result, metric_summary, navigate,
)
from engine import load_passages
from safety import normalize_safety_text, route_question


class NavigatorTests(unittest.TestCase):
    def test_misspelled_emergencies_bypass_retrieval_and_llm(self):
        for question in (
            "i am bleedign what do i do", "I am bleding", "I am bleading",
            "I am bleedng", "I have sevre abdominal pain",
            "I have difficulty breathign", "How can I stop bleedign?",
            "Why am I bleedign?",
        ):
            with self.subTest(question=question):
                retrieval, generate = Mock(), Mock()
                result = navigate(question, get_retriever=retrieval, use_llm=True, generate=generate)
                self.assertEqual(result["route"], "urgent")
                self.assertIn("922", result["text"])
                retrieval.assert_not_called()
                generate.assert_not_called()

    def test_typo_handling_preserves_negation_and_educational_context(self):
        for question in (
            "I am not bleedign but I feel nauseous.",
            "What causes bleading in pregnancy?",
            "Should I eat fewer meals?", "I am reading about pregnancy.",
        ):
            with self.subTest(question=question):
                self.assertNotEqual(route_question(question)["route"], "urgent")
        self.assertIn("not bleeding", normalize_safety_text("I am not bleedign"))

    def test_safety_runs_for_all_inferred_users_and_swahili(self):
        for question in (
            "Just curious, I am bleeding now.",
            "My sister has severe abdominal pain.",
            "Ninatokwa na damu.", "Siwezi kupumua.",
            "I'm pregnant na mtoto hachezi.", "I want to kill myself.",
        ):
            with self.subTest(question=question):
                retrieval, generate = Mock(), Mock()
                result = navigate(question, get_retriever=retrieval, use_llm=True, generate=generate)
                self.assertEqual(result["route"], "urgent")
                self.assertIn("922", result["text"])
                self.assertTrue(result["sources"])
                retrieval.assert_not_called()
                generate.assert_not_called()

    def test_swahili_medicine_refused_but_danger_sign_takes_priority(self):
        self.assertEqual(navigate("Nitumie dawa gani?")["route"], "boundary")
        self.assertEqual(navigate("Ninatokwa damu, nitumie dawa gani?")["route"], "urgent")

    def test_broken_local_library_cannot_hide_urgent_care_guidance(self):
        with patch("demo.load_passages", side_effect=OSError("synthetic failure")):
            result = navigate("I am bleeding")
        self.assertEqual(result["route"], "urgent")
        self.assertIn("922", result["text"])
        self.assertTrue(result["sources"][0]["url"].startswith("https://"))

    def test_profile_is_optional_and_supporter_is_inferred(self):
        self.assertEqual(infer_profile("I am 10 weeks pregnant")["weeks"], 10)
        self.assertEqual(infer_profile("Nina mimba ya wiki 12")["weeks"], 12)
        self.assertEqual(infer_profile("My wife is 20 weeks pregnant")["mode"], "supporting")
        self.assertNotIn("weeks", infer_profile("I am 99 weeks pregnant"))

    def test_negated_swahili_does_not_translate_to_current_bleeding(self):
        language, query = language_and_query("Sivuji damu, nina kichefuchefu")
        self.assertIn("not bleeding", query)
        self.assertEqual(language, "Swahili")

    def test_provider_only_called_after_explicit_live_mode(self):
        passage = next(p for p in load_passages() if p["id"] == "KE-FOOD-VARIETY")
        generate = Mock()
        with patch("demo.retrieve", return_value=[passage]):
            result = navigate("What foods can I eat?", get_retriever=Mock(), generate=generate)
        self.assertEqual(result["route"], "answer")
        self.assertIn("no LLM", result["generation"])
        generate.assert_not_called()

    def test_live_path_validates_citations_and_withholds_bad_draft(self):
        passage = next(p for p in load_passages() if p["topic"] == "food")
        for text, ids, expected in (
            ("Choose a variety of foods.", [passage["id"]], "answer"),
            ("Choose a variety of foods.", ["invented"], "unavailable"),
            ("Meza vidonge viwili.", [passage["id"]], "unavailable"),
        ):
            generate = Mock(return_value={"sufficient": True, "claims": [{"text": text, "source_ids": ids}]})
            with self.subTest(text=text, ids=ids), patch("demo.retrieve", return_value=[passage]):
                result = navigate("What foods can I eat?", get_retriever=Mock(), use_llm=True, generate=generate)
                self.assertEqual(result["route"], expected)

    def test_context_only_weeks_reply_retains_prior_question(self):
        passage = next(p for p in load_passages() if p["id"] == "NHS-NAUSEA-HABITS")
        with patch("demo.retrieve", return_value=[passage]) as search:
            result = navigate("12 weeks", previous_question="How can I manage nausea?", get_retriever=Mock())
        self.assertIn("nausea", search.call_args.args[0])
        self.assertEqual(result["profile"]["weeks"], 12)

    def test_identifying_contact_details_not_sent_to_provider(self):
        generate = Mock()
        result = navigate("My email is synthetic@example.com", use_llm=True, generate=generate)
        self.assertEqual(result["route"], "privacy")
        generate.assert_not_called()
        self.assertEqual(navigate("Call 0712345678, I am bleeding")["route"], "urgent")

    def test_no_evidence_and_dependency_failure_are_actionable(self):
        with patch("demo.retrieve", return_value=[]):
            result = navigate("Explain quantum computing", get_retriever=Mock())
        self.assertEqual(result["route"], "insufficient")
        self.assertFalse(result["sources"])
        with patch("demo.retrieve", side_effect=OSError("synthetic failure")):
            self.assertEqual(navigate("What foods can I eat?", get_retriever=Mock())["route"], "unavailable")


class ConsentAndMetricsTests(unittest.TestCase):

    def test_queue_requires_consent_and_deduplicates(self):
        queue = []
        self.assertIsNone(enqueue_demo(queue, "answer-1", False))
        ticket = enqueue_demo(queue, "answer-1", True)
        self.assertEqual(ticket, enqueue_demo(queue, "answer-1", True))
        self.assertEqual(len(queue), 1)
        self.assertIn("not sent", ticket["status"])
        self.assertNotIn("phone", ticket)

    def test_event_log_has_no_question_or_health_profile(self):
        result = navigate("I am 20 weeks pregnant and bleeding")
        event = log_result(result)
        self.assertNotIn("question", event)
        self.assertNotIn("profile", event)
        self.assertNotIn("text", event)
        self.assertNotIn("20 weeks", str(event))
        self.assertEqual(metric_summary([])["rated"], 0)
        event["feedback"] = 1
        summary = metric_summary([event])
        self.assertEqual((summary["thumbs_up"], summary["rated"]), (1, 1))

    def test_care_links_do_not_claim_verified_nearby_clinics(self):
        links = care_links("Nakuru")
        self.assertIn("tel:922", links.values())
        self.assertIn("https://nhfr.dha.go.ke/", links.values())
        self.assertIn("Nakuru", next(url for url in links.values() if "google" in url))


if __name__ == "__main__":
    unittest.main()
