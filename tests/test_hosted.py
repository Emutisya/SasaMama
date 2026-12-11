"""Serverless state survives worker changes without a shared cookie store."""

import json
import os
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from api.index import MAX_STATE, SessionError, decode_state, encode_state, handler


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {"SESSION_SECRET": "17" * 32})
        self.environment.start()
        self.servers = []
        self.base = self.worker()

    def worker(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.servers.append((server, thread))
        return "http://127.0.0.1:" + str(server.server_port)

    def tearDown(self):
        for server, thread in self.servers:
            server.shutdown()
            server.server_close()
            thread.join()
        self.environment.stop()

    def post(self, endpoint, body=None, token=None, base=None):
        body = dict(body or {})
        if token:
            body["_session"] = token
        request = Request((base or self.base) + endpoint, data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_profile_chat_feedback_restore_and_reset_across_workers(self):
        status, initial = self.post("/api/conversation")
        self.assertEqual(status, 200)
        status, setup = self.post("/api/profile", {"journey": "pregnant"}, initial["_session"])
        self.assertEqual(status, 200)
        status, reply = self.post("/api/chat", {"message": "I am bleeding heavily"}, setup["_session"])
        self.assertEqual((status, reply["route"]), (200, "urgent"))
        self.assertTrue(reply["sources"])
        status, rating = self.post("/api/feedback", {"id": reply["id"], "value": 1}, reply["_session"])
        self.assertEqual(status, 200)
        other = self.worker()
        status, restored = self.post("/api/conversation", token=rating["_session"], base=other)
        self.assertEqual(status, 200)
        self.assertEqual(restored["setup"]["journey"], "pregnant")
        self.assertEqual(restored["turns"][0]["reply"]["id"], reply["id"])
        self.assertEqual(decode_state(restored["_session"])["events"][0]["feedback"], 1)
        status, reset = self.post("/api/reset", token=restored["_session"], base=other)
        status, empty = self.post("/api/conversation", token=reset["_session"])
        self.assertEqual((status, empty["turns"], empty["setup"]), (200, [], None))

    def test_tampering_expiry_and_oversized_state(self):
        token = encode_state({"expires": time.time() + 60, "message": "synthetic private question"})
        self.assertNotIn("synthetic", token)
        self.assertEqual(decode_state(token)["message"], "synthetic private question")
        changed = ("A" if token[0] != "A" else "B") + token[1:]
        with self.assertRaises(SessionError):
            decode_state(changed)
        expired = encode_state({"expires": time.time() - 1})
        with self.assertRaises(SessionError):
            decode_state(expired)
        with self.assertRaises(SessionError):
            encode_state({"expires": time.time() + 60, "text": "x" * MAX_STATE})
        self.assertEqual(self.post("/api/chat", {"message": "hello"}, changed)[0], 400)
        status, restored = self.post("/api/conversation", token=expired)
        self.assertEqual((status, restored["turns"]), (200, []))

    def test_rewrites_and_invalid_requests(self):
        status, data = self.post("/api/index.py?endpoint=conversation")
        self.assertEqual(status, 200)
        status, _ = self.post("/api/chat", {"message": "x" * 9000}, data["_session"])
        self.assertEqual(status, 400)
        status, _ = self.post("/api/care", {"place": "Nairobi", "consent": False}, data["_session"])
        self.assertEqual(status, 400)
        request = Request(self.base + "/api/conversation", data=b"{}",
                          headers={"Content-Type": "application/json", "Origin": "https://unrelated.example"})
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=10)
        self.assertEqual(raised.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
