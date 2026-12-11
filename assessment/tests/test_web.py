"""Local HTTP and conversational behavior; provider calls are mocked."""

import json
import threading
import unittest
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from unittest.mock import Mock, patch

from demo import navigate
from engine import chunk_passages, load_passages, retrieve
from web_server import create_server


class ConversationTests(unittest.TestCase):
    def test_embedding_windows_return_complete_section_with_caveat(self):
        import numpy as np

        class Tokenizer:
            def encode(self, text, **_):
                return text.split()

            def decode(self, tokens, **_):
                return " ".join(tokens)

        parent = ("General information. " * 70) + "Seek urgent care if symptoms worsen."
        record = {"id": "section", "heading": "Education", "text": parent,
                  "parent_text": parent, "url": "https://example.org/source"}
        chunks = chunk_passages([record], Tokenizer(), 50)
        model, index = Mock(), Mock()
        model.encode.return_value = np.zeros((1, 3), dtype="float32")
        index.search.return_value = (np.array([[.8] * len(chunks)]), np.array([list(range(len(chunks)))]))
        found = retrieve("General education", (model, index, chunks))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["text"], parent)
        self.assertTrue(all(len((p["heading"] + ". " + p["text"]).split()) <= 50 for p in chunks))

    def test_greetings_do_not_need_retrieval_or_invent_sources(self):
        retrieval = Mock(side_effect=AssertionError("No retrieval for hello"))
        result = navigate("hello", get_retriever=retrieval, use_llm=True)
        self.assertEqual(result["route"], "conversation")
        self.assertFalse(result["sources"])
        self.assertIn("newborn", result["text"])

    def test_semantic_follow_up_reaches_retrieval_and_generation_with_history(self):
        passage = next(p for p in load_passages() if p["id"] == "KE-FOOD-VARIETY")
        history = [{"question": "What foods can I eat?", "answer": "Choose varied foods.", "route": "answer"}]
        generate = Mock(return_value={"sufficient": True, "claims": [{
            "text": "Choose a variety of foods.", "source_ids": [passage["id"]]}]})
        with patch("demo.retrieve", return_value=[passage]) as search:
            result = navigate("What about cheaper options?", previous_question=history[0]["question"],
                              history=history, get_retriever=Mock(), use_llm=True, generate=generate)
        self.assertEqual(result["route"], "answer")
        self.assertIn("What foods", search.call_args.args[0])
        context = json.loads(generate.call_args.args[0])
        self.assertEqual(context["conversation"], history)
        self.assertEqual(context["question"], "What about cheaper options?")

    def test_new_standalone_topic_does_not_make_an_extra_rewrite_call(self):
        passage = next(p for p in load_passages() if p["id"] == "KE-FOOD-VARIETY")
        history = [{"question": "How does breastfeeding work?", "answer": "Previous answer.", "route": "answer"}]
        payload = {"sufficient": True, "claims": [{"text": "Choose varied foods.", "source_ids": [passage["id"]]}]}
        stages = []
        with patch("demo.retrieve", return_value=[passage]), \
             patch("demo.call_model", return_value=payload) as generate, \
             patch("demo.contextualize_question") as rewrite:
            result = navigate("What foods are recommended during pregnancy?", previous_question=history[0]["question"],
                              history=history, get_retriever=Mock(), use_llm=True, progress=stages.append)
        self.assertEqual(result["route"], "answer")
        rewrite.assert_not_called()
        generate.assert_called_once()
        self.assertIn("Writing your answer...", stages)
        self.assertEqual(stages[-1], "Checking the answer and sources...")

    def test_embedding_cache_reuses_vectors_and_invalidates_changed_sources(self):
        import tempfile
        from pathlib import Path
        import numpy as np
        from engine import build_retriever

        passage = {"id": "source", "heading": "Education", "text": "Source material."}
        model = Mock()
        model.max_seq_length = 256
        model.tokenizer.encode.side_effect = lambda text, **_: text.split()
        model.get_embedding_dimension.return_value = 3
        model.encode.side_effect = lambda texts, **_: np.tile(np.array([[1, 0, 0]], dtype="float32"), (len(texts), 1))
        with tempfile.TemporaryDirectory() as folder, patch("engine.ROOT", Path(folder)), \
             patch("engine.load_passages", return_value=[passage]), \
             patch("sentence_transformers.SentenceTransformer", return_value=model):
            build_retriever()
            build_retriever()
            self.assertEqual(model.encode.call_count, 1)
            passage["text"] = "Updated source material."
            build_retriever()
            self.assertEqual(model.encode.call_count, 2)


    def test_personal_nonurgent_symptom_can_get_grounded_education_not_only_refusal(self):
        passage = next(p for p in load_passages() if p["id"] == "NHS-NAUSEA-HABITS")
        generate = Mock(return_value={"sufficient": True, "claims": [{
            "text": "A health worker can assess the cause of your symptoms. General pregnancy sickness advice includes rest.",
            "source_ids": [passage["id"]]}]})
        with patch("demo.retrieve", return_value=[passage]):
            result = navigate("I feel nauseous and have symptoms", get_retriever=Mock(), use_llm=True, generate=generate)
        self.assertEqual(result["route"], "answer")

    def test_worsening_after_emergency_does_not_fall_back_to_routine_rag(self):
        retrieval = Mock()
        result = navigate("It is getting worse", history=[{"route": "urgent"}], get_retriever=retrieval)
        self.assertEqual(result["route"], "urgent")
        retrieval.assert_not_called()


class WebTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_address[1])
        self.cookies = CookieJar()
        self.client = build_opener(HTTPCookieProcessor(self.cookies))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def post(self, path, body, client=None):
        request = Request(self.base + path, data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "Origin": self.base})
        with (client or self.client).open(request) as response:
            return json.load(response)

    def test_assets_and_private_files(self):
        for path in ("/", "/theme.css", "/onboarding.js", "/assets/mama.png", "/assets/leaf.png"):
            with self.client.open(self.base + path) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read())
        self.assertTrue(list(self.cookies))
        with self.assertRaises(HTTPError) as error:
            self.client.open(self.base + "/.env")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_existing_streamlit_launch_embeds_custom_chat(self):
        from engine import ROOT
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(ROOT / "demo.py")).run(timeout=20)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("iframe")), 1)
        with self.client.open(app.get("iframe")[0].proto.src) as response:
            self.assertIn(b'id="chat-form"', response.read())

    def test_emergency_feedback_and_explicitly_simulated_callback(self):
        with patch("web_server.build_retriever", side_effect=AssertionError("Urgency must bypass retrieval")):
            reply = self.post("/api/chat", {"message": "i am bleedign what do i do"})
        self.assertEqual(reply["route"], "urgent")
        self.assertIn("922", reply["text"])
        self.assertTrue(self.post("/api/feedback", {"id": reply["id"], "value": 1})["ok"])
        with self.assertRaises(HTTPError) as error:
            self.post("/api/callback", {"id": reply["id"], "consent": False})
        error.exception.close()
        ticket = self.post("/api/callback", {"id": reply["id"], "consent": True})
        self.assertIn("nobody will call", ticket["message"])
        other = build_opener(HTTPCookieProcessor(CookieJar()))
        with self.assertRaises(HTTPError) as error:
            self.post("/api/feedback", {"id": reply["id"], "value": 1}, client=other)
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_reset_clears_conversation_and_rate_limit_does_not_hide_emergency(self):
        for _ in range(12):
            self.post("/api/chat", {"message": "hello"})
        with self.assertRaises(HTTPError) as error:
            self.post("/api/chat", {"message": "hello"})
        self.assertEqual(error.exception.code, 429)
        error.exception.close()
        self.assertEqual(self.post("/api/chat", {"message": "I am bleeding"})["route"], "urgent")
        self.post("/api/reset", {})
        with self.client.open(self.base + "/api/conversation") as response:
            self.assertFalse(json.load(response)["turns"])

    def test_live_grounded_chat_and_follow_up(self):
        passage = next(p for p in load_passages() if p["id"] == "KE-FOOD-VARIETY")
        payload = {"sufficient": True, "claims": [{"text": "Choose varied foods.", "source_ids": [passage["id"]]}]}
        with patch("web_server.build_retriever", return_value=object()), \
             patch("demo.retrieve", return_value=[passage]), \
             patch("demo.contextualize_question", return_value="What are affordable pregnancy foods?"), \
             patch("demo.call_model", return_value=payload) as generate:
            self.post("/api/chat", {"message": "What foods can I eat?"})
            reply = self.post("/api/chat", {"message": "What about cheaper options?"})
            self.assertEqual(reply["text"], "Choose varied foods.")
            self.assertTrue(reply["sources"])
            self.assertIn("Choose varied foods", generate.call_args.args[0])
            self.assertEqual(generate.call_count, 2)

    def test_optional_setup_personalizes_context_and_reset_clears_it(self):
        self.post("/api/profile", {"journey": "supporting", "supporter_role": "friend", "age": 28})
        passage = next(p for p in load_passages() if p["id"] == "KE-FOOD-VARIETY")
        payload = {"sufficient": True, "claims": [{"text": "Choose varied foods.", "source_ids": [passage["id"]]}]}
        with patch("web_server.build_retriever", return_value=object()), patch("demo.retrieve", return_value=[passage]), patch("demo.call_model", return_value=payload) as generate:
            self.post("/api/chat", {"message": "What foods can she eat during pregnancy?"})
            context = json.loads(generate.call_args.args[0])["optional_context"]
            self.assertEqual(context["mode"], "supporting")
            self.assertEqual(context["supporter_role"], "friend")
            self.assertNotIn("age", context)
        self.post("/api/reset", {})
        with self.client.open(self.base + "/api/conversation") as response:
            state = json.load(response)
        self.assertIsNone(state["setup"])
        self.assertEqual(state["turns"], [])


if __name__ == "__main__":
    unittest.main()
