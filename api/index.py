"""Vercel adapter. Conversation state is encrypted, bounded and tab-local."""

import base64
import io
import json
import os
import secrets
import threading
import time
import zlib
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from web_server import create_handler

MAX_BODY = 262144
MAX_STATE = 196608


class SessionError(ValueError):
    pass


def cipher():
    try:
        key = bytes.fromhex(os.environ.get("SESSION_SECRET", ""))
    except ValueError:
        key = b""
    if len(key) != 32:
        raise RuntimeError("The deployment session key is not configured.")
    return AESGCM(key)


def encode_state(state):
    payload = json.dumps({key: value for key, value in state.items() if key != "lock"},
                         ensure_ascii=False, separators=(",", ":")).encode()
    if len(payload) > MAX_STATE:
        raise SessionError("This conversation is full. Please restart chat.")
    nonce = secrets.token_bytes(12)
    encrypted = cipher().encrypt(nonce, zlib.compress(payload), b"sasamama-session-v1")
    return base64.urlsafe_b64encode(nonce + encrypted).decode()


def decode_state(token):
    try:
        if not isinstance(token, str) or not 40 <= len(token) <= MAX_BODY:
            raise ValueError()
        blob = base64.b64decode(token, altchars=b"-_", validate=True)
        compressed = cipher().decrypt(blob[:12], blob[12:], b"sasamama-session-v1")
        decoder = zlib.decompressobj()
        payload = decoder.decompress(compressed, MAX_STATE + 1)
        if len(payload) > MAX_STATE or not decoder.eof:
            raise ValueError()
        state = json.loads(payload)
        if not isinstance(state, dict) or state.get("expires", 0) <= time.time():
            raise ValueError()
        return state
    except RuntimeError:
        raise
    except Exception:
        raise SessionError("Your conversation has expired or could not be restored. Please select Restart chat.") from None


BaseHandler = create_handler()


class handler(BaseHandler):
    def allowed_host(self):
        if not os.environ.get("VERCEL"):
            return super().allowed_host()
        allowed = {os.environ.get(name, "") for name in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "APP_HOST")}
        return self.headers.get("Host", "") in allowed - {""}

    def session(self):
        if getattr(self, "state", None) is not None:
            return self.state
        token = getattr(self, "request_token", None)
        if token and self.path != "/api/reset":
            try:
                state = decode_state(token)
            except SessionError:
                if self.path != "/api/conversation":
                    raise
                state = None
        else:
            state = None
        if state is None:
            state = {"profile": {}, "setup": None, "last_question": "", "history": [], "replies": [],
                     "requests": [], "care_requests": [], "events": [], "queue": [], "progress": "Ready to help"}
        state["expires"] = time.time() + 3600
        state["lock"] = threading.RLock()
        self.state = state
        return state

    def send(self, code, payload, mime="application/json; charset=utf-8"):
        if isinstance(payload, dict) and getattr(self, "state", None) is not None and self.path != "/api/progress":
            payload = {**payload, "_session": encode_state(self.state)}
        return super().send(code, payload, mime)

    def mapped_path(self):
        parsed = urlsplit(self.path)
        endpoint = parse_qs(parsed.query).get("endpoint", [""])[0].strip("/")
        return "/health" if endpoint == "health" else "/api/" + endpoint if endpoint else parsed.path

    def do_GET(self):
        self.path = self.mapped_path()
        if self.path.startswith("/api/"):
            return self.send(405, {"error": "Please use the SasaMama page to restore or update a conversation."})
        return super().do_GET()

    def do_POST(self):
        self.path = self.mapped_path()
        self.state = None
        try:
            scheme = "https://" if os.environ.get("VERCEL") else "http://"
            origin = self.headers.get("Origin")
            if not self.allowed_host() or (origin and origin != scheme + self.headers.get("Host", "")):
                return self.send(403, {"error": "Please use the SasaMama page."})
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send(415, {"error": "Expected a JSON request."})
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
            self.request_token = body.pop("_session", None)
            clean = json.dumps(body).encode()
            if len(clean) > 8192:
                raise ValueError()
            self.rfile = io.BytesIO(clean)
            self.headers.replace_header("Content-Length", str(len(clean)))
            if self.path in {"/api/conversation", "/api/progress"}:
                return super().do_GET()
            return super().do_POST()
        except SessionError as error:
            self.state = None
            return self.send(400, {"error": str(error)})
        except (ValueError, UnicodeDecodeError):
            return self.send(400, {"error": "Please send a shorter, valid message."})
        except Exception:
            self.state = None
            return self.send(503, {"error": "I couldn't complete that request. Please try again. For urgent help, call 922 or seek care now; don't wait for this chat."})
